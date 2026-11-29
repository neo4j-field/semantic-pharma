# Brief: layer-snapshot

Branch `op/b3-layer-snapshot`. Track: Phase 3, seed list item "Layer snapshot", backlog item 3 in `docs/b3/backlog.md`. Tag D: B3 fixes the code, and the B2 report only discloses the gap.

## Goal

`Runner._record` in `src/pharma_eval/agent/runner.py` writes `layer_snapshot="none"` on every run record. So a result cannot be tied to the Databricks layer it ran against, which is what `src/pharma_semantic/databricks/snapshot.py` says the hash is for.

The compile step already writes that hash. `compile.py` writes `snapshot.json` at the root of its out folder, and its `layer_snapshot` key holds the `sha256:` value. The committed copy is `semantic/databricks/snapshot.json`. The run reads the deployed layer from `data/semantic/databricks`, the folder whose `sql/40_governance.sql` the harness names as `governance_sql`.

## Acceptance rules

1. **Arm D records carry the layer snapshot:**
   - When the run set includes arm D (`Arm.DATABRICKS`), run setup in `src/pharma_eval/agent/cli.py` reads `layer_snapshot` from `snapshot.json` in the compiled layer folder. That folder is the parent of the `sql/` folder that holds `harness.governance_sql`.
   - Every arm D run record's `layer_snapshot` equals that value.
   - Records of every other arm keep `"none"`, because B3 has no snapshot for them.
   - The dry run is unchanged.
2. **A missing or bad snapshot stops the run before any run starts:**
   - When arm D is in the run set and `snapshot.json` is missing or unreadable, or has no string `layer_snapshot` starting with `sha256:`, setup raises `ConfigError`. The message names the path and what was wrong, in one line, and quotes no file content.
   - A run set without arm D does not read the file.

Give each rule one test. Put rule 2's cases (missing, not JSON, no key, wrong prefix) in one table test. Test the reader and the record directly with a tmp folder. Do not call the live setup path.

## Paths

```paths
src/pharma_eval/agent/runner.py
src/pharma_eval/agent/cli.py
```

Tests go in an existing `tests/pharma_eval/` file that already builds a `Runner`, such as `test_loop_runner.py`. Docs: the `Runner` docstring or field comment, if it says what a record holds. No other doc changes.

## Checks

- Run only the test files you touch, by file, for example `timeout 300 uv run pytest tests/pharma_eval/test_loop_runner.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. It runs the import contracts too.
- Push `op/b3-layer-snapshot`, then run `uv run python scripts/b2/ci_wait.py op/b3-layer-snapshot <full tip SHA> --worktree <your worktree> < /dev/null` in the background. CI must be fully green.

size estimate: 70 changed lines.

## Rulings already made

- Read the file with a small Pydantic model (`extra="ignore"`), not a hand-written parser. Do not import from `pharma_semantic`: the `scoring-arm-neutral` import contract counts indirect imports through `pharma_eval.agent`, and a new one fails it.
- Find the folder from `harness.governance_sql`. Add no new harness field, constant path, option or flag.
- The backlog named `agent/manifest.py`, but the manifest holds no snapshot, so this branch does not touch it.
- No Neo4j snapshot, and no restart check that compares the snapshot of earlier records. Both go to the lead's "Later" list.
- No new dependency. `RunRecord` keeps its fields.
- **Line budget:** package `eval` is over its pinned line budgets, so the fast check's ratchet fails any net growth. The branch adds no net source lines and no net test lines in `eval`. It pays for its lines with cuts in `runner.py`, `cli.py` and the test files you touch that keep behavior and output text the same. Good cuts merge duplicated lines, drop dead code, or fold a case into an existing table. Do not pack unrelated constants onto one line just to save lines. List each cut in your report, with its file and what it was. If you cannot reach CLEAN without changing behavior, stop and report.
- Do not `git merge b3` unless the lead asks. If the lead asks, its message names the `ci_wait.py` option to use.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits while B2 runs

- **Offline only:** no live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets.
- **Secrets:** never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** no Docker tests, because the full suite runs in CI. Keep the load light: run only your own tests, by file or node id.
- **B2:** never write to, commit in, or run git or tmux against the B2 tree, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files or answer keys.
- **Data:** never write under `data/`.
- **Git:** never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-layer-snapshot`.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** the guard refuses a bare `eval` path argument, so use `eval/config` or a full path. A denied command is a finding: report it and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
