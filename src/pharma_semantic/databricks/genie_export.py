"""``pharma-dbx genie-export``: write the live Genie space's ``serialized_space``.

The export is one read, ``genie.get_space`` with ``include_serialized_space``.
It changes nothing in the workspace. The file holds
``{"serialized_space": <string>}``, the shape ``pharma-dbx snapshot
--serialized-space`` unwraps, so a pre-run check can hash the live space
against the committed layer. The server string is written unchanged. The
file is written to a temp file next to it, then moved into place, so a failed
write leaves no partial file.

The space id is never printed. Errors name ``GENIE_SPACE_ID`` and the
``PHARMA_GENIE_SPACE_ID`` setting instead, and an SDK error has the id
replaced before it is shown.
"""

from __future__ import annotations

import contextlib
import json
import os
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Protocol

from databricks.sdk.service.dashboards import GenieSpace

from pharma_semantic.databricks.deploy_live import (
    GENIE_SPACE_VAR,
    DeployConfigError,
    DeployError,
)

SPACE_SETTING = "PHARMA_GENIE_SPACE_ID"
ID_MASK = f"<{GENIE_SPACE_VAR}>"


class GenieSpaces(Protocol):
    """The one SDK GenieAPI call the export makes."""

    def get_space(
        self, space_id: str, *, include_serialized_space: bool | None = None
    ) -> GenieSpace: ...


def space_id(variables: Mapping[str, str]) -> str:
    """The space id in ``GENIE_SPACE_ID``. Raises when it is not set."""
    found = variables.get(GENIE_SPACE_VAR)
    if not found:
        raise DeployConfigError(
            f"{GENIE_SPACE_VAR} is not set. Set {SPACE_SETTING} to the id "
            "pharma-dbx deploy prints."
        )
    return found


def export_space(genie: GenieSpaces, space_id: str) -> str:
    """The space's ``serialized_space``, as the server sent it.

    A failed read, or a response without a JSON object in
    ``serialized_space``, raises ``DeployError``. The message and the chain
    leave out the space id.
    """
    action = f"genie get-space {GENIE_SPACE_VAR}"
    try:
        space = genie.get_space(space_id, include_serialized_space=True)
    except (OSError, ValueError) as exc:
        # DatabricksError is an OSError. The SDK raises ValueError when it
        # cannot sign in. "from None" keeps the original, which may carry the
        # id, out of any traceback.
        code = getattr(exc, "error_code", None)
        detail = str(exc).replace(space_id, ID_MASK)
        raise DeployError(
            f"{action} failed: {type(exc).__name__}"
            + (f" [{code}]" if code else "")
            + f": {detail}"
        ) from None
    text = space.serialized_space
    if text is None:
        raise DeployError(f"{action} returned no serialized_space.")
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        parsed = None
    if not isinstance(parsed, dict):
        raise DeployError(
            f"{action} returned a serialized_space that is not a JSON object."
        )
    return text


def write_export(out: Path, serialized_space: str) -> None:
    """Write ``{"serialized_space": ...}`` to ``out``.

    The text goes to a temp file in ``out``'s directory, which ``Path.replace``
    then moves onto ``out``. On any failure the temp file is removed and an
    earlier ``out`` is left as it was.
    """
    text = json.dumps({"serialized_space": serialized_space}, ensure_ascii=False)
    fd, name = tempfile.mkstemp(dir=out.parent, prefix=f".{out.name}.", suffix=".tmp")
    os.close(fd)
    temp = Path(name)
    try:
        temp.write_text(text + "\n", encoding="utf-8")
        temp.replace(out)
    finally:
        # After a successful replace the temp name is gone.
        with contextlib.suppress(FileNotFoundError):
            temp.unlink()


__all__ = [
    "SPACE_SETTING",
    "GenieSpaces",
    "export_space",
    "space_id",
    "write_export",
]
