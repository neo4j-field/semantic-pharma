# Brief: r4-dbx-only

Branch `op/b3-r4-dbx-only`. Track: phase R4 of `docs/b3/b3-improved.md`, the item "The Databricks layer redeploys to the bench catalog only" [N2]. The driver wrote this brief on 2026-12-07. Read `docs/b3/briefs/redesign-common.md` first. Its rules bind this brief.

## Goal

`uv run python scripts/live/deploy_layers.py --databricks-only` redeploys D's compiled layer to the bench catalogs, and every role can read what D's tools read afterwards. It never touches a Genie space and never runs the key check. The user's guard patch for R4 opens exactly this command to the lead, so the flag name and its lack of other arguments are fixed. The script is built and tested offline only. Its live run waits for the user's go.

## Driver rulings this brief applies

- **No key check:** The pool's keys were checked in B3-3 against the data whose manifest hash `contracts/tables.json` pins. Rule 7 makes each R4 script refuse any other data, so the key check would add nothing. It also reads the sealed folder and costs warehouse time. So `--databricks-only` skips it.
- **No Genie:** Arm G gets a fresh space from its own script, `fresh_genie.py`, in a separate branch. D no longer uses Genie. So this path never reads, updates or names a Genie space, and its space id never reaches the output.
- **Grants run here:** D's R2 work added reference tables and `tools` functions. A redeploy without grants could leave a role unable to read them, which R5's P1 equality would only find live. So the grants for D's objects run as the last step of this path.

## Acceptance rules

1. **The flag:** `--databricks-only` runs the build phase, the metadata phase and the domains, in that order, with the same absolute input paths as the no-argument path. It never runs the Genie section and never runs the key check. Passing it with `--key-check-only` exits 2 before any call.
2. **Refusals before any write:** After `guard.require_ready()`, the path refuses the shared warehouse `1ad956697a680c71` as the configured warehouse. It also refuses unless `PHARMA_ENV_FILE` names the same file the harness loads, `launch.LIVE_ENV_FILE`, and refuses the default catalog names in `DEFAULT_NAMES`. The deploy and arm D then read one env file, so their catalogs match by construction. Both refusals exit nonzero before the first deploy call. Name the catalog rule in the docstring.
3. **Grants:** After the three deploy calls, the path runs only the semantic-catalog statements of `grants_pharma.sql`, rendered through `pharma_infra.databricks.grants`, plus the Genie ref-table grants `run()` makes today, for each role group in `principals.yaml`. It adds no direct `SELECT` on any other ref table. D reaches the ref and store tables only through owner-rights `tools` functions, so `EXECUTE` on the `tools` schema is enough. Do not add another grant path or SQL file. Change no Genie space permission. An offline test checks that every `tools` function D's handlers call is covered by the `EXECUTE` grant, and that every table D's compiled layer reads is reached through a `tools` function or a metric view. A new object without a grant then fails CI.
4. **Output:** One line per step. No SQL text, key, question text or Genie space id. A failed call exits nonzero before any later call or the grants.
5. **The no-argument path is unchanged:** Its existing tests pass as they are.
6. **Tests first, with fakes:** Tests cover the call order, that the Genie section and the key check never run, both refusals happening before any call, the flag clash and the grant coverage. Show each of these mutants fails a test, then revert it:
   - the Genie selection added back to the `--databricks-only` calls;
   - the shared-warehouse refusal removed;
   - the grant step removed;
   - one reference table dropped from the grant set.
   - `require_data()` skipping one file's hash;
   - a grant on one data-catalog table.
7. **The data tie [seq M1]:** `data/` is git-ignored, so git cannot show it changed. Add one helper, `guard.require_data()`, that refuses unless each table and knowledge file under `data/` hashes to its entry in `data/manifest.json`, the hashes combine to the manifest's `manifest_hash`, and that equals the `manifest_hash` committed in `contracts/tables.json`. Reuse the hash functions in `pharma_data.writer`. Do not write another hash. `--databricks-only` and `reset_aura.py` call it right after `guard.require_ready()`, before any call. `fresh_genie.py` calls it in its own branch. A refusal names the first file that differs, never a value.
8. **Grants stay in the semantic catalog [seq M3]:** Every grant this path adds names an object in the semantic catalog only, never the data catalog or the foreign catalog. Every arm's direct rights on those are the reference under contract 3.8. An offline test checks this.
9. **No tracked file [seq S1]:** The path writes no tracked file, so the next R4 step's clean-inputs check still passes. A test checks it on the fakes.

Rules 7 to 9 were added after seq's review of 2026-12-07. Rules 2 and 3 were narrowed by the driver's ruling on the builder's questions the same day. Option (c) sets the catalog check. No ref table gains direct read, because all arms share the role principals. Output capture on this path only is accepted for rule 4.

## Paths

```paths
scripts/live/deploy_layers.py
tests/scripts/test_live_deploy.py
scripts/live/guard.py
scripts/live/reset_aura.py
tests/scripts/test_live_aura.py
src/pharma_infra/databricks/grants.py
infra/databricks/sql/grants_pharma.sql
tests/pharma_infra/test_dbx_grants.py
scripts/b2/fast_checks.py
tests/scripts/test_b2_fast_checks.py
```

The two kit files were added by the driver's ruling of 2026-12-07 on the test ratio. The ratio counted gross added lines, so the +75 -75 refold of an existing test file, done to keep the infra test budget flat, counted as 75 new test lines. The ratio now counts test lines net per file, floored at zero, and keeps counting source lines gross. Source stays gross after seq's S1: net source would let a source rewrite count 0 and skip the ratio.

## Stop line

Stop and report if the diff passes 400 changed lines.

## Note for the driver

The user's R4 patch `b3-approval-r4-dbx.patch` opens `deploy_layers.py --databricks-only`, with no other argument, when `contracts`, `semantic`, `src` and `scripts/live` are as committed, after the rebuild for seq's M1. `data/` is git-ignored, so rule 7 ties it in the script. If this branch changes the flag name, the patch must be rebuilt.
