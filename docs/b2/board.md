# B2 board

| Branch | Track | Brief | Owned paths | State | Tip | Round |
|---|---|---|---|---|---|---|
| wp/c-federation-check | Phase 4 (C-2 script body) | docs/b2/briefs/c-federation-check.md | scripts/live/federation_check.py, its test | APPROVED at 5cdb7d6 (round 2); merged b2 again at d7b27cc for ae3628e; builder CI wait running | d7b27cc | 1 |
| wp/s-scores | S (B-7 part 3) | docs/b2/briefs/s-scores.md | scoring/ route, answer_schema, compare, extract, scores, cli, scoring_files, sql_facts; records.py SCORES_COLUMNS; the scoring test files the brief names | building | - | 0 |
| wp/l-metadata-graph | L (B-5 part 3) | docs/b2/briefs/l-metadata-graph.md | pharma_semantic/neo4j/; semantic/neo4j/; shared/tool_contract.py; agent/prompts.py; eval/config/arms.yaml; contracts/tools.md; tests/pharma_eval/test_tools.py | return check ok (CI 46116543611); in review | 60421d6 | 0 |
| wp/r-bench-run | R (B-9 part 3) | docs/b2/briefs/r-bench-run.md | pharma_eval/bench.py; agent cli, cli_options, plan, manifest, runner; docs/pipeline.md, docs/walkthrough.md; tests/pharma_eval/; agent/ for deletions (not prompts.py) | test ratio pass (ruling 06:33Z), not pushed | 91c19e6 | 0 |
| wp/q-check-rerun | Q (B-4 tooling, validator part 4) | docs/b2/briefs/q-check-rerun.md | scripts/b2/check_questions.py, its test | Blocked, BLK-6: CI red at 7ff0eea only on the pinned duck import test | 7ff0eea | 0 |

**Stage O3** started 2026-11-28T05:23:59Z at b2 361ab55. BLK-2 and BLK-3 are closed. The three open branches are behind b2 by code, so each needs one asked-for `git merge b2` after its review.

**Merged in O3:** `q-business-spec-2` (B-3) at b2 3b47ff2, from reviewed tip 65728c0, CI run 46112495506. `q-check-facts-2` (validator part 2) at b2 cd8d6be, from reviewed tip 0121efb, nit pass APPROVED at 9d6dfa9, CI run 46112838926. `r-input-manifest-2` (B-9 part 2) at b2 642ebc3, from reviewed tip 99a6e6c, nit pass APPROVED at 6eacadc, merged tip 3257165, CI run 46113260850. `q-check-mix` (validator part 3) from reviewed tip 7c95ee6, nit pass APPROVED at c1d6ebe, CI run 46114933216. `s-extract` (B-7 part 2) at b2 ae3628e, from reviewed tip 9aebce2, merged tip 78afde8, CI run 46116059149.

**Queued, Track Q:** `q-check-rerun` follows `q-check-mix` on the same file. `docs/b2/author-examples.md` is written. `q-check-shapes` merged at b2 dce811b. `q-regenerate-data` merged at b2 c8e530f, and the live data run is done (manifest hash `f9650b5a…98f1`). **B-4 authoring is on HOLD** (operator ruling, 2026-11-28, recorded 06:16:33Z) until the operator's go and the re-pin of the author and key checker agent files. No question author, key checker or Codex run starts. The Claude author started at 06:14:32Z was stopped at 06:16:33Z. Its partial files stay unused in its sealed folder. The Codex run never started (BLK-5). `q-check-rerun` (validator part 4) goes on as tooling.

**Queued, Tracks R and L:** `l-one-sql-tool` merged at b2 aabde3b. `l-certified-sql` merged at b2 a8bf6de. `r-plan-model` merged at b2 3641423. `l-metadata-graph` is building. Next in L: `l-certified-nodes` (certified query nodes, `get_context` output, the knowledge text that names the dropped tools). Lead docs fix after `r-bench-run` and `l-metadata-graph` merge: the walkthrough lines on `supply.py` and the arm N tool list. `r-input-manifest-2` merged at b2 642ebc3. Next in R: the `pharma-bench` command branch.

**Queued, Track X (B-10 rows):** (1) Databricks build output (commit none of `sql/`, `metric_views/` or `deploy_plan.json`; the deploy builds the plan in memory), paired with the `deploy_layers.py` body for C-3. It waits for `s-extract`, because `scoring/auditor.py` reads those outputs. (2) Databricks governance as hand-written `.sql` files, after (1) on the same compile code. (3) The Neo4j model row (hand-written load statements), after `l-certified-nodes`. (4) The lint trackers, when their counts reach zero.

**Queued, Track S:** `s-compare` merged at b2 032b3fa. `s-extract` merged at b2 ae3628e. `s-scores` is building (route score, extract command, new scores). Next: `s-b1-schemas` (B-6, data only), then O-27 and O-28 after `r-bench-run`. Track X row (1) no longer waits on `s-extract`.

**Totals:** not measured. The fast check prints no counts, and `find -exec wc` was denied. From `wc -l` on the source trees at f418b83: eval about 8,700 against 3,400, semantic about 13,000 against 5,100, data about 5,800 against 2,200. Every branch in those packages must not raise the package count. At the merge, `l-certified-sql` netted -418 semantic source lines.
