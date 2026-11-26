"""``pharma-dbx genie-check``: the live Genie space holds the compile's content.

The Genie server stores a ``serialized_space`` in its own form. The first live
export, on 2026-11-26, showed three rewrites:

- The server sorts lists, such as the tables and the benchmark questions.
- The server stores the metric views under ``data_sources.tables``.
- The server drops empty lists, such as an empty ``column_configs``.

A hash of the export therefore never equals the compile's hash. ``server_form``
makes the same three rewrites to either side, and ``check`` compares the two
results as JSON. A list of objects that all carry ``id`` or ``identifier`` is
sorted by it. Every other list keeps its order, so reordered text lines are a
difference. The result names JSON paths only, never values.

No library was found for this: the Databricks SDK has no comparison for a
``serialized_space``, and ``deepdiff`` would be a new dependency.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError

from pharma_semantic.shared.errors import ConfigError

ID_KEYS = ("id", "identifier")

type Json = dict[str, Json] | list[Json] | str | int | float | bool | None
type Space = dict[str, Json]


class GenieExport(BaseModel):
    """The file ``pharma-dbx genie-export`` writes."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    serialized_space: str


def _space(text: str, what: str) -> Space:
    try:
        space = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{what} is not JSON.") from exc
    if not isinstance(space, dict):
        raise ConfigError(f"{what} is not a JSON object.")
    return space


def load_compiled(compiled_dir: Path) -> Space:
    """The compile's ``genie/serialized_space.json``."""
    path = compiled_dir / "genie" / "serialized_space.json"
    return _space(path.read_text(encoding="utf-8"), str(path))


def load_export(path: Path) -> Space:
    """The space inside a genie-export file."""
    try:
        export = GenieExport.model_validate_json(path.read_text(encoding="utf-8"))
    except ValidationError as exc:
        raise ConfigError(f"{path} is not a genie-export file.") from exc
    return _space(export.serialized_space, f"The serialized_space in {path}")


def _normal_object(value: Space) -> Space:
    return {k: _normal(v) for k, v in value.items() if v != []}


def _normal(value: Json) -> Json:
    if isinstance(value, dict):
        return _normal_object(value)
    if not isinstance(value, list):
        return value
    items = [_normal(v) for v in value]
    objects: list[Space] = [item for item in items if isinstance(item, dict)]
    if not objects or len(objects) != len(items):
        return items
    # A list of objects that all carry one id key is sorted by it.
    found = next((k for k in ID_KEYS if all(k in item for item in objects)), None)
    if found is None:
        return items
    key: str = found

    def by_id(item: Space) -> str:
        return str(item[key])

    ordered: list[Json] = [*sorted(objects, key=by_id)]
    return ordered


def server_form(space: Space) -> Space:
    """``space`` with the server's three rewrites made."""
    data = copy.deepcopy(space)
    sources = data.get("data_sources")
    if isinstance(sources, dict) and "metric_views" in sources:
        views = sources.pop("metric_views")
        tables = sources.get("tables", [])
        if not isinstance(views, list) or not isinstance(tables, list):
            raise ConfigError("data_sources tables and metric_views must be lists.")
        sources["tables"] = [*tables, *views]
    return _normal_object(data)


def _differences(want: Json, got: Json, path: str, out: list[str]) -> None:
    if type(want) is not type(got):
        kinds = f"{type(want).__name__} in the compile, {type(got).__name__} live"
        out.append(f"{path}: {kinds}")
    elif isinstance(want, dict) and isinstance(got, dict):
        for key in sorted(set(want) | set(got)):
            if key not in got:
                out.append(f"{path}.{key}: only in the compile")
            elif key not in want:
                out.append(f"{path}.{key}: only live")
            else:
                _differences(want[key], got[key], f"{path}.{key}", out)
    elif isinstance(want, list) and isinstance(got, list):
        if len(want) != len(got):
            out.append(f"{path}: {len(want)} items in the compile, {len(got)} live")
        for i, (w, g) in enumerate(zip(want, got, strict=False)):
            _differences(w, g, f"{path}[{i}]", out)
    elif want != got:
        out.append(f"{path}: value differs")


def check(compiled_dir: Path, export: Path) -> tuple[str, ...]:
    """The JSON paths where the live space differs from the compile.

    Both sides are put in the server's form first. An empty result is a match.
    """
    want = server_form(load_compiled(compiled_dir))
    got = server_form(load_export(export))
    out: list[str] = []
    _differences(want, got, "$", out)
    return tuple(out)


__all__ = ["GenieExport", "check", "load_compiled", "load_export", "server_form"]
