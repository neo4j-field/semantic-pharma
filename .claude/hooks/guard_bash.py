#!/usr/bin/env python3
"""PreToolUse hook entry for B2. It fails closed.

The rules live in guard_rules.py next to this file. The top level here holds
only standard library imports and constants, so this file always loads. It
imports the rules inside a try, so an import failure, a syntax error or any
error inside a rule exits 2, which blocks the call. Claude Code fails open on
any exit code other than 2, so nothing here exits with one except 0, which
means no decision. stderr is the reason Claude sees.

/usr/bin/python3 runs it, so it and guard_rules.py stay standard library only
and Python 3.9 safe.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

HOOKS = str(Path(__file__).resolve().parent)
FAILED = "Blocked by .claude/hooks/guard_bash.py: the guard failed ({}), so it blocks"


def main() -> None:
    try:
        sys.path.insert(0, HOOKS)
        importlib.import_module("guard_rules").main()
    except SystemExit as stop:
        sys.exit(0 if stop.code in (None, 0) else 2)
    except BaseException as err:  # noqa: BLE001 - every failure must block
        print(FAILED.format(type(err).__name__), file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
