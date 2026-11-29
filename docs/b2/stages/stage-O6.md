# Stage O6

**Written:** 2026-11-28T22:16:23Z by the lead. **Started:** 2026-11-28T19:52:21Z, right after the stage O5 checkpoint. **Ends:** a stage stop. Every open track waits on BLK-29, which needs the operator.

## Merged

Each branch merged into `b2` from a reviewed tip with a green CI run on the merged tip. The audit log gives every reviewed tip, merged tip and CI run.

| Branch | Track | What |
|---|---|---|
| `x-deploy-no-pages` | X | The live deploy runs B1's four calls with no knowledge pages, BLK-23 option (b). It also carries the stage O5 mypy fix. |
| `x-genie-keep-title` | X | The Genie space update sends no title, BLK-24 option (c). |
| `r-report-tail` | R | B-9 report part 3f: table 17, table 24 and the knowledge neither arm got. |
| `x-ic-goal-members` | X | The read-only ic_goal group membership check for the BLK-26 condition. |
| `r-pilot-inputs` | R | The question set script, the pilot plan file and two ignore lines. |
| `x-live-bench` | X | The fixed live script `scripts/live/bench.py` for `pharma-bench` and `pharma-score`, BLK-28 option (3). |
| `x-stage-mypy-o6` | X | The Stage mypy fix for this checkpoint, in three test files. |

**Line budgets:** No merged branch raised the eval or semantic source counts. `r-report-tail` folded code until eval source stayed at 8002.

**Live script hashes:** These are in the audit log for `deploy_layers.py` (4aa61e12...), `ic_goal_members.py` (13dff0a8...) and `bench.py` (2cb9ca8a...).

**Stage mypy:** The fix for the O5 checkpoint merged inside `x-deploy-no-pages`, with full mypy `Success: no issues found in 362 source files`. This stage file's first push, b2 f740c5d, was red on Stage mypy in CI run 46196128237, with 3 errors in 3 test files. The fix `x-stage-mypy-o6` merged at 22:34:13Z from reviewed tip 46ca02e, with full mypy `Success: no issues found in 365 source files`. This line's push runs full mypy again.

## Live steps

- **C-3 deploy:** Four attempts ran. The second failed on the Genie title, BLK-24. The third passed all four calls, and the key check then stopped on a missing `FABRIC_LAKEHOUSE_NAME`, BLK-25. The fourth ran on the operator's approval. Under the operator's C-3 ruling of 21:25:54Z, the deploy counts as done. BLK-21, BLK-23, BLK-24 and BLK-25 are closed.
- **C-3 key check sort:** Seven Fabric-only questions got a table name case fix with their keys unchanged. CQ18 and GQ20 share one cause, the ic_goal row filter, which is BLK-26. CQ21 is slow, which is BLK-27. No question is dropped: 0 of 40 scored, and the dev set is 8.
- **Role field fix:** Six questions moved from COMMERCIAL_ANALYST to MARKET_ACCESS or SUPPLY_PLANNER, with no key change.
- **ic_goal check:** It ran twice and refused both times before it signed in. The first refusal was BLK-28, no host. The second is BLK-29, no role principal keys. No SQL ran.
- **Question set:** `question_set.py` exited 0 on the sealed area, with dev 8, scored 40 and 48 schema files.

**Phase 4** is Complete under the operator's C-3 ruling. **Phase 5** is In progress, and C-4's live half is Blocked on BLK-29.

## In flight

| Branch | State |
|---|---|
| none | No branch is open. No subagent is running. |

## Spend against caps

| Cap | Spent |
|---|---|
| Live benchmark phases | $0 of $236. No benchmark phase has run. The pilot's $15 cap is unspent. |
| C-1 re-score | Done in O5, under the $100 cap. The lead has no cost figure for it. |
| Codex | Author 1 of 1, revise 3 of 4, key 1 of 2, rekey 0 of 3. |

## Open blocked entries

- **BLK-29:** The live env has no role principal keys. It waits on the user to copy the eight `PHARMA_DBX_<ROLE>_CLIENT_ID` and `_CLIENT_SECRET` keys into `b2-live.env`. The operator checked by name that this is the full missing list for the pilot.
- **BLK-26:** The CQ18 and GQ20 keys stand under option (ii). The membership check must pass as each arm principal before C-5 seals. It waits on BLK-29.
- **BLK-27:** CQ21 goes back to its author for a faster query after the pilot, under option (a). C-7 rechecks it.

## Counts for the stage

These counts come from the builder and reviewer reports that the audit log records. They are lower bounds, because some reports gave no count.

| Count | Value |
|---|---|
| Fast check exit 3s | 0 reported. |
| Denied calls | At least 7, and none was retried in the same shape. The lead had 2: a `shasum` on a docs file and an `ls` of the memory folder. Builders had 3: a `git grep` over an `eval` path, a `git ls-files eval` and a `git fetch origin b2`, which the lead's own message asked for. The question author had 1, a python one-liner. |
| Fix rounds | 2, on `x-ic-goal-members` and `r-pilot-inputs`. There were also 2 nit passes. |
| Builder `git merge b2` commits | At least 3, all asked for. |

The lead also made 2 errors this stage. It wrote three audit-log stamps ahead of the real time, which the operator caught and the lead corrected. It also wrote in BLK-28 that `pharma-bench` never loads the env, which it does.

## Notes for the operator

- **Kit fix items:** Add the `bench.py` body hash to `approval.md`, and give `bench.py` its own allow line in `.claude/settings.json`. Today only the general `scripts/live/*` rule covers it.
- **`l-gaps-both` rest:** The `platforms`, `roles`, `standards`, `teams` and `warehouse_metadata` pairs are deferred until after the runs, by the lead's ruling at 22:16:23Z. The report lists them as knowledge neither arm got.

## Next stage plan (O7)

1. **BLK-29 answer:** Rerun `scripts/live/ic_goal_members.py` once. Two trues close BLK-26. Any false is a stop with no drop.
2. **C-4 pilot:** Run through `scripts/live/bench.py`: `pharma-bench manifest --plan eval/plans/pilot.yaml`, then `pharma-bench run --plan eval/plans/pilot.yaml` under the $15 cap, then the four `pharma-score` steps with `--schemas` set to the sealed `run/schemas`.
3. **After the pilot:** Apply P1 to P8 and P1b, write O-39 into the design doc and tick C-4. Send CQ21 back to its author, and the slow eval questions CQ02, CQ12 and GQ19 with the pilot batch.
4. **C-5 seal:** Seal once every fix and drop is in and BLK-26 is closed.
