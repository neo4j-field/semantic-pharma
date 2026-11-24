"""The C4 layer snapshot hash for the Databricks layer.

The hash covers the Genie ``serialized_space``, the UC metadata and the metric
view YAML. Each part is hashed as canonical JSON, then the part hashes are
hashed together. A run records the hash so a result can be tied to the exact
layer it ran against.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

SNAPSHOT_PARTS = ("genie_space", "metric_views", "uc_metadata")


def canonical(data: Any) -> bytes:
    return json.dumps(
        data, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def sha256(data: Any) -> str:
    return hashlib.sha256(canonical(data)).hexdigest()


def layer_snapshot(
    space: dict[str, Any], uc_metadata: dict[str, Any], metric_views: dict[str, str]
) -> dict[str, Any]:
    """Part hashes and the combined ``sha256:`` layer snapshot."""
    parts = {
        "genie_space": sha256(space),
        "metric_views": sha256(metric_views),
        "uc_metadata": sha256(uc_metadata),
    }
    return {"parts": parts, "layer_snapshot": f"sha256:{sha256(parts)}"}


def snapshot_dir(out: Path, serialized_space: Path | None = None) -> dict[str, Any]:
    """Recompute the snapshot from a compiled directory.

    With ``serialized_space`` the Genie part is hashed from that file instead,
    for example a ``serialized_space`` exported from a live space.
    """
    space_path = serialized_space or out / "genie" / "serialized_space.json"
    text = space_path.read_text(encoding="utf-8")
    space = json.loads(text)
    if isinstance(space, dict) and isinstance(space.get("serialized_space"), str):
        space = json.loads(space["serialized_space"])
    uc = json.loads((out / "uc_metadata.json").read_text(encoding="utf-8"))
    views = {
        p.stem: p.read_text(encoding="utf-8")
        for p in sorted((out / "metric_views").glob("*.yaml"))
    }
    return layer_snapshot(space, uc, views)


__all__ = ["SNAPSHOT_PARTS", "canonical", "layer_snapshot", "sha256", "snapshot_dir"]
