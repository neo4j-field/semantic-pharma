"""SQL templates under infra/: ``{{NAME}}`` placeholders and statement splitting.

These match render_sql and split_sql from the old infra/common.sh, so the
templates keep their format.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path

from pharma_infra.core.context import InfraConfigError
from pharma_settings.resources import ResourceNames

_PLACEHOLDER = re.compile(r"\{\{([A-Z0-9_]+)\}\}")
_COMMENT_LINE = re.compile(r"^\s*--.*\n", re.MULTILINE)
_TERMINATOR = re.compile(r";[ \t]*(?:\n|\Z)")


def render_sql(text: str, values: Mapping[str, str], source: str = "SQL") -> str:
    """Replace every ``{{NAME}}`` with ``values[NAME]``. A missing name fails."""

    def fill(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in values:
            raise InfraConfigError(f"{source}: {{{{{name}}}}} has no value")
        return values[name]

    return _PLACEHOLDER.sub(fill, text)


def split_sql(text: str) -> list[str]:
    """Statements split on ``;`` at a line end, with ``--`` comment lines removed."""
    body = _COMMENT_LINE.sub("", text if text.endswith("\n") else text + "\n")
    return [part.strip() for part in _TERMINATOR.split(body) if part.strip()]


def sql_statements(
    path: Path, values: Mapping[str, str], *, resources: ResourceNames | None = None
) -> list[str]:
    """Render the template at ``path`` and split it into statements."""
    names = resources or ResourceNames.from_env(values)
    rendered = names.render(path.read_text(encoding="utf-8"))
    return split_sql(render_sql(rendered, values, path.name))
