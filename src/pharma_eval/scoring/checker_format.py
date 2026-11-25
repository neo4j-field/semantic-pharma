from __future__ import annotations

import re
from datetime import date, timedelta

DEFAULT_YEAR = 2026


MONTHS = {
    m: i
    for i, names in enumerate(
        [
            ("jan", "january"),
            ("feb", "february"),
            ("mar", "march"),
            ("apr", "april"),
            ("may",),
            ("jun", "june"),
            ("jul", "july"),
            ("aug", "august"),
            ("sep", "sept", "september"),
            ("oct", "october"),
            ("nov", "november"),
            ("dec", "december"),
        ],
        start=1,
    )
    for m in names
}


_MONTH_RE = "|".join(sorted(MONTHS, key=len, reverse=True))


_NUMBER_RE = re.compile(r"(?<![\w.])(-?\d{1,3}(?:,\d{3})+|-?\d+(?:\.\d+)?)(\s*%)?")


_ISO_DATE_RE = re.compile(r"\b(20\d\d)-(\d\d)-(\d\d)\b")


_MONTH_DAY_RE = re.compile(
    rf"\b({_MONTH_RE})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:\s*[\u2013-]\s*\d{{1,2}})?(?:,?\s+(20\d\d))?\b",
    re.IGNORECASE,
)


_DAY_MONTH_RE = re.compile(
    rf"\b(\d{{1,2}})(?:\s*[\u2013-]\s*\d{{1,2}})?\s+({_MONTH_RE})\.?(?:,?\s+(20\d\d))?\b",
    re.IGNORECASE,
)


# Text helpers ---------------------------------------------------------------------


_PLAIN = str.maketrans(
    {
        "\u2013": "-",
        "\u2014": "-",
        "\u2011": "-",
        "\u2019": "'",
        "\u00a0": " ",
    }
)


def normalize(text: str) -> str:
    """Lower case, with typographic dashes, quotes and spaces made plain."""
    return text.translate(_PLAIN).lower()


def dates(text: str, default_year: int = DEFAULT_YEAR) -> set[date]:
    """Dates written as ISO, 'Oct 7' or '7 October'. A range keeps its first day."""
    out: set[date] = set()
    text = normalize(text)
    for y, m, d in _ISO_DATE_RE.findall(text):
        _add_date(out, int(y), int(m), int(d))
    for mon, day, year in _MONTH_DAY_RE.findall(text):
        _add_date(out, int(year or default_year), MONTHS[mon.lower()], int(day))
    for day, mon, year in _DAY_MONTH_RE.findall(text):
        _add_date(out, int(year or default_year), MONTHS[mon.lower()], int(day))
    return out


def _add_date(out: set[date], year: int, month: int, day: int) -> None:
    try:
        out.add(date(year, month, day))
    except ValueError:
        return


def date_within(text: str, expected: str, days: int = 0) -> bool:
    target = date.fromisoformat(expected)
    window = timedelta(days=days)
    return any(abs(d - target) <= window for d in dates(text))


def ndc_mentioned(text: str, ndc11: str) -> bool:
    dashed = f"{ndc11[:5]}-{ndc11[5:9]}-{ndc11[9:]}"
    return ndc11 in text or dashed in text
