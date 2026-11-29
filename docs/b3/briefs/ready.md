# Brief: ready

Branch `op/b3-ready`. Track: Phase 2, item "Live-readiness check".

## Goal

One `ready` command checks every live setup item the batch config lists and prints one line per item with its state and the fix. It never stops at the first gap, prints no secret, and exits non-zero on any gap. In B3 it is built and tested offline with recorded fixtures only. Its first live run waits for "After B3", so no session runs it now.

## Design

Two parts, so the checks are pure and testable offline:

- `gather(config) -> Facts`: the live part. It reads the live env file named by `PHARMA_ENV_FILE` with `pharma_settings.read_env_file`, the Databricks profile only through `pharma_settings/databricks_profiles.py`, `eval/config/principals.yaml` through `pharma_infra.core.roles`, and makes the Databricks SDK calls for the host and grants. It returns a frozen dataclass `Facts` that holds only names, flags, counts and states, never a secret value.
- `report(config, facts) -> list[Line]`: pure. One `Line` per item the config lists, as `<item>: ok` or `<item>: gap: <state>; fix: <fix>`.

`main` calls `guard.require_ready()` first, as every live script does, then `gather`, then `report`, prints the lines and exits 1 if any line is a gap.

## Acceptance rules

1. **Items in the config:** `scripts/b2/batch_config.py` gains a `ready` field, a list drawn from `host`, `settings`, `role_keys`, `grants` and `governance`. An unknown item raises the module's existing error naming the field. Extend the existing table-driven bad-config test. `eval/config/batches/b3.yaml` lists all five.
2. **Every gap in one run:** a recorded `Facts` fixture with gaps in at least three items gives a gap line for each, in config order, and an ok line for the rest. The items are:
   - `host`: the profile resolves to a workspace host and the SDK's current-user call answered;
   - `settings`: `PHARMA_ENV_FILE` is set, and the file it names exists, has mode 0600 and parses with `read_env_file`;
   - `role_keys`: each role in `principals.yaml` has its key names set in the env file (presence only);
   - `grants`: each role can read each layer table from `pharma_infra.databricks.grants.layer_tables`;
   - `governance`: `data/semantic/databricks/sql/40_governance.sql` exists and holds the masks and row filters `pharma_eval.agent.governance_check` reads from the hand-written file.
   One table-driven test over fixtures covers each item's ok and gap states.
3. **No secret printed:** `gather` run against recorded inputs (an env file and SDK answers recorded as fixtures, with a fake SDK client) whose secret values are a known marker string returns `Facts` and output in which the marker never appears. One test.
4. **Exit code:** `main` exits 0 when every line is ok and 1 when any line is a gap, with `gather` replaced by a fixture. One test.

## Paths

```paths
scripts/live/ready.py
scripts/b2/batch_config.py
eval/config/batches/b3.yaml
tests/fixtures/ready/
```

Tests go in `tests/scripts/test_live_ready.py` and the existing `tests/scripts/test_b2_batch_config.py`. A module docstring in `ready.py` gives the usage and says its first live run waits for "After B3". No other doc changes.

## Checks

- `timeout 300 uv run pytest tests/scripts/test_live_ready.py tests/scripts/test_b2_batch_config.py < /dev/null`, by file only.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. It runs strict mypy on `scripts/live`.
- `uv run python scripts/b2/ci_wait.py op/b3-ready <full tip SHA> < /dev/null` in the background, green.

size estimate: 380 changed lines. If it will pass about 400, stop at rules 1, 3 and 4 plus the `host`, `settings`, `role_keys` and `governance` items, say so in the report, and the lead briefs `grants` as its own branch.

## Rulings already made

- `ready.py` lives in `scripts/live/`, because it is a live script with the live guard. It is never run in B3, and the b3 guard refuses to run it.
- Reuse the existing readers: `pharma_settings.read_env_file`, `databricks_profiles.read_profile`, `pharma_infra.core.roles.role_names`, `grants.layer_tables`, and `governance_check`'s reader. Write no new parser.
- Use the Databricks SDK for the host and grant calls. No REST by hand, no `databricks` CLI text.
- Fixtures are recorded files under `tests/fixtures/ready/`, with made-up values only. No real host, ID, key or token goes in a fixture.
- No option or flag. No new dependency.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`. Never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules, with one test per acceptance rule and the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits while B2 runs

- Offline only: no live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets. Never run `ready.py` itself.
- Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`. Tests use files in `tmp_path` and fixtures only.
- No Docker tests. The full suite runs in CI.
- Light load: run only your own tests, by file or node id.
- B2 data is read-only, and this branch needs none of it. Never write, commit, run git or tmux against the B2 tree, `b2`, `b2-start` or the B2 sessions.
- Never write under `.git/info` or change shared git config. Never start a git gc.
- Never force-push. Push only `op/b3-ready`.
- Warehouse `1ad956697a680c71` is never touched.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
