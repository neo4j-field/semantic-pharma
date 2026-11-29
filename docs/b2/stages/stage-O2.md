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

## Suggestions for the builder workflow

These are for the operator to weigh with the kit fixes. Each one changes a setup file pinned in `docs/b2/approval.md`, a fixed script or an agent file. The lead makes none of them.

1. **Print the line counts in the fast check.** Builders learned they were over budget, or over the test ratio, only when the check failed. `r-input-manifest` took three fast check runs and a scope cut. The fast check could print each touched package's source and test counts, plus the net change against `b2`. The board's totals line would then have real numbers.
2. **Say "net zero" in the brief, with the deletions named.** The eval, semantic and data packages are far over budget. A brief for one of those packages could name the dead code the builder should delete. Its paths block would then cover that code from the start. `r-input-manifest` needed its paths widened mid-branch.
3. **Let the fast check wait for a slot.** Exit 3 sends the builder back to retry with no backoff, and a merge wave fills both slots. A built-in wait with a deadline would save tool calls, and so would a third slot.
4. **Stop builders merging `b2` while they wait.** `q-check-facts` merged `b2` four times while it waited on CI. Each merge costs a CI run and a clean-merge check. A builder could merge `b2` only when the lead asks, at step 7.
5. **Script the return check and the clean-merge check.** The lead runs the step 4 checks by hand for each merge commit back to R. A fixed `scripts/b2/` script could print pass or fail for each rule. It would also remove a source of lead mistakes.
6. **List the allowed command shapes in the builder agent file.** Builders lost many tool calls to denied commands: pipes, `; echo` chains, `git grep -A`, `python -c`, shell variables, `cd .venv`, `ps -axo` and subshells. A short list of the shapes that run would stop most of them. The deny rule could also allow `git grep -A` and `-B`, which are read only.
7. **Fix the builder environment.** The WorktreeCreate hook could link `data/manifest.json` into each worktree, so the validator checks table membership against the real manifest. The launch env could unset `VIRTUAL_ENV` for subagents, which would stop the warning on every fast check.
8. **Make the test-first rule checkable.** `q-check-facts` wrote its tests after the code. The builder report could give the SHA of the failing-test commit, and the reviewer could check that it comes before the code commit.
9. **Let a reviewer pass a one-line fix.** `q-business-spec` used a whole fix round, with a fresh reviewer, on a hyphen in one pattern. A reviewer could mark a finding "nit, fix before merge". The lead would then check only that diff, and no round would be spent.
10. **Give the lead the read-only commands it needs.** The lead rules say to check stalls with `ps -o ... -p <pid>`, and that command is denied. `git ls-remote origin <ref>` is also denied, so the lead cannot confirm a builder's push. Allowing both read-only commands would let the lead follow its own rules.
11. **Ask for a size estimate in the builder report.** `q-check-facts` came in at 301 lines against about 180. A builder that sees it will pass 1.5 times the brief's estimate could report back before it finishes. The lead could then cut scope early.

## Next stage plan

1. Read the operator's rulings and kit fixes, then the board, the audit log and `blocked.md`.
2. Return checks, then reviews: `q-business-spec` round 2, `q-check-facts` round 0, `r-input-manifest` round 0.
3. After `q-business-spec` merges: write `docs/b2/author-examples.md`, then rebuild the author view.
4. After `q-check-facts`: brief `q-check-mix`, then `q-check-rerun`.
5. `l-certified-sql` merged: add the certified names to O-5 in `docs/b2/design.md`, then brief the metadata-only graph branch.
6. Track S: brief the extractor, the route score and the B1 answer schemas. Track X: the next B-10 rows. Track R: `pharma-bench` after BLK-3, with the manifest-writing command on top of `write_manifest`.
7. Fix the stale run, schedule and layer-snapshot docs after `r-input-manifest` merges.
8. Authoring starts after the spec, the validator through `q-check-mix`, the data run (done) and the author examples. Record the commit and data hash first.
