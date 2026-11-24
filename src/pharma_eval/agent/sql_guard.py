"""Read-only SQL guard.

The role principals also hold read-only grants. This guard is a second line.

C3 allows a single ``SELECT`` or ``WITH ... SELECT``. ``SHOW``, ``DESCRIBE`` and
``EXPLAIN`` are rejected, because they would show arm D's Unity Catalog comments and
tags to arms W and N.
"""

from __future__ import annotations

import re

from pharma_eval.agent.registry import ToolError

_ALLOWED_FIRST = frozenset({"SELECT", "WITH"})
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
        "WAITFOR",
        "DBCC",
        "KILL",
        "SHUTDOWN",
        "RECONFIGURE",
    }
)
_IDENTIFIERS = r"`(?:[^`]|``)*`|\[[^\]]*\]"
_COMMENT = r"(?P<comment>--[^\n]*|/\*.*?\*/)"
# One left-to-right tokenizer per quoting rule. Whichever of a string, a quoted
# identifier or a comment starts first wins, so a "--" inside a string is not a
# comment and a quote inside a comment does not open a string.
_STANDARD = re.compile(
    r"(?P<string>'(?:[^']|'')*')"
    rf"|(?P<ident>\"(?:[^\"]|\"\")*\"|{_IDENTIFIERS})"
    rf"|{_COMMENT}",
    re.DOTALL,
)
# Databricks SQL also ends a quote early with a backslash escape.
_BACKSLASH = re.compile(
    r"(?P<string>'(?:[^'\\]|\\.|'')*')"
    rf"|(?P<ident>\"(?:[^\"\\]|\\.|\"\")*\"|{_IDENTIFIERS})"
    rf"|{_COMMENT}",
    re.DOTALL,
)
_REPLACEMENT = {"string": "''", "ident": "x", "comment": " "}
_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


class ReadOnlyViolationError(ToolError, ValueError):
    """Raised when SQL is not a single read-only statement."""


_NOT_NAME = re.compile(r"[^A-Za-z0-9_.]")


def _unquoted(token: str) -> str:
    """A quoted identifier as a bare name the auditor can still read."""
    return _NOT_NAME.sub("_", token[1:-1]) or "x"


def strip_sql(
    sql: str, *, backslash_escapes: bool = True, keep_identifiers: bool = False
) -> str:
    """Replace string literals, quoted identifiers and comments in one pass.

    Strings become ``''``, quoted identifiers become ``x`` and comments become a
    space. backslash_escapes follows Databricks SQL, where ``\\'`` does not end a
    string. T-SQL has no backslash escapes. keep_identifiers unquotes identifiers
    instead, so the auditor sees the table names inside backticks or brackets.
    """
    pattern = _BACKSLASH if backslash_escapes else _STANDARD

    def replace(match: re.Match[str]) -> str:
        kind = match.lastgroup or "comment"
        if kind == "ident" and keep_identifiers:
            return _unquoted(match.group(0))
        return _REPLACEMENT[kind]

    return pattern.sub(replace, sql)


def strip_comments(sql: str, *, backslash_escapes: bool = True) -> str:
    """Replace only comments, with the same tokenizer. Strings stay as written."""
    pattern = _BACKSLASH if backslash_escapes else _STANDARD
    return pattern.sub(lambda m: " " if m.lastgroup == "comment" else m.group(0), sql)


def _check(bare_sql: str) -> None:
    bare = bare_sql.strip().rstrip(";").strip()
    words = [w.upper() for w in _WORD.findall(bare)]
    if not words:
        raise ReadOnlyViolationError("empty or non-SQL statement")
    if ";" in bare:
        raise ReadOnlyViolationError("expected exactly one statement")
    if words[0] not in _ALLOWED_FIRST:
        raise ReadOnlyViolationError(
            f"only SELECT or WITH ... SELECT queries are allowed, got {words[0]}"
        )
    forbidden = sorted(set(words) & _FORBIDDEN)
    if forbidden:
        raise ReadOnlyViolationError(
            f"read-only: keyword {forbidden[0]} is not allowed"
        )


def check_read_only(sql: str) -> None:
    """Accept one SELECT-style statement. Raise ReadOnlyViolationError otherwise.

    The check runs under both quoting rules, because the guard does not know the
    dialect. A statement must pass both.
    """
    _check(strip_sql(sql, backslash_escapes=True))
    _check(strip_sql(sql, backslash_escapes=False))
