# Semantic Layer Comparison Plan

**Status:** This plan has been built. Both layers are deployed, and the P0, P1 and MB1 phases have passed. The **Open** decisions below were settled during the build. [architecture.md](architecture.md) and [evaluation.md](evaluation.md) describe what was built. This file keeps the original design and fairness rules.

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
- Small samples. The original used three runs per question and gave no confidence intervals. B1 also runs each arm three times per question, and its results carry confidence intervals.
- Grader dependence. The original relied on one LLM grader. Now SQL facts from each run's own queries ground one blind LLM grader and cap its score. Scores still rest on that one grader.
- Tuning to the test. The original refined scenarios during development. Now both layers freeze before the full runs. An author who never read the layers writes a holdout question set, and the layers take no changes based on it.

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
| n = 3 | Each arm and question runs 3 times in B1, and results carry bootstrap 95% confidence intervals. More questions, not more repeats, would narrow them. |
| One model | One outer model stays as a control. A second model is an optional robustness run. |
| LLM grader | SQL facts from each run's own queries ground one blind LLM grader and cap its score. |
| Oracle approves everything | This applies only to experiment 2, which this plan does not run. |
| Scenarios refined during development | Layers freeze before the full runs. An author who never read the layers writes six holdout questions. |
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
- **One LLM grader.** One blind LLM grader scores every run. SQL facts from the run's own queries ground it and cap its score. Dropped: a second grader model, the deterministic checker and human review.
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

**Open 7: Sample size and holdout.** Recommendation: use n = 5 per arm and question, plus six holdout questions. That gives 3 arms times 20 questions times 5 runs, or 300 graded runs. Raising n to 10 roughly doubles token and compute cost. On 2026-11-27 B1 moved to n = 3, or 180 graded runs, because the question count sets the range width more than the repeat count.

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

