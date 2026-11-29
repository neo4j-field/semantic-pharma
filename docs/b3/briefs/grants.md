# Brief: grants

Branch `op/b3-grants`. Track: Phase 2, item "Live-readiness check", the `grants` item that `ready` left out under its size fallback.

## Goal

`scripts/live/ready.py` checks the fifth live setup item, `grants`: each role can read each layer table. It works like the four items already merged, as one `grants: ok` or `grants: gap: <state>; fix: <fix>` line in config order. With it, the config's `ready` list names all five items, and `ready` is done for B3. It is built and tested offline only. Its first live run waits for "After B3".

## Acceptance rules

1. **The item exists in both places:** `ReadyItem` in `scripts/b2/batch_config.py` accepts `grants` again, and `ready.py`'s `CHECKS` has a `grants` entry. `eval/config/batches/b3.yaml` lists all five items. Extend the existing batch config tests and the b3-file test.
2. **The check:** `gather` asks the Databricks SDK, `grants.get_effective` on each table, whether each role group named in `principals.yaml` holds `SELECT` or `ALL_PRIVILEGES` on each layer table from `pharma_infra.databricks.grants.layer_tables`. `Facts` holds only the count of tables checked and the role and table names that lack read, never an SDK error text. `report` gives `grants: ok`, or a gap naming the missing role and table pairs, plus the fix. Extend the existing rule 2 table test with a `grants` ok row and a gap row.
3. **No secret:** Extend the existing rule 3 test, so the fake SDK client also answers `get_effective`, and the marker still appears nowhere in `Facts` or the output.

The cut code in commit `4f75091` on `op/b3-ready` already did step 2. Read it with `git show 4f75091:scripts/live/ready.py` and reuse it.

## Paths

```paths
scripts/live/ready.py
scripts/b2/batch_config.py
eval/config/batches/b3.yaml
tests/fixtures/ready/
```

Tests go in the existing `tests/scripts/test_live_ready.py` and `tests/scripts/test_b2_batch_config.py`. No doc changes beyond the `ready.py` docstring, if it lists the items.

## Checks

- `timeout 300 uv run pytest tests/scripts/test_live_ready.py tests/scripts/test_b2_batch_config.py < /dev/null`, by file only.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. It runs strict mypy on `scripts/live`.
- `uv run python scripts/b2/ci_wait.py op/b3-grants <full tip SHA> --worktree <your worktree> < /dev/null` in the background. CI is expected red on exactly one test, `tests/scripts/test_b3_bootstrap.py::test_the_b3_approval_record_is_approved_and_pins_the_kit`, naming only `scripts/b2/launch.py` and `scripts/b2/watcher.py`. That is BLK-4 and is accepted. Any other failure is yours.

size estimate: 90 changed lines.

## Rulings already made

- Never run `ready.py`. Use fake SDK objects and recorded fixtures only, with made-up values.
- Use the Databricks SDK `grants.get_effective`. No REST calls by hand, and no `databricks` CLI text.
- In tests that read the env, clear any shell `DATABRICKS_CONFIG_PROFILE` and `PHARMA_DBX_<ROLE>_GROUP` values with `monkeypatch.delenv(..., raising=False)`, as the merged rule 3 test does.
- Keep the `stages` field and the other four items unchanged. Never touch `scripts/b2/launch.py`, `scripts/b2/watcher.py` or `docs/b3/approval.md`.
- No option or flag. No new dependency.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`. Never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules, with one test per acceptance rule and the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits while B2 runs

- Offline only: no live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets. Never run `ready.py` itself.
- Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`. Tests use files in `tmp_path` and fixtures only.
- No Docker tests. The full suite runs in CI.
- Light load: run only your own tests, by file or node id.
- Never write, commit, run git or tmux against the B2 tree, `b2`, `b2-start` or the B2 sessions.
- Never write under `.git/info` or change shared git config. Never start a git gc.
- Never force-push. Push only `op/b3-grants`.
- Warehouse `1ad956697a680c71` is never touched.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
