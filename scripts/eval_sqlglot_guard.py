"""Evaluate sqlglot as the read-only SQL guard and the semantic fence.

This is an evaluation only. pharma_eval/agent/sql_guard.py is unchanged.

The script runs the offline tests once with check_read_only and SemanticFence's
reasons and refusal recorded, so every statement a test sends through the guard
or the fence becomes a case, with the current verdict. The tests pass, so each
recorded verdict is the one a test expects. Each case is then checked with
sqlglot under the Databricks and T-SQL dialects, and the report lists the
statements each approach accepts and rejects where it differs from the current
guard.

Run: uv run python scripts/eval_sqlglot_guard.py --out report.md [test paths]
"""

from __future__ import annotations

import argparse
import logging
import re
import sys
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

import pytest
import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

from pharma_eval.agent import sql_guard
from pharma_eval.agent.sql_guard import ReadOnlyViolationError, SemanticFence
from pharma_eval.scoring.audit_models import AuditCall, Flag
from pharma_eval.scoring.auditor import Auditor

DIALECTS = ("databricks", "tsql")
TESTS_DIR = Path(__file__).resolve().parents[1] / "tests"
# This script's own tests run the recorder on statements of their own.
OWN_TESTS = TESTS_DIR / "scripts" / "test_eval_sqlglot_guard.py"
# Always passed, so naming other test paths keeps the docker filter, and the
# recorder never records its own tests.
FIXED_PYTEST_ARGS = ("-m", "not docker", f"--ignore={OWN_TESTS}")
# Nodes that change data, schema, grants or session state, and Command, which is
# a statement sqlglot could not parse and kept as text.
_NOT_READ_ONLY = (
    exp.DML,
    exp.DDL,
    exp.Into,
    exp.Command,
    exp.Execute,
    exp.Use,
    exp.Set,
    exp.Grant,
    exp.Revoke,
    exp.TruncateTable,
    exp.Show,
    exp.Describe,
    exp.Pragma,
    exp.Transaction,
)


@dataclass(frozen=True)
class Verdict:
    accepted: bool
    reason: str = ""


ACCEPT = Verdict(True)


@dataclass(frozen=True)
class GuardCase:
    """A statement a test sent through check_read_only, and the verdict."""

    sql: str
    current: Verdict


@dataclass(frozen=True)
class FenceCase:
    """A statement a test sent through the fence, and whether it was refused."""

    sql: str
    fence: SemanticFence
    refused: bool


def _parse(sql: str, dialect: str) -> list[exp.Expr]:
    """The statements sqlglot reads, without the empty ones. Raises SqlglotError."""
    return [
        statement
        for statement in sqlglot.parse(sql, read=dialect)
        if statement is not None and not isinstance(statement, exp.Semicolon)
    ]


def sqlglot_read_only(sql: str, dialect: str) -> Verdict:
    """The read-only check as sqlglot can do it: one query, and no node in it that
    writes or that sqlglot kept as unparsed text."""
    try:
        statements = _parse(sql, dialect)
    except SqlglotError as err:
        return Verdict(False, f"sqlglot cannot parse it: {type(err).__name__}")
    if not statements:
        return Verdict(False, "empty or non-SQL statement")
    if len(statements) > 1:
        return Verdict(False, "expected exactly one statement")
    [statement] = statements
    if not isinstance(statement, exp.Query):
        return Verdict(False, f"not a query: {type(statement).__name__}")
    node = statement.find(*_NOT_READ_ONLY)
    if node is not None:
        return Verdict(False, f"not read-only: {type(node).__name__}")
    return ACCEPT


def guard_approaches() -> dict[str, Callable[[str], bool]]:
    """Each candidate guard, as whether it accepts a statement. "both" accepts
    only what both dialects accept, as the current guard does with its two
    quoting rules. The last keeps the current guard's unreadable() check first."""

    def accepts(dialect: str) -> Callable[[str], bool]:
        return lambda sql: sqlglot_read_only(sql, dialect).accepted

    def both(sql: str) -> bool:
        return all(accepts(dialect)(sql) for dialect in DIALECTS)

    return {
        "sqlglot databricks": accepts("databricks"),
        "sqlglot tsql": accepts("tsql"),
        "sqlglot both": both,
        "unreadable() + sqlglot both": lambda sql: (
            sql_guard.unreadable(sql) is None and both(sql)
        ),
    }


def misses(
    cases: Sequence[GuardCase], accepts: Callable[[str], bool]
) -> list[GuardCase]:
    """The cases the current guard rejects and the approach accepts."""
    return [case for case in cases if not case.current.accepted and accepts(case.sql)]


def _texts(tree: exp.Expr) -> list[str]:
    """The identifiers, string literals and comments in a statement."""
    texts: list[str] = []
    for node in tree.walk():
        texts += node.comments or []
        if isinstance(node, exp.Identifier) or (
            isinstance(node, exp.Literal) and node.is_string
        ):
            texts.append(node.name)
    return texts


def _names_a_target(tree: exp.Expr, fence: SemanticFence) -> bool:
    """Whether the statement names a fenced name, schema, catalog or function."""
    texts = _texts(tree)
    for name in fence.names:
        word = re.compile(rf"(?<![A-Za-z0-9_]){re.escape(name)}(?![A-Za-z0-9_])", re.I)
        if any(word.search(text) for text in texts):
            return True
    # A column's qualifier names a table the same way a table reference does,
    # as in information_schema.tables.table_name.
    qualifiers = [table.parts for table in tree.find_all(exp.Table)] + [
        column.parts[:-1] for column in tree.find_all(exp.Column)
    ]
    for qualifier in qualifiers:
        parts = [part.name.lower() for part in qualifier]
        if set(parts) & fence.schemas or (
            len(parts) >= 3 and parts[0] in fence.catalogs
        ):
            return True
    return any(
        (func.name if isinstance(func, exp.Anonymous) else func.sql_name()).upper()
        in fence.functions
        for func in tree.find_all(exp.Func)
    )


def sqlglot_fence_refuses(sql: str, fence: SemanticFence, dialect: str) -> bool:
    """The fence as sqlglot can apply it. A statement it cannot read as one
    statement is refused, which fails closed. Names count in identifiers, string
    literals and comments, as the current fence counts them."""
    try:
        statements = _parse(sql, dialect)
    except SqlglotError:
        return True
    if len(statements) != 1:
        return True
    [tree] = statements
    kind = tree.name if isinstance(tree, exp.Command) else type(tree).__name__
    return kind.upper() in fence.statements or _names_a_target(tree, fence)


@contextmanager
def _recording() -> Iterator[
    tuple[dict[str, GuardCase], dict[tuple[str, SemanticFence], FenceCase]]
]:
    """Record every check_read_only call and fence check until the block ends.

    check_read_only is replaced on its module before the tests import it, so
    each test module and tool module binds the recording version. The auditor
    also passes the table names from a tool's input through the fence. Those
    are not statements, so only the statements of an audited call are recorded.
    """
    guard: dict[str, GuardCase] = {}
    fence: dict[tuple[str, SemanticFence], FenceCase] = {}
    auditing: list[bool] = []
    check = sql_guard.check_read_only
    reasons = SemanticFence.reasons
    refusal = SemanticFence.refusal
    flags = Auditor._flags

    def recorded_check(sql: str) -> None:
        try:
            check(sql)
        except ReadOnlyViolationError as err:
            guard.setdefault(sql, GuardCase(sql, Verdict(False, str(err))))
            raise
        guard.setdefault(sql, GuardCase(sql, ACCEPT))

    def recorded_reasons(
        self: SemanticFence, sql: str, *, platform: str | None
    ) -> list[str]:
        found = reasons(self, sql, platform=platform)
        if not auditing:
            fence.setdefault((sql, self), FenceCase(sql, self, bool(found)))
        return found

    def recorded_flags(self: Auditor, call: AuditCall, arm: str) -> list[Flag]:
        if arm in self.policy.fence.arms:
            for statement in call.statements:
                recorded_reasons(
                    self.policy.fence, statement.sql, platform=statement.platform
                )
        auditing.append(True)
        try:
            return flags(self, call, arm)
        finally:
            auditing.pop()

    def recorded_refusal(
        self: SemanticFence, sql: str, *, platform: str | None
    ) -> str | None:
        found = refusal(self, sql, platform=platform)
        fence.setdefault((sql, self), FenceCase(sql, self, found is not None))
        return found

    sql_guard.check_read_only = recorded_check
    SemanticFence.reasons = recorded_reasons  # type: ignore[method-assign]
    SemanticFence.refusal = recorded_refusal  # type: ignore[method-assign]
    Auditor._flags = recorded_flags  # type: ignore[method-assign]
    try:
        yield guard, fence
    finally:
        sql_guard.check_read_only = check
        SemanticFence.reasons = reasons  # type: ignore[method-assign]
        SemanticFence.refusal = refusal  # type: ignore[method-assign]
        Auditor._flags = flags  # type: ignore[method-assign]


def record_cases(pytest_args: Sequence[str]) -> tuple[list[GuardCase], list[FenceCase]]:
    """Run pytest with the guard and the fence recorded. Raises RuntimeError
    when the run fails, since a failed test's verdict is not the expected one."""
    with _recording() as (guard, fence):
        code = pytest.main(["-q", *FIXED_PYTEST_ARGS, *pytest_args])
    if code != pytest.ExitCode.OK:
        raise RuntimeError(f"the recorded test run failed with exit code {code}")
    return list(guard.values()), list(fence.values())


def _verdict(accepted: bool) -> str:
    return "accepts" if accepted else "rejects"


def write_report(
    guard: Sequence[GuardCase], fence: Sequence[FenceCase], out: TextIO
) -> None:
    """A Markdown report: a summary per approach, then every case where an
    approach differs from the current guard or fence."""
    approaches = guard_approaches()
    accepted = [case for case in guard if case.current.accepted]
    rejected = [case for case in guard if not case.current.accepted]
    out.write(f"# sqlglot {sqlglot.__version__} as the SQL guard\n\n")
    out.write(
        f"{len(guard)} statements went through check_read_only in the tests: "
        f"{len(accepted)} accepted and {len(rejected)} rejected.\n\n"
        "| Approach | Accepts what the guard accepts | Rejects what the guard "
        "rejects | Misses |\n|---|---|---|---|\n"
    )
    for name, accepts in approaches.items():
        kept = sum(accepts(case.sql) for case in accepted)
        refused = len(rejected) - len(misses(rejected, accepts))
        out.write(
            f"| {name} | {kept}/{len(accepted)} | {refused}/{len(rejected)} | "
            f"{len(rejected) - refused} |\n"
        )
    out.write("\n## Statements where an approach differs from the guard\n\n")
    for case in guard:
        verdicts = {name: accepts(case.sql) for name, accepts in approaches.items()}
        if all(value == case.current.accepted for value in verdicts.values()):
            continue
        out.write(
            f"- `{case.sql!r}`\n  - current guard {_verdict(case.current.accepted)}"
        )
        if case.current.reason:
            out.write(f": {case.current.reason}")
        out.write("\n")
        for dialect in DIALECTS:
            verdict = sqlglot_read_only(case.sql, dialect)
            out.write(f"  - sqlglot {dialect} {_verdict(verdict.accepted)}")
            out.write(f": {verdict.reason}\n" if verdict.reason else "\n")
    if not fence:
        return
    refused = sum(case.refused for case in fence)
    out.write(
        f"\n## The fence\n\n{len(fence)} statements went through the fence: "
        f"{refused} refused. sqlglot refuses a statement when either dialect "
        "does.\n\n"
    )
    for checked in fence:
        by_dialect = {
            dialect: sqlglot_fence_refuses(checked.sql, checked.fence, dialect)
            for dialect in DIALECTS
        }
        if any(by_dialect.values()) == checked.refused:
            continue
        out.write(
            f"- `{checked.sql!r}`\n  - current fence "
            f"{'refuses' if checked.refused else 'allows'}; "
            + ", ".join(
                f"sqlglot {dialect} {'refuses' if value else 'allows'}"
                for dialect, value in by_dialect.items()
            )
            + "\n"
        )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True, help="the report file")
    parser.add_argument(
        "pytest_args",
        nargs="*",
        default=[str(TESTS_DIR)],
        help="test paths, after the fixed docker filter and --ignore",
    )
    args = parser.parse_args(argv)
    # sqlglot logs a warning for each statement it keeps as a Command.
    logging.getLogger("sqlglot").setLevel(logging.ERROR)
    guard, fence = record_cases(args.pytest_args)
    with args.out.open("w") as out:
        write_report(guard, fence, out)
    sys.stdout.write(f"wrote {args.out}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
