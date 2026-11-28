# Stage O5

**Written:** 2026-11-28T19:52:21Z by the lead. **Started:** 2026-11-28T14:55:38Z, right after the stage O4 checkpoint. **Ends:** a checkpoint at about 5 hours. Work goes on into stage O6 with no stop.

## Merged

Each branch merged into `b2` from a reviewed tip with a green CI run on the merged tip. The audit log gives every reviewed tip, merged tip and CI run.

| Branch | Track | What |
|---|---|---|
| `r-report-layer` | R | B-9 report part 3d, tables 7, 22 and 23. |
| `d-stale-docs-3` | docs | The third stale docs pass. |
| `r-report-disclose` | R | B-9 report part 3e, tables 16 and 19, the [O-4] line and the policy disclosure. |
| `op/b2-leakscan` | kit | The operator's kit fix: allow rules, lead autonomy and hard limits. The operator merged it. |
| `x-neo4j-load` | X | The B-10 row "Neo4j model". |
| `l-knowledge-parity` | L | B-8 part 1, the item parity test with 25 open gap pairs. |
| `x-dbx-build-output` | X | The B-10 row "Databricks build output". |
| `x-live-ops` | X | C-3 live bodies, part 1: the reload and the Genie redeploy. |
| `l-gaps-arm-n` | L | B-8 part 2, the arm N semantic models gap. |
| `x-live-aura` | X | C-3 live bodies, part 2: the Aura reset. |
| `x-live-deploy` | X | C-3 live bodies, part 3: the deploy and the live key check. |
| `l-gaps-arm-d` | L | B-8 part 3, three one-sided gaps on arm D. |
| `l-gaps-sandbox-fakes`, `l-gaps-sandbox`, `l-gaps-sandbox-test` | L | B-8 part 4, the arm N sandbox gap, split three ways by path. |
| `x-fabric-op-poll` | X | Fabric operations poll by `x-ms-operation-id`, the fix for the first reload failure. |
| `l-gaps-both-n`, `l-gaps-both-n-test` | L | B-8 part 5 arm N: join paths and concept relationships in `get_context`. |
| `k-fence-certifi` | kit | The fence accepts the approved certifi add. |
| `x-aura-certifi` | X | Aura TLS trusts the certifi bundle, the fix for BLK-18. |
| `x-openssl-check` | X | The live Fabric steps refuse unless Homebrew libssl is OpenSSL 3. |
| `x-page-owner-env`, `x-page-owner-env-test` | X | The deploy reads `PAGE_OWNER_ID` from `PHARMA_PAGE_OWNER_ID`, the fix for BLK-21. |
| `l-gaps-both-d` | L | B-8 part 5 arm D: join paths and concept relationships in the Genie text. No one-sided gap is left. |

**Line budgets:** No merged branch raised the eval or semantic source counts.

**Live steps:**
- **C-1:** The B1 re-score is done. The operator ran the four `pharma-score` steps, and the lead ran none. The agreement table is `docs/b2/c1-rescore.md`.
- **C-3 reload:** It passed on its third run, after `x-fabric-op-poll` and the operator's OpenSSL fix.
- **C-3 Aura reset:** It passed on its second attempt, after `x-aura-certifi`.
- **C-3 deploy:** It refused once on a missing page owner, BLK-21. Its first real run failed at the knowledge pages, BLK-23. The second and last attempt runs after `x-deploy-no-pages` merges.
- **Leak scan:** It ran once with no leak.

**B-4:** All 48 keys agree inside the Codex window, so the scored set is the whole set.

**Stage mypy:** The checkpoint push b2 061b978 was red only on Stage mypy, in CI run 46183443722, with 21 errors in 4 test files. `x-deploy-no-pages` carried the fix and merged with full mypy `Success: no issues found in 362 source files`. This line's push runs full mypy again.

## In flight

| Branch | State |
|---|---|
| none | `x-deploy-no-pages` merged after the checkpoint, so no branch is open. |

## Spend against caps

| Cap | Spent |
|---|---|
| Live benchmark phases | $0 of $236. No benchmark phase has run. |
| C-1 re-score | The operator ran it under the $100 cap with `--max-calls 180`. The lead has no cost figure for it. |
| Codex | Author 1 of 1, revise 1 of 4, key 1 of 2, rekey 0 of 3. The 2-hour Codex window closed at 17:32Z. |

## Open blocked entries

- **BLK-21:** The deploy refused with no source for `PAGE_OWNER_ID`. The fix merged, and the entry closes when the deploy passes.
- **BLK-23:** The deploy failed at the knowledge pages. The operator ruled option (b), and `x-deploy-no-pages` merged at 20:09:33Z. The entry closes when the deploy and its key check pass.

## Counts for the stage

These counts come from the builder and reviewer reports that the audit log records. They are lower bounds, because some reports gave no count.

| Count | Value |
|---|---|
| Fast check exit 3s | 0 reported. |
| Denied calls | At least 14, and none was retried in the same shape. The lead had 6, among them a `cp -R` of the C-1 input and a `jq` with file options. Builders had about 6. Reviewers had 2. In `l-gaps-both-d`, a reviewer used `git grep -l` after a denied `git ls-files` glob. |
| Fix rounds | 1. There were also 3 nit passes. |
| Builder `git merge b2` commits | At least 14, all asked for. |

The lead also made 3 message errors this stage. Each was a `ci_wait.py` call with a short SHA, which exits 2 and was rerun with the full SHA.

## Notes for the operator

- **Knowledge pages:** B2's live deploy runs B1's four calls and leaves the knowledge pages out. The pages code stays in the compile.
- **Untracked snapshot:** The Aura reset writes `semantic/neo4j/snapshot/` into the lead's tree, untracked and not ignored. The lead leaves it in place and does not commit it.
- **Splits:** The pinned 1.2 test ratio split `l-gaps-sandbox`, `l-gaps-both-n` and `x-page-owner-env` into source and test halves.

## Next stage plan (O6)

1. **x-deploy-no-pages:** Return check, review and merge. Record the new `deploy_layers.py` hash.
2. **C-3 deploy rerun:** Run it as the second and last attempt once `b2` is green. Close BLK-21 and BLK-23 when the deploy and its key check pass. A second failure is a stop.
3. **B-8 report item:** If `x-deploy-no-pages` finds knowledge that only the pages carry, move it into the Genie text or log a one-sided gap before C-8.
4. **l-gaps-both-d-test:** The test that each new Genie line matches arm N's `get_context`.
5. **C-4 dev pilot:** Write the brief from R2 and R17 once C-3 passes.
