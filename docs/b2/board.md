# B2 board

| Branch | Track | Brief | Owned paths | State | Tip | Round |
|---|---|---|---|---|---|---|
| wp/l-certified-nodes | L (B-5 part 4) | docs/b2/briefs/l-certified-nodes.md | shared/certified.py, shared/tool_contract.py; pharma_semantic/neo4j/; databricks/functions.py; semantic/neo4j/, semantic/databricks/; three knowledge YAML files; agent/prompts.py; contracts/tools.md; shared/knowledge.py and databricks/tools.py for unused re-exports (08:10Z); docs/b2/business-spec.md (07:58:29Z) | Merged b2 (47e5950) and fixed the spec (13d5779). Round 0 APPROVED at 13d5779 with one nit (lost Select, placeholder and source-table checks). Nit pass at the builder | 13d5779 | 0 |
| wp/r-report-core | R (B-9 part 4, report part 1: tables 1 to 3, R3, R13) | docs/b2/briefs/r-report-core.md | scoring/report.py, scoring/cli.py, test_scores_report.py | Building from b2 08:11:00Z | - | 0 |
| wp/q-check-floor | Q (R1, validator part 5) | docs/b2/briefs/q-check-floor.md | scripts/b2/check_questions.py, its test | Building from b2 08:08:21Z | - | 0 |
| wp/s-leak-scan | S (R12, go rule G5) | docs/b2/briefs/s-leak-scan.md | scripts/b2/leak_scan.py, its test | Building from b2 08:06:37Z. Running it at the tag waits on BLK-9 | - | 0 |
| wp/r-sealed-inputs | R (R10, R11) | docs/b2/briefs/r-sealed-inputs.md | src/pharma_eval/agent/plan.py, tests for plan, bench and scoring cli | Building from b2 08:06:37Z | - | 0 |

**B-4 authoring, run 1:** started 2026-11-28T08:03:05Z from b2 af6e9ce, data hash `f9650b5a…98f1`. The Claude author (CQ) and the Codex authoring run (GQ, 2-hour timeout) are running. Expected finish is by about 10:05Z.

**Kit merge hold (operator, 07:27:56Z):** No new builder, reviewer, Codex run or CI wait. In-flight work finishes. `l-certified-nodes` parks unreviewed after its builder reports.

Kit merge checkpoint ready 2026-11-28T07:54:11Z

**Resumed 2026-11-28T07:58:29Z** at b2 f1a5c35, after the kit merge. The hold is lifted, and the B-4 go came with the ruling file `docs/b2/inputs/scope-1128/scope-1128.md`. Queued from it: `q-check-floor` (R1, after `q-check-rerun`), `s-leak-scan` (R12), the R10 runner follow-up and the R11 scoring defaults check.

**Stage O3** started 2026-11-28T05:23:59Z at b2 361ab55. BLK-2 and BLK-3 are closed. The three open branches are behind b2 by code, so each needs one asked-for `git merge b2` after its review.

**Merged in O3:** `q-business-spec-2` (B-3) at b2 3b47ff2, from reviewed tip 65728c0, CI run 46112495506. `q-check-facts-2` (validator part 2) at b2 cd8d6be, from reviewed tip 0121efb, nit pass APPROVED at 9d6dfa9, CI run 46112838926. `r-input-manifest-2` (B-9 part 2) at b2 642ebc3, from reviewed tip 99a6e6c, nit pass APPROVED at 6eacadc, merged tip 3257165, CI run 46113260850. `q-check-mix` (validator part 3) from reviewed tip 7c95ee6, nit pass APPROVED at c1d6ebe, CI run 46114933216. `s-extract` (B-7 part 2) at b2 ae3628e, from reviewed tip 9aebce2, merged tip 78afde8, CI run 46116059149. `c-federation-check` (C-2 script body) at b2 00d28f3, from reviewed tip 5cdb7d6, merged tip d7b27cc, CI run 46116795080. The C-2 live run was refused at 06:33:53Z on two missing settings (BLK-7). `l-metadata-graph` (B-5 part 3) at b2 cce3962, from reviewed tip 60421d6, nit pass APPROVED at 3b144c5, merged tip 5f33ba2, CI run 46117721264. `r-bench-run` (B-9 part 3) at b2 9fc5983, from reviewed tip 1c47a99, merged tip 3d53607 after two asked-for `git merge b2`, CI run 46118502611. `s-scores` (B-7 part 3) at b2 458f012, from reviewed tip 714ab38, round 1 APPROVED at 8f96575, nit pass APPROVED at 714ab38, merged tip 176dda1, CI run 46121370358. `q-check-rerun` (validator part 4) at b2 2b70c20, from reviewed tip be4d274, round 0 APPROVED with no nits, CI run 46123800258.

**Queued, Track Q:** `q-check-rerun` follows `q-check-mix` on the same file. `docs/b2/author-examples.md` is written. `q-check-shapes` merged at b2 dce811b. `q-regenerate-data` merged at b2 c8e530f, and the live data run is done (manifest hash `f9650b5a…98f1`). B-4 authoring was on hold from 06:16:33Z. The hold was lifted at 07:58:29Z by the operator's go. The Claude author started at 06:14:32Z was stopped at 06:16:33Z. Its partial files stay unused in its sealed folder. The Codex run never started (BLK-5). `q-check-rerun` (validator part 4) goes on as tooling.

**Queued, Tracks R and L:** `l-one-sql-tool` merged at b2 aabde3b. `l-certified-sql` merged at b2 a8bf6de. `r-plan-model` merged at b2 3641423. `l-metadata-graph` merged at b2 cce3962. Next in L: `l-certified-nodes` (certified query nodes, `get_context` output, the knowledge text that names the dropped tools). It is building. Next in R: the report code on simulated scores, with the infra stop at phase start and the G6 check brought back, after `s-scores`. Lead docs fix after `r-bench-run` and `l-metadata-graph` merge: the walkthrough lines on `supply.py` and the arm N tool list. `r-input-manifest-2` merged at b2 642ebc3. Next in R: the `pharma-bench` command branch.

**Queued, Track X (B-10 rows):** (1) Databricks build output (commit none of `sql/`, `metric_views/` or `deploy_plan.json`; the deploy builds the plan in memory), paired with the `deploy_layers.py` body for C-3. It waits for `s-extract`, because `scoring/auditor.py` reads those outputs. (2) Databricks governance as hand-written `.sql` files, after (1) on the same compile code. (3) The Neo4j model row (hand-written load statements), after `l-certified-nodes`. (4) The lint trackers, when their counts reach zero.

**Queued, Track S:** `s-compare` merged at b2 032b3fa. `s-extract` merged at b2 ae3628e. `s-scores` merged at b2 458f012. Next, after the kit merge: `s-b1-schemas` (B-6, data only), then O-27 and O-28. Track X row (1) no longer waits on `s-extract`.

**Totals:** not measured. The fast check prints no counts, and `find -exec wc` was denied. From `wc -l` on the source trees at f418b83: eval about 8,700 against 3,400, semantic about 13,000 against 5,100, data about 5,800 against 2,200. Every branch in those packages must not raise the package count. At the merge, `l-certified-sql` netted -418 semantic source lines.
