# Stage O4

**Written:** 2026-11-28T14:51Z by the lead. **Started:** 2026-11-28T10:14Z, right after the stage O3 checkpoint. **Ends:** a checkpoint at about 5 hours. Work goes on into stage O5 with no stop.

## Merged

Each branch merged into `b2` from a reviewed tip with a green CI run on the merged tip. The board's "Merged in O4" line gives every reviewed tip, merged tip and CI run.

| Branch | Track | What |
|---|---|---|
| `x-stage-mypy-o3` | X | The source half of the stage O3 mypy fix. |
| `x-stage-mypy-o3-tests` | X | The test half of the stage O3 mypy fix. |
| `d-scope-docs` | docs | The scope file's design and proposal edits, R2 to R18. It merged as is after round 2, with one nit under Later. |
| `d-stale-docs` | docs | The stale command lines in the docs, first pass. |
| `r-report-routes` | R | B-9 report part 3a, tables 4, 5, 6 and 9. |
| `x-dbx-governance` | X | The B-10 row "Databricks governance". It merged after round 2, with one nit under Later. |
| `d-stale-docs-2` | docs | The stale docs lines, second pass, with the governance lines. |
| `r-report-groups` | R | B-9 report part 3b, tables 10, 11, 20 and 21. |
| `r-report-failures` | R | B-9 report part 3c, tables 12, 13 and 14, with the `batch` and `failure` scores columns. It merged as is after round 2. Its two owed test rows are rule 8 of `r-report-layer`. |

**Line budgets:** No merged branch raised the eval or semantic counts.

**Live steps:** None ran in this stage.

## In flight

| Branch | State |
|---|---|
| `wp/r-report-layer` | B-9 report part 3d, tables 7, 22 and 23. It is in fix round 2, the last round, from tip fc2c88f. |
| `wp/x-neo4j-load` | The B-10 row "Neo4j model". Round 1 APPROVED it at 7ebaf10. Its merge waits on the Docker run (BLK-14). |
| `wp/l-knowledge-parity` | B-8 part 1. It is parked unpushed at b0fd3a9 on BLK-11, and its worktree is kept. |

## Spend against caps

| Cap | Spent |
|---|---|
| Live phases | $0 of $236. No benchmark phase has run. |
| Codex | Author 1 of 1 (attempt 1 of 2), revise 0 of 4, key 0 of 2, rekey 0 of 3. No Codex run started in this stage, because the GPT half waits on BLK-10. |

## Open blocked entries

- **BLK-9:** No allow rule runs the leak scan. It goes into the next kit fix before the tag.
- **BLK-10:** The Codex read check FLAGGED 2 files after authoring run 1. The GPT half, the generator change and both keying runs wait on it.
- **BLK-11:** The B-8 knowledge parity test does not fit the semantic test budget. Report table 24 waits on it too, because it reads `not_expressible.yaml`.
- **BLK-12:** No allow rule runs the scoring commands for the C-1 B1 re-score.
- **BLK-13:** The B-10 row "Databricks build output" needs a change to the merged C-2 script body. The `deploy_layers.py` body for C-3 waits on it.
- **BLK-14:** The Docker daemon is not running. The `x-neo4j-load` merge waits on it.

## Counts for the stage

These counts come from the builder and reviewer reports that the audit log records. They are lower bounds, because some reports gave no count.

| Count | Value |
|---|---|
| Fast check exit 3s | 0 reported. |
| Denied calls | At least 9, and none was retried another way. Builders had 6: two `git fetch origin b2` calls that a wrong lead message sent, one `cp` to the scratchpad, one `git ls-files` with an `eval` path, and two in `r-report-layer`, one of them a `grep` with the pattern `eval`. Reviewers had 2: a `grep` whose pattern held `\$236`, and a `git grep` with an `eval` pathspec. The lead had 1: `gh run rerun`. |
| Fix rounds | 10: `d-scope-docs` 2, `x-dbx-governance` 2, `x-neo4j-load` 1, `r-report-groups` 1, `r-report-failures` 2 and `r-report-layer` 2 so far. |
| Builder `git merge b2` commits | 6, all asked for: `d-scope-docs` 2, `x-stage-mypy-o3-tests` 1, `x-dbx-governance` 2 and `r-report-groups` 1. |

## Notes for the operator

- **The `eval` word:** The guard reads any `eval` in a command as the shell builtin. A `git grep`, `git ls-files` or `grep` that names the `eval/` folder or the word is denied. Three denials in this stage came from it.
- **Push before a b2 merge:** CI's scope fence diffs against `origin/b2`. A builder that merged an unpushed local b2 went red on the fence. The lead now pushes b2 before it asks a builder to merge b2.
- **Line budgets:** The eval package is still far over budget. Each report branch paid for its lines with safe compressions and test folds. `r-report-layer` needed its added-line limit raised to 480 for that.
- **`compute_usd`:** The runner always writes it empty, so cost per run is model cost only. The design 11.1 cost rule also counts warehouse compute. This is under Later.

## Next stage plan (O5)

1. **r-report-layer:** Return check, review and merge.
2. **Report parts left:** Tables 15 to 19 and the [O-4] feature list. The G6 and go rule checks go with the section code. Table 24 waits on BLK-11.
3. **Final docs pass:** The stale docs lines under Later, the report table lists and the `pharma-neo render` lines. The `pharma-neo render` lines go after `x-neo4j-load` merges.
4. **x-neo4j-load:** After BLK-14, the Docker run, an asked-for `git merge b2`, then the merge.
5. **Operator rulings:**
   - BLK-10 unblocks the GPT half, the generator change, the trap rerun and both keying runs.
   - BLK-11 unblocks B-8 and table 24.
   - BLK-12 unblocks C-1.
   - BLK-13 unblocks the Databricks build output row and the `deploy_layers.py` body.
6. **C-4 dev pilot:** Write the brief from R2 and R17 when C-3 is runnable.
