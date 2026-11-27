#!/usr/bin/env python3
"""Notification hook for B2: log every notice and raise a desktop notice.

In the dontAsk mode no permission prompt should ever appear. If one does, the
setup has a hole. This hook writes one line to runs-local/b2/watcher.log in the
lead's worktree, which the lead copies into docs/b2/blocked.md, and shows a
macOS notice so the operator sees it. Standard library only and Python 3.9
safe, because /usr/bin/python3 runs it.
"""

from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

LOG = (
    Path.home()
    / "projects"
    / "neo4j-field"
    / "semantic-pharma-b2"
    / "runs-local"
    / "b2"
    / "watcher.log"
)


def main() -> None:
    data = json.load(sys.stdin)
    kind = str(data.get("notification_type") or data.get("hook_event_name"))
    message = " ".join(str(data.get("message", "")).split())
    now = dt.datetime.now(dt.timezone.utc)  # noqa: UP017 - Python 3.9 has no dt.UTC
    stamp = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    line = f"{stamp} notification {kind} session {data.get('session_id')}: {message}"
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a") as log:
        log.write(line + "\n")
    title = json.dumps(f"B2 {kind}")
    script = f"display notification {json.dumps(message)} with title {title}"
    subprocess.run(["osascript", "-e", script], check=False, timeout=10)


if __name__ == "__main__":
    main()
