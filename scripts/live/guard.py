"""The check every live script makes before it loads credentials.

A live script calls require_ready() first and loads credentials only after it
returns. It refuses, with exit 1 and the reason, when anything under
scripts/live/ has a local change, so a live run always uses committed scripts.

SCRATCH is the folder beside the checkout where the live scripts write their
logs and results, outside git.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRATCH = ROOT.parent / f"{ROOT.name}-scratch"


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
    if git("status", "--porcelain", "--", "scripts/live"):
        found.append("scripts/live/ has a local change")
    return found


def require_ready() -> None:
    found = failures()
    if found:
        sys.exit("live script refused: " + "; ".join(found))
