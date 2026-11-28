# Brief: x-live-deploy

**Track:** X, the live script bodies step C-3 needs, part 3. **Branch:** `wp/x-live-deploy`. **Written:** 2026-11-28T16:27:03Z by the lead.

## Goal

Write the body of the approved live script `scripts/live/deploy_layers.py`, the action "Build and deploy both layers". Today it is a stub that refuses to run. The lead runs it from its own worktree at step C-3, after `reload_warehouses.py`, and again at C-7. It does two things in order:

1. **Deploy:** It runs the whole Databricks deploy, all three phases (build, metadata and knowledge), from the plan built in memory from `data/manifest.json` and `data/`. A Databricks reload drops the metadata, so the metadata phase must run again after every reload. The Neo4j layer is not loaded here, because `reset_aura.py` loads it.
2. **Live key check:** Design section 7.1. For every question that is not dropped, it runs each reference query with `key_source: sql` on Databricks, through the foreign catalog, and compares the result with the fact's DuckDB key at the fact's tolerance. A Fabric-only question's queries also run natively on Fabric in T-SQL.

Read these first:

- `docs/b2/design.md` section 7.1 and slot O-3, the 30-second budget.
- `scripts/live/federation_check.py`, for the guard, the settings and the shared warehouse refusals.
- `scripts/b2/check_questions.py`: `Question`, `Fact`, `load`, `AUTHOR_HALVES`, `parse_sql`, `fact_value`, `matches` and `passes`.
- `src/pharma_infra/core/sql.py`: `databricks_sql` and `fabric_sql`, which give a `SqlEngine` with typed rows.
- `src/pharma_semantic/databricks/cli.py`: the `deploy` command with `--manifest`.

## Acceptance rules

1. **Guard first:** The script calls `guard.require_ready()` before it loads a setting, opens a connection or reads a question. When the guard refuses, nothing runs.
2. **Shared warehouse:** It refuses, before any write, when the configured warehouse id or the Genie space's warehouse is `SHARED_WAREHOUSE_ID`. Follow `federation_check.py`.
3. **Fixed deploy:** The script takes no argument, option or flag. It calls `pharma_semantic.databricks.cli.main` with `deploy --manifest <root>/data/manifest.json --data <root>/data`, and passes every path the CLI defaults to a relative value, such as `--knowledge` and `--dev-questions`, as an absolute path under `guard.ROOT`. It keeps the CLI's other defaults. A failed deploy exits nonzero before the key check starts.
4. **Questions read:** The key check reads `questions/*.yaml` under each of `AUTHOR_HALVES` in the two sealed folders `<sealed>/question-author/` and `<sealed>/codex/`, where `<sealed>` is `guard.ROOT.parent / f"{guard.ROOT.name}-sealed"`. It loads each one with `check_questions.load` and `QUESTION`, and skips a question that is `dropped`. A half folder that does not exist is passed over.
5. **Transpile and run:** Each fact with `key_source: sql` has its query transpiled from `duckdb` with `sqlglot`. On Databricks the `supply_demo` catalog maps to `ctx.resources.foreign_catalog` and `pharma_demo` to the data catalog the resources name. On Fabric the catalog part is dropped, so the name is `dbo.<table>` in the Lakehouse database. Facts with `key_source: spec` or `policy` are skipped and counted.
6. **Pass rule:** A fact passes when the shape rule of `fact_value` and `matches` give its key. Split the shape rule out of `fact_value` so the DuckDB path and the live path share it, and keep the DuckDB results the same. A question passes when every fact on every platform it runs on passes.
7. **Slow:** A query that takes more than 30 seconds of wall time marks its question `slow`, and that question is not compared. A query that raises marks its question `fail`.
8. **Output holds no question content:** Each question prints one line, `<id> pass`, `<id> fail` or `<id> slow`, with the count of skipped facts. No printed line, log line or results file holds SQL, a key, a result value, question text or a fact prompt. The script writes one results JSON and one log in the scratch folder `live-keycheck/`, with ids, statuses, platforms and seconds only. The last line printed is the results file path.
9. **Exit:** It exits 0 when no question fails, even when some are slow. It exits 1 when one fails or a refusal hits.

## Paths

```paths
scripts/live/deploy_layers.py
scripts/b2/check_questions.py
```

Matching tests go in one new file, `tests/scripts/test_live_deploy.py`, plus the existing `tests/scripts/test_check_questions.py` for the split in rule 6. Do not use the `test_b2_` prefix.

## Docs to update

Only the script's own docstring. Keep the stub's first line.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 600 uv run pytest tests/scripts/test_live_deploy.py tests/scripts/test_check_questions.py < /dev/null`.
- Push `wp/x-live-deploy` and run `uv run python scripts/b2/ci_wait.py wp/x-live-deploy <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.
- Do not run a live script yourself. The guard hook allows them only from the lead's worktree, and the lead runs them after the merge.

size estimate: 480 changed lines

**Size ruling, 16:42:38Z:** The first build came to +464 -12 with the fast check CLEAN and the tests inside the 1.2 ratio. The 300 estimate was the lead's, and it was low for two halves plus the shared shape rule, so it rises to 480.

## Tests

Tests use synthetic question files in a temporary folder, with made-up ids, SQL and keys. Never read the sealed area. Patch the guard, the settings, the deploy call and both engines. No test makes a live call, recorded or not.

- Rules 1 to 3 are one table-driven test: the guard refuses, the warehouse is shared, the space's warehouse is shared, and the deploy fails. In each case the key check does not start. On a pass, check the deploy argv paths are absolute under the root.
- Rules 4 to 9 are one table-driven test over a fake engine: a pass, a value outside tolerance, a raised error, a slow query, a spec fact, a dropped question and a Fabric-only question that runs on both platforms. Check the printed lines, the exit code, the catalog names in the SQL each engine received, and that no line or results file holds a key or SQL from the fixtures.
- Extend one existing `fact_value` test for the split in rule 6.

The pinned test ratio check runs once a branch adds a source line, at a cap of 1.2 test lines per source line, so keep the tests lean.

## Rulings already made

- **Live key check inside the deploy:** The live key check is part of the approved action "Build and deploy both layers", by the lead's C-3 ruling at 16:15Z, so it is not a new live action.
- **Reads only in the check:** The key check runs read-only SELECTs. It writes nothing on Databricks or Fabric.
- **Sealed area:** The script reads the sealed folders only when the lead runs it. A builder or reviewer never opens them. Name the paths in code and nothing more.
- **No retry and no cancel logic:** Time each query with a monotonic clock. A query over 30 seconds is slow after it returns. Add no timeout layer of your own.
- **Bodies are not pinned:** When the lead merges this branch, it records the body's sha256 in the audit log. A later change to a merged body is a `blocked.md` entry.
- **No new settings or dependencies:** Use only the settings and clients the reused code already reads.
- **Never:** No call pauses Aura, touches warehouse `1ad956697a680c71`, deletes a resource or grants to a new principal.

## Key requirements

### Keep the plan current

- Only the lead edits the plan. It holds the status of every phase.
- The lead updates the plan when a phase starts, when a checklist item is done, when a track stops and when a phase ends. Each update carries the time from `date -u`.
- Adding or removing work changes the scope. The lead decides it and logs the call on the board. A builder reports such a need to the lead in its report.
- The lead does not start the next phase until the plan shows the current one Complete or Blocked.

### Keep the implementation simple and in scope

- The proposal's section 6 list and section 9 steps are the whole scope. An idea outside them goes in your report as a follow-up, and the lead puts it under "Later" in the audit log.
- Write the least code that meets the acceptance rules above. A maintained library or stock tool beats hand-written code.
- Each acceptance rule gets one test. Edge cases of one rule go in one table-driven test.
- Add no option, flag, setting, abstraction or process that the plan does not name.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 600 uv run pytest tests/scripts/test_live_deploy.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
