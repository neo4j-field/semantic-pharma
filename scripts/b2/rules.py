"""Print the allow rules a stage needs that the settings files lack.

    uv run python scripts/b2/rules.py <stage> < /dev/null

The stage's rules come from eval/config/batches/b3.yaml in this tree. The held
rules are permissions.allow in .claude/settings.json and
.claude/settings.local.json under the config's tree. A missing local file holds
none. Rules compare as exact strings. Each stage rule that neither file holds
prints as `missing: <rule>`. The script only reads the settings files.
Exit 0 is every rule present, 1 is a rule missing or a file that does not load,
2 is an unknown stage or a bad argument count.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import BaseModel, ValidationError

if TYPE_CHECKING:
    from scripts.b2 import batch_config
else:
    # Run as a script, Python puts this folder on sys.path. A test loads this
    # file by its path, so the folder goes on sys.path here as well.
    sys.path.append(str(Path(__file__).resolve().parent))
    import batch_config

ROOT = Path(__file__).resolve().parents[2]
PROJECT = Path(".claude/settings.json")
LOCAL = Path(".claude/settings.local.json")


class _Permissions(BaseModel):
    allow: tuple[str, ...] = ()


class _Settings(BaseModel):
    permissions: _Permissions = _Permissions()


def _allow(path: Path) -> tuple[str, ...]:
    """The permissions.allow rules in path, which must exist and parse."""
    text = path.read_text(encoding="utf-8")
    return _Settings.model_validate(json.loads(text)).permissions.allow


def main(argv: list[str]) -> int:
    try:
        cfg = batch_config.load(ROOT / "eval" / "config" / "batches" / "b3.yaml")
    except batch_config.BatchConfigError as err:
        print(f"rules refused: {err}", file=sys.stderr)
        return 1
    if len(argv) != 1 or argv[0] not in cfg.stages:
        stages = ", ".join(cfg.stages)
        print(f"usage: rules.py <stage>, one of {stages}", file=sys.stderr)
        return 2
    stage = argv[0]
    local = cfg.tree / LOCAL
    held: set[str] = set()
    for path in (cfg.tree / PROJECT, *([local] if local.exists() else [])):
        try:
            held.update(_allow(path))
        except (
            OSError,
            UnicodeDecodeError,
            json.JSONDecodeError,
            ValidationError,
        ) as err:
            print(f"rules refused: {path}: {err}", file=sys.stderr)
            return 1
    missing = [rule for rule in cfg.stages[stage] if rule not in held]
    for rule in missing:
        print(f"missing: {rule}")
    if missing:
        return 1
    print(f"rules ok: {stage}, {len(cfg.stages[stage])} rules present")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
