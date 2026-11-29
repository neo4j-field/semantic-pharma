# Brief: records-tests

Branch `op/b3-records-tests`. Track: Phase 2, CI upkeep before the kit branches.

## Goal

Two bootstrap tests in `tests/scripts/test_b3_bootstrap.py` assert a fresh state that stops holding once the lead works. Every full CI run on `b3` or an `op/b3-*` branch then goes red. Make both tests check what must stay true, and nothing that the lead's normal work changes.

1. `test_the_b3_records_start_empty_with_b3_headings` asserts that `docs/b3/board.md`, `audit-log.md` and `blocked.md` hold no `B2` and no `BLK-`, and that `docs/b3/briefs/` and `docs/b3/stages/` hold only `.gitkeep`. The lead's records now name B2, blocked entries are named `BLK-<n>`, and briefs exist.
2. `test_the_b3_approval_record_is_approved_and_pins_the_kit` asserts `launch.hash_failures() == []`. The approval record says: "Plan ticks change the plan's hash, so toq re-pins docs/plans/b3-plan.md before any `launch.py start` or restart." So the plan pin drifts by design between re-pins.

## Acceptance rules

1. The records test keeps its first-line heading check for the three records, `# B3 board`, `# B3 audit log` and `# B3 blocked`, and no longer checks their text for `B2` or `BLK-` or the contents of `briefs/` and `stages/`. Rename it to say what it now checks.
2. The approval test passes when the only hash failure is `docs/plans/b3-plan.md does not match its pinned hash`, and still fails on a hash failure for any other pinned file. Every other assert in that test stays as it is. Use the failure strings `launch.hash_failures()` already returns, with no new helper in `launch.py`.

Rule 2 is a change to an existing test, so its proof is the test passing on this branch's tip, where the plan pin has drifted. Do not add a separate test that edits a pinned file.

## Paths

```paths
tests/scripts/test_b3_bootstrap.py
```

No doc changes. Do not touch `scripts/b2/launch.py` or any other pinned file.

## Checks

- `timeout 300 uv run pytest tests/scripts/test_b3_bootstrap.py < /dev/null`, by file only.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN.
- `uv run python scripts/b2/ci_wait.py op/b3-records-tests <full tip SHA> < /dev/null` in the background, green.

size estimate: 20 changed lines

## Rulings already made

- The lead made this branch first so that later full CI runs can go green. Logged in `docs/b3/audit-log.md` at 2026-11-29T09:29Z.
- The plan pin is the only pin allowed to drift in this test. Drift in the guard, settings, CI or launcher pins must still fail.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`. Never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules, with one test per acceptance rule and the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits while B2 runs

- Offline only: no live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets.
- No Docker tests. The full suite runs in CI.
- Light load: run only your own tests, by file or node id.
- B2 data is read-only, and this branch needs none of it. Never write, commit, run git or tmux against the B2 tree, `b2`, `b2-start` or the B2 sessions.
- Never write under `.git/info` or change shared git config. Never start a git gc.
- Never force-push. Push only `op/b3-records-tests`.
- Warehouse `1ad956697a680c71` is never touched.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
