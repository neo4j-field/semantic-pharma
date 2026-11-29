"""Preconditions every B2 live script checks before it loads credentials.

The guard hook checks the same rules from the command text. This module checks
them again in code, because a hook sees only what a command line says:

- the B1 done marker exists,
- the script runs from the lead's worktree, on b2,
- nothing under scripts/live/ has a local change.

A live script calls require_ready() first and loads credentials only after it
returns. A failed check exits 1 with the reason.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
B1_DONE = ROOT.parent / f"{ROOT.name}-scratch" / "b1-done"
LEAD_NAME = "semantic-pharma-b2"
BRANCH = "b2"


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=ROOT,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    ).stdout.strip()


def failures() -> list[str]:
    found = []
    if not B1_DONE.exists():
        found.append("the B1 done marker does not exist")
    if ROOT.name != LEAD_NAME:
        found.append(f"the script is not in the lead's worktree {LEAD_NAME}")
    if git("rev-parse", "--abbrev-ref", "HEAD") != BRANCH:
        found.append(f"the worktree is not on {BRANCH}")
    if git("status", "--porcelain", "--", "scripts/live"):
        found.append("scripts/live/ has a local change")
    return found


def require_ready() -> None:
    found = failures()
    if found:
        sys.exit("live script refused: " + "; ".join(found))
