"""Rebuild the author view.

    uv run python scripts/b2/worktree.py author

Builder and reviewer worktrees come from the WorktreeCreate hook,
.claude/hooks/make_worktree.py, not from this script.

author: rebuild the author view, a plain folder that holds only the files on
the author allow list. The tracked files come from the b2 branch through
`git show`, and the git-ignored data comes from the lead's worktree. A listed
file that does not exist yet is skipped with a note, because later steps write
the data dictionary and the question validator. The view is not a git
worktree, so no git command run there can reach the layers or the B1 keys.
The first run also makes a small venv with only duckdb, sqlglot, pydantic and pyyaml
at the versions in uv.lock, so the authors run duck.py and the validator
without uv or the project venv.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import tomllib
from pathlib import Path

BASE = Path.home() / "projects" / "neo4j-field"
LEAD_TREE = BASE / "semantic-pharma-b2"
WP = BASE / "semantic-pharma-b2-wp"
AUTHOR_VIEW = WP / "author-view"
AUTHOR_VENV = WP / "author-venv"
LEAD_BRANCH = "b2"
AUTHOR_FILES = (
    "docs/b2/business-spec.md",
    "docs/b2/data-dictionary.md",
    "docs/b2/author-examples.md",
    "scripts/b2/duck.py",
    "scripts/b2/check_questions.py",
)
AUTHOR_DATA = ("data/databricks", "data/fabric", "data/knowledge", "data/manifest.json")
VENV_PACKAGES = ("duckdb", "sqlglot", "pydantic", "pyyaml")


def git(*args: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        ["git", *args], cwd=LEAD_TREE, capture_output=True, check=False
    )


def pins(lock: Path) -> list[str]:
    """name==version for each venv package, read from uv.lock."""
    found = {
        p["name"]: p["version"] for p in tomllib.loads(lock.read_text())["package"]
    }
    return [f"{name}=={found[name]}" for name in VENV_PACKAGES]


def make_venv() -> None:
    if (AUTHOR_VENV / "bin" / "python").exists():
        return
    version = (LEAD_TREE / ".python-version").read_text().strip()
    steps = [
        ["uv", "venv", "--python", version, str(AUTHOR_VENV)],
        [
            "uv",
            "pip",
            "install",
            "--python",
            str(AUTHOR_VENV / "bin" / "python"),
            *pins(LEAD_TREE / "uv.lock"),
        ],
    ]
    for step in steps:
        subprocess.run(step, check=True, stdin=subprocess.DEVNULL)


def make_author() -> None:
    if AUTHOR_VIEW.exists():
        shutil.rmtree(AUTHOR_VIEW)
    for rel in AUTHOR_FILES:
        run = git("show", f"{LEAD_BRANCH}:{rel}")
        if run.returncode != 0:
            print(f"skipped {rel}: not on {LEAD_BRANCH} yet")
            continue
        (AUTHOR_VIEW / rel).parent.mkdir(parents=True, exist_ok=True)
        (AUTHOR_VIEW / rel).write_bytes(run.stdout)
    for rel in AUTHOR_DATA:
        src = LEAD_TREE / rel
        if not src.exists():
            print(f"skipped {rel}: not in {LEAD_TREE} yet")
        elif src.is_dir():
            shutil.copytree(src, AUTHOR_VIEW / rel)
        else:
            (AUTHOR_VIEW / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, AUTHOR_VIEW / rel)
    make_venv()
    print(f"author view {AUTHOR_VIEW}, python {AUTHOR_VENV / 'bin' / 'python'}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="mode", required=True)
    sub.add_parser("author")
    parser.parse_args(argv)
    make_author()


if __name__ == "__main__":
    main()
