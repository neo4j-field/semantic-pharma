"""Score stockout risk and attribute coverage amounts to the right pack."""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from pharma_data.master import PRODUCTS
from pharma_data.supply import FG_NDC
from pharma_eval.scoring.checker_days import (
    _EMPHASIS_RE,
    _WORD_RE,
    DayCount,
    _words,
    day_counts,
    read_header,
)
from pharma_eval.scoring.checker_format import normalize
from pharma_eval.scoring.checker_models import CheckInput, Fact, _key
from pharma_eval.scoring.checker_text import (
    _DC_ID_RE,
    LINE_WINDOW,
    LabeledCell,
    _label_cell_lines,
    _label_pattern,
    _labeled_cells,
    _line_snippets,
    _other_dc,
    _table_row_lines,
    number_anywhere,
)

NOT_AT_RISK = (
    "not at risk",
    "no stockout risk",
    "isn't at risk",
    "is not at risk",
    "no risk of",
    "low risk",
)


def _pack_labels(pack: dict[str, Any]) -> tuple[str, ...]:
    """The finished good id, plus any pack label or product name the key carries."""
    labels = [pack["material"], pack.get("pack"), pack.get("product")]
    return tuple(dict.fromkeys(label for label in labels if label))


def _size_labels(pack: dict[str, Any]) -> tuple[str, ...]:
    """The pack size alone, such as '5 mL' from 'LACRIVIA 0.1% 5 mL'."""
    labels = []
    for name in (pack.get("pack"), pack.get("product")):
        if name and (size := _SIZE_RE.search(normalize(name))):
            labels += [f"{size.group(1)} ml", f"{size.group(1)}ml"]
    return tuple(dict.fromkeys(labels))


_SIZE_RE = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)\s*ml\b")
_FG_ID_RE = re.compile(r"\bfg-\d+\b")

_STRENGTH_RE = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)\s*%")
# Between a product's brand, strength and size, such as 'OCULON 0.005% 5 mL', the
# cells 'OCULON | 0.005% | 5 mL' or 'CYCLOSPORINE OS (0.05%) - 5 mL'.
_GAP = r"[\s|(),:-]*"
# Between a size and a brand or id written after it, as in '5 mL Oculon' or '5 mL
# (FG-1003)'. A pipe or comma ends the size's own cell or item, so it is no gap.
_GAP_AFTER = r"[\s(-]*"
_STRENGTH_BEFORE_RE = re.compile(rf"(?<![\d.])(\d+(?:\.\d+)?)\s*%{_GAP}$")
_FG_AFTER_RE = re.compile(rf"{_GAP_AFTER}(fg-\d+)\b")
# How far back from a size a strength or brand before it is looked for. A brand,
# strength and the gap between them fit well within it.
_LOOKBACK = 200
# Where a table cell or a clause of prose ends.
_SEGMENT_END_RE = re.compile(r"[|;\n]|[.,](?=\s|$)")


def _segment_bounds(low: str, offset: int) -> tuple[int, int]:
    """The start of the segment before the one holding offset, and the end of the
    segment holding offset. A segment is a table cell or a clause. Only the text
    near offset is read, so a long line costs no more than a short one."""
    found = 0
    start = 0
    for i in range(offset - 1, -1, -1):
        if _SEGMENT_END_RE.match(low, i):
            found += 1
            if found == 2:
                start = i + 1
                break
    end = m.start() if (m := _SEGMENT_END_RE.search(low, offset)) else len(low)
    return start, end


def _phrase_re(phrases: Iterable[str]) -> re.Pattern[str] | None:
    """Any of the phrases as whole words. A space matches any run of spaces."""
    ordered = sorted(set(phrases), key=len, reverse=True)
    if not ordered:
        return None
    alts = "|".join(r"\s+".join(map(re.escape, p.split())) for p in ordered)
    return re.compile(rf"(?<![a-z])(?:{alts})(?![a-z])")


@dataclass(frozen=True)
class _PackMarks:
    """What marks text as about the pack, and what marks it as about another one.

    The catalog is pharma_data.master.PRODUCTS. The pack's own products are those
    whose brand the key names, or failing that, those with the key's pack. A key
    that names neither, only a material such as 'FG-1001', names the brand and pack
    of the material's product, found by its NDC. Rivals
    are every other product: their brands, the first word of each brand and their
    molecules, minus the words of the own brands and molecules, so 'cyclosporine'
    stays the pack's own when it is LACRIVIA's molecule. Siblings are the own
    brands' other packs, such as LACRIVIA 0.1% 10 mL for LACRIVIA 0.1% 5 mL.
    """

    material: str
    labels: tuple[tuple[str, bool], ...]
    """Each own label, normalized, and whether it needs the same-product test."""
    rival_brands: re.Pattern[str] | None
    rival_strengths: frozenset[float]
    sibling_labels: tuple[str, ...]

    @classmethod
    def of(cls, pack: dict[str, Any]) -> _PackMarks:
        names = " ".join(
            normalize(n) for n in (pack.get("pack"), pack.get("product")) if n
        )
        own_pack = normalize(pack.get("pack") or "")
        ndc = FG_NDC.get(pack["material"], "").replace("-", "")
        if not names and (item := next((p for p in PRODUCTS if p.ndc11 == ndc), None)):
            names, own_pack = normalize(item.label), normalize(item.pack)
        own = [
            p
            for p in PRODUCTS
            if re.search(rf"(?<![a-z]){re.escape(normalize(p.brand))}(?![a-z])", names)
        ] or [p for p in PRODUCTS if normalize(p.pack) == own_pack]
        own_words = {
            word
            for p in own
            for word in re.findall(r"[a-z]+", normalize(f"{p.brand} {p.molecule}"))
        }
        rivals = [p for p in PRODUCTS if p.brand not in {o.brand for o in own}]
        brands = set()
        for p in rivals:
            brand, molecule = normalize(p.brand), normalize(p.molecule)
            brands.add(brand)
            if (first := brand.split()[0]) not in own_words:
                brands.add(first)
            if molecule not in own_words:
                brands.add(molecule)
        own_strengths = {
            float(s) for p in own for s in _STRENGTH_RE.findall(normalize(p.pack))
        }
        rival_strengths = {
            float(s) for p in rivals for s in _STRENGTH_RE.findall(normalize(p.pack))
        }
        siblings = [p for p in own if normalize(p.pack) != own_pack]
        sibling_labels = [
            label
            for p in siblings
            for label in (
                normalize(p.label),
                normalize(p.pack),
                *_size_labels({"pack": p.pack}),
            )
        ]
        product = normalize(pack.get("product") or "")
        labels = [
            *(
                (
                    normalize(label),
                    normalize(label) != product and label != pack["material"],
                )
                for label in _pack_labels(pack)
            ),
            *((label, True) for label in _size_labels(pack)),
        ]
        return cls(
            material=normalize(pack["material"]),
            labels=tuple(dict.fromkeys(labels)),
            rival_brands=_phrase_re(brands),
            rival_strengths=frozenset(rival_strengths - own_strengths),
            sibling_labels=tuple(dict.fromkeys(sibling_labels)),
        )

    def same_product(self, context: str, offset: int) -> bool:
        """Whether a size or pack label at offset belongs to the pack.

        A size such as '5 mL' fits several products. It is another product's when
        a finished good id other than the pack's comes straight after it or is the
        last one before it in its own cell or clause or the one before, when a
        rival brand or molecule comes just before or after it, or when a strength
        no own product has comes just before it.

        Only the text from twice _LOOKBACK before offset to _LOOKBACK after it is
        read, so a long line costs no more than a short one.
        """
        window_start = max(0, offset - 2 * _LOOKBACK)
        low = normalize(context[window_start : offset + _LOOKBACK])
        offset -= window_start
        size = _SIZE_RE.search(low, offset)
        end = size.end() if size else offset
        if fg := _FG_AFTER_RE.match(low, end):
            return fg.group(1) == self.material
        start, _ = _segment_bounds(low, offset)
        ids = _FG_ID_RE.findall(low, start, offset)
        if ids and ids[-1] != self.material:
            return False
        reach = max(0, offset - _LOOKBACK)
        strength = _STRENGTH_BEFORE_RE.search(low, reach, offset)
        if strength and float(strength.group(1)) in self.rival_strengths:
            return False
        before_end = strength.start() if strength else offset
        if self.rival_brands is None:
            return True
        brand_before = re.compile(rf"{self.rival_brands.pattern}{_GAP}$")
        brand_after = re.compile(rf"{_GAP_AFTER}{self.rival_brands.pattern}")
        return not (
            brand_before.search(low, reach, before_end) or brand_after.match(low, end)
        )

    def own_mentions(self, text: str) -> list[tuple[int, int]]:
        """Where the text names the pack."""
        low = normalize(text)
        return [
            m.span()
            for label, test in self.labels
            for m in _label_pattern(label).finditer(low)
            if not test or self.same_product(text, m.start())
        ]

    def rival_mentions(self, text: str) -> list[tuple[int, int]]:
        """Where the text names another pack: another finished good id, a sibling
        pack's label, or a rival brand or molecule."""
        low = normalize(text)
        spans = [
            m.span() for m in _FG_ID_RE.finditer(low) if m.group() != self.material
        ]
        spans += [
            m.span()
            for label in self.sibling_labels
            for m in _label_pattern(label).finditer(low)
        ]
        if self.rival_brands is not None:
            spans += [m.span() for m in self.rival_brands.finditer(low)]
        return spans


def _runs(
    own: list[tuple[int, int]],
    rival: list[tuple[int, int]],
    counts: Sequence[DayCount],
) -> list[tuple[int, int, bool]]:
    """Mentions in order, with neighbours on the same side and no day count between
    them merged into one run. Each run is (start, end, is_own)."""
    mentions = sorted([(*s, True) for s in own] + [(*s, False) for s in rival])
    runs: list[tuple[int, int, bool]] = []
    for start, end, side in mentions:
        if (
            runs
            and runs[-1][2] == side
            and not any(runs[-1][1] <= c.start < start for c in counts)
        ):
            runs[-1] = (runs[-1][0], max(runs[-1][1], end), side)
        elif runs and start < runs[-1][1]:
            continue
        else:
            runs.append((start, end, side))
    return runs


def _by_position(counts: Sequence[DayCount]) -> list[list[DayCount]]:
    """Day counts grouped by offset, so a number read in two units is one entry."""
    groups: dict[int, list[DayCount]] = {}
    for c in counts:
        groups.setdefault(c.start, []).append(c)
    return [groups[k] for k in sorted(groups)]


def _own_line_counts(
    counts: list[DayCount],
    own: list[tuple[int, int]],
    rival: list[tuple[int, int]],
    length: int,
) -> list[DayCount]:
    """The day counts of a line that belong to the pack.

    On a line that names no other pack, every count does. Otherwise the line splits
    into runs of mentions of the pack and of other packs. A count belongs to the
    run before it, as in 'FG-1001 1.3, FG-1002 1.9', unless the last run has no
    count after it, as in '1.3 days for FG-1001 and 1.9 days for FG-1002', where it
    belongs to the run after it. When the runs come first and every count follows
    the last one, one count per run, as in 'FG-1001 and FG-1002 have 1.3 and 1.9
    days respectively', they pair in order.
    """
    if not rival:
        return counts
    runs = _runs(own, rival, counts)
    bounds = [r[0] for r in runs[1:]] + [length]
    after = [
        [c for c in counts if run[1] <= c.start < bound]
        for run, bound in zip(runs, bounds, strict=True)
    ]
    starts = [0] + [r[1] for r in runs[:-1]]
    before = [
        [c for c in counts if start <= c.start < run[0]]
        for run, start in zip(runs, starts, strict=True)
    ]
    last = _by_position(after[-1])
    if not any(after[:-1]) and len(runs) > 1 and len(last) == len(runs):
        return [
            c for run, group in zip(runs, last, strict=True) if run[2] for c in group
        ]
    segments = before if not after[-1] else after
    return [c for run, seg in zip(runs, segments, strict=True) if run[2] for c in seg]


def _own_cell_counts(
    marks: _PackMarks, cell: LabeledCell, several_dcs: bool, dc: str | None = None
) -> list[DayCount]:
    """The day counts of a table cell that belong to the pack.

    The header is the cell's row name or column header and the cell that holds the
    label, so 'FG-1001 DOS' gives the cells under it a unit. A cell whose name or
    label cell is another span of time, a rate or a target, such as 'Lead time' or
    'FG-1001 lead time', has no count, even one with its own unit. When the label
    cell names other packs too, as in 'FG-1001 / FG-1002', the cell's counts pair
    with the packs in order, and count only when there is one per pack.

    ``dc`` is the DC the question asks about. A cell whose name names DCs but not
    ``dc``, as row 'DC-CENTRAL' when the question asks about DC-EAST, has no count.
    When ``dc`` is unknown and the label heads cells named by several DCs, a cell
    named by a DC takes no unit from the label cell, because the checker cannot
    tell which DC the question asks about.
    """
    if (
        read_header(cell.name).other
        or read_header(cell.label_cell).other
        or _other_dc(cell.name, dc)
    ):
        return []
    header = cell.name
    if not (dc is None and several_dcs and _DC_ID_RE.search(normalize(cell.name))):
        header = f"{header} {cell.label_cell}"
    counts = day_counts(cell.text, header=header)
    rival = marks.rival_mentions(cell.label_cell)
    if not rival:
        return counts
    runs = _runs(marks.own_mentions(cell.label_cell), rival, ())
    groups = _by_position(counts)
    if len(groups) != len(runs):
        return []
    return [c for run, group in zip(runs, groups, strict=True) if run[2] for c in group]


def _days_of_supply_near(
    answer: str, pack: dict[str, Any], dc: str | None = None
) -> bool:
    """A day count for the pack within 20% of the key, its whole-day rounding, or a
    range that holds it.

    The count comes from a line outside a table that names the pack, from a table
    cell that holds a label of the pack, read as a line, or from a table cell that
    such a label heads. A bare size such as '5 mL' or a pack such as '0.1% 5 mL'
    names the pack only when the text around it does not make it another
    product's. On a line or in a cell that also names another pack, only the
    counts that go with the pack count. ``dc`` is the DC the question asks about,
    in normalized text. A table cell whose row name or column header names other
    DCs, but not ``dc``, before its first qualifier has no count. A DC named
    elsewhere, such as in the label cell, in another column of the row or in a
    heading above the table, does not mark the cell as another DC's.
    """
    expected = pack["days_of_supply"]
    marks = _PackMarks.of(pack)
    rows = _table_row_lines(answer)
    counts: list[DayCount] = []
    for label, test in marks.labels:
        keep = marks.same_product if test else None
        for start, text in _line_snippets(answer, label, LINE_WINDOW, keep):
            if answer.rfind("\n", 0, start) + 1 in rows:
                continue
            counts += _own_line_counts(
                day_counts(text),
                marks.own_mentions(text),
                marks.rival_mentions(text),
                len(text),
            )
        for line in _label_cell_lines(answer, label, keep, dc):
            counts += _own_line_counts(
                day_counts(line),
                marks.own_mentions(line),
                marks.rival_mentions(line),
                len(line),
            )
        cells = _labeled_cells(answer, label, keep)
        dcs = {d for c in cells for d in _DC_ID_RE.findall(normalize(c.name))}
        for cell in cells:
            counts += _own_cell_counts(marks, cell, len(dcs) > 1, dc)
    for c in counts:
        if c.low != c.high:
            if c.low <= expected <= c.high:
                return True
        elif abs(c.low - expected) <= abs(expected) * 0.2 or c.low == round(expected):
            return True
    return False


def _key_dc(key: dict[str, Any]) -> str | None:
    """The DC a key's definition names, as in 'average daily DC-EAST shipments',
    in normalized text. None when it names no DC or more than one."""
    dcs = set(_DC_ID_RE.findall(normalize(str(key.get("definition", "")))))
    return dcs.pop() if len(dcs) == 1 else None


# Words that name demand. An up word next to one says demand is rising.
_DEMAND_RE = re.compile(r"\b(?:trx|demand|prescriptions?|scripts?|trend\w*)\b")
# A clause ends at a line break, ';', or '.', ',', '!' or '?' before a space. A
# table row's cells stay together, so '| TRx trend | Up 2.6% |' is one clause.
_TREND_CLAUSE_END_RE = re.compile(r"[\n;]|[.,!?](?=\s)")
_UP_RE = re.compile(
    r"(?<![\w-])(?:up|ris(?:e|es|ing|en)|rose|increas\w*|grow\w*|grew|higher"
    r"|climb\w*)(?![\w-])"
)
# How far after a demand word its up word may sit, as in 'TRx over the last 4
# weeks vs the prior 4 is up 2.6%'.
_TREND_REACH = 80
# Words that make an up word after them a denial, as in 'not rising demand'.
_NEGATIONS = _words("not no never without nor neither isn aren wasn weren doesn didn")
# Words before 'up' that make it part of another verb, as in 'speed up the PO'.
_UP_VERBS = _words("speed follow set back build make step ramp scale stock top pick")


def _up_word_for_demand(clause: str, match: re.Match[str]) -> bool:
    """Whether an up word in a clause says demand is rising.

    It must follow a demand word within _TREND_REACH characters, as in 'TRx is
    up', or come right before one, as in 'rising demand'. A negation among the
    three words before it, as in 'not rising demand', makes it say nothing. So
    does a verb that 'up' belongs to, as in 'speed up', or 'to' after 'up', as in
    'up to 3 weeks'.
    """
    near = any(
        0 <= match.start() - d.end() <= _TREND_REACH
        or (match.end() <= d.start() and not clause[match.end() : d.start()].strip())
        for d in _DEMAND_RE.finditer(clause)
    )
    if not near:
        return False
    before = _WORD_RE.findall(clause[: match.start()])[-3:]
    if not _NEGATIONS.isdisjoint(before):
        return False
    return match.group() != "up" or not (
        (before and before[-1].startswith(tuple(_UP_VERBS)))
        or clause[match.end() :].lstrip().startswith("to ")
    )


def _says_demand_up(answer: str) -> bool:
    """Whether the answer says demand is rising anywhere, as in 'TRx is up 2.6%'
    or 'flat to slightly up'. Up words are up, rise, increase, growth, higher and
    climb in their forms. 'Not rising demand: TRx is flat' does not say so."""
    low = _EMPHASIS_RE.sub(" ", normalize(answer))
    return any(
        _up_word_for_demand(clause, m)
        for clause in _TREND_CLAUSE_END_RE.split(low)
        for m in _UP_RE.finditer(clause)
    )


def check_stockout_risk(inp: CheckInput) -> list[Fact]:
    head = normalize(inp.answer[:600])
    at_risk = (
        "yes" in head
        or "at risk" in head
        or "stockout" in head
        or "stock-out" in head
        or "run out" in head
    ) and not any(p in head for p in NOT_AT_RISK)
    packs = _key(inp.key, "packs")
    below = all(
        number_anywhere(inp.answer, p["on_hand"], 0)
        and number_anywhere(inp.answer, p["safety_stock"], 0)
        for p in packs
    )
    dc = _key_dc(inp.key)
    dos = all(_days_of_supply_near(inp.answer, p, dc) for p in packs)
    trend = _says_demand_up(inp.answer)
    return [
        Fact("at risk", at_risk == bool(_key(inp.key, "at_risk")), main=True),
        Fact("on-hand below safety for both packs", below, main=False),
        Fact("days of supply within 20%", dos, main=False),
        Fact("demand trending up", trend, main=False),
    ]
