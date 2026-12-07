# Brief: r4-dbx-only

Branch `op/b3-r4-dbx-only`. Track: phase R4 of `docs/b3/b3-improved.md`, the item "The Databricks layer redeploys to the bench catalog only" [N2]. The driver wrote this brief on 2026-12-07. Read `docs/b3/briefs/redesign-common.md` first. Its rules bind this brief.

## Goal

`uv run python scripts/live/deploy_layers.py --databricks-only` redeploys D's compiled layer to the bench catalogs, and every role can read what D's tools read afterwards. It never touches a Genie space and never runs the key check. The user's guard patch for R4 opens exactly this command to the lead, so the flag name and its lack of other arguments are fixed. The script is built and tested offline only. Its live run waits for the user's go.

## Driver rulings this brief applies

- **No key check:** `data/` is unchanged since `b2-start`, and the pool's keys were checked in B3-3 against the same data. The key check also reads the sealed folder and costs warehouse time. So `--databricks-only` skips it.
- **No Genie:** Arm G gets a fresh space from its own script, `fresh_genie.py`, in a separate branch. D no longer uses Genie. So this path never reads, updates or names a Genie space, and its space id never reaches the output.
- **Grants run here:** D's R2 work added reference tables and `tools` functions. A redeploy without grants could leave a role unable to read them, which R5's P1 equality would only find live. So the grants for D's objects run as the last step of this path.

## Acceptance rules

1. **The flag:** `--databricks-only` runs the build phase, the metadata phase and the domains, in that order, with the same absolute input paths as the no-argument path. It never runs the Genie section and never runs the key check. Passing it with `--key-check-only` exits 2 before any call.
2. **Refusals before any write:** After `guard.require_ready()`, the path refuses the shared warehouse `1ad956697a680c71` as the configured warehouse. It also refuses when the catalogs it would deploy to differ from the catalogs the harness reads for arm D at run time. Both refusals exit nonzero before the first deploy call. Name the catalog rule in the docstring.
3. **Grants:** After the three deploy calls, each role group in `principals.yaml` holds read on every reference table and `EXECUTE` on every `tools` function that D's handlers use. Use the existing grant code in `pharma_infra.databricks.grants` or its SQL files. Do not add another grant path. Change no Genie permission. An offline test checks that the grant set covers every reference table and `tools` function in D's compiled layer, so a new object without a grant fails CI.
4. **Output:** One line per step. No SQL text, key, question text or Genie space id. A failed call exits nonzero before any later call or the grants.
5. **The no-argument path is unchanged:** Its existing tests pass as they are.
6. **Tests first, with fakes:** Tests cover the call order, that the Genie section and the key check never run, both refusals happening before any call, the flag clash and the grant coverage. Show each of these mutants fails a test, then revert it:
   - the Genie selection added back to the `--databricks-only` calls;
   - the shared-warehouse refusal removed;
   - the grant step removed;
   - one reference table dropped from the grant set.

## Paths

```paths
scripts/live/deploy_layers.py
tests/scripts/test_live_deploy.py
src/pharma_infra/databricks/grants.py
infra/databricks/sql/grants_pharma.sql
tests/pharma_infra/test_dbx_grants.py
```

## Stop line

Stop and report if the diff passes 300 changed lines.

## Note for the driver

The user's R4 patch `b3-approval-r4-dbx.patch` opens `deploy_layers.py --databricks-only`, with no other argument, when `data`, `semantic`, `src` and `scripts/live` are as committed. If this branch changes the flag name, the patch must be rebuilt.
