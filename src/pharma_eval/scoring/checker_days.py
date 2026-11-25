"""Parse inventory coverage quantities and their units."""

from __future__ import annotations

import re
from bisect import bisect_left, bisect_right
from collections.abc import Iterable, Sequence
from functools import lru_cache
from typing import NamedTuple

from pharma_eval.scoring.checker_format import (
    _DAY_MONTH_RE,
    _ISO_DATE_RE,
    _MONTH_DAY_RE,
    normalize,
)


def _words(*lines: str) -> frozenset[str]:
    """The space-separated words of the lines."""
    return frozenset(" ".join(lines).split())


# Days of supply may be stated in hours, days, weeks or months. The value is the
# multiplier to days. A month counts as 30 days.
DAY_UNITS: dict[str, float] = {
    "h": 1 / 24,
    "hr": 1 / 24,
    "hrs": 1 / 24,
    "hour": 1 / 24,
    "hours": 1 / 24,
    "d": 1,
    "day": 1,
    "days": 1,
    "wk": 7,
    "wks": 7,
    "week": 7,
    "weeks": 7,
    "mo": 30,
    "mos": 30,
    "month": 30,
    "months": 30,
}


# Short names for days or weeks of supply or on hand, as table headers use them.
_HEADER_UNITS: dict[str, float] = {"dos": 1, "doh": 1, "wos": 7}


# Other units a number can carry. Such a number is never a day count.
OTHER_UNITS = frozenset(
    {"%", "unit", "units", "ml", "pack", "packs", "trx", "nrx", "x", "k", "vs"}
)


# A number, an optional second number of a range, and the unit or word after it. A
# hyphen may join the unit, as in '1.3-day supply', and 'calendar' may come before
# it, as in '1.3 calendar days'.
_NUMBER = r"\d+(?:,\d{3})*(?:\.\d+)?"


_QUANTITY_RE = re.compile(
    rf"(?<![\w.])({_NUMBER})"
    rf"(?:\s*(?:-|to)\s*({_NUMBER}))?"
    r"(?:\s*-\s*(?=[a-z])|\s*)(?:calendar\s+)?(%|[a-z]+)?"
)


# Words that may follow a bare number that a phrase or header gives a unit. Any
# other word, as in '1 open PO', means the number counts something else.
_FOLLOW_WORDS = _words(
    "and or at for in on of out to versus against from with while but which as if",
    "when before after until by below above under over compared is are was were",
    "now today currently only each respectively left remaining target goal supply",
    "cover coverage stock inventory fg",
)


# Words that make a number near them some other span of time, such as a lead time,
# a delay, an age or a window. In prose they count among the three words before a
# number in the same clause, or as the word after its unit. In a table header they
# count anywhere unless the header's main phrase names the supply left.
_SPAN_WORDS = _words(
    "lead transit late overdue age aged aging ageing since ago ship ships shipped",
    "shipping shipment shipments delivery deliveries deliver delivered arrival",
    "arrive arrives eta delay delayed lag wait turnaround cycle open outstanding",
    "elapsed expiry expiration shelf horizon window period past due receipt",
    "restock replenish replenishment inbound order rolling trailing",
)


# Header words that make a time span something other than the supply left, as in
# 'Days without stock' or 'Weeks below safety'.
_HEADER_SPAN_WORDS = _words("below above under over out short shortage oos without")


_SUPPLY_WORDS = r"(?:supply|cover|coverage|stock|inventory|on hand|left|remaining)\b"


# A word between 'days of' and the supply word that turns the phrase into something
# else, as in 'days without stock' or 'days of safety stock'.
_NOT_SUPPLY = r"(?!(?:without|no|out|below|under|since|safety)\b)"


# A phrase such as 'days of supply' or 'weeks of stock left' gives a bare number its
# unit, as a table header does for the cells under it.
_SUPPLY_PHRASES = (
    (
        re.compile(
            rf"\bdays?'?\s+(?:of\s+)?(?:{_NOT_SUPPLY}[a-z]+\s+)?{_SUPPLY_WORDS}|\bdos\b"
        ),
        1,
    ),
    (
        re.compile(
            rf"\bweeks?'?\s+(?:of\s+)?(?:{_NOT_SUPPLY}[a-z]+\s+)?{_SUPPLY_WORDS}|\bwos\b"
        ),
        7,
    ),
)


_TIME_UNIT = r"(?:hours?|hrs?|days?|d|weeks?|wks?|w|months?|mos?)"


# A window a header names, as in 'Cover (days, 28-day avg)'. It is not the unit.
_WINDOW_RE = re.compile(rf"(?<![\w.-])\d+(?:\.\d+)?[\s-]*{_TIME_UNIT}\b")


_STOCKOUT_RE = re.compile(r"\bstock[\s-]?outs?\b")


# A rate such as 'Units/day' or 'Demand per week' is not a span of time.
_RATE_RE = re.compile(rf"/\s*{_TIME_UNIT}\b|\bper\s+{_TIME_UNIT}\b")


_TARGETS = (
    r"(?:safety|targets?|goals?|min|minimum|max|maximum|policy|threshold|reorder"
    r"|required)"
)


_SUPPLY_TERMS = (
    r"(?:days?|weeks?|wks?|months?|dos|doh|wos|of|supply|cover|coverage|stock"
    r"|inventory|hand)"
)


# A target or limit next to a supply term, as in 'Days of supply target', 'Min days
# of cover' or 'Safety stock (days)', names a goal, not the supply left.
_TARGET_RE = re.compile(
    rf"\b{_TARGETS}\s+{_SUPPLY_TERMS}\b|\b{_SUPPLY_TERMS}\s+{_TARGETS}\b"
)


# Where the qualifiers of a header start, as in 'Days to stockout (no inbound)',
# 'Days to stockout, no inbound' or 'DOS vs safety stock'. The text before is the
# header's main phrase.
_QUALIFIER_RE = re.compile(
    r"[(\[,]|\b(?:vs|versus|without|before|excl|excluding|except|with|at|assuming"
    r"|if|unless|given|using|incl|including|no)\b"
)


# A main phrase that names the supply left: a time to stockout, a runway, DOS, DOH
# or WOS, days or weeks of supply or cover, days on hand, cover, or days left.
_DOS_PHRASE_RE = re.compile(
    rf"\b(?:{_TIME_UNIT}|time)\s+(?:to|until|till)\s+(?:stockout|zero|oos"
    r"|out\s+of\s+stock|empty|run\s*out|depletion)\b"
    r"|\brunway\b|\b(?:dos|doh|wos)\b"
    r"|\b(?:days?|weeks?|wks?)'?\s+(?:of\s+)?(?:supply|cover|coverage|stock"
    r"|inventory)\b"
    r"|\bdays?\s+on\s+hand\b|\bcover(?:age)?\b"
    r"|\b(?:days?|weeks?|wks?)\s+(?:left|remaining)\b|\bstockout\s+in\b"
)


class HeaderReading(NamedTuple):
    """What a table header says about the numbers under it.

    ``scales`` are the units it gives them, as multipliers to days. ``other`` is
    whether it names a span of time other than the supply left, a rate or a target,
    so that no number under it is the supply left, whatever its unit.
    """

    scales: tuple[float, ...]
    other: bool


def _named_scales(low: str) -> list[float]:
    """The units a normalized header names: its supply phrases, then its units."""
    words = re.findall(r"[a-z]+", low)
    phrases = [scale for phrase, scale in _SUPPLY_PHRASES if phrase.search(low)]
    scales = (DAY_UNITS.get(word) or _HEADER_UNITS.get(word) for word in words)
    return list(dict.fromkeys([*phrases, *(scale for scale in scales if scale)]))


# The longest header whose reading is cached. A table reads the same few headers
# once per cell, so caching them saves the time. The cap keeps a long cell out of
# the cache.
_HEADER_CACHE_CHARS = 200


def read_header(header: str) -> HeaderReading:
    """What a table header says about the numbers under it. See _read_header."""
    if len(header) > _HEADER_CACHE_CHARS:
        return _read_header(header)
    return _read_short_header(header)


def _read_header(header: str) -> HeaderReading:
    """What a table header says about the numbers under it.

    The main phrase is the header before its first qualifier, such as '(no
    inbound)', ', no inbound', 'vs safety stock' or 'before restock'. When the
    main phrase names the supply left, as in 'Days to stockout (no inbound)',
    'Runway before restock (days)' or 'DOS vs safety stock', the header gives the
    units its main phrase names, or failing that, those the whole header names.
    When the main phrase is a rate such as 'Units/day' or a target such as 'Days of
    supply target', it gives none.

    Otherwise a header with a phrase such as 'days of cover' gives that unit, and
    any other header gives the units of time it names, unless it also names
    another span of time, as in 'Lead time (days)', 'Days late' or 'Weeks below
    safety', or a rate or target anywhere. A window such as '28-day avg' is never a
    unit.
    """
    low = _STOCKOUT_RE.sub("stockout", _WINDOW_RE.sub(" ", normalize(header)))
    main = _QUALIFIER_RE.split(low, maxsplit=1)[0]
    if _RATE_RE.search(main) or _TARGET_RE.search(main):
        return HeaderReading((), other=True)
    main_words = re.findall(r"[a-z]+", main)
    if (
        _DOS_PHRASE_RE.search(main)
        and _SPAN_WORDS.isdisjoint(main_words)
        and (scales := _named_scales(main) or _named_scales(low))
    ):
        return HeaderReading(tuple(scales), other=False)
    if _RATE_RE.search(low) or _TARGET_RE.search(low):
        return HeaderReading((), other=True)
    words = re.findall(r"[a-z]+", low)
    if not any(phrase.search(low) for phrase, _ in _SUPPLY_PHRASES) and not (
        _SPAN_WORDS.isdisjoint(words) and _HEADER_SPAN_WORDS.isdisjoint(words)
    ):
        return HeaderReading((), other=True)
    return HeaderReading(tuple(_named_scales(low)), other=False)


_read_short_header = lru_cache(maxsize=1024)(_read_header)


def header_scales(header: str) -> list[float]:
    """The units a table header gives the numbers under it, as multipliers to days.
    See read_header for which headers give one."""
    return list(read_header(header).scales)


class DayCount(NamedTuple):
    """A day count found in a snippet: its offset and its (low, high) span in days."""

    start: int
    low: float
    high: float


# 'N of M' or 'N out of M' with whole numbers, followed by what is counted, is a
# count of things, such as '1 of 2 DCs' or '2 of its 3 DCs', so neither number is a
# day count. A decimal, as in '1.3 of 14', an M followed by a time unit or a target,
# as in '1 of 14 day target', or an M with nothing after it is not a count.
_WHOLE = r"\d{1,3}(?:,\d{3})+(?![\w,]|\.\d)|\d+(?![\w,]|\.\d)"


_TIME_OR_TARGET = "|".join(
    sorted({*DAY_UNITS, "target", "goal"}, key=len, reverse=True)
)


_COUNT_OF_TOTAL_RE = re.compile(
    rf"(?<![\w.,])(?:{_WHOLE})\s*(?:out\s+)?of\s+(?:(?:the|all|its|our)\s+)?"
    rf"(?:{_WHOLE})(?=\s*[a-z])(?![\s-]*(?:{_TIME_OR_TARGET})\b)"
)


# Numbers that are not amounts: dates, whole-number ratios and slash dates such as
# '1/3 DCs' or '10/1', ordinals such as 'week 2' or 'since 3', and ids such as
# 'FG-1001' or 'DC-2'.
_NOT_AMOUNT_RES = (
    _ISO_DATE_RE,
    _MONTH_DAY_RE,
    _DAY_MONTH_RE,
    _COUNT_OF_TOTAL_RE,
    re.compile(r"(?<![\w.,])\d+(?:\s*/\s*\d+)+(?![\w.]|,\d)"),
    re.compile(r"\b(?:since|week|wk|month|day)\s*#?\d+"),
    re.compile(r"\b[a-z]{1,5}-\d+\b"),
)


# A window that prose names, as in 'over the last 28 days', 'based on 28 days of
# shipments', 'the 28-day average' or '(28-day avg)'. Its number is not a day count.
_PROSE_WINDOW_RE = re.compile(
    r"\b(?:last|past|trailing|rolling|previous|prior|recent|based\s+on|using)\s+"
    rf"(?:(?:the|a|an)\s+)?{_NUMBER}[\s-]*{_TIME_UNIT}\b"
    rf"|(?<![\w.]){_NUMBER}[\s-]*{_TIME_UNIT}\s+(?:avg|average|mean|window|rolling"
    r"|trailing|rate|run[\s-]?rate|trend)\b"
)


_EMPHASIS_RE = re.compile(r"[*`]")


_CLAUSE_END_RE = re.compile(r"[|;\n]|[.,](?=\s|$)")


# Where the words after a number stop: a clause end, or a parenthesis that opens a
# side note, as in '1.3 days (shipments average 53.6/day)'.
_AFTER_END_RE = re.compile(r"[|;\n(]|[.,](?=\s|$)")


# Words after a number that the span word after them still belongs to, as in '3
# days in transit' or '2 days until restock'.
_SPAN_LINKS = frozenset({"in", "until", "till", "to"})


_WORD_RE = re.compile(r"[a-z]+")


class _Words(NamedTuple):
    """Where a snippet's words and clause ends are, found once so each number's
    span words take a lookup rather than a scan of its clause. ``after_ends`` ends
    with the snippet's length, so every offset has an end after it."""

    starts: list[int]
    ends: list[int]
    texts: list[str]
    clause_ends: list[int]
    after_ends: list[int]

    @classmethod
    def of(cls, low: str) -> _Words:
        words = list(_WORD_RE.finditer(low))
        return cls(
            [m.start() for m in words],
            [m.end() for m in words],
            [m.group() for m in words],
            [m.start() for m in _CLAUSE_END_RE.finditer(low)],
            [*(m.start() for m in _AFTER_END_RE.finditer(low)), len(low)],
        )


def _near_span_word(words: _Words, start: int, tail: int) -> bool:
    """A span word is among the three words before start within the clause, or is
    the word right after tail, or the word after that when the first links them,
    before any clause end or parenthesis."""
    k = bisect_left(words.clause_ends, start)
    clause_start = words.clause_ends[k - 1] if k else -1
    j = bisect_right(words.ends, start)
    before = [
        words.texts[i]
        for i in range(max(0, j - 3), j)
        if words.starts[i] > clause_start
    ]
    stop = words.after_ends[bisect_left(words.after_ends, tail)]
    i = bisect_left(words.starts, tail)
    after = [
        words.texts[n]
        for n in range(i, min(i + 2, len(words.texts)))
        if words.ends[n] <= stop
    ]
    if after and after[0] not in _SPAN_LINKS:
        after = after[:1]
    return not _SPAN_WORDS.isdisjoint([*before, *after])


def _merged(spans: Iterable[tuple[int, int]]) -> tuple[list[int], list[int]]:
    """Spans merged where they overlap, as their starts and their ends, in order."""
    starts: list[int] = []
    ends: list[int] = []
    for a, b in sorted(spans):
        if starts and a <= ends[-1]:
            ends[-1] = max(ends[-1], b)
        else:
            starts.append(a)
            ends.append(b)
    return starts, ends


def _in_spans(starts: Sequence[int], ends: Sequence[int], at: int) -> bool:
    """Whether at falls in one of the merged spans."""
    k = bisect_right(starts, at) - 1
    return k >= 0 and at < ends[k]


def day_counts(snippet: str, header: str = "") -> list[DayCount]:
    """The day counts a snippet states, in order, with their offsets.

    A number in hours, days, weeks or months counts, so '1.5 weeks' is 10.5 days,
    and so does a number in DOS, DOH or WOS. A number with no unit counts only when
    the snippet says days or weeks of supply, or when the header of the table cell
    it came from gives a unit, and takes that unit. When it could take more than
    one, it is read every way. A bare number followed by a word other than a small
    set of joining words, as in '1 open PO', does not count.

    A number in any other unit, such as units or %, never counts. Neither do dates,
    ids, ordinals such as 'week 2', ratios such as '1/3', counts such as '1 of 2
    DCs', windows such as 'the last 28 days' or '28-day average', or a number with a
    span word such as 'lead', 'late' or 'since' among the three words before it in
    its clause or right after its unit, as in '2 days late' or '3 days in transit'.
    A parenthesis after the unit opens a side note, so '1.3 days (no inbound
    scheduled)' counts.
    """
    low = _EMPHASIS_RE.sub(" ", normalize(snippet))
    unitless: list[float] = [s for phrase, s in _SUPPLY_PHRASES if phrase.search(low)]
    unitless += [scale for scale in header_scales(header) if scale not in unitless]
    mask_starts, mask_ends = _merged(
        m.span()
        for pattern in (*_NOT_AMOUNT_RES, _PROSE_WINDOW_RE)
        for m in pattern.finditer(low)
    )
    words = _Words.of(low)
    out = []
    for match in _QUANTITY_RE.finditer(low):
        first, second, unit = match.groups()
        if _in_spans(mask_starts, mask_ends, match.start()):
            continue
        number_end = match.end(2) if second else match.end(1)
        if unit in DAY_UNITS or unit in _HEADER_UNITS:
            scales = [DAY_UNITS.get(unit) or _HEADER_UNITS[unit]]
            tail = match.end()
        elif unit is None or unit in _FOLLOW_WORDS:
            scales = unitless
            tail = number_end
        else:
            continue
        if _near_span_word(words, match.start(), tail):
            continue
        for scale in scales:
            lo = float(first.replace(",", "")) * scale
            hi = float((second or first).replace(",", "")) * scale
            out.append(DayCount(match.start(), lo, hi))
    return out


def day_spans(snippet: str, header: str = "") -> list[tuple[float, float]]:
    """The (low, high) span in days of each day count a snippet states. See
    day_counts for what counts."""
    return [(c.low, c.high) for c in day_counts(snippet, header)]
