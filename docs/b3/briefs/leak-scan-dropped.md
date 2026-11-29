# Brief: leak-scan-dropped

Branch `op/b3-leak-scan-dropped`. Track: Phase 3, seed list item "Leak scan", backlog item 8 in `docs/b3/backlog.md`.

## Goal

A question file can carry `dropped: true`. `check_questions.py` accepts that field, and a dropped question is never scored. `scripts/b2/leak_scan.py` ignores the field today, so it scans a dropped `set: eval` question's text as a scored term and reports a hit for it. It should skip a dropped file.

## Acceptance rules

1. **A dropped file is skipped:** `hits` leaves out every file with `dropped: true`. Its texts are neither scored terms nor public text. A dropped `set: eval` file whose question is in a scanned file gives no hit, and the scan exits 0 when no live file has a hit.
2. **A live file still fails:** a file with no `dropped` field, the same question and the same scanned text still gives its `<qid> <path>` hit and exit 1, as today.
3. **Only dropped files left:** a folder whose only `set: eval` files are dropped has no scored question, so the scan exits 2 with `cannot run: <folder>`, as "no scored question" does today.

All three go in the existing `ROWS` table of `test_leak_scan` in `tests/scripts/test_leak_scan.py`, as new rows:
- a dropped eval file with a leak, exit 0;
- the same file live next to it, exit 1 with only the live file's hit;
- only a dropped eval file, exit 2.

`_file` may take a `dropped` argument for this.

## Paths

```paths
scripts/b2/leak_scan.py
```

Tests go in `tests/scripts/test_leak_scan.py`. Docs: the module docstring of `leak_scan.py` says which files count. Add one short sentence there saying that a file with `dropped: true` is skipped. No other doc.

## Checks

- Run only the test file you touch, by file: `timeout 300 uv run pytest tests/scripts/test_leak_scan.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN.
- Push `op/b3-leak-scan-dropped`, then run `uv run python scripts/b2/ci_wait.py op/b3-leak-scan-dropped <full tip SHA> --worktree <your worktree> < /dev/null` in the background. CI must be fully green.

size estimate: 20 changed lines.

## Rulings already made

- The question model takes `dropped` the way `check_questions.py` does: true or left out. A plain `dropped: bool = False` field on `QuestionFile` is enough. Do not change `AnswerSchema` in `src/pharma_eval/`.
- A dropped file is skipped before the set split, so it is neither scored nor public. A dropped `set: dev` file is skipped the same way and needs no row of its own.
- The scan still reads and validates a dropped file. A bad dropped file still exits 2, because the validator would fail it anyway.
- **Line budget:** if the fast check's ratchet fails for this script's package, pay for the new lines with behavior-preserving cuts in the files you touch, and list each cut in your report. Do not pack lines to save lines. If you cannot reach CLEAN without changing behavior, stop and report.
- **Size stop line:** stop and report only if the diff passes 400 changed lines.
- Do not `git merge b3` unless the lead asks. If the lead asks, its message names the `ci_wait.py` option to use.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits while B2 runs

- **Offline only:** no live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets.
- **Secrets:** never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** no Docker tests, because the full suite runs in CI. Keep the load light: run only your own tests, by file or node id.
- **B2:** never write to, commit in, or run git or tmux against the B2 tree, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files or answer keys, or the B3 sealed area.
- **Data:** never write under `data/`.
- **Git:** never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-leak-scan-dropped`.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** the guard refuses a bare `eval` path argument, so use `eval/config` or a full path. A denied command is a finding: report it and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
