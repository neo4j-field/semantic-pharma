# Stage O3

Written 2026-11-29T16:52Z by the B3 lead. The stage ran from 15:30Z, after the O2 stage end. Its middle followed plan rev 6, rev 7 and rev 8. This is the clean stop toq asked for before the laptop goes offline tonight. Every branch is merged, no builder or reviewer is running, and the board's "What is left" line names the rest.

## Merged

Six branches merged on `b3` this stage, in four merge commits. A fresh reviewer APPROVED each one, and each had a green CI run. Each pair is an octopus merge of two branches that share no path, under rev 8's Pairs rule.

| Branch | Merge | Track |
|---|---|---|
| `eval-budget` | `29be2057` | Phase 3, the `eval` budget `(8330, 7790)`, BLK-5 |
| `lenient` | `30e3684c` | Phase 3 backlog 26, daz's lenient scorer ported from MAIN `bd2eba7a` |
| `extract-cap` | `72317cde` (pair) | Phase 3 backlog 16, the S-10 pretag gap |
| `route-metric-views` | `72317cde` (pair) | Phase 3 backlog 18, the S-1 point 4 metric view route |
| `parse-compare` | `3579801b` (pair) | Phase 3 backlog 20 and 21, cut to five rules |
| `lenient-wire` | `3579801b` (pair) | Phase 3 backlog 26b, the lenient fact score beside the strict one |

- `relaxed-parse`, the first try at item 26, was stopped unmerged by toq's 15:55Z ruling. The lenient port replaced it. Its local and remote branch stay for reference.
- Backlog 17 and the S-11 gap closed with no branch at 15:41Z.
- Items 13, 15, 22, 23, 25 and 27 are deferred to B4 by the user's choice, relayed by toq at 16:28Z.
- toq re-pinned the plan as rev 6 (`67199a64`), rev 7 (`5ea03d39`) and rev 8 (`43f99288`), each with olliz's go.

## Stage-end full run

Run 46286131131 on `bee0d30c` is green. That tip holds every merge of this stage. Since then `b3` moved only by docs: this file and the lead records.

## In flight

- No builder or reviewer is running. Every worktree from this stage is removed, and every merged branch is deleted.
- **B2 diagnosis:** `docs/b3/b2-diagnosis.md` waits for seq's review. It now holds daz's sort of the strict-0 runs and the GQ17 key check.
- **Phase 4 design:** `docs/b3/benchmark-design.md` holds the answer format contract and the tuned arm D plan. The pool does not freeze, and the pre-registration is not fixed, until seq has reviewed the diagnosis.

## Waiting on rulings

None of these is a hard limit, so none has a `blocked.md` entry. Each waits on a ruling from toq and olliz, or on the user's go.

- **Metric branches:** `context-cost` (backlog 28), `context-ratios` (29 and 30) and `context-precision` (31 and 32) wait on the `eval` budget ask, `(9050, 8510)`. The `eval` count is about 8194 source and 7524 test lines, with about 136 and 266 lines of headroom. `context-cost` alone needs about +140/+150.
- **Fix 1, `uc-context`:** The brief is written and logged in plan section 8 under "### toq". It is about 160 changed lines in `semantic`. It waits for the user's go and two rulings: a raise of the `semantic` budget, which is about 11756 source lines against 5100, and the tool's input form, object names or the question.
- **Item 19, the semantic YAML gaps:** This waits on toq's ruling on whether a change to both layers' YAML counts as tuning. It would also hit the `semantic` budget.
- **Item 33:** The lead's B2 numbers for the metrics follow the metric branches. Haiku results are read only when daz says they are ready.

## Open blocked entries

None. BLK-5 closed at 16:12Z by olliz's go.

## Counts this stage

From the builder reports and the board:

- **Fast check exit 3s:** 0.
- **Denied calls:** 2 in builders, none retried: `lenient`'s `git cherry-pick` and `route-metric-views`' `git fetch origin b3`. A reviewer had 1, a `git diff` with a bare `eval` path. The lead had 3: a `git fetch`, a merge the guard refused because `b3` had moved by a TESTED_DOCS file, and a `git grep` with a backtick pattern.
- **Fix rounds:** 0. Four branches had one nit pass each: `eval-budget`, `extract-cap`, `parse-compare` and `lenient-wire`.
- **Builder `git merge b3` commits:** 5, each one the lead asked for: `lenient` 1, `extract-cap` 2 and `route-metric-views` 2.

## Next stage

1. When the `eval` budget is raised, the three metric branches in the plan's priority order, then item 33 as lead docs.
2. When the user gives the go and the two rulings come, fix 1 `uc-context`.
3. When toq rules, item 19, either inside the equal D and N tuning budget or deferred to B4.
4. seq's review of the diagnosis, then the frozen pool and the pre-registration in Phase 4.
