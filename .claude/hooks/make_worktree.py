#!/usr/bin/env python3
"""WorktreeCreate hook for B2: make each builder's and reviewer's worktree.

Claude Code runs this hook in place of its own worktree code when the lead
starts a subagent whose agent file sets `isolation: worktree`. The hook input
names the worktree `agent-<agent_id>`. The hook runs
`git worktree add --detach WP/<name> b3` from the lead's worktree, so the
subagent starts in its own folder, detached at the b3 tip. Its working folder
is then its own worktree, and it runs plain git with no `cd` and no `git -C`.
A builder names its branch with `git switch -c op/b3-<name>`. A reviewer moves
to the commit under review with `git switch --detach <sha>`. The hook links
the lead's git-ignored `data/manifest.json` into the new worktree, so the
question validator checks table names against the real manifest. It is a
link, not a copy, so every worktree sees the manifest the data step last
wrote. The guard resolves links for tool writes, so a builder's own Write or
Edit of the link is blocked. A program the builder runs that writes
data/manifest.json writes through the link to the lead's file. Code a builder
runs can already write to the lead tree by its absolute path, so the link
adds an accidental path, not a new power.

Claude Code reads the last stdout line as the worktree path, so git output
goes to stderr and the path is the only stdout line. Claude Code keeps every
worktree a hook makes and never deletes its branch. The lead removes both
after the merge.

Any refusal exits 1, which makes the worktree creation fail, so the subagent
does not start. A name other than `agent-<letters and digits>`, a folder that
already exists, a lead tree with no `data/manifest.json`, bad hook input or a
git failure is refused. The paths come
from guard_rules.py, so the guard and this hook agree on WP. Standard library
only and Python 3.9 safe, because /usr/bin/python3 runs it.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from guard_rules import LEAD_BRANCH, LEAD_TREE, WP

NAME = re.compile(r"agent-[A-Za-z0-9]{1,64}")
GIT_TIMEOUT = 60
MANIFEST = Path("data") / "manifest.json"


class RefusedError(Exception):
    """The hook will not make this worktree."""


def worktree_name(text: str) -> str:
    """The worktree name from the hook input, or a refusal."""
    try:
        event = json.loads(text)
    except ValueError as err:
        raise RefusedError(f"the hook input is not JSON: {err}") from err
    if not isinstance(event, dict):
        raise RefusedError("the hook input is not a JSON object")
    name = event.get("name")
    if not isinstance(name, str) or not NAME.fullmatch(name):
        raise RefusedError(f"worktree name {name!r} does not match {NAME.pattern}")
    return name


def make(name: str) -> Path:
    """Add the worktree WP/<name>, detached at the b3 tip, with the manifest."""
    path = WP / name
    if path.exists():
        raise RefusedError(f"{path} already exists")
    manifest = LEAD_TREE / MANIFEST
    if not manifest.is_file():
        raise RefusedError(
            f"{LEAD_TREE} has no {MANIFEST.as_posix()}: run the data step,"
            " scripts/live/regenerate_data.py, in the lead tree first"
        )
    try:
        run = subprocess.run(
            [
                "git",
                "-C",
                str(LEAD_TREE),
                "worktree",
                "add",
                "--detach",
                str(path),
                LEAD_BRANCH,
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=GIT_TIMEOUT,
            stdin=subprocess.DEVNULL,
        )
    except (OSError, subprocess.TimeoutExpired) as err:
        raise RefusedError(f"git worktree add failed: {err}") from err
    sys.stderr.write(run.stdout + run.stderr)
    if run.returncode != 0:
        raise RefusedError(f"git worktree add exited {run.returncode}")
    try:
        (path / MANIFEST.parent).mkdir(exist_ok=True)
        (path / MANIFEST).symlink_to(manifest)
    except OSError as err:
        reason = f"cannot link {MANIFEST.as_posix()}: {err}"
        if failed := remove_worktree(path):
            reason += f"; git worktree remove {failed}, so {path} is half made"
        raise RefusedError(reason) from err
    return path


def remove_worktree(path: Path) -> str:
    """Remove a half-made worktree, and say how the removal failed, or ''."""
    remove = ["git", "worktree", "remove", "--force", str(path)]
    try:
        run = subprocess.run(
            remove,
            cwd=LEAD_TREE,
            capture_output=True,
            check=False,
            timeout=GIT_TIMEOUT,
            stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired:
        return f"timed out after {GIT_TIMEOUT} s"
    except OSError as err:
        return f"failed: {err}"
    return f"exited {run.returncode}" if run.returncode else ""


def main() -> int:
    try:
        path = make(worktree_name(sys.stdin.read()))
    except RefusedError as err:
        print(f"make_worktree.py refused: {err}", file=sys.stderr)
        return 1
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
