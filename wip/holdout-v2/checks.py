"""Rule checks for holdout v2.

Rule 2 (no key values): no graded number in /tmp/holdout-v2/holdout_answers.json
may appear in eval/golden/golden_answers.json. A graded number is any dict with
exactly the keys value, low and high. A golden number is any numeric leaf, or any
standalone number written inside a string. Two numbers collide when they are equal,
equal after rounding both to 4 decimals, or equal after a x100 percent rescale.

Rule 7 (warehouse only): every table named in a golden_sql statement is ratified in
contracts/tables.json, and sits in the statement's catalog.

Also checked: each check string in holdout.yaml matches the key, and each graded
number lies inside its own bounds. The first holdout's key is compared too, for
information only.

Run from the repo root:
    uv run python -I /tmp/holdout-v2/checks.py
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import yaml

REPO = Path.cwd()
HOLDOUT_DIR = Path("/tmp/holdout-v2")
KEY = HOLDOUT_DIR / "holdout_answers.json"
QUESTIONS = HOLDOUT_DIR / "holdout.yaml"
GOLDEN = REPO / "eval/golden/golden_answers.json"
OLD_HOLDOUT = REPO / "eval/golden/holdout_answers.json"
CONTRACT = REPO / "contracts/tables.json"

NUMBER_IN_TEXT = re.compile(r"(?<![\w.\-])-?\d+(?:\.\d+)?(?![\w\-]|\.\d)")
TABLE_REF = re.compile(
    r"\b(pharma_demo\.[a-z0-9_]+\.[a-z0-9_]+|supply_demo\.dbo\.[a-z0-9_]+)\b",
    re.IGNORECASE,
)
GRADED_KEYS = {"value", "low", "high"}


def graded(node: Any, path: str = "") -> Iterator[tuple[str, dict[str, Any]]]:
    """Yield (path, fact) for every graded number in an answer."""
    if isinstance(node, dict):
        if set(node) == GRADED_KEYS:
            yield path, node
            return
        for k, v in node.items():
            yield from graded(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from graded(v, f"{path}[{i}]")


def numbers(node: Any) -> Iterator[float]:
    """Yield every numeric leaf and every standalone number inside a string."""
    if isinstance(node, bool):
        return
    if isinstance(node, int | float):
        yield float(node)
    elif isinstance(node, str):
        for token in NUMBER_IN_TEXT.findall(node):
            yield float(token)
    elif isinstance(node, dict):
        for v in node.values():
            yield from numbers(v)
    elif isinstance(node, list):
        for v in node:
            yield from numbers(v)


def collides(value: float, pool: set[float]) -> list[float]:
    """Golden numbers that match value exactly, at 4 decimals, or rescaled x100."""
    hits = []
    for g in pool:
        same = abs(value - g) < 1e-9 or round(value, 4) == round(g, 4)
        scaled = abs(value * 100 - g) < 1e-9 or abs(value - g * 100) < 1e-9
        if same or scaled:
            hits.append(g)
    return sorted(hits)


def rule2(key: dict[str, Any], pool: set[float], label: str) -> int:
    failures = 0
    total = 0
    for qid, entry in key["answers"].items():
        for path, f in graded(entry["answer"], qid):
            total += 1
            hits = collides(float(f["value"]), pool)
            if hits:
                failures += 1
                print(f"  COLLISION {path} = {f['value']} matches {label} {hits}")
    print(f"  {total} graded numbers checked against {len(pool)} {label} numbers")
    return failures


def rule7(key: dict[str, Any]) -> int:
    contract = json.loads(CONTRACT.read_text())
    status = {t["fq_name"].lower(): t["governance"]["status"] for t in contract["tables"]}
    failures = 0
    for qid, entry in key["answers"].items():
        for n, stmt in enumerate(entry["golden_sql"]):
            refs = {r.lower() for r in TABLE_REF.findall(stmt["sql"])}
            for ref in sorted(refs):
                state = status.get(ref, "missing from contract")
                catalog_ok = ref.startswith(stmt["catalog"].lower() + ".")
                if state != "ratified" or not catalog_ok:
                    failures += 1
                    print(f"  FAIL {qid} sql[{n}] {ref}: {state}, catalog ok={catalog_ok}")
                else:
                    print(f"  ok   {qid} sql[{n}] {ref}")
    return failures


def check_text(key: dict[str, Any]) -> int:
    questions = yaml.safe_load(QUESTIONS.read_text())["questions"]
    failures = 0
    for q in questions:
        if q["check"] != key["answers"][q["id"]]["check"]:
            failures += 1
            print(f"  MISMATCH {q['id']}: holdout.yaml check differs from the key")
    for qid, entry in key["answers"].items():
        for path, f in graded(entry["answer"], qid):
            if not f["low"] <= f["value"] <= f["high"]:
                failures += 1
                print(f"  BOUNDS {path}: {f}")
    return failures


def main() -> int:
    key = json.loads(KEY.read_text())
    golden_pool = set(numbers(json.loads(GOLDEN.read_text())))
    old_pool = set(numbers(json.loads(OLD_HOLDOUT.read_text())))

    print("Rule 2: no graded number appears in eval/golden/golden_answers.json")
    r2 = rule2(key, golden_pool, "golden_answers.json")
    print(f"  {'PASS' if r2 == 0 else 'FAIL'} ({r2} collisions)")

    print("Info: graded numbers vs the first holdout key (not a rule)")
    info = rule2(key, old_pool, "holdout_answers.json v1")
    print(f"  {info} collisions (informational)")

    print("Rule 7: golden SQL names only ratified tables")
    r7 = rule7(key)
    print(f"  {'PASS' if r7 == 0 else 'FAIL'} ({r7} failures)")

    print("Consistency: yaml check text matches the key; values inside bounds")
    ct = check_text(key)
    print(f"  {'PASS' if ct == 0 else 'FAIL'} ({ct} failures)")
    return 1 if r2 or r7 or ct else 0


if __name__ == "__main__":
    sys.exit(main())
