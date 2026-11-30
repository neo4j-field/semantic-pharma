# B3 on hold

Written 2026-11-30 at about 21:40Z by toq, the B3 operator. Read this first when B3 resumes.

The user put B3 on hold at about 19:00Z on 2026-11-30. Their words: "Stop after the blind keying, go ahead". The lead stopped at 20:57Z after O7's blind keying, with stop marker `O7`. toq then stopped the lead and the watcher with `launch.py stop`. Nothing was torn down.

- **The hold starts from:** `b3` at the commit that holds this file. The lead's last commit is `deb9e449`. Its push run 46511902566 and full run 46511912109 are both green.
- **Resuming needs the user's word.** The first paid step after the resume is a W calibration round, at about $6.

## State of each stage

| Stage | State |
|---|---|
| O1 to O6 | Complete. Each has a stage file in `docs/b3/stages/`. All O6 code is merged. |
| O7 | Blocked on seq's key rulings. The 30 calibration questions are written and keyed blind. See `docs/b3/stages/stage-O7.md` and `docs/b3/stages/stage-O7-hold.md`. |
| O8 | Not started. It covers the 90-question pool, the key checks, seq's blind review and the freeze. |
| After B3 | Not started. It covers the live D and N snapshot check, the dry run, the scored batch and the O9 report. |

The plan is `docs/plans/b3-plan.md`. It is not pinned, and nobody re-pins it. Its Summary and Remaining time sections give the full picture.

## O7: finished and open

**Finished:**
- BLK-6 is closed. The user chose option (a), and `50616fcf` lets `question-author` and `key-checker` run.
- The calibration author wrote KQ01 to KQ30 from `docs/b3/author-briefs/kq-1.md`, 10 per skill group. The validator passes all 30, and the read logs are clean.
- A fresh key checker keyed all 30 blind. Every paired fact agrees at the stricter tolerance, and every crossing key matches.
- Pre-registration 2 is at draft 2.1, `1407243d`. toq asked seq at about 17:02Z for the review of draft 2.0, `benchmark-design.md` rev 11 and `b2-diagnosis.md`. Check the board for seq's answers before resuming.

**Open:**
- **seq's key rulings are in:** seq ruled on the five groups after 21:40Z, in `~/projects/neo4j-field/semantic-pharma-b3-scratch/seq-o7-key-rulings.md`. Its sha256 is `1966b3feaaa309bc9ad05b32a99bc3a1adfc4a4e276214f5b05e62e5862e0b56`. The file holds no question text, key values or SQL. seq first checked all 334 sealed files against the hash list, and all match. The verdict is CHANGES NEEDED. seq differs from the lead's proposed call in three places:
  - KQ07's top prior-authorization pack becomes a main fact.
  - The W floor does not apply to this round, so KQ01, KQ04 and KQ22 need no rewrite.
  - Tables of record use the union, except `dbo.plant` in KQ07, KQ22 and KQ28.
- **The fold-in:** It is one author revision run, covering the fixes listed under "What the fold-in needs" in seq's file. Then the checker rekeys KQ08 and KQ22, the only questions whose wording changes. Nothing is folded in until the hold ends.
- **Two toq decisions are due before the 90-question pool.** seq raised both, and toq decides them at the resume:
  - **Short pack names:** An answer that names a pack by brand and size without the strength matches neither key form. One option keeps this as a miss-check call, which counts it as a format miss. The other adds `core.product` names to the lenient aliases, but that changes the scorer against the pre-registered scorer commit. toq's leaning is the miss-check call, because it leaves the pre-registration alone.
  - **Days-of-supply window:** In KQ17 and KQ19, the author uses the 28 days ending on the data date. The checker uses the 28 days ending on the last Friday. The business spec says "last 28 days" at L181 and L348, and "week-ending Fridays" at L100. toq reads the spec and sets one window in the O8 author brief.
- **W calibration:** The calibration round of W waits for the user's go.

## Sealed files

The questions, keys, SQL and author logs stay out of git, under `~/projects/neo4j-field/semantic-pharma-b3-sealed/question-author/` and `key-checker/`. toq hashed all 334 files at about 21:30Z. The list is in `~/projects/neo4j-field/semantic-pharma-b3-scratch/o7-hold-sealed-sha256.txt`, and its own sha256 is `7bd31df425e5fba841509fbd96f1d5414d0577887581929b517fc28f551e7900`.

To check the files before resuming, run:

```
cd ~/projects/neo4j-field/semantic-pharma-b3-sealed && shasum -a 256 -c ~/projects/neo4j-field/semantic-pharma-b3-scratch/o7-hold-sealed-sha256.txt < /dev/null | grep -v ': OK$'
```

No output means every file matches. The stage file lists 72 files in `key-checker/keycheck/sql/`, but there are 73. All 73 are KQ query files written by 20:38Z, before the stage file, so the stage file's count is off by one.

## Branches

- **Unmerged, kept:** `op/b3-genie-error-sql` and `op/b3-relaxed-parse`.
- **Merged, kept:** `op/b3-bootstrap`. It still has a worktree at `semantic-pharma-b3-wp/bootstrap`.
- **Deleted by the user at this stage end:** `op/b3-question-check`, `op/b3-direct-api-extract` and `op/b3-stage-mypy-4`. No merged branch is left to delete.

## Approvals

**Still in force:**
- B3 stays on the Databricks AI Gateway for calibration and the scored batch. The direct API switch moves to B4.
- The plan stays unpinned. The guard, settings, CI and launcher stay pinned in `docs/b3/approval.md`.
- The lead's autonomy list, the FOR TOQ rules and the full mypy rule for builders are in the plan and on the board.
- BLK-6 option (a): the calibration authors may run.

**Still open, each needs the user's go:**
- Each W calibration round, at about $6.
- The live D and N snapshot check and the dry run.
- The scored batch of 360 runs, at about $78.
- Tags, and the merge of `b3` into main.

## Next steps, in order

1. The lead folds in seq's rulings: one author revision run, then a checker rekey of KQ08 and KQ22. O7's keys are then settled. toq makes the two decisions above before O8.
2. W calibration, 1 or 2 rounds, plus the no-layer miss check. This needs the user's go.
3. O8: write the 90-question pool with keys, run the DuckDB key checks, get seq's blind review, run the similarity check, and freeze the pool.
4. After B3: the live snapshot check and the dry run, then the scored batch, then the O9 report.
5. The user merges `b3` into main.

| Work | Hours | Needs a go |
|---|---|---|
| The fold-in of seq's rulings and the KQ08 and KQ22 rekey | 1 to 2 | No |
| Calibration: 1 or 2 W rounds and the no-layer miss check | 2 to 5 | Yes, about $6 per round |
| O8 pool: 90 questions with keys, the DuckDB key checks, seq's blind review, the similarity check, the freeze | 5 to 8 | No |
| The D and N snapshot check and a dry run | about 1 | Yes, live |
| The scored batch: 360 runs, one after another, at 50 to 80 s each | 5 to 8, unattended | Yes, about $78 |
| O9 report | 2 to 3 | No |
| Merge of `b3` into main | under 0.5 | Yes, the user's |

**Total:** The total is about 16 to 27 hours, of which about 11 to 18 are hands-on. That is 2 to 3 sessions. A calibration miss adds 3 to 4 hours and $6.

## How to resume

Run these in order, from `~/projects/neo4j-field/semantic-pharma-b3`.

1. **Get the user's word to resume.**
2. **Restore the B2 worktree, if it was deleted.** daz copied B2's data to `semantic-benchmark-results/b2-data/` and checked the copy. The `b2` branch and `semantic-pharma-b2-sealed` stay. The guard and settings name `semantic-pharma-b2` paths, so the folder goes back at the same path and no pin changes:

   ```
   mkdir -p ~/projects/neo4j-field/semantic-pharma-b2
   rsync -a ~/projects/neo4j-field/semantic-benchmark-results/b2-data/ ~/projects/neo4j-field/semantic-pharma-b2/ < /dev/null
   git -C ~/projects/neo4j-field/semantic-pharma archive b2 eval/questions eval/golden docs/b2 | tar -x -C ~/projects/neo4j-field/semantic-pharma-b2
   ```

3. **Check the sealed files** with the `shasum -c` command above.
4. **Check that `b3` matches GitHub:** `git fetch origin && git status -sb` should show `b3` even with `origin/b3`.
5. **Start the watcher, then resume the lead:**

   ```
   uv run python scripts/b2/launch.py start < /dev/null
   uv run python scripts/b2/launch.py next < /dev/null
   ```

   `start` starts the watcher. It does not start a second lead, because the lead's session file is still there. `next` reads the marker `O7` and resumes the lead's session with the stage kickoff. While the marker exists, the watcher resumes no lead on its own.
   If the old session will not resume, start a fresh lead instead: move `runs-local/b3/lead-session-id` aside, then run `start`.
6. **Tell the lead the hold is over.** Point it at this file and at seq's rulings file. The lead's allow list may not reach `semantic-pharma-b3-scratch`, so if it can't read the rulings, copy them into the lead's inbox. Send the message with `tmux send-keys -t =b3-lead: -l "Operator (toq): ..."` and then a separate `tmux send-keys -t =b3-lead: Enter`.
7. **Restart the operator check:** one cron at :13 and :43, using the toq B3 operator check prompt. Continue its log in `semantic-pharma-b3-scratch/toq-b3-checks.log`, where the last check is 29.
8. **Tell seq and daz** that B3 has resumed.

## Risks that grow while B3 waits

- **Databricks secrets expire on 2027-02-23.** Renew them by 2027-02-09.
- **B2's Genie space and warehouse must still exist** for the D and N snapshot check and the batch. If either is gone, the batch stops until the user decides.
- **`b3` drifts from main.** The longer the hold, the larger the final merge.
- **The keys depend on the data snapshot.** If the pharma data changes, the 30 calibration keys must be rechecked before W runs.
- **The B2 scoring records hold the Genie space ID** (backlog 33). Never commit anything from `b2-records/scoring`.
