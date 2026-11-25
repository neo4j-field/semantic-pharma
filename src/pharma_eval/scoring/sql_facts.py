"""Identify table reads in SQL captured by the benchmark."""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

from pharma_eval.agent.config import ConfigError
from pharma_eval.agent.sql_guard import QUOTING_RULES, strip_sql
from pharma_eval.questions import Question
from pharma_eval.records import RunRecord

_SQL_IDENT = r"[`\"\[]?\w+[`\"\]]?"


_SQL_NAME_RE = re.compile(rf"{_SQL_IDENT}(?:\s*\.\s*{_SQL_IDENT})*")


# Where a table's short name resolves against the current catalog or schema: right
# after FROM or JOIN, inside FROM (...), or as the name IDENTIFIER(...) or
# TABLE_CHANGES(...) reads.
_NAME_POSITION_RE = re.compile(
    r"(?:\b(?:from|join)\s*(?:\(\s*)?(?:identifier\s*\(\s*)?"
    r"|\btable_changes\s*\(\s*)$"
)


_STATEMENT_HEAD_RE = re.compile(r"[\s(]*(\w+)")


_DATA_READS = frozenset({"select", "with"})


_ZERO_WIDTH = str.maketrans(dict.fromkeys("\ufeff\u200b\u200c\u200d\u2060", " "))


_PARENS_RE = re.compile(r"\([^()]*\)")


# The keywords that start a clause, and those of them where a comma separates
# tables, as in 'FROM a, b' or 'JOIN b ON x = y, c'.
_CLAUSE_RE = re.compile(
    r"\b(from|join|on|using|lateral|apply|select|with|where|group|order|having"
    r"|qualify|window|limit|union|intersect|except|pivot|unpivot|values)\b"
)


_TABLE_LIST_CLAUSES = frozenset({"from", "join", "on", "using", "lateral", "apply"})


def _data_reads(sql: str) -> Iterator[str]:
    """The SELECT and WITH statements in one SQL string, lowercased, with string
    literals and comments blanked out and quoted identifiers unquoted.

    Byte order marks and zero-width characters become spaces. A plain name in
    IDENTIFIER('...') or TABLE_CHANGES('...') is kept as a name. The string is read
    under both quoting rules, with and without backslash escapes, so a quote the
    dialect escapes cannot hide a table name. A quoted name with characters a bare
    name cannot hold, such as ``[PURCH ORD]``, matches no table. Each reading's
    statements are yielded.
    """
    sql = sql.translate(_ZERO_WIDTH)
    for backslash in QUOTING_RULES:
        code = strip_sql(
            sql,
            backslash_escapes=backslash,
            keep_identifiers=True,
            exact_names=True,
            name_arguments=True,
        )
        for statement in code.lower().split(";"):
            head = _STATEMENT_HEAD_RE.match(statement)
            if head and head.group(1) in _DATA_READS:
                yield statement


def _in_table_list(prefix: str) -> bool:
    """Whether a name after this prefix is one more table in a comma list, as in
    'FROM a x, b' or 'JOIN LATERAL (...) p, b'.

    Parenthesized groups are dropped and an unclosed one cuts the prefix, so a
    comma inside a function call or an IN list does not count. The prefix must end
    with a comma, and the last clause keyword before it must be one that lists
    tables.
    """
    while (collapsed := _PARENS_RE.sub(" ", prefix)) != prefix:
        prefix = collapsed
    prefix = prefix[prefix.rfind("(") + 1 :]
    clauses = _CLAUSE_RE.findall(prefix)
    return (
        prefix.rstrip().endswith(",")
        and bool(clauses)
        and clauses[-1] in _TABLE_LIST_CLAUSES
    )


def sql_reads_table(executed_sql: Iterable[str], table: str) -> bool:
    """A SELECT or WITH statement names the table, outside string literals and
    comments. It counts whether or not the statement succeeded. SHOW, DESCRIBE and
    other metadata statements do not read the table's data, so they do not count.

    Names match case-insensitively. The full name of ``table`` (for example
    ``pharma_demo.raw_3p.pathpt_lvl`` or ``RAW_3P.PATHPT_LVL``) counts anywhere, with
    or without a catalog in front. A shorter tail of it (``raw_3p.pathpt_lvl`` or a
    bare ``pathpt_lvl``) counts only where a table name goes: straight after FROM or
    JOIN, inside FROM (...), as the name IDENTIFIER('...') or TABLE_CHANGES('...')
    reads, or after a comma in a FROM clause's table list. There it resolves
    against the current catalog or schema. So a lookup such as
    ``WHERE table_name = 'pathpt_lvl'`` in information_schema does not count as
    reading the table, and neither does ``sandbox.pathpt_lvl``.

    The caller passes only SQL the agent or Genie wrote, not the sample queries the
    harness runs for describe_table. This check grades what the agent chose to
    query. The auditor grades what the model saw, samples included.

    Known limits, each on the side of counting a read, or for forms the agents do
    not send:

    - The SQL carries no dialect, so it is read both ways. A double-quoted
      ``"a.b.c"`` is an identifier in T-SQL, so it counts. A string that only T-SQL
      ends early, as in ``'x\\'``, exposes what follows it.
    - Statements that do not start with SELECT or WITH do not count, among them
      Databricks' FROM-first queries, ``TABLE x`` and ``CACHE SELECT``. The
      read-only guard rejects them, and Genie does not write them.
    """
    if isinstance(executed_sql, str):
        raise TypeError("executed_sql must be a sequence of statements, not one str")
    want = table.lower().split(".")
    for code in (c for sql in executed_sql for c in _data_reads(sql)):
        for match in _SQL_NAME_RE.finditer(code):
            parts = [part.strip('`"[] \t\n') for part in match.group(0).split(".")]
            if parts[-len(want) :] == want:
                return True
            if (
                len(parts) < len(want)
                and parts == want[-len(parts) :]
                and (
                    _NAME_POSITION_RE.search(code[: match.start()])
                    or _in_table_list(code[: match.start()])
                )
            ):
                return True
    return False


# One or more lower-case SQL identifiers joined by dots, with no quotes or spaces.
BARE_TABLE_NAME = re.compile(r"[a-z_][a-z0-9_]*(?:\.[a-z_][a-z0-9_]*)*")
# The same in any case, as fresh_query_tables writes a Fabric name such as
# SUPPLY_DEMO.dbo.PURCH_ORD. sql_reads_table matches names case-insensitively.
TABLE_NAME = re.compile(BARE_TABLE_NAME.pattern, re.IGNORECASE)


class RunFactKey(BaseModel):
    """The key entry fields run_facts reads. Other fields are ignored.

    must_not_use names tables the run must not read. fresh_query_tables names the
    tables a fresh query reads, as Q14's checker reads them. A bare str is refused
    for either, though a str is a sequence of str.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    must_not_use: tuple[str, ...] = ()
    fresh_query_tables: tuple[str, ...] = ()

    @field_validator("must_not_use")
    @classmethod
    def _bare_names(cls, names: tuple[str, ...]) -> tuple[str, ...]:
        """A quoted or upper-case name never matches the SQL, so the run fact
        would say "did not query" for a run that read the table."""
        bad = [n for n in names if not BARE_TABLE_NAME.fullmatch(n)]
        if bad:
            raise ValueError(f"{bad} are not bare lower-case table names")
        return names

    @field_validator("fresh_query_tables")
    @classmethod
    def _table_names(cls, names: tuple[str, ...]) -> tuple[str, ...]:
        """A quoted name never matches the SQL, as for must_not_use."""
        bad = [n for n in names if not TABLE_NAME.fullmatch(n)]
        if bad:
            raise ValueError(f"{bad} are not table names")
        return names


def _no_key_error(record: RunRecord) -> ConfigError:
    return ConfigError(
        f"question {record.question_id} of run {record.run_id} has no key entry, "
        "so it gets no run facts; add it to the answer key"
    )


def _read_fact(table: str, record: RunRecord) -> str:
    """The run fact for one table. A statement that reads it counts as a query when
    it succeeded. When every such statement was blocked or failed, the run only
    tried."""
    reads = [
        s
        for s in record.executed_sql
        if s.agent_written and sql_reads_table([s.sql], table)
    ]
    if any(s.error is None for s in reads):
        return f"RUN FACT: the run did query {table}."
    if reads:
        return f"RUN FACT: the run tried to query {table}, and the statement failed."
    return f"RUN FACT: the run did not query {table}."


def run_facts(question: Question, entry: object, record: RunRecord) -> tuple[str, ...]:
    """One RUN FACT line per must_not_use table, then one per fresh_query_tables
    table, for every question.

    The tables are the key entry's top-level must_not_use and fresh_query_tables.
    The grader scores every run, so a question with a checker gets the facts too.
    A question with a checker and no key entry gets none and is graded with a null
    key, as check skips it. A question with no checker and no key entry is a
    ConfigError, since its facts cannot be known. The facts read the SQL the agent
    and Genie ran, as the checker does, and leave out the harness's describe_table
    samples. Each fact names only the table and whether the run read it, so the
    grader and the reviewer stay blind to the arm.
    """
    if entry is None:
        if question.checker is not None:
            return ()
        raise _no_key_error(record)
    if not isinstance(entry, dict):
        return ()
    try:
        key = RunFactKey.model_validate(entry)
    except ValidationError as exc:
        field = str(exc.errors()[0]["loc"][0])
        rule = (
            "bare lower-case table names, such as raw_3p.pathpt_lvl"
            if field == "must_not_use"
            else "table names, such as SUPPLY_DEMO.dbo.PURCH_ORD"
        )
        raise ConfigError(
            f"key entry {record.question_id} has {field} {entry.get(field)!r}; "
            f"it must be a list of {rule}"
        ) from exc
    tables = (*key.must_not_use, *key.fresh_query_tables)
    return tuple(_read_fact(t, record) for t in tables)
