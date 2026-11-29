# Brief: launch-pin

Branch `op/b3-launch-pin`. Track: Phase 2, BLK-4 fix before toq's re-pin (operator ruling, toq, after olliz's review of `03b9eaf6..ee9bcb46`).

## Goal

The launcher's pin check must not trust the unpinned batch config. Today `scripts/b2/launch.py` takes `APPROVAL`, `BRANCH` and `PERSONA` from `eval/config/batches/b3.yaml`. A config edit can then point `hash_failures()` at another APPROVED file, or swap the lead's branch or persona, without a re-pin. After this branch, those three are constants in `launch.py`. A config that names any of them refuses with one line. After the merge, toq pins `b3.yaml` and `batch_config.py` too, so any later config edit fails at the next start until a re-pin.

## Acceptance rules

1. **Constants, not config:** `launch.py` sets `APPROVAL = ROOT / "docs" / "b3" / "approval.md"`, `BRANCH = "b3"` and `PERSONA = ROOT / ".claude" / "personas" / "lead.md"` as constants. `scripts/b2/batch_config.py` drops the `branch`, `persona` and `approval` fields, and its `_file_in_tree` check keeps only `plan`. `eval/config/batches/b3.yaml` drops the three keys. Update the existing tests that read those fields, `tests/scripts/test_b2_batch_config.py` near lines 45-159 and `tests/scripts/test_b2_launch.py` near lines 467-513, so they test the constants.
2. **A config naming them refuses:** The model keeps `extra="forbid"`, so a config that names `approval`, `branch` or `persona` refuses at load. Extend the existing `test_a_bad_config_refuses_to_start` in `tests/scripts/test_b2_launch.py` into a table, with one row per field. Each row gives a value pointing at another approval file, another branch or another persona. It expects exit non-zero, exactly one stderr line that names the field, no stdout and no `runs-local`. Keep the existing `watcher_tmux` row.
3. **next's refusal says what to do:** The refusal `next` gives when no lead process holds the session id after the kickoff ends with `; if the lead is up, delete the marker and do not rerun next`. Extend the existing assertion near `tests/scripts/test_b2_launch.py:224` to check the full line.

## Paths

```paths
scripts/b2/launch.py
scripts/b2/batch_config.py
eval/config/batches/b3.yaml
```

Tests go in the existing `tests/scripts/test_b2_launch.py` and `tests/scripts/test_b2_batch_config.py`. Docs to update: the `launch.py` module docstring, which now says the persona, branch and approval record come from the config, and the `batch_config.py` docstring and the `b3.yaml` header comment, which list `persona` and `approval`. No other doc changes.

## Checks

- `timeout 300 uv run pytest tests/scripts/test_b2_launch.py tests/scripts/test_b2_batch_config.py < /dev/null`, by file only.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN.
- `uv run python scripts/b2/ci_wait.py op/b3-launch-pin <full tip SHA> --worktree <your worktree> < /dev/null` in the background. CI is expected red on exactly one test, `tests/scripts/test_b3_bootstrap.py::test_the_b3_approval_record_is_approved_and_pins_the_kit`, naming only `scripts/b2/launch.py` and `scripts/b2/watcher.py`. That is BLK-4 and is accepted. Any other failure is yours.

size estimate: 90 changed lines.

## Rulings already made

- Drop the three fields from the model instead of checking their values. It is less code, and `extra="forbid"` already turns a config that names them into a one-line refusal.
- `plan` stays in the config. toq did not name it, and no script reads it. The lead notes it in BLK-4 for toq and olliz.
- `scripts/b2/watcher.py` reads none of the three fields, so it is not touched. toq re-pins it with the rest.
- Never edit `docs/b3/approval.md`. toq re-pins `launch.py`, `watcher.py`, the plan, `b3.yaml` and `batch_config.py` in one commit after the merge.
- Keep the `stages` and `ready` fields and their values unchanged.
- No option or flag. No new dependency.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`. Never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules, with one test per acceptance rule and the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits while B2 runs

- Offline only: no live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets. Never run `launch.py` or `watcher.py` against the real tree. Tests use copies in `tmp_path`.
- Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- No Docker tests. The full suite runs in CI.
- Light load: run only your own tests, by file or node id.
- Never write, commit, run git or tmux against the B2 tree, `b2`, `b2-start` or the B2 sessions.
- Never write under `.git/info` or change shared git config. Never start a git gc.
- Never force-push. Push only `op/b3-launch-pin`.
- Warehouse `1ad956697a680c71` is never touched.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
