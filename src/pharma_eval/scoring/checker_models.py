"""Inputs and facts shared by deterministic scoring rules."""

from __future__ import annotations

import re
from bisect import bisect_left
from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from functools import cached_property
from itertools import accumulate, pairwise
from typing import Any

from pharma_eval.scoring.checker_format import normalize
from pharma_settings.resources import DEFAULT_NAMES, ResourceNames


class CheckerError(KeyError):
    """No rule exists for a checker name, or the key lacks a needed field."""


@dataclass(frozen=True)
class CheckInput:
    """What a rule sees: the final answer, the key, and the SQL the agent ran.

    executed_sql leaves out the harness's describe_table samples, which the agent
    did not write. A Genie statement counts: the agent asked for it.
    """

    answer: str
    key: dict[str, Any]
    executed_sql: Sequence[str] = ()
    resources: ResourceNames = DEFAULT_NAMES

    @cached_property
    def tables(self) -> Tables:
        """The answer's markdown tables, parsed once for all of a rule's lookups.

        The parse lives on the CheckInput, and no module-level cache may hold a
        whole answer.
        """
        return Tables.of(self.answer)


class FactOwner(StrEnum):
    """Who decides a fact. The checker decides its own facts. An EITHER fact is
    the checker's when it holds and is deferred to the grader when it fails."""

    CHECKER = "checker"
    EITHER = "either"


@dataclass(frozen=True)
class Fact:
    name: str
    ok: bool
    main: bool = True
    detail: str = ""
    owner: FactOwner = FactOwner.CHECKER


@dataclass(frozen=True)
class CheckResult:
    score: float
    verdict: str
    facts: list[Fact] = field(default_factory=list)

    def failed(self) -> list[str]:
        return [f.name for f in self.facts if not f.ok]


def result_from_facts(facts: list[Fact]) -> CheckResult:
    if all(f.ok for f in facts):
        return CheckResult(1.0, "correct", facts)
    if all(f.ok for f in facts if f.main):
        return CheckResult(0.5, "partial", facts)
    return CheckResult(0.0, "incorrect", facts)


Cell = tuple[int, str]
"""A markdown table cell: its offset in the text and its text."""


_TABLE_RULE_CELL_RE = re.compile(r"\s*:?-+:?\s*")


def _table_cells(line: str, offset: int) -> list[Cell]:
    """The cells of one markdown table line. The outer pipes are optional."""
    pipes = [i for i, ch in enumerate(line) if ch == "|"]
    bounds = pipes if line.lstrip().startswith("|") else [-1, *pipes]
    cells = [(offset + a + 1, line[a + 1 : b]) for a, b in pairwise(bounds)]
    if line.rstrip().endswith("|"):
        return cells
    return [*cells, (offset + bounds[-1] + 1, line[bounds[-1] + 1 :])]


def _is_table_rule(line: str) -> bool:
    """A line such as |---|:--:| or ---|--- that sits under a table header."""
    return "|" in line and all(
        _TABLE_RULE_CELL_RE.fullmatch(cell) for _, cell in _table_cells(line, 0)
    )


def _markdown_tables(text: str) -> list[list[list[Cell]]]:
    """Each markdown table as its header row then its body rows.

    As in GitHub's markdown, a table is a header line with a pipe, a rule line such
    as |---|:--:| under it, and the lines after that up to the first line without a
    pipe. The outer pipes are optional. The rule line is left out.
    """
    lines = text.splitlines(keepends=True)
    offsets = list(accumulate((len(line) for line in lines), initial=0))
    tables: list[list[list[Cell]]] = []
    i = 1
    while i < len(lines):
        header = lines[i - 1]
        if not _is_table_rule(lines[i]) or "|" not in header or _is_table_rule(header):
            i += 1
            continue
        rows = [_table_cells(header.rstrip("\r\n"), offsets[i - 1])]
        i += 1
        while i < len(lines) and "|" in lines[i]:
            rows.append(_table_cells(lines[i].rstrip("\r\n"), offsets[i]))
            i += 1
        tables.append(rows)
    return tables


@dataclass(frozen=True)
class TableRow:
    """A table row, with its cells joined by '|' as the label search reads it.

    ``low`` is the joined text normalized. ``ends`` holds where each cell ends in
    the joined text, the '|' after it included.
    """

    cells: tuple[Cell, ...]
    joined: str
    low: str
    ends: tuple[int, ...]

    @classmethod
    def of(cls, cells: Sequence[Cell]) -> TableRow:
        joined = "|".join(cell for _, cell in cells)
        ends = tuple(accumulate(len(cell) + 1 for _, cell in cells))
        return cls(tuple(cells), joined, normalize(joined), ends)

    def cell_at(self, offset: int) -> int:
        """The index of the cell that holds an offset of the joined text."""
        return next(k for k, end in enumerate(self.ends) if offset < end)


@dataclass(frozen=True)
class Table:
    """A markdown table: its header row, its body rows and its header cells
    normalized."""

    header: TableRow
    body: tuple[TableRow, ...]
    heads: tuple[str, ...]


@dataclass(frozen=True)
class Tables:
    """A text's markdown tables, parsed once, with the offsets where the lines of
    their rows start, header rows included."""

    text: str
    tables: tuple[Table, ...]
    row_lines: frozenset[int]

    @classmethod
    def of(cls, text: str) -> Tables:
        parsed = _markdown_tables(text)
        tables = tuple(
            Table(
                TableRow.of(header),
                tuple(TableRow.of(row) for row in body),
                tuple(normalize(head) for _, head in header),
            )
            for header, *body in parsed
        )
        row_lines = frozenset(
            text.rfind("\n", 0, row[0][0]) + 1
            for table in parsed
            for row in table
            if row
        )
        return cls(text, tables, row_lines)

    def checked(self, text: str) -> Tables:
        """These tables, after a check that they were parsed from ``text``."""
        if text != self.text:
            raise ValueError("the tables were parsed from another text")
        return self


def _tables_of(text: str, tables: Tables | None) -> Tables:
    return Tables.of(text) if tables is None else tables.checked(text)


def _line_breaks(text: str) -> list[int]:
    """The offset of each line break in the text, in order."""
    return [m.start() for m in re.finditer("\n", text)]


def _line_start(breaks: Sequence[int], offset: int) -> int:
    """Where the line holding offset starts, given the text's line breaks. The
    lookup costs the same on a long line as on a short one."""
    k = bisect_left(breaks, offset)
    return breaks[k - 1] + 1 if k else 0


def _key(key: dict[str, Any], name: str) -> Any:
    try:
        return key[name]
    except KeyError as exc:
        raise CheckerError(f"answer key has no field {name!r}") from exc
