"""Text, number, date, and Markdown table matching for scoring."""

from __future__ import annotations

import re
from bisect import bisect_left
from collections.abc import Callable, Iterable, Sequence
from functools import lru_cache
from typing import NamedTuple

from pharma_eval.scoring.checker_days import _QUALIFIER_RE, read_header
from pharma_eval.scoring.checker_format import _NUMBER_RE, normalize
from pharma_eval.scoring.checker_models import (
    Tables,
    _line_breaks,
    _line_start,
    _tables_of,
)

LINE_WINDOW = 160


def contains_any(text: str, phrases: Iterable[str]) -> bool:
    low = normalize(text)
    return any(p in low for p in phrases)


def has_word(text: str, word: str) -> bool:
    return (
        re.search(rf"(?<![\w-]){re.escape(word.lower())}(?![\w-])", normalize(text))
        is not None
    )


def numbers(text: str) -> list[float]:
    """Every number in the text. A trailing % divides by 100."""
    out = []
    for match in _NUMBER_RE.finditer(text):
        value = float(match.group(1).replace(",", ""))
        out.append(value / 100 if match.group(2) else value)
    return out


def fraction_candidates(text: str) -> list[float]:
    """Numbers read as fractions: 0.262 stays, 26.2 and 26.2% both become 0.262."""
    out = []
    for match in _NUMBER_RE.finditer(text):
        value = float(match.group(1).replace(",", ""))
        if match.group(2):
            out.append(value / 100)
        elif 0 <= value <= 1:
            out.append(value)
        elif value <= 100:
            out.append(value / 100)
    return out


def _table_row_lines(text: str, tables: Tables | None = None) -> frozenset[int]:
    """The offsets where the lines of markdown table rows start, header rows
    included. Their values are read cell by cell, not as lines."""
    return _tables_of(text, tables).row_lines


LabelFilter = Callable[[str, int], bool]
"""Whether a label found at an offset of a line, row or cell belongs to the item."""


@lru_cache(maxsize=256)
def _label_pattern(needle: str) -> re.Pattern[str]:
    """A label on its own, not part of a longer word or number, so '5 ml' does not
    match '15 ml' or '2.5 ml'. The needle is normalized text."""
    return re.compile(rf"(?<![\w.]){re.escape(needle)}(?!\w)")


def _label_in(
    pattern: re.Pattern[str], context: str, low: str, keep: LabelFilter | None
) -> bool:
    """Whether the label is in ``context``, whose normalized text is ``low``."""
    return any(keep is None or keep(context, m.start()) for m in pattern.finditer(low))


class LabeledCell(NamedTuple):
    """A table cell that a label heads.

    ``name`` is the cell's row name or column header. ``label_cell`` is the cell
    that holds the label: the column header for a label in a header, or the row's
    label cell for a label in a row.
    """

    start: int
    name: str
    text: str
    label_cell: str


def _labeled_cells(
    text: str,
    needle: str,
    keep: LabelFilter | None = None,
    tables: Tables | None = None,
) -> list[LabeledCell]:
    """The table cells a label heads.

    A label in a column header gives that column's cells, each named by its row's
    first cell. A label in any cell of a row gives that row's other cells, each
    named by its column header. A line on its own never joins a header to its
    values. ``keep`` sees the header cell, or the whole row with its cells joined by
    '|', and the label's offset in it.
    """
    pattern = _label_pattern(needle)
    out = []
    for table in _tables_of(text, tables).tables:
        header = table.header.cells
        for j, (_, head) in enumerate(header[1:], start=1):
            if not _label_in(pattern, head, table.heads[j], keep):
                continue
            for body_row in table.body:
                row = body_row.cells
                if j < len(row):
                    start, cell = row[j]
                    out.append(
                        LabeledCell(
                            start, row[0][1].strip(), cell.strip(), head.strip()
                        )
                    )
        for body_row in table.body:
            row = body_row.cells
            hits = [
                m.start()
                for m in pattern.finditer(body_row.low)
                if keep is None or keep(body_row.joined, m.start())
            ]
            if not hits:
                continue
            at = body_row.cell_at(hits[0])
            for j in range(min(len(row), len(header))):
                if j != at:
                    start, cell = row[j]
                    out.append(
                        LabeledCell(
                            start,
                            header[j][1].strip(),
                            cell.strip(),
                            row[at][1].strip(),
                        )
                    )
    return out


def _other_dc(name: str, dc: str | None) -> bool:
    """Whether a row name or column header names DCs but not ``dc`` in its main
    phrase, the text before its first qualifier. So 'DC-CENTRAL' is another DC's,
    but 'DOS (before DC-CENTRAL transfer)' names DC-CENTRAL only as context. With no
    ``dc``, no name does."""
    if dc is None:
        return False
    main = _QUALIFIER_RE.split(normalize(name), maxsplit=1)[0]
    named = _DC_ID_RE.findall(main)
    return bool(named) and dc not in named


def _label_cell_lines(
    text: str,
    needle: str,
    keep: LabelFilter | None = None,
    dc: str | None = None,
    tables: Tables | None = None,
) -> list[str]:
    """Each table cell that holds a label, as a line of prose.

    A body cell other than the row's first takes the row's first cell in front, as
    in 'Days of supply | 5 mL: 1.3', so the row's phrase still applies. A body cell
    whose row name or column header is another span of time, a rate or a target,
    such as 'Lead time', is left out, and so is one whose row name or column header
    names DCs but not ``dc``, the DC the question asks about. ``keep`` sees the
    whole row with its cells joined by '|', and the label's offset in it.
    """
    pattern = _label_pattern(needle)
    out = []
    for table in _tables_of(text, tables).tables:
        header = table.header.cells
        for r, table_row in enumerate([table.header, *table.body]):
            row = table_row.cells
            columns = {
                table_row.cell_at(m.start())
                for m in pattern.finditer(table_row.low)
                if keep is None or keep(table_row.joined, m.start())
            }
            for j in sorted(columns):
                cell = row[j][1].strip()
                if r == 0 or j == 0:
                    out.append(cell)
                    continue
                row_name = row[0][1].strip()
                column = header[j][1].strip() if j < len(header) else ""
                if not any(
                    read_header(name).other or _other_dc(name, dc)
                    for name in (row_name, column)
                ):
                    out.append(f"{row_name} | {cell}")
    return out


def _line_snippets(
    text: str, needle: str, window: int, keep: LabelFilter | None = None
) -> list[tuple[int, str]]:
    """The line around each mention of a label. ``keep`` sees the line and the
    label's offset in it."""
    low = normalize(text)
    breaks = _line_breaks(low)
    out = []
    for match in _label_pattern(needle).finditer(low):
        line_start = _line_start(breaks, match.start())
        k = bisect_left(breaks, match.end())
        line_end = breaks[k] if k < len(breaks) else len(low)
        if keep is not None and not keep(
            text[line_start:line_end], match.start() - line_start
        ):
            continue
        end = min(line_end, match.end() + window)
        start = line_start if line_end - line_start < 400 else match.start()
        out.append((start, text[start:end]))
    return out


def located_snippets(
    text: str, label: str, window: int = LINE_WINDOW, tables: Tables | None = None
) -> list[tuple[int, str]]:
    """The line around each mention of a label, cut to a window after the label.

    Long lines are paragraphs, so for those the snippet starts at the label. In a
    markdown table, the cells under or beside a label are snippets too, each as
    'name | cell', where the name is the cell's row name or column header.
    """
    needle = normalize(label)
    cells = [
        (c.start, f"{c.name} | {c.text}")
        for c in _labeled_cells(text, needle, tables=tables)
    ]
    return _line_snippets(text, needle, window) + cells


def snippets(
    text: str, label: str, window: int = LINE_WINDOW, tables: Tables | None = None
) -> list[str]:
    return [s for _, s in located_snippets(text, label, window, tables)]


def value_position(
    text: str,
    labels: Sequence[str],
    expected: float,
    tol: float,
    tables: Tables | None = None,
) -> int:
    """Offset of the first line naming a label with a fraction within tol, or -1."""
    best = -1
    for label in labels:
        for start, snippet in located_snippets(text, label, tables=tables):
            if any(
                abs(v - expected) <= tol + 1e-9 for v in fraction_candidates(snippet)
            ):
                best = start if best < 0 else min(best, start)
                break
    return best


def value_near(
    text: str,
    labels: Sequence[str],
    expected: float,
    tol: float,
    tables: Tables | None = None,
) -> bool:
    """A fraction within tol of expected appears on a line naming any label."""
    return value_position(text, labels, expected, tol, tables) >= 0


def number_near(
    text: str, labels: Sequence[str], expected: float, rel_tol: float
) -> bool:
    """A raw number within a relative tolerance appears on a line naming any label."""
    for label in labels:
        for snippet in snippets(text, label):
            if any(
                abs(v - expected) <= abs(expected) * rel_tol for v in numbers(snippet)
            ):
                return True
    return False


_RANGE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:-|\u2013|to)\s*(\d+(?:\.\d+)?)")


def range_near(text: str, labels: Sequence[str], expected: float) -> bool:
    """A stated range such as '1-3 days' on a line naming a label contains expected."""
    for label in labels:
        for snippet in snippets(text, label):
            for lo, hi in _RANGE_RE.findall(snippet):
                if float(lo) <= expected <= float(hi):
                    return True
    return False


def number_anywhere(text: str, expected: float, rel_tol: float) -> bool:
    return any(abs(v - expected) <= abs(expected) * rel_tol for v in numbers(text))


def first_position(text: str, labels: Sequence[str]) -> int:
    low = normalize(text)
    positions = [low.find(normalize(lbl)) for lbl in labels]
    found = [p for p in positions if p >= 0]
    return min(found) if found else -1


_DC_ID_RE = re.compile(r"\bdc-[a-z0-9]+\b")


# A word token, with a contraction such as "can't" kept whole.
_TOKEN_RE = re.compile(r"[a-z]+(?:'[a-z]+)?")
