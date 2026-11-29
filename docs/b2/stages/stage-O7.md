# Stage O7

**Written:** 2026-11-29T00:39:03Z by the lead. **Started:** 2026-11-28T22:47:24Z at b2 1d65200, after the operator's stage O6 kit fix. **Ended:** 2026-11-29T00:39:03Z. Its planned work, C-4 and C-5, is done. This file replaces the stop report of 22:47:40Z, which the operator's 22:49:03Z ruling superseded.

## Summary of the step notes

- **C-4:** The dev pilot ran all 8 dev questions once on arms W, D and N. All 24 runs ended ok, the scoring steps passed and the go rules pass for `b2-pilot`. It cost $5.02 of its $15 cap. BLK-28 to BLK-31 shaped it, and BLK-26 closed on the BLK-30 check. Six questions moved role before the pilot, with no text or key change. The result is in design slot O-39.
- **C-5:** The sealed run folder holds 40 scored and 8 dev questions with 48 schema files, and its hash is in the audit log at 00:31:55Z. It cost $0 beyond one Claude author run and Codex revision run 4. CQ02, CQ12, CQ21 and GQ19 were rewritten for speed first, and C-7 rechecks them.

The full notes are in `docs/b2/steps.md`.

## Merged

| Branch | Track | What |
|---|---|---|
| `wp/r-run-scripts` | B-10 | Deletes the nine `scripts/runs/*.sh` scripts and their four test files. |
| `wp/x-dead-stubs` | B-10 | Deletes the dead pgrep and stat stubs and their conftest, and fixes four doc lines. |
| `wp/r-go-rules` | B-9 | Adds the G1 to G4 and G6 go rule checks to `pharma-score report`, with a required `--plan`. |

Stage mypy fix, 2026-11-29T01:00:35Z: this report's push, b2 cc2b36f, was red only on Stage mypy, in CI run 46207434357. `wp/r-mypy-fix` fixed it with two renames in `scoring/auditor.py` and `scoring/report.py`, merged at b2 52ec07c from reviewed tip 2b559cf, CI run 46208847200.

## Live steps

- **ic_goal check:** It ran on the BLK-29 and BLK-30 answers. The 23:38Z run gave true for every arm principal.
- **C-4 pilot:** It ran through `scripts/live/bench.py` on the BLK-31 answer, then the four `pharma-score` steps.
- **C-5:** The seal ran offline.

## In flight

| Branch | State |
|---|---|
| `wp/r-extract-sample` | Building. It adds the O-28 sample extraction and report table 15. |
| `wp/r-plan-harness` | Building. It lets a plan name its harness, for the C-12 second-model runs. |
| C-7 | `scripts/live/deploy_layers.py` started at 00:35Z on b2 6b91562. |

## Spend against caps

| Cap | Spent |
|---|---|
| C-4 pilot | $5.02 of $15. |
| Live benchmark phases | $5.02 of the $330 total. |
| Codex | Revision runs 4 of 4 used. The other Codex counts are unchanged from stage O6. |

## Open blocked entries

None. BLK-26 and BLK-29 to BLK-31 closed in this stage.

## Counts for the stage

| Count | Value |
|---|---|
| Fast check exit 3s | 0 in the `r-go-rules` report. The lead did not log this count for `r-run-scripts` or `x-dead-stubs`. |
| Denied calls | 1 in the `r-go-rules` report. Not logged for the other two. |
| Fix rounds | 1, on `r-go-rules`. The other two were APPROVED in their first review with no findings. |
| Builder `git merge b2` commits | 1, the asked-for merge on `r-go-rules`. |

## Next stage plan (L5)

1. **C-7:** Finish the final deploy and live key check, recheck the four rewritten questions, and drop any that are still slow or failing, within the drop limits.
2. **Before the tag:** Merge `r-extract-sample` and `r-plan-harness`. Brief table 18 and the P0, section and C-12 plan files. Fill design slots O-23, O-24 and O-25.
3. **C-8:** Run the G5 leak scan, then the tag and manifest.
4. **C-9:** Run P0, one run at a time, under its $25 cap.
