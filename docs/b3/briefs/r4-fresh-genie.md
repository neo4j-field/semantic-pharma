# Brief: r4-fresh-genie

Branch `op/b3-r4-fresh-genie`. Track: phase R4 of `docs/b3/b3-improved.md`, the item "A fresh Genie space deploys" [seq M1, S3, N2]. The driver wrote this brief on 2026-12-07. Read `docs/b3/briefs/redesign-common.md` first. Its rules bind this brief.

## Goal

A new script, `scripts/live/fresh_genie.py`, run with no arguments, creates a new Genie space for arm G from the Genie space that lane D compiles. It never updates, trashes or deletes an existing space. B2's space stays as it is. The user's guard patch for R4 opens exactly `uv run python scripts/live/fresh_genie.py` to the lead, so the script takes no arguments. It is built and tested offline only. Its live run waits for the user's go, after the Databricks redeploy.

## Acceptance rules

1. **Refusals before any write:** The script calls `guard.require_ready()` first. It refuses the shared warehouse `1ad956697a680c71` as the configured warehouse. It refuses when a space with its title and parent path already exists, so a rerun can never update a space. Each refusal exits nonzero before any write.
2. **A distinct title:** The space's title differs from B2's Genie title. Keep it a constant in the script, derived from the existing names, and add no setting or env var.
3. **The content:** The space body comes from the same compile that `pharma-dbx deploy --section genie` uses. Before the create call, the script refuses a body that lists any function in D's `tools` schema, such as P1's store function [seq M1]. A test runs this check on the body compiled from the repo, so a later knowledge change that adds one fails CI.
4. **Create only:** The script creates the space with the SDK's create call. A test shows no update, trash or delete call is ever made, whatever the workspace already holds.
5. **The id:** The new space id replaces the `PHARMA_GENIE_SPACE_ID` value in the env file the live scripts read, written atomically. The id is never printed or logged, and goes in no tracked file. The run manifest reads it from the env at run time. The old id is not printed either.
6. **CAN_RUN only:** Each role group in `principals.yaml` gets `CAN_RUN` on the new space, through the existing helper in `pharma_infra.databricks.grants`. No role gets a higher level.
7. **The learning check [S3]:** After the grant, the script reads the space's permissions with the SDK permissions API, read only. It exits 1 if any role principal holds `CAN_EDIT` or `CAN_MANAGE`, directly or through a group. It prints principal names and levels only. This is seq's rule from task 4.6: only an author's actions can change a space.
8. **Output and failure:** One line per step, with no id, SQL or question text. A failure after the create prints that the space exists and that the env file holds its id, then exits nonzero. A rerun then refuses under rule 1.
9. **Tests first, with fakes:** Tests cover each rule above. Show each of these mutants fails a test, then revert it:
   - the `tools` function check removed;
   - the id printed;
   - `CAN_MANAGE` granted in place of `CAN_RUN`;
   - the same-title refusal removed.
10. **No other change:** `redeploy_genie.py` and `deploy_layers.py` stay unchanged.

## Paths

```paths
scripts/live/fresh_genie.py
tests/scripts/test_live_fresh_genie.py
src/pharma_infra/databricks/grants.py
tests/pharma_infra/test_dbx_grants.py
```

## Stop line

Stop and report if the diff passes 350 changed lines.

## Note for the driver

The user's R4 patch `b3-approval-r4-genie.patch` opens `fresh_genie.py` with no arguments when `data`, `semantic`, `src` and `scripts/live` are as committed. If this branch renames the script, the patch must be rebuilt. `r4-dbx-only` also lists `grants.py`. The driver merges `r4-dbx-only` first, and this branch takes `b3` before its merge.
