# Brief: dbx-default-names

Branch `op/b3-dbx-default-names`. Track: phase R4 of `docs/b3/b3-improved.md`. The driver wrote this brief on 2026-12-07, after R4 step 1 refused before any call. Read `docs/b3/briefs/redesign-common.md` first. Its rules bind this brief.

## Goal

`scripts/live/deploy_layers.py --databricks-only` no longer refuses the default catalog names. The live env file names no catalog, so the bench catalogs are the defaults that arm D reads, and the pinned snapshot 571d233f was built with them. The rule in `r4-dbx-only` rule 2 could never pass. User ruling, 2026-12-07: drop that refusal from this path only.

## Acceptance rules

1. Remove only the default-name refusal and fix the two docstrings. Keep `require_ready`, `require_data`, the `PHARMA_ENV_FILE` tie and the shared-warehouse refusal before any call.
2. seq's conditions: `deploy_argv`, `DEPLOY_SELECTIONS`, the input paths, the grants and the step order stay byte-unchanged. The semantic-catalog-only grant test (M3) passes on the tip, and its data-catalog-grant mutant fails it.
3. Mutants: the env-file tie removed and the shared-warehouse refusal removed each fail a test.

## Paths

```paths
scripts/live/deploy_layers.py
tests/scripts/test_live_deploy.py
```

## Stop line

Stop and report if the diff passes 120 changed lines.
