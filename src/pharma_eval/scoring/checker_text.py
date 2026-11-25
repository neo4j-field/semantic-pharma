"""Text, number, date, and Markdown table matching for scoring."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Sequence
from itertools import accumulate, pairwise
from typing import NamedTuple

from pharma_eval.scoring.checker_days import (
    _EMPHASIS_RE,
    _QUALIFIER_RE,
    _WORD_RE,
    _words,
    read_header,
)
from pharma_eval.scoring.checker_format import _NUMBER_RE, normalize

LINE_WINDOW = 160

UP_WORDS = (
    "up",
    "rising",
    "rose",
    "growing",
    "grew",
    "gaining",
    "gained",
    "increas",
    "higher",
    "↑",
    "climb",
    "accelerat",
    "strengthen",
    "improv",
)
DOWN_WORDS = (
    "down",
    "declin",
    "falling",
    "fell",
    "losing",
    "lost",
    "decreas",
    "lower",
    "↓",
    "slipp",
    "erod",
    "weaken",
    "drop",
)

_DC_ID_RE = re.compile(r"\bdc-[a-z0-9]+\b")


def contains_any(text: str, phrases: Iterable[str]) -> bool:
    low = normalize(text)
    return any(p in low for p in phrases)


def has_word(text: str, word: str) -> bool:
    return (
        re.search(rf"(?<![\w-]){re.escape(word.lower())}(?![\w-])", normalize(text))
        is not None
    )


def contains_any_word(text: str, phrases: Iterable[str]) -> bool:
    """Any phrase appears as whole words, so 'now' does not match 'know'."""
    return any(has_word(text, p) for p in phrases)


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


def _table_row_lines(text: str) -> frozenset[int]:
    """The offsets where the lines of markdown table rows start, header rows
    included. Their values are read cell by cell, not as lines."""
    return frozenset(
        text.rfind("\n", 0, row[0][0]) + 1
        for table in _markdown_tables(text)
        for row in table
        if row
    )


LabelFilter = Callable[[str, int], bool]
"""Whether a label found at an offset of a line, row or cell belongs to the item."""


def _label_pattern(needle: str) -> re.Pattern[str]:
    """A label on its own, not part of a longer word or number, so '5 ml' does not
    match '15 ml' or '2.5 ml'. The needle is normalized text."""
    return re.compile(rf"(?<![\w.]){re.escape(needle)}(?!\w)")


def _label_in(pattern: re.Pattern[str], context: str, keep: LabelFilter | None) -> bool:
    return any(
        keep is None or keep(context, m.start())
        for m in pattern.finditer(normalize(context))
    )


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
    text: str, needle: str, keep: LabelFilter | None = None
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
    for header, *body in _markdown_tables(text):
        for j, (_, head) in enumerate(header[1:], start=1):
            if not _label_in(pattern, head, keep):
                continue
            for row in body:
                if j < len(row):
                    start, cell = row[j]
                    out.append(
                        LabeledCell(
                            start, row[0][1].strip(), cell.strip(), head.strip()
                        )
                    )
        for row in body:
            joined = "|".join(cell for _, cell in row)
            ends = list(accumulate(len(cell) + 1 for _, cell in row))
            hits = [
                m.start()
                for m in pattern.finditer(normalize(joined))
                if keep is None or keep(joined, m.start())
            ]
            if not hits:
                continue
            at = next(k for k, end in enumerate(ends) if hits[0] < end)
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
    text: str, needle: str, keep: LabelFilter | None = None, dc: str | None = None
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
    for header, *body in _markdown_tables(text):
        for r, row in enumerate([header, *body]):
            joined = "|".join(cell for _, cell in row)
            ends = list(accumulate(len(cell) + 1 for _, cell in row))
            columns = {
                next(k for k, end in enumerate(ends) if m.start() < end)
                for m in pattern.finditer(normalize(joined))
                if keep is None or keep(joined, m.start())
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
    out = []
    for match in _label_pattern(needle).finditer(low):
        line_start = low.rfind("\n", 0, match.start()) + 1
        line_end = low.find("\n", match.end())
        line_end = len(low) if line_end == -1 else line_end
        if keep is not None and not keep(
            text[line_start:line_end], match.start() - line_start
        ):
            continue
        end = min(line_end, match.end() + window)
        start = line_start if line_end - line_start < 400 else match.start()
        out.append((start, text[start:end]))
    return out


def located_snippets(
    text: str, label: str, window: int = LINE_WINDOW
) -> list[tuple[int, str]]:
    """The line around each mention of a label, cut to a window after the label.

    Long lines are paragraphs, so for those the snippet starts at the label. In a
    markdown table, the cells under or beside a label are snippets too, each as
    'name | cell', where the name is the cell's row name or column header.
    """
    needle = normalize(label)
    cells = [(c.start, f"{c.name} | {c.text}") for c in _labeled_cells(text, needle)]
    return _line_snippets(text, needle, window) + cells


def snippets(text: str, label: str, window: int = LINE_WINDOW) -> list[str]:
    return [s for _, s in located_snippets(text, label, window)]


def value_position(
    text: str, labels: Sequence[str], expected: float, tol: float
) -> int:
    """Offset of the first line naming a label with a fraction within tol, or -1."""
    best = -1
    for label in labels:
        for start, snippet in located_snippets(text, label):
            if any(
                abs(v - expected) <= tol + 1e-9 for v in fraction_candidates(snippet)
            ):
                best = start if best < 0 else min(best, start)
                break
    return best


def value_near(text: str, labels: Sequence[str], expected: float, tol: float) -> bool:
    """A fraction within tol of expected appears on a line naming any label."""
    return value_position(text, labels, expected, tol) >= 0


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


# A clause ends at a line break, ';', or '.', ',', '!' or '?' before a space. A
# table row's cells stay together, so '| TRx trend | Up 2.6% |' is one clause.
_TREND_CLAUSE_END_RE = re.compile(r"[\n;]|[.,!?](?=\s)")
# Words that make a trend word after them a denial, as in 'not rising demand'.
_NEGATIONS = _words("not no never without nor neither isn aren wasn weren doesn didn")
# Words before 'up' that make it part of another verb, as in 'speed up the PO'.
_UP_VERBS = _words("speed follow set back build make step ramp scale stock top pick")
# Words before 'down' that make it part of another verb, as in 'break Part D down
# by plan'.
_DOWN_VERBS = _words("break broke drill narrow write wrote written shut")
# An en or em dash between words, as between 'Commercial' and 'up 3 pts',
# separates them. normalize() makes it a hyphen, which would join them, so it is
# padded with spaces first.
_WORD_DASH_RE = re.compile("[\u2013\u2014]")


def _trend_re(words: Sequence[str]) -> re.Pattern[str]:
    """A pattern for trend words. Most are stems, as 'declin' for 'declining'.
    'Up' and 'down' are whole words, or take a suffix such as 'ward' or 'turn', so
    'update' and 'downstream' do not match."""
    suffix = r"(?:-?(?:wards?|ticks?|turns?|trends?|swings?))?"
    return re.compile(
        "|".join(
            rf"(?<![\w-]){w}{suffix}(?![\w-])"
            if w in ("up", "down")
            else rf"(?<![a-z]){re.escape(w)}"
            for w in words
        )
    )


SHARE_UP_RE = _trend_re(UP_WORDS)
SHARE_DOWN_RE = _trend_re(DOWN_WORDS)


def _states_trend(clause: str, match: re.Match[str]) -> bool:
    """Whether a trend word in a clause states a trend.

    A negation among the three words before it, as in 'not rising', makes it say
    nothing. So does a verb that 'up' belongs to, as in 'speed up', or 'to' after
    'up', as in 'up to 3 weeks'. So does a verb among the three words before
    'down' that it belongs to, as in 'break Part D down'.
    """
    before = _WORD_RE.findall(clause[: match.start()])[-3:]
    if not _NEGATIONS.isdisjoint(before):
        return False
    if match.group() == "up":
        return not (
            (before and before[-1].startswith(tuple(_UP_VERBS)))
            or clause[match.end() :].lstrip().startswith("to ")
        )
    if match.group() == "down":
        return not any(word.startswith(tuple(_DOWN_VERBS)) for word in before)
    return True


def trend_near(text: str, labels: Sequence[str], pattern: re.Pattern[str]) -> bool:
    """Whether a line naming a label holds a trend word that pattern matches.

    The word must state the trend, as _states_trend reads it. So 'Part D is not
    declining' and 'break Part D down by plan' say nothing.
    """
    for label in labels:
        for snippet in snippets(text, label):
            low = normalize(_WORD_DASH_RE.sub(" - ", snippet))
            low = _EMPHASIS_RE.sub(" ", low)
            if any(
                _states_trend(clause, m)
                for clause in _TREND_CLAUSE_END_RE.split(low)
                for m in pattern.finditer(clause)
            ):
                return True
    return False


def first_position(text: str, labels: Sequence[str]) -> int:
    low = normalize(text)
    positions = [low.find(normalize(lbl)) for lbl in labels]
    found = [p for p in positions if p >= 0]
    return min(found) if found else -1
