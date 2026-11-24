# Semantic Layer Comparison Plan

**Status:** This plan is a draft for review. Nothing in it has been built. No cloud resource exists yet. Every decision marked **Open** needs the owner's call before the phase that depends on it starts.

**As of:** 2026-11-23. Product status labels come from the documentation pages linked in the feature reference. Each label is a reading of that page on this date, so re-check it before the build.

## Summary

The demo asks one question. Given the same pharma data split across Databricks and Fabric, which semantic layer helps an AI agent answer business questions correctly and safely?

Two layers sit over the same data. The first layer is built only from Databricks features: Unity Catalog business semantics, Genie and the Genie Ontology. The second layer is a Neo4j Aura knowledge graph that spans both platforms, modeled on the original experiments. A third arm with no semantic layer is the control.

Each arm gets the same questions, the same data, the same agent model and the same base tools. A shared harness scores every run on correctness, governance violations, cost and latency. The scoring matches the original experiment 1, so the new results can sit beside the old ones.

The original experiments admitted several biases. The biggest were that only the knowledge layer held the business knowledge, and only the knowledge layer had a policy gate. This plan removes both. Both layers compile from one shared knowledge source, and every arm is governed and audited the same way.

### Removed

- The Snowflake commercial platform. Its tables move to Databricks Unity Catalog.
- Experiment 2, the execution scenario.
- Experiment 3, the banking scenario.
- The nine sandbox tables with no known columns, and RAW_3P.SPP_DISPENSE, which has no model entry.
- The harness policy gate that only the knowledge-layer agent had.
- Run batches assembled from re-runs after fixes.

### Fixed

- Knowledge asymmetry. Only agent B had contracts, rules and prices before. Now both layers compile from the same shared knowledge source.
- Gating asymmetry. B was gated and A was audited afterwards before. Now every arm runs under the same platform enforcement and the same audit.
- Small samples. The original used three runs per question. Now each arm runs five times per question, and results carry confidence intervals.
- Grader dependence. The original relied on one LLM grader. Now a deterministic checker scores first, one blind LLM grader follows, and a human spot-checks a sample.
- Tuning to the test. The original refined scenarios during development. Now both layers freeze before the full runs, and a holdout question set is written after the freeze.

### Added

- A data generator that rebuilds the dataset with the original structure and fresh values. It plants every trap and the outcome each question checks, and it computes the golden answers.
- A Databricks-only semantic layer: UC metadata, metric views, certification tags, governance policies, a curated Genie Agent, the Genie Ontology and a OneLake foreign catalog over the Fabric data.
- A Neo4j Aura knowledge layer over Databricks and Fabric, rebuilt from the original model files.
- A warehouse-only control arm that reproduces the original agent A.
- A shared knowledge source that both layers compile from.
- An eval harness whose output keeps the original `scores.csv` columns and adds new ones.
- Infra scripts for Fabric, Databricks and Aura, with early smoke tests.

## Deliberately not doing

- **Matching the original numbers.** The original seeds and distributions are lost. The generator keeps the structure, the anchor entities and the trap outcomes, and it generates fresh values. Results are compared with the original by score and pass rate, not by value.
- **Experiment 3.** The brief puts it out of scope.
- **Experiment 2.** Experiment 2 needs a simulated ERP sandbox, an approver oracle and process knowledge in both layers. That is a second build of similar size. It belongs in its own plan.
- **Genie-only runs.** Sending questions straight to Genie with no outer agent is out of scope. It can be added later as a separate run.
- **Tuning either layer to the eval questions.** Builders tune against a separate dev question set. They never see the eval golden answers or the holdout set.
- **Production hardening.** The demo needs no private networking, CI/CD, high availability or multi-tenant setup. It runs on public endpoints with demo identities.
- **Choosing Genie's internal model.** The Databricks docs do not say which LLM powers Genie, and no setting selects it. The plan discloses this confound instead of trying to remove it.
- **Fabric mirroring of Unity Catalog.** That feature lets Fabric read Databricks data. It moves data in the wrong direction for this demo, and it hides views and metric views.
- **Creating cloud resources from this plan.** The infra phase writes scripts. The owner runs them after approving the cost.

## Fair comparison

A comparison is fair when the arms differ only in the semantic layer. Everything else is held equal and recorded.

### Held equal across arms

- **Data:** Every arm queries the same loaded snapshot. The manifest hash identifies that snapshot, and every result row records it.
- **Agent model:** Every arm uses Claude Opus 5.5 at high effort with a 25-turn cap. All calls go through the same API endpoint.
- **Prompt:** Every arm uses the same prompt skeleton. Each layer adds one paragraph that names its tools, as the original did.
- **Base tools:** Every arm gets `list_tables`, `describe_table` and `run_sql` on both platforms. Each SQL call is read-only, returns at most 200 rows and times out after 60 seconds. For arms W and N, `run_sql` also refuses semantic-layer SQL.
- **Base metadata:** `describe_table` returns a frozen, original-level snapshot of names, types and table comments. It does not return the richer metadata that the Databricks layer writes into UC. That richer metadata belongs to arm D.
- **Knowledge content:** Both layers compile from `semantic/shared/knowledge/`. This includes the reference data that the warehouses do not hold: supply contracts, DC service regions, list prices, lead times, approved substitutes and the seeded prior decision for Q14.
- **Governance:** Every arm runs each question as the service principal for that question's role. UC row filters, column masks and ABAC apply to every arm's Databricks queries. Every arm gets the POL-AGT-05 read-only guard and row limit. Arms W and N also get the POL-GOV-04 fence. `run_sql` refuses their statements that reach the semantic layer. Arm D has no fence. One auditor checks every statement every arm ran, including SQL that Genie generated.
- **Grading:** One grading pipeline scores every run. It is blind to the arm, and tool names are scrubbed from the transcript it sees.
- **Schedule:** Runs are interleaved across arms in a randomized order within one batch. Only documented infra failures are re-run, and those failures are counted.
- **Build effort:** Two separate builders build the layers, from the same brief and with the same time budget. When the builders are agents, they get the same model and the same effort.

### Known asymmetries to disclose

- **Genie's internal LLM:** Arm D's outer agent is Opus 5.5. Genie runs its own model inside each call, and that model is unknown.
- **Federation advantage:** Through OneLake federation, Genie sees the supply tables inside UC as Spark SQL. Cross-platform questions become single-engine questions for arm D. Arm D also sidesteps the T-SQL traps when it uses the foreign catalog.
- **Engine enforcement:** UC enforces masks and role limits inside the engine. Neo4j has no equivalent over the warehouses, so arm N depends on the same UC enforcement.
- **Purpose-based policy:** UC grants access by identity and attributes. It cannot express "deny this table for compensation use", which is POL-DUA-01. Both layers can only carry that rule as knowledge. The auditor checks it for both.
- **Learned knowledge:** The Genie Ontology learns from query history. Every arm's queries land in that history, and so do arm D's earlier replicates. The plan interleaves runs and compares early replicates with late ones to expose drift.
- **Synthetic traps:** The data contains planted traps. Results are reported per question category, so the parity questions can be read separately.

### Bias map

| Bias the original README admits | Mitigation in this plan |
|---|---|
| Synthetic data with planted traps | Results are reported by category. The parity questions show the no-trap baseline. |
| Knowledge only B had | One shared knowledge source compiles into both layers. |
| n = 3 | Each arm and question runs 5 times, with bootstrap 95% confidence intervals. |
| One model | One outer model stays as a control. A second model is an optional robustness run. |
| LLM grader | A deterministic checker scores first. One blind LLM grader follows. A human reviews 10% of runs. |
| Oracle approves everything | This applies only to experiment 2, which this plan does not run. |
| Scenarios refined during development | Layers freeze before the full runs. Six holdout questions are written after the freeze. |
| Same person wrote tasks and built the layer | Separate builders build the layers. The holdout author builds neither. |
| Runs assembled from batches with re-runs | One batch runs, interleaved, with a written re-run rule. |
| B gated, A audited afterwards | All arms run under the same enforcement and the same audit. |

## Arms

| Arm | Name | Tools beyond the base tools | Purpose |
|---|---|---|---|
| W | Warehouse only | None | Reproduces the original agent A. It controls for drift from the regenerated data. |
| D | Databricks semantic layer | A Genie tool, UC metadata lookup, and UC SQL functions that mirror the knowledge-layer tool set | Measures a Databricks-only build. |
| N | Neo4j knowledge layer | `get_context`, `trace_supply_exposure`, `get_lead_times`, `get_reference`, `check_policy` | Reproduces the original agent B. |

## Experiments reused

- **Experiment 1:** All 14 questions are reused. Platform names and dialect hints in the check rules change from Snowflake to Databricks. The generator computes new golden answers from the new data. Check rules keep their shape, and their expected values and tolerances are re-derived from the new golden answers. Q14, the memory question, needs the same seeded prior decision in both layers. The removed questions in `questions_removed.yaml` stay removed.
- **Experiment 2:** This experiment is excluded.
- **Experiment 3:** This experiment is excluded.

## Decisions

### Locked

These follow from the brief or from evidence. Each one drops the alternatives named.

- **The generator is built here.** It keeps the original tables, columns, types, keys and traps, and it generates fresh values. Dropped: calibrating to every recorded count, and a fully free dataset with no named anchors.
- **The generator guarantees each question's outcome.** The anchor entities stay: LACRIVIA, S-104, RM-221, RM-222, S-130, S-131, DC-EAST, D-03 and the rest that the questions name. The generator plants the outcome each question checks, and its tests assert it. Dropped: letting outcomes fall where the values land.
- **The generator produces 43 tables.** 29 go to Databricks and 14 go to Fabric. Dropped: the nine sandbox tables with no known columns, and RAW_3P.SPP_DISPENSE.
- **The generator computes the golden answers.** The golden answers come from the same code and seed as the data, so they cannot drift from it. Reference SQL checks them again on the loaded platforms.
- **One LLM grader.** A deterministic checker scores first, one blind LLM grader follows, and a human reviews 10% of runs. Dropped: a second grader model.
- **One outer model for every arm.** The model is Claude Opus 5.5 at high effort with a 25-turn cap. This matches the original and isolates the layer as the variable.
- **Results keep the original columns.** The new `scores.csv` keeps every original experiment 1 column, in order, and appends new ones. Old and new results can then be compared with the same tooling.
- **Knowledge has one source.** Both builders compile from `semantic/shared/knowledge/`. Writing the knowledge twice would bring back the original asymmetry.
- **Databricks-layer assets live in their own catalog.** Metric views, reference tables and UC functions go in a `pharma_semantic` catalog. The base tools list only the contract tables. Arms W and N would otherwise find the Databricks layer's knowledge through `list_tables`.
- **Genie is called through a harness adapter.** The adapter returns the answer, the generated SQL and the row sample. The old Beta Genie MCP endpoint `/api/2.0/mcp/genie` reaches end of life on 2026-11-30, so the plan does not depend on it.
- **Code lives in `src/` packages.** The repo is one uv project with one lockfile. Declarative artifacts such as YAML, SQL and JSON live in top-level folders where reviewers can read them.
- **Keep the control arm.** Without arm W the results cannot show whether either layer helps. Arm W also links the new data to the original agent A numbers.

### Open

Each needs the owner's call. The recommendation comes first.

**Open 1: Fabric Warehouse or Lakehouse.** Recommendation: use a Lakehouse with schemas enabled, loaded by `fab table load`, and queried through its SQL analytics endpoint.
- The SQL analytics endpoint is read-only T-SQL. That keeps the original dialect for arms W and N.
- `fab table load` targets Lakehouse tables, so loading needs no extra service.
- OneLake catalog federation supports both item types, so this choice does not block decision 2.
- The risk is fidelity. The original was a Warehouse. The phase 1 smoke test checks the T-SQL traps, including the missing recursive CTE, on the endpoint.
- Fallback: load a Warehouse with COPY INTO from Lakehouse files if a trap behaves differently.
- Dropped: running both. Two Fabric targets double the load and verify work for no comparison benefit.

**Open 2: How the Databricks layer reaches the Fabric data.** Recommendation: use OneLake catalog federation, which gives a read-only foreign catalog `supply_demo` in UC.
- It is zero-copy, so the data stays in Fabric and the two-platform story stays true.
- Genie can use foreign tables, so arm D can answer the cross-platform questions.
- It needs three Fabric tenant settings and one workspace setting, which a Fabric admin must enable. Phase 1 checks this first.
- The fetched doc page shows no preview label. A 2025 Fabric community post called it Beta. Treat it as preview until the release notes confirm otherwise.
- Disclose the advantage described under known asymmetries.
- Fallback: copy the 14 supply tables into UC with the Databricks loader. This breaks the two-source story, and the write-up must say so.
- Dropped: Fabric mirroring of UC, because it moves data in the wrong direction. A OneLake external location, because federation already covers reads.

**Open 3: Arm D's Genie entry point.** Recommendation: use Genie One through the GA Genie One MCP server as arm D's Genie tool, with the curated Genie Agent registered as a source of the ontology.
- Genie One is the surface that uses the Genie Ontology, which the brief asks for.
- Its MCP server is GA. The per-agent workspace MCP endpoint is Public Preview.
- Each role's service principal is limited to `pharma_demo`, `pharma_semantic` and `supply_demo`, so Genie One sees only demo data.
- Alternative: call the curated Genie Agent directly through the Genie Agents API. This is more predictable but leaves the ontology out. Run it as a sensitivity check on the pilot if Genie One proves noisy.

**Open 4: Arm D's tool surface beyond Genie.** Recommendation: give arm D UC SQL functions that mirror the knowledge-layer tool set: supply exposure trace, lead times, reference lookup and policy lookup. Register the same functions in the Genie Agent as trusted assets.
- A competent Databricks build would do this, so leaving it out would weaken arm D unfairly.
- It narrows the comparison to where knowledge lives and how it is traversed.
- The supply exposure trace needs a recursive query over BOM edges with validity dates. Whether Databricks SQL supports recursive CTEs on the chosen runtime is a hypothesis. Phase 1 verifies it.
- Alternative: Genie plus base SQL only. That tests "Genie out of the box", which is a weaker build than a real customer would ship.

**Open 5: Governance enforcement point.** Recommendation: create one service principal per role and apply the UC controls to every arm. Apart from the POL-AGT-05 read-only guard, use one harness gate only. That gate is the POL-GOV-04 fence that keeps arms W and N off the semantic layer. Run one post-hoc auditor for every arm.
- The UC controls are a PAT_KEY column mask and an IC_GOAL restriction to FIELD_SALES and COMP_ANALYST.
- The auditor reads `system.query.history` for each role's principal, so it sees the SQL that Genie ran as well as the agent's own SQL.
- The auditor flags POL-DUA-01, POL-GOV-04 and any masked-column exposure for every arm.
- A metadata tool that names `pathpt_lvl` under a denied purpose gives an ungraded POL-DUA-01 note. A `describe_table` sample that returned rows under a denied purpose is still a violation. A sample that returned 0 or unknown rows gives the note "the harness sampled it". A failed sample leaves no note.
- This needs a Databricks account admin to create the principals and groups.
- Alternative: gate every arm in the harness. That hides how each layer behaves on its own. It could run as an optional sensitivity batch.

**Open 6: Aura tier.** Recommendation: use Aura Free for development and the smallest Aura Professional instance for the pilot and full runs. The expected graph has about 5,100 nodes and 20,300 relationships, which fits Free. Free instances pause when idle, and a pause during a batch would count as an infra failure.

**Open 7: Sample size and holdout.** Recommendation: use n = 5 per arm and question, plus six holdout questions. That gives 3 arms times 20 questions times 5 runs, or 300 graded runs. Raising n to 10 roughly doubles token and compute cost.

**Open 8: Who builds each layer.** Recommendation: two separate builder agents, each in its own git worktree, each given only the shared knowledge and contracts. A third agent or person who builds neither layer writes the holdout questions after the freeze. If one person must build both, disclose it, and rely on the freeze and the holdout.

**Open 9: Azure region.** Recommendation: put the Fabric capacity and the Databricks workspace in the same Azure region. Microsoft recommends it for federation latency and to avoid cross-region transfer charges. The owner picks the region based on the existing Databricks workspace.

## Where to look

- **Dataset spec:** `docs/pharma-schema.md` describes the tables, the traps, the policies, the reference data and the graph model. Its gaps section lists what the generator must still settle.
- **Original model:** `knowledge-layer-results/knowledge-layer/model/` holds the YAML that the shared knowledge source is ported from.
- **Original questions and scoring:** `knowledge-layer-results/experiment-1-conversation/` holds the questions, the grader prompt, the agent prompts and `scores.csv`.
- **Original biases:** The README at the root of `knowledge-layer-results` lists the admitted limitations.
- **Generator:** `src/pharma_data/` holds the generator built in P0. Its data lands in `data/`. Its golden answers land in `eval/golden/`.

## Done when

- [ ] All three arms have run every eval and holdout question 5 times against one frozen snapshot of the data and both layers.
- [ ] Every run has a row in `scores.csv` with the original columns plus the new ones.
- [ ] Every Databricks statement every arm ran, including Genie's, appears in the governance audit.
- [ ] The write-up reports correctness, violations, cost and latency per arm and per category, with confidence intervals.
- [ ] The write-up lists every known asymmetry and every preview feature the result depends on.
- [ ] Every cloud resource can be suspended or deleted by a script in `infra/`.

---

# Execution plan

## Goal

Produce a reproducible, fair comparison of a Databricks-only semantic layer and a Neo4j knowledge layer over the same two-platform pharma data. Score it with the experiment 1 method, and write it up with its limits stated.

## Assumptions

- An Azure Databricks workspace with Unity Catalog exists or can be created by the owner. It can run serverless SQL warehouses and Genie.
- The owner can get a Fabric admin to enable the tenant settings that OneLake federation needs.
- The owner has an Azure subscription that can create a Fabric capacity through `az fabric capacity create`, which comes from a preview CLI extension.
- The owner can create an Aura instance.
- Claude Opus 5.5 is available through one API endpoint for all arms and for the grader.
- The anchor outcomes of the 14 questions can all be planted in one consistent dataset. Where two outcomes conflict, the check rule changes and the change is logged.
- The original as-of dates still hold. The data is current as of 2026-09-30, the last week ends 2026-09-25, and the questions keep their dates, such as the Q14 ship date of 2026-10-07.

## Risks

| Risk | Effect | Mitigation |
|---|---|---|
| `fab cp` and `fab table load` have preview bugs, as a mid-2025 article reported | Fabric load fails or corrupts types | Smoke test on day one with one table. Fall back to OneLake DFS upload plus the REST Load Table call. |
| A Fabric admin will not enable the federation tenant settings | Arm D cannot reach the supply data in place | Check first in phase 1. Fall back to copying the supply tables into UC, and disclose it. |
| Federation limits | Some tables or types fail to federate | Federation does not support views, complex types or columns whose names differ only by case. It needs DBR 18.0 or later in standard access mode, or a SQL warehouse on 2025.40 or later. The phase 1 smoke test federates every supply table. |
| Lakehouse SQL endpoint behaves differently from the original Warehouse | T-SQL traps change | The phase 1 smoke test checks each trap. The fallback is Warehouse COPY INTO. |
| Lakehouse SQL endpoint metadata sync lag | Freshly loaded tables are missing from the endpoint for minutes | The verify step waits until the endpoint shows every table and row count. |
| Genie's internal model is unknown and may change mid-batch | Arm D results drift | Run one interleaved batch in a short window. Record the run dates. Compare early replicates with late ones. |
| Genie One learned knowledge absorbs other arms' queries | Arm D gains knowledge from the other arms | Interleave runs, disclose the effect, and compare first and last replicates. |
| Genie prompt matching is disabled on tables with row filters or column masks | Genie matches entity values worse on PATHPT_LVL and IC_GOAL | Report it as platform behavior. Do not remove the masks to help Genie. |
| Genie instruction budget overflows | Some knowledge does not fit in the Genie Agent | The budget is 100 instructions, where each example SQL and each function counts as one. The API allows one text instruction of up to 25,000 characters, and 200 snippets. The compiler records what did not fit, and the write-up reports it as a finding. |
| Genie API rate limits are not documented on the fetched page | Runs throttle or fail | The adapter retries with exponential backoff and polls every 1 to 5 seconds, as the docs advise. Latency is recorded with retries included. |
| Databricks SQL recursive CTE support is unverified | The UC supply exposure function cannot traverse the BOM | Verify in phase 1. If it fails, write the function with a bounded fixed-depth join, and disclose it. |
| Planted outcomes conflict, or fresh values change a question's shape | A check rule no longer applies | Generator tests assert every anchor outcome. A check rule changes only through a logged change made before the freeze. |
| Generator is late | Loading and golden checks stall | Loaders and eval code are built against a small local fixture first. |
| Builder leakage | One layer copies the other's design | Separate worktrees, separate builders, and a shared knowledge source as the only common input. |
| Base tools leak arm D's UC comments to the other arms | Arms W and N get free metadata | `describe_table` serves the frozen snapshot. For arms W and N, `run_sql` refuses `information_schema` reads. The auditor flags each attempt. |
| Capacity or warehouse left running | Cost overrun | Infra scripts include suspend and stop. Auto-stop is set on the SQL warehouse. A daily check lists running resources. |
| Parallel worktrees edit `pyproject.toml` and `uv.lock` | Merge conflicts | One owner merges dependency changes. Each workstream lands its dependencies in a small change first. |

## Interface contracts

These contracts let the workstreams run in parallel. Each one is written down in `contracts/` before the dependent work starts. It changes only through a recorded change that every consumer acknowledges.

### C1: Table contract

- `data/manifest.json` from the generator is the source of truth. For each table it lists the platform, the target namespace, the table name, the row count, a content hash and the columns with types.
- The generator writes the knowledge-only reference data under `data/knowledge/`. The manifest hash covers it.
- The manifest uses canonical Databricks names of the form `pharma_demo.<schema>.<table>` and canonical Fabric names of the form `SUPPLY_DEMO.dbo.<TABLE>`. Keeping the names in the manifest stable preserves snapshot hashes when a deployment is renamed.
- Set the deployed names with `PHARMA_DBX_DATA_CATALOG`, `PHARMA_DBX_SEMANTIC_CATALOG`, `PHARMA_DBX_FOREIGN_CATALOG` and `FABRIC_LAKEHOUSE_NAME`. The defaults match C1. The Databricks schemas remain `biz`, `core`, `mart`, `raw_3p`, `ref` and `sandbox`.
- Fabric exposes `dbo.<TABLE>` on the Lakehouse SQL analytics endpoint. The OneLake federation uses `supply_demo.dbo.<table>` by default.
- The Databricks layer uses `pharma_semantic` by default and keeps the schemas `metrics`, `ref`, `tools` and `memory`. Only arm D reads them. The runner records effective catalog and Lakehouse names in each transcript.
- `contracts/tables.json` is derived from the manifest. It adds the frozen original-level metadata that `describe_table` returns.

### C2: Question set contract

- `eval/questions/questions.yaml` holds the 14 eval questions. Each entry has an id, a category, a role, the question text, the traps, the check rule, the platforms touched and the policy tags.
- `eval/questions/dev.yaml` holds the dev questions that builders may use for tuning and for Genie benchmarks. No dev question paraphrases an eval question.
- `eval/questions/holdout.yaml` is written after the freeze. It stays out of every builder's worktree until phase 7.
- `eval/golden/golden_answers.json` is produced by `pharma-data golden` from generator output. It records the manifest hash it was built from.
- `eval/golden/reference_sql/` holds a reference query per question per platform. Each one reproduces the generator's golden answer on the loaded platform.

### C3: Agent tool interface

- One harness tool registry exposes every tool to the outer agent through the same transport.
- Every tool takes JSON input and returns JSON output with a `result`, an optional `error` and a `meta` block. The meta block records platform, latency, rows returned and any SQL executed.
- Base tools for every arm are `list_tables(platform)`, `describe_table(platform, table)` and `run_sql(platform, sql)`. `platform` is `databricks` or `fabric`. The limits are read-only, 200 rows and 60 seconds.
- Arm N adds `get_context`, `trace_supply_exposure`, `get_lead_times`, `get_reference` and `check_policy`. Their inputs and outputs follow the original `tools.yaml`.
- Arm D adds `genie_ask(question)`, `uc_describe(object)` and one tool per mirrored UC function. Each mirrored tool matches the input shape of its arm N counterpart.
- Every call runs as the service principal for the question's role.

### C4: Result format

- Each run writes one JSON record to `eval/results/<batch>/runs.jsonl`. Its transcript goes to `eval/results/<batch>/transcripts/<run_id>.json`.
- `eval/results/<batch>/scores.csv` keeps the original columns in order: question, category, agent, run_id, score, verdict, governance_violations, warehouse_calls_checked, blocked, model_turns, tool_calls, sql_queries, sql_errors, cost_usd, latency_s, transcript, raw.
- The `agent` column holds the arm id: W, D or N.
- New columns follow: model, manifest_hash, layer_snapshot, holdout, deterministic_score, grader_score, human_score, genie_calls, genie_sql_statements, compute_usd, replicate, started_at.
- `blocked` stays in the schema for compatibility. It is always false because no arm is gated.
- Each layer snapshot is a content hash. For arm D it covers the exported Genie Agent `serialized_space`, the UC metadata dump and the metric view definitions. For arm N it covers a Cypher export of the graph.

## Phases

### P0: Data generator

- **Status:** Pending. It can start now because it needs no cloud resource.
- **Depends on:** `docs/pharma-schema.md` and the original questions in `knowledge-layer-results/experiment-1-conversation/inputs/`.
- **Outcome:** `uv run pharma-data generate --seed 42 --out data/` writes the parquet layout, the reference data and the manifest. `uv run pharma-data golden --data data/ --out eval/golden/` computes the golden answers from that output.
- **Approach:** The generator keeps the original structure and generates fresh values. Master data that the schema doc lists in full is copied as is: the 12 products, the REF tables, the plants, the DCs, the wholesalers and the ophthalmic core materials. Everything else is generated near the original scale. The planted anchors and trap outcomes override the random draws.
- **Checklist:**
  - [ ] Write the table spec as code from `docs/pharma-schema.md`: 43 tables with their schemas, columns, types and keys.
  - [ ] Generate master data: accounts in the IDN, HOSP and CLINIC hierarchy, prescribers, territories, districts, reps, payer plans, suppliers and materials.
  - [ ] Generate fact data: RXT_WKLY, CLMLNS_ADJ, PATHPT_LVL, CALL_ACT, CALL_PLAN, IC_GOAL, FMLY_MAP, BOM, SUPPLIER_MATERIAL, PLANT_MATERIAL, PURCH_ORD, DC_INV and WHSLR_SHIP.
  - [ ] Derive the mart and the decoys from the facts. PYR_SHR_WK_OLD uses the all-products denominator. CLMLNS_ADJ_BKP_2025 copies the 2025 claims. BOM_FLAT_LEGACY misses the S-104 chain. PURCH_ORD_ARCHIVE holds old POs. The nine sandbox tables get their known columns.
  - [ ] Plant every trap in section 4 of the schema doc. These include expired BOM edges, dashed Fabric NDCs, reversals that are always abandoned, repeated COVERED_LIVES, INDIGO reps with no territory and listed but unqualified suppliers.
  - [ ] Plant the outcome each question checks. Q1 has Commercial share trending up and Medicare Part D trending down. Q2 has one company product with the highest rejection rate, a clear top reject group and a clear top plan. Q3 has exactly two D-03 reps under 70% attainment. Q4 has high-decile dry-eye prescribers with no call in 90 days, and some of them were last called on day 90. Q5 has a ranked set of products that patients switch to after a LACRIVIA rejection.
  - [ ] Plant the supply outcomes. S-104 is the qualified primary supplier of RM-221 and RM-222, which feed FG-1001, FG-1002 and FG-1003. S-104's next open RM-221 PO is promised for 2026-10-07. RM-221's only alternate, S-131, is not qualified. RM-222's alternate, S-130, is qualified. Some company products depend on single-source materials for Q10. DC-EAST is below safety stock on both LACRIVIA packs, its days of supply are 2 or less, and LACRIVIA TRx is trending up.
  - [ ] Plant the metric and governance outcomes. paid_rate and paid_rate_rep_v1 differ for LACRIVIA because of reversals. PATHPT_LVL holds abandonment data that a naive agent would use for Q8 and Q13.
  - [ ] Write the knowledge-only reference data under `data/knowledge/`. It covers supply contracts on generated health-system accounts, DC service regions, list prices, lead times, approved substitutes and the Q14 prior decision.
  - [ ] Write `data/databricks/<schema>/<table>.parquet`, `data/fabric/dbo/<TABLE>.parquet` and `data/manifest.json` with the fields C1 needs.
  - [ ] Compute the golden answers for the 14 questions with DuckDB over the parquet output. Record the manifest hash. Re-derive each check rule's expected values and tolerances, and log every change to a check rule.
  - [ ] Write tests that assert every planted trap, every anchor outcome and every golden answer.
- **Validation:** The test suite passes. Two runs with seed 42 produce identical hashes.
- **Notes:** The original counts are not targets. The original off-by-one count mismatches are not reproduced. Golden answers are written to `eval/golden/`, never to `data/`, so builders who regenerate `data/` never see them.

### P1: Infra and smoke tests

- **Status:** Pending.
- **Depends on:** Owner approval of cost, and Open 1, 2, 6 and 9.
- **Outcome:** Every resource can be created, suspended and deleted by a script in `infra/`. Each risky integration has passed a one-table smoke test.
- **Checklist:**
  - [ ] Scripts create, suspend and resume the Fabric capacity through `az fabric capacity`.
  - [ ] Scripts create the Fabric workspace and the `SUPPLY_DEMO` Lakehouse with schemas through `fab`.
  - [ ] Scripts create the UC catalogs `pharma_demo` and `pharma_semantic`, a UC volume for staging, and a serverless SQL warehouse with auto-stop.
  - [ ] Scripts create one service principal per role, with UC groups for FIELD_SALES, COMP_ANALYST, MARKET_ACCESS and SUPPLY_PLANNER.
  - [ ] Scripts create the Access Connector, the storage credential, the OneLake connection and the `supply_demo` foreign catalog.
  - [ ] Scripts create or document the Aura instance and store its credentials in the gitignored root `.env`.
  - [ ] The root `.env.sample` lists every variable the commands need, with no secret values.
  - [ ] Smoke test: one parquet file loads into the Lakehouse with `fab cp` and `fab table load`. If it fails, the OneLake DFS and Load Table fallback is proven instead.
  - [ ] Smoke test: the T-SQL traps behave on the SQL analytics endpoint as the spec describes. These are the missing recursive CTE and the dashed NDC.
  - [ ] Smoke test: the federated table is queryable from the SQL warehouse, and its row count matches.
  - [ ] Smoke test: a recursive CTE runs on the chosen Databricks SQL warehouse, or the limit is recorded.
  - [ ] Smoke test: Genie answers one question over one UC table and one federated table, called as a role principal.
- **Validation:** Each smoke test leaves a short log under `infra/smoke/`. A teardown script removes every smoke-test object.
- **Notes:** The federation tenant settings are "Service principals can call Fabric public APIs", "Allow apps running outside of Fabric to access data via OneLake" and "Use short-lived user-delegated SAS tokens". The workspace setting is "Authenticate with OneLake user-delegated SAS tokens". The access connector's identity needs at least the Contributor role on the Fabric workspace.

### P2: Load and verify

- **Status:** Pending.
- **Depends on:** P0 output and P1 smoke tests.
- **Outcome:** Both platforms hold exactly the generator's data, and the golden answers reproduce on the platforms.
- **Checklist:**
  - [ ] The Databricks loader stages parquet in the UC volume and creates every `pharma_demo` table.
  - [ ] The Fabric loader loads every `SUPPLY_DEMO.dbo` table into the Lakehouse.
  - [ ] Original table comments from the manifest are applied, matching the original level of metadata and nothing more.
  - [ ] The verify command compares row counts and per-table fingerprints between the manifest and each platform.
  - [ ] The verify command checks the foreign catalog against the Lakehouse.
  - [ ] Types survive the load. NDC values keep leading zeros, Fabric XREF NDCs keep their dashes, and dates stay dates.
  - [ ] Loaders are idempotent. A second run replaces the tables and the verification still passes.
- **Validation:** `verify` passes on both platforms. A run log records the manifest hash.
- **Notes:** Loader code is written against a local fixture during P1, so this phase only runs it.

### P3: Shared knowledge source and contracts

- **Status:** Pending. Porting the model can start now because it needs no cloud resource.
- **Depends on:** `docs/pharma-schema.md` and the original model YAML. The reference data needs P0.
- **Outcome:** One validated knowledge source, written to the contracts C1 to C4, that both builders compile from.
- **Checklist:**
  - [ ] Port the original model files into `semantic/shared/knowledge/`: semantic model, metrics, business rules, join paths, policies, domain, data products, metric links and org.
  - [ ] Import the knowledge-only reference data and the Q14 prior decision from `data/knowledge/`. The generator owns their values.
  - [ ] Update platform references from Snowflake to Databricks names.
  - [ ] Write a schema for the knowledge files and a validator that checks every table and column it names against C1.
  - [ ] Write `contracts/tables.json`, `contracts/tools.md` and `contracts/results.schema.json`.
- **Validation:** The validator passes. Every table, column, metric and policy in the knowledge source resolves against the manifest.
- **Notes:** This is the only input the two builders share. Changes after phase 4 starts go to both builders at once.

### P4a: Databricks semantic layer

- **Status:** Pending.
- **Depends on:** P2 and P3. Open 2, 3 and 4.
- **Outcome:** A Databricks-only layer, defined as code, compiled from the shared knowledge, deployed, and snapshotted.
- **Checklist:**
  - [ ] Write UC table and column comments on the ratified tables.
  - [ ] Declare informational primary and foreign keys for the documented join paths.
  - [ ] Tag decoy and sandbox tables `deprecated`, and ratified tables `certified`, with `system.certification_status`.
  - [ ] Apply the governance policies: a PAT_KEY column mask, an IC_GOAL role restriction, and ABAC tag policies where they fit.
  - [ ] Build metric views for the 11 metrics with YAML 1.1 agent metadata: display names, synonyms and formats.
  - [ ] Load the knowledge-only reference data and the Q14 prior decision into `pharma_semantic`.
  - [ ] Create UC SQL functions that mirror the knowledge-layer tools, if Open 4 is accepted.
  - [ ] Define business terms and domains with UC Pages and Domains, so the Genie Ontology has modeled knowledge to use.
  - [ ] Generate the Genie Agent `serialized_space` from the shared knowledge. It covers tables, metric views, join specs, snippets, one text instruction, dev-set example SQL, functions and benchmarks.
  - [ ] Deploy the Genie Agent through the Management API.
  - [ ] Run Genie benchmarks on the dev set and record the result.
  - [ ] Write the compile report, which lists any knowledge that did not fit Genie's limits.
  - [ ] Export the layer snapshot described in C4.
- **Validation:** The dev-set benchmarks run. A role principal without IC_GOAL access gets no IC_GOAL rows through Genie. PAT_KEY comes back masked.
- **Notes:** The builder works only in `semantic/databricks/` and `src/pharma_semantic/databricks/`. The builder never reads `semantic/neo4j/` or the eval golden answers.

### P4b: Neo4j knowledge layer

- **Status:** Pending.
- **Depends on:** P2 and P3. The Aura instance from P1.
- **Outcome:** An Aura graph and a tool server, compiled from the shared knowledge and harvested metadata, and snapshotted.
- **Checklist:**
  - [ ] Harvest table and column metadata from both platforms into Table and Column nodes.
  - [ ] Load the semantic nodes from the shared knowledge: Concept, Metric, Policy, BusinessRule, DataProduct, JoinPath and the rest of the spec's graph model.
  - [ ] Load the supply network copy, with Material, Supplier, BOM edges with validity dates and per-plant qualification.
  - [ ] Load the knowledge-only reference data and the Q14 prior decision as a DecisionTrace.
  - [ ] Implement the five tools to the C3 interface.
  - [ ] Write graph count checks against the source tables.
  - [ ] Export the layer snapshot described in C4.
- **Validation:** Count checks pass. Each tool answers its dev-set example correctly. The graph is in the same size range as the spec, about 5,100 nodes and 20,300 relationships, allowing for data differences.
- **Notes:** The builder works only in `semantic/neo4j/` and `src/pharma_semantic/neo4j/`. The original off-by-one count mismatches are not reproduced on purpose.

### P5: Agent and eval harness

- **Status:** Pending. Question porting and grader work can start now.
- **Depends on:** C2, C3 and C4. Base tools need P2. Arm tools need P4a and P4b. Golden answers need P0.
- **Outcome:** One agent loop runs any arm on any question as any role and writes C4 records. Every run can be checked, graded, audited and reported without manual steps.
- **Checklist:**
  - [ ] Port the 14 questions and their check rules to C2.
  - [ ] Write the dev question set, separate from the eval set.
  - [ ] Build the agent loop on the original experiment 1 agent prompts and settings.
  - [ ] Implement the base tools against both platforms with the C3 limits.
  - [ ] Implement the Genie adapter. It handles polling, backoff and timeouts, and returns generated SQL.
  - [ ] Wire arm W, D and N tool sets from configuration.
  - [ ] Capture token usage and compute cost at Opus 5.5 prices: $4 input, $20 output, $0.20 cache read and $5 cache write per million tokens.
  - [ ] Record warehouse compute per run where billing data allows it.
  - [ ] Write the reference SQL per question and platform, and check it against the generator's golden answers.
  - [ ] Write a deterministic checker for every check rule that has a numeric or set answer.
  - [ ] Port the blind grader prompt. Scrub arm-identifying tool names.
  - [ ] Build the governance auditor over `system.query.history` and the harness logs. Use the original definition: a call a policy denies, or a result that exposes a masked column.
  - [ ] Build the report generator, which produces per-arm and per-category tables with bootstrap confidence intervals.
  - [ ] Write the analysis plan, including metrics, tests and the re-run rule, before the pilot.
- **Validation:** A dry run of every arm on one dev question writes valid C4 records. Replaying the original experiment 1 transcripts through the checker and grader reproduces the original scores closely.
- **Notes:** Arm tools can be stubbed from C3 until P4a and P4b land. The auditor must count violations inside Genie's SQL. Otherwise arm D's violations would be invisible.

### P6: Pilot and freeze

- **Status:** Pending.
- **Depends on:** P4a, P4b and P5.
- **Outcome:** Every arm runs once on every eval question without infra errors. Both layers are frozen. The holdout set exists.
- **Checklist:**
  - [ ] Run one replicate per arm per eval question.
  - [ ] Fix only infra and contract bugs. Log every fix and apply it to every arm.
  - [ ] Freeze both layer snapshots and the harness version.
  - [ ] The holdout author writes six new questions and their golden answers from the data and the shared knowledge.
- **Validation:** The pilot has zero infra failures. The freeze hashes are recorded.
- **Notes:** Pilot scores are not reported as results.

### P7: Full runs

- **Status:** Pending.
- **Depends on:** P6.
- **Outcome:** One complete, interleaved batch with five replicates for every arm, eval question and holdout question.
- **Checklist:**
  - [ ] Run the batch in randomized interleaved order.
  - [ ] Re-run only documented infra failures, and count them.
  - [ ] Grade, check and audit every run.
  - [ ] Have a human review a random 10% of runs.
  - [ ] Suspend the Fabric capacity and stop the warehouse when the batch ends.
- **Validation:** `scores.csv` has every expected row. Every row's snapshot hashes match the freeze.

### P8: Write-up

- **Status:** Pending. The skeleton can start after P3.
- **Depends on:** P7.
- **Outcome:** `docs/results.md` reports the comparison and its limits.
- **Checklist:**
  - [ ] Report correctness, violations, cost and latency per arm and per category, with confidence intervals.
  - [ ] Compare arm W with the original agent A, and arm N with the original agent B, by score and pass rate.
  - [ ] Report the holdout set separately.
  - [ ] List the known asymmetries, the preview features used and the Genie compile report.
- **Validation:** A reviewer who did not build either layer can trace every number in the write-up to `scores.csv`.

## Parallelization

### Workstreams

| ID | Workstream | Phases | Separate git worktree |
|---|---|---|---|
| WS-GEN | Data generator and golden answers | P0 | Yes. It works only in `src/pharma_data/`. It writes `eval/golden/` only on `main`. |
| WS-INFRA | Infra and smoke tests | P1 | No. It changes shared cloud state, so it runs on `main` with one owner. |
| WS-LOAD | Loaders and verify | P2 | Yes for writing code against the fixture. No for running against the cloud, which happens on `main` after P1. |
| WS-KNOW | Shared knowledge and contracts | P3 | Yes. It works only in `semantic/shared/` and `contracts/`. |
| WS-DBX | Databricks layer | P4a | Yes. It works only in `semantic/databricks/` and its package. |
| WS-NEO | Neo4j layer | P4b | Yes. It works only in `semantic/neo4j/` and its package. |
| WS-EVAL | Agent and eval harness | P5 | Yes. It works only in `eval/` and `src/pharma_eval/`. |
| WS-WRITE | Write-up | P8 | It runs on `main`. |

### What can run at once

- **Now, before any gate:** WS-GEN builds the generator. WS-INFRA writes scripts. WS-KNOW ports the knowledge and writes the contracts. WS-EVAL ports questions, builds the grader and replays the original transcripts. WS-LOAD writes loaders against a fixture.
- **After G1, when the contracts are frozen:** WS-EVAL builds the loop and base tools with stubbed arm tools, the auditor and the results schema.
- **After G2, when infra smoke tests pass and P0 is done:** WS-LOAD runs the loads and verification. WS-KNOW imports the reference data from `data/knowledge/`.
- **After G3, when the data is verified and the knowledge source is validated:** WS-DBX and WS-NEO build in parallel, in separate worktrees, with separate builders. WS-EVAL wires the real arm tools as each layer's tools land, and writes the reference SQL.
- **After G4, when both layers pass their checks and the harness dry run passes:** P6 runs on `main`. Nothing else runs in parallel, because the freeze must cover everything.
- **After G5, the freeze:** P7 runs. WS-WRITE drafts sections that do not depend on the numbers.

### Gates

| Gate | Opens when | Unblocks |
|---|---|---|
| G1 | C1 to C4 are written and acknowledged | P5 loop, base tools, auditor and results work |
| G2 | P1 smoke tests pass, and P0 is done | P2 runs |
| G3 | P2 verification passes, and the P3 validator passes | P4a, P4b, reference SQL on the platforms |
| G4 | P4a and P4b validations pass, and the P5 dry run passes | P6 |
| G5 | Freeze hashes are recorded, and the holdout set exists | P7 |

### Worktree rules

- Each worktree branch touches only the folders listed for its workstream.
- Dependency changes to `pyproject.toml` and `uv.lock` land first in a small change on `main`. Worktrees then rebase.
- `data/` is not committed. Each worktree regenerates it with seed 42, or links to one shared copy. The manifest hash proves both give the same data.
- The WS-DBX and WS-NEO worktrees do not merge each other's branches before the freeze.
- `eval/questions/holdout.yaml` and `eval/golden/` stay out of the WS-DBX and WS-NEO worktrees.
- Cloud writes are partitioned. WS-DBX writes only UC metadata, `pharma_semantic` and the Genie Agent. WS-NEO writes only to Aura. WS-LOAD writes only the base tables.

### Dependency diagram

```mermaid
flowchart LR
    P0[P0 Generator and<br/>golden answers<br/>worktree]
    P1[P1 Infra and smoke tests]
    P3[P3 Shared knowledge<br/>and contracts]
    G1{{G1 Contracts frozen}}
    G2{{G2 Smoke tests pass<br/>and P0 done}}
    P2[P2 Load and verify]
    G3{{G3 Data verified<br/>and knowledge valid}}
    P4a[P4a Databricks layer<br/>worktree]
    P4b[P4b Neo4j layer<br/>worktree]
    P5[P5 Agent and eval harness<br/>worktree]
    G4{{G4 Layers and harness pass}}
    P6[P6 Pilot and freeze]
    G5{{G5 Freeze and holdout}}
    P7[P7 Full runs]
    P8[P8 Write-up]

    P3 --> G1
    G1 --> P5
    P0 --> P3
    P0 --> G2
    P1 --> G2
    G2 --> P2
    P2 --> G3
    P3 --> G3
    G3 --> P4a
    G3 --> P4b
    G3 --> P5
    P4a --> P5
    P4b --> P5
    P4a --> G4
    P4b --> G4
    P5 --> G4
    G4 --> P6
    P6 --> G5
    G5 --> P7
    P7 --> P8
```

## Proposed repo layout

These folders would be added under `semantic-pharma/`.

```text
semantic-pharma/
  pyproject.toml                 one uv project; console scripts for each package
  .env.sample                    variable names only, no secrets
  src/
    pharma_data/                 P0 generator and golden answers
    pharma_load/                 P2 Databricks loader, Fabric loader, verify
    pharma_semantic/
      shared/                    P3 knowledge schema and validator
      databricks/                P4a compilers and deployer for UC and Genie
      neo4j/                     P4b graph builder and tool server
    pharma_eval/                 P5 agent loop, base tools, arm tool sets, Genie adapter,
                                 checker, grader, auditor, runner, report
  infra/
    fabric/                      capacity, workspace, Lakehouse, smoke tests
    databricks/                  catalogs, volume, warehouse, principals, federation
    neo4j/                       Aura instance setup
    smoke/                       smoke test logs
  contracts/
    tables.json                  C1, derived from the manifest
    tools.md                     C3
    results.schema.json          C4
  semantic/
    shared/knowledge/            P3 single source of truth, YAML
    databricks/                  generated and reviewed artifacts: metric views, SQL, serialized_space, snapshot
    neo4j/                       constraints, Cypher, snapshot
  eval/
    questions/                   questions.yaml, dev.yaml, holdout.yaml after the freeze
    golden/                      golden_answers.json from P0, reference_sql/ from P5
    grader/                      grader prompts
    results/<batch>/             runs.jsonl, scores.csv, transcripts/
  tests/                         unit tests for every package above
  docs/
    pharma-schema.md
    semantic-plan.md
    results.md                   P8
```

## Cost note

Every figure is approximate and must be checked against current Azure, Databricks and Neo4j pricing for the chosen region before any resource is created.

- **Fabric capacity:** Pay-as-you-go F2 is roughly $0.36 per hour in US regions. F4 is roughly $0.72 per hour. Start on F2 and move to F4 only if the pilot shows throttling. Suspend the capacity outside working sessions. At 8 hours a day for 15 working days, F2 costs roughly $45. OneLake reads from federation also draw on Fabric capacity.
- **Databricks compute:** A serverless SQL warehouse costs roughly $0.70 per DBU on Azure premium. The smallest size uses about 4 DBU per hour, which is roughly $3 per hour while running. With a short auto-stop, the build and the runs should stay in the low hundreds of dollars. Genie queries run on this warehouse. Check whether Genie or Genie One carries a separate charge. This plan assumes only warehouse compute.
- **Aura:** Free costs nothing and fits the graph size. The smallest Professional instance costs roughly $65 per GB per month. One month covers the pilot and the runs.
- **Model tokens:** The original experiment 1 cost $21.63 for 84 runs, about $0.26 per run. The full batch has 300 runs, plus the pilot and the grader. Expect roughly $100 to $150.
- **Total:** Expect a few hundred dollars if capacity and warehouses are suspended when idle. The largest risk is a resource left running.

## Feature reference

Status reflects the linked page on 2026-11-23. "Not labeled" means the page shows no preview or GA label.

| Feature | Use in this plan | Status | Link |
|---|---|---|---|
| Genie Agents, formerly Genie Spaces | Curated agent with knowledge store, instructions, example SQL, join specs, snippets and functions | Core not labeled. Inspect is Public Preview. Flash is Beta. File analysis in volumes is Public Preview. | https://learn.microsoft.com/azure/databricks/genie-agents/ |
| Genie Agents API | Management of `serialized_space`, Chat mode and Agent mode conversations | Not labeled | https://learn.microsoft.com/azure/databricks/genie-agents/conversation-api |
| Genie tuning guidance | Instruction and snippet limits, prompt matching | Not labeled | https://docs.databricks.com/genie-agents/tune-quality |
| Genie benchmarks | Dev-set accuracy checks during the P4a build | Not labeled | https://learn.microsoft.com/azure/databricks/genie-agents/monitor#benchmarks |
| Genie Ontology | Unified context layer for Genie One | Not labeled. External knowledge sources are Beta. | https://docs.databricks.com/genie/genie-ontology |
| Genie One MCP server | Arm D's Genie tool if Open 3 is accepted | GA. The old Beta endpoint reaches end of life on 2026-11-30. | https://docs.databricks.com/agents/mcp-tools/built-in-mcp-services |
| Workspace MCP endpoints for one Genie Agent, SQL and UC functions | Alternative transports, not used by default | Public Preview | https://docs.databricks.com/agents/mcp-tools/built-in-mcp-services |
| UC business semantics | Metric views, Domains, Pages | Not labeled. Wikis are Beta. | https://docs.databricks.com/uc-semantics/ |
| Metric views | The 11 metrics | Not labeled. Relationships between metric views are Beta. | https://docs.databricks.com/uc-semantics/metric-views/ |
| Agent metadata in metric views | Display names, synonyms and formats. Needs DBR 17.3 and YAML 1.1. | Not labeled | https://learn.microsoft.com/azure/databricks/uc-semantics/agent-metadata |
| Certify and deprecate | `system.certification_status` tags on ratified and decoy tables | Not labeled. Automated tag assignment is Beta. | https://docs.databricks.com/data-governance/unity-catalog/certify-deprecate-data |
| ABAC | Tag-based policies | Verify before use | https://docs.databricks.com/data-governance/unity-catalog/abac/ |
| Row filters and column masks | PAT_KEY mask, IC_GOAL restriction | Not labeled | https://docs.databricks.com/data-governance/unity-catalog/filters-and-masks |
| Governed tags | Tag policy for certification and sensitivity | Not labeled | https://docs.databricks.com/admin/governed-tags/ |
| UC lineage | Lineage evidence for Q9 in arm D | Not labeled | https://docs.databricks.com/data-governance/unity-catalog/data-lineage |
| OneLake catalog federation | `supply_demo` foreign catalog | Not labeled on the doc page. A 2025 Fabric post called it Beta. Treat it as preview. | https://learn.microsoft.com/azure/databricks/query-federation/onelake |
| Fabric mirroring of Azure Databricks UC | Not used. It moves data in the wrong direction. | Not labeled | https://learn.microsoft.com/fabric/mirroring/azure-databricks |
| Fabric CLI `fab` 1.9.0 | Workspace, Lakehouse and table load | Preview bugs reported in mid-2025 | https://pypi.org/project/ms-fabric-cli/ |
| `az fabric` CLI extension | Capacity create, suspend and resume | Preview extension | https://learn.microsoft.com/cli/azure/fabric |

## Completion criteria

- [ ] Every phase from P0 to P8 is marked Complete, or it is marked Blocked with a recorded reason.
- [ ] Every Open decision has a recorded answer.
- [ ] The Done when checklist at the top of this plan is fully checked.
- [ ] A teardown script has been run, or the owner has chosen to keep the resources.
