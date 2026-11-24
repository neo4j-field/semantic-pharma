"""Read-only SQL guard.

The role principals also hold read-only grants. This guard is a second line.
"""

from __future__ import annotations

import re

_ALLOWED_FIRST = frozenset({"SELECT", "WITH", "SHOW", "DESCRIBE", "DESC", "EXPLAIN"})
_FORBIDDEN = frozenset(
    {
        "INSERT",
        "UPDATE",
        "DELETE",
        "MERGE",
        "CREATE",
        "DROP",
        "ALTER",
        "TRUNCATE",
        "GRANT",
        "REVOKE",
        "DENY",
        "COPY",
        "PUT",
        "CALL",
        "EXEC",
        "EXECUTE",
        "OPTIMIZE",
        "VACUUM",
        "REFRESH",
        "RESTORE",
        "INTO",
        "USE",
        "SET",
        "DECLARE",
        "BACKUP",
        "BULK",
        "OPENROWSET",
        "SP_EXECUTESQL",
    }
)
_COMMENTS = re.compile(r"--[^\n]*|/\*.*?\*/", re.DOTALL)
_STRINGS = re.compile(r"'(?:[^']|'')*'")
_QUOTED_IDENTIFIERS = re.compile(r'"[^"]*"|`[^`]*`|\[[^\]]*\]')
_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


class ReadOnlyViolationError(ValueError):
    """Raised when SQL is not a single read-only statement."""


def strip_sql(sql: str) -> str:
    """Remove comments, string literals and quoted identifiers."""
    without_comments = _COMMENTS.sub(" ", sql)
    without_strings = _STRINGS.sub("''", without_comments)
    return _QUOTED_IDENTIFIERS.sub("x", without_strings)


def check_read_only(sql: str) -> None:
    """Accept one SELECT-style statement. Raise ReadOnlyViolationError otherwise."""
    bare = strip_sql(sql).strip().rstrip(";").strip()
    if not bare:
        raise ReadOnlyViolationError("empty statement")
    if ";" in bare:
        raise ReadOnlyViolationError("expected exactly one statement")
    words = [w.upper() for w in _WORD.findall(bare)]
    if words[0] not in _ALLOWED_FIRST:
        raise ReadOnlyViolationError(
            f"only read-only queries are allowed, got {words[0]}"
        )
    forbidden = sorted(set(words) & _FORBIDDEN)
    if forbidden:
        raise ReadOnlyViolationError(
            f"read-only: keyword {forbidden[0]} is not allowed"
        )
