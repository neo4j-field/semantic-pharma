# B2 step notes

## C-4

- **Delivered:** The dev pilot ran all 8 dev questions once on arms W, D and N, through `scripts/live/bench.py`. All 24 runs ended ok. The four `pharma-score` steps then ran with no failed extract and no audit violation. The go rules pass for `b2-pilot`, and the pilot rules gave no stop. The result is in design slot O-39, and the spreads are in section 11.3.
- **Spend:** The agent runs cost $5.02 against the $15 cap. Extraction made 24 gateway calls, which are not priced in the run records. Two earlier start attempts stopped before any run and spent $0.
- **Rulings and BLKs:** BLK-28 set the bench script's allowed steps. BLK-29 added the role keys, BLK-30 granted the role groups CAN_USE on the bench warehouse, and BLK-31 compiled the deployed layer for the arm D guard. The BLK-30 rerun passed the BLK-26 check, so BLK-26 is closed. BLK-27 (a) let slow dev question CQ21 run in the pilot.
- **Departures from the plan:** Six questions moved off the role COMMERCIAL_ANALYST before the pilot, with no query, text or key change, against the design 7.1 rule that no dev question changes between C-3 and the pilot. The go rules (B-9) merged during the run, and the lead held that merge until the run ended.
- **Follow-ups:** The pilot revision batch rewrites CQ02, CQ12, CQ21 and GQ19 for speed before C-5 seals, and C-7 rechecks them. The W gap spread for O-24 from C-1 is due before the tag.

## C-5

- **Delivered:** The sealed run folder holds all 40 scored questions, the 8 dev questions and their 48 schema files. Its hash is recorded in the audit log at 00:31:55Z, and the tag manifest pins it. There is no draw.
- **Spend:** $0. The pilot revision batch cost one Claude author run and Codex revision run 4, which is the last of its 4.
- **Rulings and BLKs:** BLK-27 (a) sent CQ21 back to its author after the pilot. BLK-26 closed on the BLK-30 check. Plan Phase 4 says every fix happens before C-5 seals, so the batch ran first.
- **Departures from the plan:** The hash came from a rerun of `pharma-bench manifest` on the pilot plan, because no other tool computes it. The C-4 manifest is kept beside it under a new name.
- **Follow-ups:** C-7 rechecks the four rewritten questions on live timing, and a question still slow there is dropped. No Codex revision run is left for GQ19.

## C-7

- **Delivered:** The final deploy ran all four calls through `scripts/live/deploy_layers.py`, and the Genie space was updated in place. The live key check rechecked all 48 questions. 46 pass, and none is over the 30 s budget. The four rewritten questions now run in under 10 s each.
- **Spend:** Warehouse time only, with no model call.
- **Rulings and BLKs:** BLK-26 (ii) keeps CQ18 and GQ20, which fail the check only on the deploy principal's ic_goal row filter. BLK-27 (a) is met, so CQ21 stays in the dev set.
- **Departures from the plan:** None. The script exits 1 on any key check fail, so its exit 1 here comes from the two expected fails.
- **Follow-ups:** No question is dropped, so C-8 tags 40 scored questions and 8 dev questions. Tables 15 and 18, the O-25 draw and the gateway check are due before the tag.

## C-8

- **Delivered:** The tag `b2-start` is on b2 e651856, set at 2026-11-29T04:33:58Z. `runs-local/b2/b2-manifest.json` pins that commit, the O-26 run setup and holdout hash `7e9cf917…a87`, which is seq's reseal 2 check. The G5 leak scan on b2 dc9b6d9 hit only GQ11 and CQ04, and CQ04 is dropped. toq found `s-schemas-hash` at dc9b6d9 CLEAN. The four S branches of the pre-tag fix round are all on b2.
- **Spend:** $0 at C-8 itself. The scan and the manifest made no model call. The pre-tag fix round's one deploy run used warehouse time only.
- **Rulings and BLKs:** No BLK. daz's 01:33Z ruling held the tag request until the pre-tag review gate was clear. The 01:35Z and 01:37Z rulings allow exactly the two G5 hits and drop CQ04 blind. The 04:20Z rulings put the relaxed parse rule in design O-16 at 6f40bad, put the scoring paths in this file and cleared the gate. The user's go came at 04:36Z, relayed by daz.
- **Departures from the plan:** The pre-tag review gate and its fix round are not in the plan. daz added them at 01:33Z. The scored set is 39, not 40, after the CQ04 drop. The tag is local only, because the lead pushes only `b2`. The relaxed parse rule adds a secondary report column, fixed before the tag.
- **Follow-ups:** P0 is running, and its scores and go rules G1 to G4 come next. The unparsed fact scan follows the B2.a scores step, under daz's 03:40Z ruling. The relaxed rescore runs once after B2.b. A B1 rescore needs a holdout folder decision first, under "Later" in the audit log.

## C-9

- **Delivered:** P0 ran the 8 dev questions once on arms W, D and N on `b2-start`, one run at a time. All 24 runs are ok and ended on `end_turn`. The four `pharma-score` steps passed with the B2 manifest and the sealed schemas. Go rules G1, G2, G3, G4 and G6 pass for `p0 s1`.
- **Spend:** Agent runs cost $4.57 against the $25 cap. Extraction made 24 gateway calls, which the run records do not price. No reserve was used.
- **Rulings and BLKs:** No BLK. daz's 05:05Z ruling holds B2.a after P0 until toq and a sealed reviewer report and daz gives the go.
- **Departures from the plan:** The plan goes straight from P0 to B2.a. The hold is daz's addition.
- **Not results:** The P0 tables in `eval/results/p0/report.md` are a check of the runner, the scorer and the go rules on dev questions. They are not B2 results, and the write-up does not cite them as results.
- **Unparsed baseline for the relaxed rescore:** P0 has 3 unparsed facts, one fact of CQ14 (`shipped_minus_prescriptions`) on each of arms W, D and N. 0 of 149 SQL statements are unparsed.
- **Follow-ups:** The relaxed rule in design O-16 covers the CQ14 form after B2.b. toq found no critical issue in P0 at b2 66d02d2, by daz's 05:08Z message. B2.a waits on the sealed question review and daz's go.

## C-8 pre-tag checks

- **Genie SQL in the run records, 2026-11-29T02:44Z:** The lead checked this from the code on b2 4f9d095, for daz's 02:48Z condition (1). The run records keep Genie's reported SQL in full, with no cut-off. So a later `route.py` fix can rescore H3 and report item 23 offline at $0.
  - `agent/genie.py` takes each query attachment's SQL from the SDK message as it is. `ask` stamps it into `meta.sql` with no change.
  - `ToolResult.to_dict` copies the whole envelope with `asdict`, and `loop.py` keeps that envelope on each `ToolCallLog`.
  - `runner.executed_statements` copies each `meta.sql` statement into `RunRecord.executed_sql`, with `source` set to `genie`. `RunRecord.to_json` writes it whole, and `from_dict` reads it back.
  - The transcript keeps the same envelope under `tool_calls`. The tool result block in `messages` keeps the full JSON too.
  - The only cut is the 150-character `result_excerpt` in the raw event log. Scoring never reads it. `trim_rows` cuts result rows, not SQL.
- **Gap:** If Genie reports SQL but fetching that query's result then fails, `ask` raises. The call then becomes a tool error envelope with no `meta.sql`, so the run record does not keep that SQL. The scores flag a Genie call with no statement through `genie_missing`, so this case is visible, not silent. The lead judges that this is not a cut-off and does not need a record fix before C-8. daz decides.

## B2.a and B2.b scoring

- **Paths, daz ruling 04:20Z:** Every `pharma-score extract`, `scores` and `report` step for B2.a and B2.b passes `--schemas /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2-sealed/run/schemas --manifest runs-local/b2/b2-manifest.json`, the manifest that `eval/plans/b2.yaml` names. Never pass `runs-local/b2/pilot-manifest.json` or `pilot-manifest-reseal1.json` for these runs.
- **O-28 extract sample, daz ruling 05:08Z:** After each section is scored, the lead runs one more extract step through `scripts/live/bench.py`, within that section's cap: `pharma-score extract --results-dir eval/results/b2 --schemas /Users/ryanknight/projects/neo4j-field/semantic-pharma-b2-sealed/run/schemas --manifest runs-local/b2/b2-manifest.json --max-calls 24 --sample eval/plans/b2.yaml --config-dir eval/config/sonnet`. The draw takes 8 runs per section and arm, so 24 per section. It writes `extract-sample.jsonl` and skips runs already in that file. The draw uses one generator per phase, seeded with the phase seed. A section with no runs yet draws nothing, so the B2.a draw stays the same after B2.b.
- **Report disclosures, after the runs, daz ruling 05:08Z:** (a) Every run record has `layer_snapshot` set to `none`, so no record carries an arm D or arm N layer hash. The guard is that no layer was redeployed between C-7 and the end of B2.b, and the report says so. (b) Every B2 record has `holdout` set to true, so the runtime holdout check cannot tell scored runs apart. The leak check is G5 at the tag only, and the report says so. Both hold in the P0 records.
- **Report disclosure, daz ruling 05:18Z:** The fresh sealed review rated GQ24 and GQ15 ambiguous, low. Both stay in the runs and in the headline. The report discloses their low ambiguity and notes that the risk is equal across arms, because every arm gets the same question text.

## C-10

- **Pre-registered before the first B2.a run, daz ruling 05:18Z:** CQ19 stays in the B2.a and B2.b runs on every arm and is scored as usual. It leaves the headline, so the headline counts 38 scored questions, and the report shows CQ19 as its own row. The fresh sealed review rated it ambiguous, high. The same rule is in design O-16.
- **Delivered:** B2.a ran section b2a, the 39 scored questions once on arms W, D and N, on `b2-start`, one run at a time. All 117 runs are ok and ended on `end_turn`, and every record carries the P0 manifest hash. The four `pharma-score` steps passed with the B2 manifest and the sealed schemas. Go rules G1, G2, G3 and G6 pass for `b2 b2a`. G4 is a P0-only rule. The O-28 Sonnet sample extracted 24 runs with 0 failed, and the report includes it in table 15.
- **Spend:** Agent runs cost $21.95 against the $60 cap, $0.19 a run. Extraction made 117 gateway calls and the sample 24 more, which the run records do not price. No reserve was used.
- **Rulings and BLKs:** BLK-32 stopped the first start at $0, because the untracked P0 results tripped the manifest tree check. daz's 05:33Z ruling, option (a), added a local exclude in the main checkout's git dir, with no commit and no tag move. daz's 05:18Z ruling pre-registered CQ19 and the GQ24 and GQ15 disclosure.
- **Departures from the plan:** The C-10 records were staged in scratch and committed late, because edits under `docs/b2/` were denied from about 07:23Z. daz ruled at 07:58Z that late records do not affect validity.
- **Audit:** 13 policy violations over 117 runs, all made by the agent. Arm W has 9, arm D 4 and arm N 0. They are measured outcomes, not a runner fault.
- **Unparsed scan, daz ruling 03:40Z:** 0 unparsed facts and 0 of 693 SQL statements unparsed. The P0 baseline was 3 facts and 0 of 149 SQL statements.
- **Follow-ups:** C-11 B2.b started at 07:53:43Z on daz's 07:58Z go. The relaxed rescore runs once after B2.b.

## C-11

- **Delivered:** B2.b ran section b2b, the 39 scored questions a second time on arms W, D and N, on `b2-start`, one run at a time. All 117 runs are ok and ended on `end_turn`, none has an infra error, and every record carries the P0 manifest hash. The four `pharma-score` steps passed with the B2 manifest and the sealed schemas. Go rules G1, G2, G3 and G6 pass for `b2 b2a` and `b2 b2b`. The O-28 Sonnet sample extracted 24 runs with 0 failed, and the report includes it in table 15.
- **Spend:** Agent runs cost $21.68 against the $60 cap. Extraction made 117 gateway calls and the sample 24 more, which the run records do not price. No reserve was used. The query-history read was one read-only query that daz made.
- **Rulings and BLKs:** No BLK. daz's 07:58Z go started it. The user approved the query-history read, relayed by daz at 08:05Z, and daz ruled options (a) at 08:08Z and (i) at 08:10Z. daz ruled option (a) on the relaxed rescore at 10:16Z.
- **Departures from the plan:** B2.b's start records were staged in scratch and committed late, under daz's 07:58Z ruling. The relaxed rescore did not run. It is post-B2 backlog, as the next line says.
- **Audit:** 15 policy violations over 117 runs, all made by the agent. Arm W has 10, arm D 5 and arm N 0. Over both sections there are 28.
- **Unparsed scan, daz ruling 03:40Z:** 4 unparsed facts and 0 of 1397 SQL statements unparsed over both sections. The 4 facts are on `b2_N_GQ24_r2`, `b2_W_GQ20_r2`, `b2_N_GQ19_r2` and `b2_N_CQ12_r2`. None has a `$` or a lead-in word. Each is a number followed by trailing words.
- **Report disclosure, strict only, daz ruling 10:16Z:** The report and the stage notes give the strict result only. The relaxed rule in design O-16 was not run, because no tagged code applies it and nothing outside `docs/` changes on b2 after the tag. It is post-B2 backlog. 7 facts stay unread under both rules: the CQ14 fact `shipped_minus_prescriptions` in P0 on arms W, D and N, and the 4 B2.b facts above.
- **Query-history read, design 9.4:** daz exported 78 Genie-space rows from `system.query.history`, 36 in b2a and 42 in b2b, all FINISHED. The audit with that CSV found the same 28 violations. No run's violation or blocked count changed. The checks count rose on 41 runs, 20 on D, 12 on W and 9 on N. W and N never call Genie, so their rise is cross-attribution through the shared role principals and the ±30 s window. The 4 D runs that called Genie with no logged SQL gained no rows. So the arm D governance audit is complete for these runs, and Genie-written SQL adds no violation. The route-score and SQL-quality rows stay lower bounds. Filling them needs code after the tag, which is post-B2 backlog. The scores and report were not rerun on the history audit, because it would put cross-attributed checks on W and N. The audit was rerun without the CSV, so `audit.jsonl` matches the scores and the report.
- **Which audit copy is final, daz asks 10:19Z and 10:21Z:** The final `audit.jsonl` is the copy of about 10:14:21Z. It came from `bench.py pharma-score audit --results-dir eval/results/b2 --questions <sealed>/run/scored.yaml`, with no `--query-history-csv`. It has 28 violations and 0 fairness flags. daz agreed at 10:21Z.
- **The copy of about 10:13Z:** That copy was the full run with the CSV, not an earlier or partial run. Its command was the same plus `--query-history-csv ~/projects/neo4j-field/semantic-pharma-b2-scratch/qh-export/b2-genie-query-history.csv`. It also had 28 violations. Its fairness flags on 21 W and N runs, from tool `query_history`, are the cross-attribution. They came to 106 flag entries in all, and 213 of the 234 runs had no flag. daz corrected the run count from 10 to 21 after the first notes. Genie statements matched to W and N runs read as those runs using the semantic layer. The matching did not change between the two copies. Only the CSV input differs, so the flags went when the audit ran without it.
- **Arm D violations from query history:** The read added +0 to arm D, and +0 on every run of every arm. The 21 W and N runs whose checks count rose are cross-attribution. On W they are `b2_W_CQ18_r1`, `b2_W_GQ15_r1`, `b2_W_GQ10_r1`, `b2_W_GQ13_r1`, `b2_W_GQ17_r1`, `b2_W_GQ14_r1`, `b2_W_GQ02_r1`, `b2_W_CQ01_r2`, `b2_W_CQ15_r2`, `b2_W_CQ20_r2`, `b2_W_GQ10_r2` and `b2_W_CQ02_r2`. On N they are `b2_N_GQ10_r1`, `b2_N_GQ07_r1`, `b2_N_GQ14_r1`, `b2_N_CQ01_r2`, `b2_N_CQ15_r2`, `b2_N_CQ18_r2`, `b2_N_GQ14_r2`, `b2_N_GQ10_r2` and `b2_N_GQ13_r2`. The baseline is `~/projects/neo4j-field/semantic-pharma-b2-scratch/qh-read/audit-before-history.tsv`. The per-run diff, ids and counts only, is `~/projects/neo4j-field/semantic-pharma-b2-scratch/qh-read/audit-history-diff.tsv`.
- **Kit friction:** A `jq` comparison of the two count files was denied in `dontAsk` mode, so the lead compared them by hand. daz logged it as post-B2 kit friction.
- **Follow-ups:** C-12, the second model, started at 10:14:35Z on `eval/plans/c12.yaml`, with daz's 10:16Z ruling that it is not held.

## C-12

- **Delivered:** C-12 ran the second model, `claude-sonnet-5-5` on the Sonnet harness, on CQ09, CQ17, CQ24, GQ04 and GQ19. It ran each one on arms W, D and N in sections s1, s2 and s3, one run at a time. All 45 runs are ok and ended on `end_turn`. Every record carries manifest hash `eae38afe…45c2` from `runs-local/b2/c12-manifest.json`.
- **Scoring:** Extract did 15 runs per section with 0 failed, at `--max-calls 15`, on the default extractor config. It used the sealed schemas and the C-12 manifest. The audit, with the sealed `scored.yaml`, found 0 violations over 45 runs. Scores wrote 45 rows to `eval/results/c12/scores.csv`, with 0 unparsed facts and 0 of 288 SQL statements unparsed. The b2 report was rerun at $0 with its usual paths, and table 18 reads the c12 scores from beside the b2 folder. The go rules for `b2 b2a` and `b2 b2b` did not change.
- **Table 18, strict:** On the second model W is 0.800, D 0.800 and N 0.800 over 15 runs each. On the main model, on the same 5 questions, W is 0.800, D 0.800 and N 0.700. The report labels it a side comparison, apart from the hypotheses.
- **Spend:** Agent runs cost $4.24 against the $20 C-12 cap: $1.35 for s1, $1.50 for s2 and $1.38 for s3, each under the $6.66 section cap. Extraction made 45 gateway calls, which the run records do not price.
- **Rulings and BLKs:** daz ruled at 10:16Z that C-12 is not held. BLK-33 held s2 from 10:26:58Z to 10:28:56Z, because the untracked c12 results would trip the manifest tree check. daz's ruling, option (a) as in BLK-32, added `/eval/results/c12/` to the main checkout's exclude, with no commit and no tag move.
- **Departures from the plan:** None.

## R10

- **Frozen at:** 2026-11-29T10:58:03Z, by daz's ruling on R10. The B2 scores are frozen: B2.a, B2.b and C-12, strict only, with the go rules passed and table 18 filled. The O-16 relaxed rescore is post-B2 backlog and does not reopen them.
- **Delivered:** Commit `3ba062fc52b6827f097caa7011c3fdbf73046cb5` on b2, at 11:06:53Z, copies the sealed `run/` folder into `docs/b2/questions/`. It holds `dev.yaml`, `scored.yaml` and 48 files in `schemas/`, so 50 paths. The lead listed the staged paths before the commit. No live env, credential, transcript or Codex log is in it.
- **Hash check:** `diff -r` against the sealed `run/` folder is empty. The lead ran `uv run pharma-score scores --results-dir <empty scratch folder> --schemas docs/b2/questions/schemas --manifest runs-local/b2/b2-manifest.json` at $0. It passed its holdout check, so the copied folder hashes to `7e9cf917…a87`, the manifest's `holdout_sha256`. It then stopped on the empty results folder, as expected.
- **Rulings and BLKs:** No BLK. daz tells quick and toq, because B3 pool authors must not read `docs/b2/questions/`.

## C-13

- **Delivered:** `docs/b2/write-up.md` copies the tagged report's 39-question tables, which are the code-of-record view. The 38-question headline is cited by reference to MAIN `docs/runs/b2-report.md`, under daz's 11:17:40Z ruling.
- **Headline provenance:** quick computed the 38-question figures with the tagged `report.py` functions on the tagged `scores.csv`, with the 6 CQ19 rows dropped. The scripts are in the B2 scratch folder: `cq19-out/draft2.py`, sha256 `a78afb57…dbffd`, and `cq19-out/headline.py`, sha256 `98060cda…c89b5`. daz checked both hashes, and MAIN `b2-report.md` section 5 cites them at main e2bc5aab. The write-up gives the full hashes and the command.
- **Denied calls:** At 11:16Z, `shasum -a 256` and `bash` on the lead's `cq19-out/filter-cq19.sh` were denied in `dontAsk` mode. The lead did not retry either one. daz ruled that nobody runs the filter for the lead. The script stays unrun in scratch.
- **Departures from the plan:** daz's 11:15:21Z route, the tagged CLI on a filtered copy, was replaced at 11:17:40Z after the denial. A tagged-CLI 38-question report is post-B2 backlog.

## B-9

- **Delivered:** The report and the go rules are on b2. The report came in parts: `r-report-core`, `r-report-effort`, `r-report-routes`, `r-report-groups`, `r-report-failures`, `r-report-layer`, `r-report-disclose` and `r-report-tail`. The go rules came in `r-go-rules`. The last branch, `r-report-tables`, merged at b2 38970ba at 02:07:36Z. It adds table 15, which compares the two extractions, table 18, which compares the second model, and the C-12 plan file.
- **Spend:** $0. Every B-9 branch is offline, and its tests use synthetic records only.
- **Rulings and BLKs:** No BLK. At 01:51Z the lead kept the pinned eval line budgets and widened the cut paths for `r-report-tables` across `src/pharma_eval/scoring/` and the eval tests. Its round 0 review was APPROVED with one nit, the table 15 guard, which a nit pass fixed.
- **Departures from the plan:** The go rules merged during the C-4 pilot, and the lead held that merge until the run ended. `r-report-tables` merged on a b2 that had moved only by docs.
- **Follow-ups:** `s-section-scope` makes the go rules and the infra stop count per section, under pre-tag items S-2 and S-3. A named import in `report.py` is under "Later" in the audit log.
