# Stage L7

**Written:** 2026-11-29T10:56:01Z by the lead. **Started:** at 05:27:01Z, when BLK-32 was Resolved. **Ended:** at 10:14:35Z, when C-12 started. This report also covers the start of stage L8 up to the end of C-12, because no checkpoint was written when L7 ended.

## What happened

- **C-10 B2.a:** The run started at 05:27:01Z and finished at 07:52:20Z. All 117 runs were ok, for $21.95 of $60. Go rules G1, G2, G3 and G6 pass. The audit found 13 agent violations. 0 facts and 0 of 693 SQL statements were unparsed. The O-28 sample did 24 runs with 0 failed.
- **C-11 B2.b:** The run started at 07:53:43Z on daz's 07:58Z go and finished by 09:55:46Z. All 117 runs were ok, for $21.68 of $60. Go rules G1, G2, G3 and G6 pass for both sections. The audit found 15 agent violations, 28 over both sections. 4 facts and 0 of 1397 SQL statements were unparsed over both sections. The O-28 sample did 24 runs with 0 failed.
- **Docs deny:** Edits under `docs/b2/` were denied from about 07:23Z until the user lifted the deny at 07:55:34Z. The held records landed unchanged as e9b15c0.
- **Query-history read:** The user approved it, and daz exported 78 Genie-space rows. Arm D gained 0 violations. The checks rose on 21 W and N runs, which is cross-attribution. The final `audit.jsonl` is the run without the CSV, as daz agreed at 10:21Z.
- **Relaxed rescore:** It did not run, because no tagged code applies it. Under daz's 10:16Z ruling, it is post-B2 backlog, and the report stays strict only.
- **C-12, stage L8:** It started at 10:14:35Z and finished at 10:56:01Z. All 45 runs were ok, for $4.24 of $20. The audit found 0 violations. 0 facts and 0 of 288 SQL statements were unparsed. Table 18 is filled. BLK-33 held s2 for 2 minutes, until daz added the c12 exclude.
- **Phase 7:** Phase 7 is Complete at 10:56:01Z, and Phase 8 is In progress.

## Merged

None. No branch was opened in this stage. Every b2 commit was docs only.

## In flight

None. No branch is open, and no run is going.

## Spend against caps

| Cap | Spent |
|---|---|
| P0 | $4.57 of $25. |
| B2.a | $21.95 of $60. |
| B2.b | $21.68 of $60. |
| C-12 | $4.24 of $20, at most $6.66 per section. |
| Reserve | $0 of $50. |
| C-4 pilot | $5.19 of $15. |
| Live benchmark phases | $57.63 of the $330 total, counted the same way as in stage L6: the pilot, P0, B2.a, B2.b and C-12. |
| Codex | No Codex run in this stage. |

## Open blocked entries

None that waits on the operator. BLK-32 and BLK-33 are Resolved. The entries still listed under Open in `docs/b2/blocked.md` are closed, and they stay there to keep the order.

## Counts for the stage

| Count | Value |
|---|---|
| Fast check exit 3s | 0. No builder ran. |
| Denied calls | 2: the `docs/b2/` edit deny from about 07:23Z, and one `jq` comparison at about 10:14Z. Neither was retried another way. |
| Fix rounds | 0. |
| Builder `git merge b2` commits | 0. |

## Next stage plan

1. **R10:** On daz's word that the scores are frozen, commit the 40 questions and keys under `docs/b2/questions/`, with the manifest hash.
2. **C-13:** Build the write-up from the `steps.md` notes and `eval/results/b2/report.md`, with every table the design names and the disclosures. The disclosures include the items below. The full set is in `steps.md` and in MAIN `docs/runs/b2-report.md` section 6.
   - `layer_snapshot` is `none` and `holdout` is true on every record.
   - GQ24 and GQ15 carry a low ambiguity rating.
   - CQ19 is reported as its own row, under the pre-registration at 5663382.
   - The report is strict only, and 7 facts stay unread.
   - The 7 unread facts are P0 CQ14 on W, D and N, plus `b2_N_GQ24_r2`, `b2_W_GQ20_r2`, `b2_N_GQ19_r2` and `b2_N_CQ12_r2`. All 4 B2.b facts score strict 0.
   - The arm D governance audit is complete, and the route and SQL rows are lower bounds.
   - The query-history audit was not adopted for W and N. D's Genie statements matched 21 W and N runs by shared principal and the 30 s window. The copy that was not adopted had 106 flag entries, and the final copy has 0.
   - BLK-33 added `/eval/results/c12/` to the local git exclude, with no commit and no tag move, as BLK-32 did.
   - toq's fairness facts.
   - Genie spend is outside every cost figure.
   - 56 of 76 arm D runs have no Genie SQL.
   - The cap is checked after each run, so a section can go up to about $0.5 over it.
   - The C-10 and C-11 records landed late, in e9b15c0.
   - The no-redeploy guard between C-7 and the end of B2.b.
   - toq's item 4, from the P0 review: the wording of the Table 4 note and the SQL quality note.
   - toq's item 5, from the B2 refinements: Genie's own statements cannot be seen on a D run with no Genie SQL, so the query-history read is the fallback.
   - The B1 rescore holdout.
3. **C-14:** Hand off the final SHA, the audit log and the list of `blocked.md` entries. Then stop the lead and the watcher with the launch script.
