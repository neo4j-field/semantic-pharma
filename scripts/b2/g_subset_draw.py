"""Draw the 30 questions that arm G runs, plan Decision 7.

Usage: uv run python scripts/b2/g_subset_draw.py <run folder> <seed> < /dev/null

Only the driver runs it. It reads every <run folder>/schemas/*.yaml. The pool
is the files with set: eval and no dropped: true. Each pool file has a
skill_group of raw-schema, Graph or Databricks.

For each group in that order, the draw sorts the group's ids, shuffles them
with random.Random(f"{seed}:{group}") and takes the first 10. It prints the 30
ids in id order, one per line, then one line `sha256 <hex>` of those lines
joined by newlines, and exits 0. The same folder and seed always give the same
ids.

It exits 1 with one line when a group has fewer than 10 questions, or when a
file does not load or lacks a field. That line never holds a question's text,
key or SQL.
"""

from __future__ import annotations

import argparse
import hashlib
import random
import sys
from pathlib import Path

import yaml

GROUPS = ("raw-schema", "Graph", "Databricks")
PER_GROUP = 10


class DrawError(Exception):
    """A failed check, as one line."""


def pool(run: Path) -> dict[str, list[str]]:
    """The ids of the eval questions that are not dropped, by skill group."""
    groups: dict[str, list[str]] = {g: [] for g in GROUPS}
    for path in sorted((run / "schemas").glob("*.yaml")):
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            qid = str(data["id"])
            wanted = data["set"] == "eval" and not data.get("dropped")
            if wanted:
                groups[data["skill_group"]].append(qid)
        except (yaml.YAMLError, KeyError, TypeError, AttributeError) as exc:
            raise DrawError(f"{path.relative_to(run)}: does not load") from exc
    return groups


def draw(groups: dict[str, list[str]], seed: int) -> list[str]:
    """PER_GROUP ids from each group, all in id order."""
    taken: list[str] = []
    for group in GROUPS:
        order = sorted(groups[group])
        if len(order) < PER_GROUP:
            raise DrawError(
                f"group {group} has {len(order)} questions, the draw needs {PER_GROUP}"
            )
        random.Random(f"{seed}:{group}").shuffle(order)  # noqa: S311
        taken += order[:PER_GROUP]
    return sorted(taken)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Draw arm G's questions.")
    parser.add_argument("run", type=Path, help="the sealed run folder")
    parser.add_argument("seed", type=int, help="the draw seed")
    args = parser.parse_args(argv)
    try:
        ids = draw(pool(args.run), args.seed)
    except DrawError as exc:
        print(exc)
        return 1
    text = "\n".join(ids)
    print(text)
    print(f"sha256 {hashlib.sha256(text.encode()).hexdigest()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
