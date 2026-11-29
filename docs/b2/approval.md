# B2 approval record

**Status:** APPROVED

The operator approves this record once, by changing the status line to `**Status:** APPROVED` and committing it. The launch script's `setup` refuses to start until the line reads that way and every hash below matches. The text of each item comes from section 11 of `docs/plans/fix-benchmarking.md`.

## Money

The runner enforces each cap.

| Phase | Cap |
|---|---|
| B1 re-score | $100 |
| Dev pilot | $15 |
| P0 | $25 |
| B2.a | $60 |
| B2.b | $60 |
| Second model | $20 |
| Reserve for one pilot rerun, one P0 rerun or one resume | $50 |
| Total | $330 |

A pilot rerun after a ceiling or a floor uses the reserve. Once the reserve is used, a P0 rerun or a resume waits for the operator's go in `blocked.md`.

## Live actions

These are the only approved live actions:

- Regenerate the data.
- Reload both warehouses.
- Run the federation check on the benchmark warehouse.
- Build and deploy both layers.
- Redeploy Genie.
- Reset Aura.
- Grant the existing benchmark principals the reads on the `supply_demo` foreign catalog that the role policy allows, where B1's grants do not already cover them.
- Start or stop the benchmark warehouse.

Each one runs only through its fixed script in `scripts/live/`, from the lead's clean worktree on `b2`, and only after B1 is done.

## Never

- Aura is never paused.
- Warehouse `1ad956697a680c71` is never touched.
- No teardown, no grant to a new principal and no resource delete. A resource is a cloud resource, such as a warehouse, workspace, catalog, capacity, principal or Aura instance.
- Replacing tables in the benchmark schemas, the Aura reset and the Genie redeploy are approved live actions, not deletes.

## Dependencies

No dependency beyond the library plan in `langgraph.md`. DuckDB and sqlglot are already present.

## Git

The lead commits on `b2` and on work branches. It pushes `b2` and work branches to `origin` so CI runs. The operator merges and pushes `main`.

## GPT co-author

Codex writes half the questions and keys the other half. This sends the business spec, the data dictionary, sample data and the holdout text to OpenAI on the operator's ChatGPT login. Codex spend is billed to that login and sits outside the $236 cap.

| Item | Value |
|---|---|
| Runner | `scripts/b2/codex-run.sh`, the lead's only way to run Codex |
| Model | `gpt-6-sol`, reasoning effort `high` |
| Authoring runs | 1, timeout 7200 s |
| Revision runs | 4, timeout 3600 s each |
| Keying runs | 2, timeout 3600 s each |
| Rekey runs | 3, timeout 3600 s each |
| Attempts per run | 2; a third attempt is refused |

The script pins no Codex version, and each event log starts with the version that ran. A run succeeds only when the question validator passes on its outputs. A failed `codex login status` is the Codex login renewal hard limit. It uses no attempt and never starts the Claude fallback. The script writes a line to the watcher log, and the lead copies it into `blocked.md`. Known limit: `codex login status` reads only the local login, so a token revoked mid-run passes the recheck and the failure then uses an attempt.

## Lead

The lead runs Claude `opus` at effort `high`, in `dontAsk` mode with project settings only. The launch script starts `claude` directly, with no ug, through `/usr/bin/env -u VIRTUAL_ENV -u PHARMA_ENV_FILE`, so no subagent's `uv run` sees the lead's `.venv` and no inherited `PHARMA_ENV_FILE` reaches the lead. The lead uses the operator's own Claude login. Codex runs directly, with no ug. Live checks read three settings from `/Users/ryanknight/projects/neo4j-field/semantic-pharma-b2-scratch/b2-live.env`: the two benchmark IDs `DATABRICKS_WAREHOUSE_ID` and `PHARMA_GENIE_SPACE_ID`, and `DATABRICKS_CONFIG_PROFILE`. The launch names that file in `PHARMA_ENV_FILE` when it exists. The user writes that file outside git, and no agent reads it.

## Managed settings file

Claude loads the OS-managed file `/Library/Application Support/ClaudeCode/managed-settings.json` in every session, whatever `--setting-sources` says. The launch script does not check it. Nothing pins the claude version, so `start` and every resume add a line with `claude --version` to `runs-local/b2/launch.log`.

## Line budgets

The fast-check script holds these per-package budgets in Python lines. A package fails when its count rises and ends over its budget. The semantic test budget only warns. The budgets add up to 20,000 source lines and 14,000 test lines. The scripts package has no source or test budget. A branch that adds source lines may add at most 1.2 test lines per source line.

| Package | Source budget | Test budget |
|---|---|---|
| infra | 7,800 | 5,250 |
| semantic | 5,100 | 3,450 |
| eval | 3,400 | 2,300 |
| data | 2,200 | 1,500 |
| load | 1,200 | 800 |
| settings | 300 | 200 |
| scripts | none | none |
| root | none | 500 |

## Stop rules

The lead decides every block itself, logs the call on the board, and carries on. It stops a track and writes one entry in `docs/b2/blocked.md` only for these hard limits:

- Spend over a cap.
- A new dependency not on the approved list.
- A live action not on the approved list.
- Warehouse 1ad956697a680c71.
- Secrets.
- Sealed eval questions.
- A deploy not on the approved list, or any teardown.
- Codex login renewal.
- Editing pinned files.

Everything else, such as a scope fix, a ceiling or a floor in the pilot, a failed P0, section or live step, or a review still open after 2 fix rounds, the lead decides and logs on the board. After a config fix it may retry a failed live step once, within the cap. A stopped track does not stop the others.

## Bug fixes and memory

The approval counts as the discussion for every fix inside the approved plan. The lead decides a fix that changes scope itself and logs it on the board. The memory folder starts over.

## Seal

The holdout questions and keys must not enter git while the benchmark runs. The tag manifest pins the hash of the holdout questions and keys subfolder only, so Codex state and logs in the sealed area never change it.

## Pinned files

Each line is `<sha256>  <path>`, with the path relative to the B2 worktree. Only `.claude/`, `.github/`, `CLAUDE.md`, `scripts/b2/codex-run.sh` and `scripts/live/guard.py` are pinned. This file is not in its own table, but the guard and settings treat it as pinned too. The guard blocks Bash writes to these files, and the settings deny the edit tool on them. The other kit scripts under `scripts/b2/`, the kit tests `tests/scripts/test_b2_*.py` and the other live scripts are not pinned. They change only under review.

```
8174be36801ca6481e22a6bd09735b27a832fc46e5cc854d449689e37a1ad676  CLAUDE.md
be1632018749e2b1aa19f02831e472a709940698765481e01ef47ad974811477  .claude/settings.json
cc4f6cede7ca5ca61ac061ed6a8223509f25d70061e94b9e9077bf7758570acb  .claude/hooks/guard_bash.py
0e423f8b54634c14b2819eb78bd2a33c349afe12d4445797c38b479400fdb1ab  .claude/hooks/guard_rules.py
8c85433614c00b72d3effcd5d6e511657752e6f4cf3ffbd2395a8863cac7166a  .claude/hooks/make_worktree.py
cf8f04e437b5869699731606773bcf738072c92515aae4ec8f93a1ed326eb793  .claude/hooks/notify.py
e0a69837022f65e00f1580dd877789e81f6151df7476596d942446896b2eb97e  .claude/agents/builder.md
2151e5101ffa0b2d4d86bb8de84758966947e4661ae7fa41524b55f6a8899305  .claude/agents/key-checker.md
fbb7bc841bdd990c04a1c75819c071bcef4578036397a088622c91a406299c10  .claude/agents/question-author.md
cb0c4d0a3071e607190d863daba92ff20ffc7b3962a4333f183a6252cbe33a0b  .claude/agents/reviewer.md
2177153ccd73f1f78274186727e31ae90818c9a135ec1a4917a4bc63f408acdc  .claude/personas/lead.md
214e1220ec6f3122722adbf7b746917a850f9b1beb745f629a54a0755872eb2f  .claude/skills/no-emdash/SKILL.md
32fa5c5f59d67e872b054223781b2c65873a7823059835ebb75dd8d3efe9d062  .claude/skills/python-focus/SKILL.md
445d94321082ae0772f84b8676262dbce2299d216c74ed79af5d2ed01d2551f1  .github/workflows/b2.yml
c1517b945d497fd4eb327c9b969ea4efb3c2254a2ef2fb9a3b4cb2421f92a2be  .github/workflows/ci.yml
2b8f5e9867e4644bd6197693f0ae8374bd1b36cd452304a1413bdcba1b6e89b9  scripts/b2/codex-run.sh
f3b6eaf83ae898916fe451053df6f51e79ce17506ce7885da381cb7d575ef078  scripts/live/guard.py
```
