# Stage O2

**Written:** 2026-11-28T03:58Z by the lead. **Ends:** stopped at the operator's request, to apply pending kit fixes and send rulings on BLK-2, BLK-3 and BLK-4.

## Merged

Into `b2` from work branches, each with a reviewer's APPROVED and a green CI run on the merged tip:

| Merge | Branch | What |
|---|---|---|
| `c88b90c` | `x-sqlglot-guard-harness` | Phase 2: the sqlglot guard harness deleted. |
| `8edaa48` | `b2-design` | Phase 2: the final design doc. Phase 2 Complete. |
| `5862c9f` | `x-record-azure-fixtures` | Track X: the Azure fixture recorder deleted. Its two `.pre-commit-config.yaml` lines wait on BLK-2. |
| `dce811b` | `q-check-shapes` | Track Q: question validator part 1. |
| `aabde3b` | `l-one-sql-tool` | Track L: one SQL tool over both catalogs, the fence and the direct Fabric tool removed. |
| `3641423` | `r-plan-model` | Track R: B-9 part 1, the plan model, the seeded run order, resume, the cap and infra stops. |
| `032b3fa` | `s-compare` | Track S: B-7 part 1, the answer schema, the fact compare, the scores and the policy count. The replay grader is gone. |
| `c8e530f` | `q-regenerate-data` | Track Q: the live data regeneration body. Its sha256 is in the audit log. |
| `a8bf6de` | `l-certified-sql` | Track L: B-5 part 2, the certified queries as hand-written `.sql` files that arm D wraps. Reviewed tip 61c790e, merged tip 1c4b3dc (clean merge of b2 checked), CI run 46105212358 green. b2 CI on a8bf6de green, run 46105488749. |

Live step: `scripts/live/regenerate_data.py` ran once from the lead worktree, exit 0. The manifest hash is `f9650b5a…98f1`, unchanged, as expected before the one generator change.

## In flight

Every builder below finishes its current step and keeps its worktree for the next stage.

| Branch | Round | Tip | State at the stop |
|---|---|---|---|
| `wp/q-business-spec` | 2 | 65728c0 | The round 2 fix (7d9e4af, the cite pattern) plus a clean `b2` merge. Fast check CLEAN, CI run 46105211303 green. Needs the return check and a fresh round 2 reviewer, the last round. |
| `wp/q-check-facts` | 0 | 0121efb | Built, `b2` merged at c8e530f. Fast check CLEAN, CI run 46105238860 green. Needs the return check and a round 0 review. It is +301 source lines against an estimate of about 180. |
| `wp/r-input-manifest` | 0 | 99a6e6c | The fallback cut taken (11e1fa3: the `pharma-eval manifest` command and more dead code dropped), `b2` merged (85b87df), the manifest tests shortened (99a6e6c). Fast check CLEAN, CI run 46105341573 green. Eval source net 0, tests net -6, test ratio 1.18. Needs the return check and a round 0 review. Its base 81b08c7 is now behind b2 by code (a8bf6de), so it needs one `git merge b2` before it can merge. The reviewer checks the `plan.infra_stop` simplification, which the builder says changes no result, and each dead-code deletion. |
Worktrees kept: the three builder worktrees under `~/projects/neo4j-field/semantic-pharma-b2-wp/`. Every reviewer worktree from this stage is removed.

## Spend against caps

| Cap | Spent |
|---|---|
| Live phases | $0 of $236. The one live step, the data regeneration, is local and calls no paid service. |
| Codex | 0 of 10 runs. No author, revise, key or rekey run started. |

## Open blocked entries

- **BLK-2:** No session can edit `.pre-commit-config.yaml`. Two `mypy-scripts` lines still name a deleted script. CI is unaffected.
- **BLK-3:** The `pharma-bench` command needs two `pyproject.toml` lines that the fence refuses. Only the last Track R branch waits on it.
- **BLK-4:** Closed in this stage after the operator deleted the probe file. The operator is sending a further ruling.

## Notes for the operator

- **Fast check slots:** two slots served up to six builders. Exits 3 were frequent, and each code merge into `b2` sent every open branch back for a fast check. The slot count and the wait live in the pinned `scripts/b2/fast_checks.py`.
- **Line budgets:** the eval, semantic and data packages are far over their budgets, so every branch there must delete as much as it adds. `r-input-manifest` needed widened paths and a scope cut (audit log, 03:37:01Z).
- **Builder environment:** builder worktrees have no `data/manifest.json`, so validator rules checked table membership only against a test manifest. Every fast check warns that `VIRTUAL_ENV` points at the lead's `.venv`.
- **Denied lead commands this stage, not retried:** `ps -o ... -p <pids>` and `git ls-remote origin <ref>`.

## Next stage plan

1. Read the operator's rulings and kit fixes, then the board, the audit log and `blocked.md`.
2. Return checks, then reviews: `q-business-spec` round 2, `q-check-facts` round 0, `r-input-manifest` round 0.
3. After `q-business-spec` merges: write `docs/b2/author-examples.md`, then rebuild the author view.
4. After `q-check-facts`: brief `q-check-mix`, then `q-check-rerun`.
5. `l-certified-sql` merged: add the certified names to O-5 in `docs/b2/design.md`, then brief the metadata-only graph branch.
6. Track S: brief the extractor, the route score and the B1 answer schemas. Track X: the next B-10 rows. Track R: `pharma-bench` after BLK-3, with the manifest-writing command on top of `write_manifest`.
7. Fix the stale run, schedule and layer-snapshot docs after `r-input-manifest` merges.
8. Authoring starts after the spec, the validator through `q-check-mix`, the data run (done) and the author examples. Record the commit and data hash first.
