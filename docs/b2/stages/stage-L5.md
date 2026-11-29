# Stage L5

**Written:** 2026-11-29T05:05:14Z by the lead. **Started:** 2026-11-29T00:39:03Z, after the stage O7 report. **Ended:** 2026-11-29T05:05:14Z. Its planned work, C-7, C-8 and C-9, is done. Phase 6 is Complete. The lead stops here to wait for daz's go on B2.a, under daz's 05:05Z ruling.

## Summary of the step notes

- **C-7:** The final deploy ran all four calls, and the live key check passed 46 of 48. CQ18 and GQ20 fail only on the ic_goal row filter and stay under BLK-26 (ii). The four rewritten questions now run in under 10 s.
- **C-8:** The pre-tag review gate added a fix round: one deploy run, two reseals, CQ04 dropped blind and the four S branches. The G5 scan hit only GQ11 and CQ04, and toq found `s-schemas-hash` CLEAN. `b2-start` is on b2 e651856. The B2 manifest pins it with holdout hash `7e9cf917…a87`. The relaxed parse rule is fixed in design O-16 at 6f40bad.
- **C-9:** P0 ran 24 of 24 runs ok on `b2-start`, at $4.57 of its $25 cap. Go rules G1 to G4 and G6 pass.

The full notes are in `docs/b2/steps.md`.

## Merged

| Branch | Track | What |
|---|---|---|
| `wp/r-mypy-fix` | Stage mypy | Two renames in `scoring/auditor.py` and `scoring/report.py` after the O7 report. |
| `wp/r-second-draw` | R | The seeded O-25 draw script. |
| `wp/r-plan-harness` | R | A plan can name its harness, for the C-12 runs. |
| `wp/r-extract-sample` | R | The O-28 sample extraction and report table 15. |
| `wp/r-run-sections` | R | `run` stops after each section, and the P0 and B2 plan file. |
| `wp/r-report-tables` | R | Report tables 15 and 18 and the C-12 plan file. |
| `wp/s-prompt-shape` | S-6 | The pre-tag prompt fix. |
| `wp/s-score-normalize` | S-1 | The scorer's number and unit parse. |
| `wp/s-section-scope` | S-2 to S-5, S-9 | Go rules and the infra stop per section. |
| `wp/s-schemas-hash` | S-7 | The scoring steps check the schemas folder against the manifest hash. |

## Live steps

- **C-7:** `scripts/live/deploy_layers.py` ran the final deploy and the live key check.
- **Pre-tag fix round:** One more `deploy_layers.py` run under daz's 01:57Z ruling, then the reseals.
- **O-25 gateway check:** One Sonnet sample extraction of the pilot through `scripts/live/bench.py`.
- **C-8 and C-9:** The manifest, the P0 run and the four `pharma-score` steps, all through `scripts/live/bench.py`.

## In flight

None. No branch is open, and no run is going.

## Spend against caps

| Cap | Spent |
|---|---|
| C-4 pilot | $5.19 of $15, with the O-25 gateway check. |
| P0 | $4.57 of $25 for the agent runs. The 24 extraction calls are not priced in the run records. |
| B2.a and B2.b | $0 of $60 each. |
| Reserve | $0 of $50. |
| Live benchmark phases | $9.76 of the $330 total. |
| Codex | No Codex run in this stage. Revision runs are 4 of 4 used, and the other counts are as in stage O7. |

## Open blocked entries

None. The B2.a hold is daz's ruling, not a `blocked.md` stop.

## Counts for the stage

| Count | Value |
|---|---|
| Fast check exit 3s | The lead did not tally this across the ten builder reports. Each merge's audit log entry gives what its builder reported. |
| Denied calls | Not tallied, as above. |
| Fix rounds | Not tallied for every branch. `s-schemas-hash` took 1 fix round plus the nit pass. |
| Builder `git merge b2` commits | Not tallied, as above. |

## Next stage plan (L6)

1. **Wait:** toq reviews the P0 results and the setup and code at `b2-start`. A sealed reviewer reviews the scored questions. daz gives the go.
2. **C-10 B2.a:** On the go, run phase `b2` section `b2a` through `scripts/live/bench.py` under its $60 cap. That is 39 scored questions on arms W, D and N, never splitting a question's arm runs.
3. **Score B2.a:** Run the four `pharma-score` steps with the paths in `docs/b2/steps.md`, check the section go rules, then do the unparsed fact scan under daz's 03:40Z ruling.
4. **Write-up:** Draft it from the B2.a section report.
