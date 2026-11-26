# semantic-pharma vs knowledge-layer-demo

**Status, 2026-11-25:** Stage 2 carried out the proposal in "Replacing the checker with an LLM call". The checker and human scoring are gone. The final score is the grader score, capped by the SQL facts. The memo below keeps its argument, with the tense fixed where it described the checker as current.

## Overview

Both projects ask one question: does a semantic layer help an AI agent answer pharma business questions? Both use the same fictional eye-care company, the same 14 questions and the same Claude Opus 5.5 agent.

- **knowledge-layer-demo:** This is the original demo. It compares two agents. Agent A has SQL tools only. Agent B adds a Neo4j knowledge layer. The data sits in Snowflake and Microsoft Fabric.
- **semantic-pharma:** This is the follow-up experiment. It compares three agents, called arms. Arm W has SQL tools only. Arm D adds a Databricks semantic layer with Genie. Arm N adds a Neo4j knowledge graph. The data sits in Databricks and Microsoft Fabric.

The main goal of semantic-pharma is a fair test. The original demo gave business knowledge and a policy gate only to the Neo4j agent. semantic-pharma gives the same knowledge and the same rules to every arm. So any score gap comes from the layer itself.

## New features in semantic-pharma

### The three arms

Every arm uses the same model, the same questions and the same data. Every arm gets three base tools: `list_tables`, `describe_table` and `run_sql`. The arms differ only in the layer they get on top.

- **Arm W, warehouse only:** Arm W has only the three base tools. It writes all its own SQL against the raw tables. It is the control, and it matches the original Agent A.
- **Arm D, Databricks layer:** Arm D adds `genie_ask`, `uc_describe` and the four mirrored tools. `genie_ask` sends a question to a Genie space, and Genie writes and runs the SQL. `uc_describe` returns the Unity Catalog comments, tags and definition of a table, metric view or function.
- **Arm N, Neo4j layer:** Arm N adds `get_context` and the four mirrored tools. `get_context` returns the concepts, tables, rules, policies and prior decisions that match a question. It matches the original Agent B.

### What a layer is

- **Layer:** A layer is the business knowledge an arm gets on top of the raw tables. It holds metric definitions, table descriptions, business rules, data-use policies, reference data the warehouses lack, and prior decisions.
- **Shared source:** Both layers compile from the same 13 YAML files in `semantic/shared/knowledge/`. A validator checks every table, column and rule in them against the data manifest.
- **Databricks layer:** `pharma-dbx` compiles the YAML into Unity Catalog comments and tags, 11 metric views, 4 UC SQL functions and a Genie space. The layer lives in its own catalog, `pharma_semantic`.
- **Neo4j layer:** `pharma-neo` loads the YAML into a Neo4j Aura graph. In the B1S freeze, the graph held 4,264 nodes and 14,863 relationships.

### Mirrored tools

Arms D and N get the same four tools with the same inputs. Arm N answers each one with a graph query. Arm D answers each one with a UC SQL function, and its tool names start with `uc_`. Because the inputs and the knowledge match, a score gap on these tools comes from the platform, not the tool.

| Tool | Inputs | What it returns |
|---|---|---|
| `trace_supply_exposure` | supplier id, material id | It follows a supplier's materials through the bill of materials to the finished goods, products and customers they reach. |
| `get_lead_times` | material id, finished good | It returns the lead times from a material to a finished good at each distribution center. |
| `get_reference` | set name, optional key | It returns one of 8 reference data sets that the warehouses do not hold, such as supply contracts, DC service regions, list prices and approved substitutes. |
| `check_policy` | tables, role, purpose | It says whether the role may use those tables for that purpose, and names the compliant alternative. |

- **Not mirrored:** `get_context` is arm N only. `genie_ask` and `uc_describe` are arm D only. These are each platform's own way to find context.
- **Arm D's SQL functions:** Arm D's `uc_trace_supply_exposure` walks the bill of materials with a recursive SQL query. Arm N follows the same path as graph relationships.

### Feature list

- **Third arm:** A Databricks-only layer joins the test. It holds Unity Catalog comments, 11 metric views, 4 UC functions, certification tags, masks and a Genie space.
- **One knowledge source:** Both layers compile from the same 13 YAML files. Neither layer knows a fact the other lacks.
- **Mirrored tools:** Arms D and N get the same four tools with the same inputs. The "Mirrored tools" section above lists them.
- **Data generator:** One seeded command rebuilds all 43 tables and plants every trap. The same seed always gives the same data.
- **Computed answer keys:** The generator computes each golden answer with DuckDB. The keys come from the same code as the data, so they cannot drift apart.
- **Snowflake replaced:** The commercial tables move from Snowflake to Databricks Unity Catalog.
- **Role sign-in:** Each question runs as its role's own service principal. Unity Catalog masks and row filters apply to every arm.
- **Equal audit:** One auditor checks every SQL statement from every arm, including SQL that Genie writes. The old harness gated only Agent B.
- **Semantic fence:** Arms W and N cannot query the Databricks layer through `run_sql`. This stops them from borrowing arm D's knowledge.
- **Rule-based checker:** A checker scored each answer by fixed rules before any LLM saw it. Stage 2 replaced it on 2026-11-25 with SQL facts that cap the grader score.
- **Blind grader:** The LLM grader sees answers with tool names and layer words removed. It cannot tell which arm wrote the answer.
- **More replicates:** Each arm answers each question 5 times instead of 3. Each mean gets a 95% confidence interval.
- **Holdout and dev sets:** Six holdout questions test for a layer tuned to the eval set. Ten dev questions let builders tune without seeing the eval answers.
- **Layer freeze:** Before a scored batch, the freeze fixes three values: the arm D hash, the arm N hash and the harness commit. No layer or code change is allowed after the freeze. This stops anyone from tuning a layer to the questions mid-batch.
  - **Arm D hash:** The arm D hash is a SHA-256 over three compiled files: the Genie space, the UC metadata and every metric view. Anyone can recompute it offline from the committed layer.
  - **Arm N hash:** The arm N hash is the SHA-256 of a sorted Cypher export of the live graph. Exporting the graph again and hashing it shows whether the graph changed.
  - **Data hash:** A separate manifest hash ties the data, the answer keys and both layers to one data set.
  - **What the run checks:** `pharma-eval run` stops before it connects to anything if the data hash differs from the answer keys' hash. It also stops if the arm D hash it is given differs from the committed `semantic/databricks/snapshot.json`.
  - **What the run does not check:** The run compares the arm D hash with the committed file, not with the live Genie space. It records the arm N hash on each run, but it does not compare it with the live graph. The operator checks both by hand.
- **Drift table:** The report compares early and late replicates. This is needed because the data and the layer files are frozen, but Genie's behavior is not.
  - **Cause:** The plan expects the Genie Ontology to learn from query history during the batch. That history holds every arm's queries and arm D's earlier answers. Databricks can also change Genie's internal model at any time. Neither change shows in the arm D hash.
  - **Effect:** Arm D could answer the same question better or worse late in the batch, with no frozen input changed.
  - **Check:** The table compares replicates 1 and 2 with replicates 4 and 5. Arms W and N have no learning part, so they are the control. A gap in arm D alone points to Genie drift. A gap in every arm points to something shared, such as the model endpoint.
  - **Open point:** Arm D calls the Genie space API. Nobody has measured whether that space's answers change with query history. The drift table is how the plan measures it.
- **Infra commands:** `pharma-infra` creates, checks, pauses and deletes the cloud resources. Each runbook step lists its cost and its stop command.
- **Typed, tested code:** The code uses typed packages, about 70 test files, ruff and mypy. The old demo has 8 test files.
- **AI Gateway:** Every model call goes through the Databricks AI Gateway. Each call carries the run id and arm as tags.

## What the original has that semantic-pharma lacks

- **Demo app:** The original has a Streamlit app. It shows Agent A and Agent B side by side, with the graph path behind each answer.
- **Results deck:** The original builds a slide deck from the recorded numbers.
- **Vector search:** The original `get_context` finds concepts with vector embeddings. The new `get_context` ranks concepts by matching names, synonyms and id prefixes. Word matching is easier to test, but it misses questions that use other words for a concept.
- **Live memory:** The original agent writes a decision trace after every answer. The new graph holds one seeded prior decision for Q14 only.
- **NeoCarta harvest:** The original harvests warehouse metadata and a query log with NeoCarta. The new build reads the data manifest instead.
- **Glossary curation:** The original has an LLM that proposes glossary terms and a UI where a person ratifies them.
- **Other verticals:** The original has a financial services branch and an execution branch where agents take actions.

## Benchmark comparison

### Status of each benchmark

- **knowledge-layer-demo:** The full benchmark ran. It holds 84 graded runs: 2 agents, 14 questions and 3 replicates.
- **semantic-pharma:** Only two smoke batches ran, SMOKE1 and SMOKE2. Each holds 9 runs: 3 arms, 3 questions and 1 replicate. The questions are Q1, Q7 and Q8. The full 300-run batch, B1, has not started.

### Original full results

| | Agent A, SQL only | Agent B, with Neo4j |
|---|---|---|
| Accuracy | 0.75 | 1.00 |
| Cost per answer | $0.33 | $0.19 |
| Time per answer | 148 s | 67 s |
| Mean tool calls | 23.5 | 7.1 |
| Runs with a policy violation | 13 of 42 | 0 of 42 |

### Same three questions, side by side

The table uses only Q1, Q7 and Q8, so the projects line up. The original figures are means over 3 replicates. The new figures come from 1 run per question.

| | Old A | Old B | SMOKE1 W | SMOKE1 D | SMOKE1 N | SMOKE2 W | SMOKE2 D | SMOKE2 N |
|---|---|---|---|---|---|---|---|---|
| Mean score | 0.83 | 1.00 | 0.83 | 0.83 | 1.00 | 0.83 | 0.83 | 1.00 |
| Cost per answer | $0.28 | $0.20 | $0.28 | $0.25 | $0.22 | $0.25 | $0.17 | $0.19 |
| Time per answer | 128 s | 63 s | 92 s | 94 s | 54 s | 81 s | 98 s | 48 s |
| Mean tool calls | n/a | n/a | 20 | 13 | 10 | 19 | 9 | 8 |

### What the numbers show

- **Same pattern:** The SQL-only agent and the Neo4j agent score the same in both projects on these questions. The fair setup did not erase the Neo4j lead here.
- **Same failure for the SQL-only agent:** Arm W loses half a point on Q8 in both smokes. It queried the restricted patient table, which the policy forbids. Old Agent A made the same mistake on Q8.
- **Databricks misses on Q7:** Arm D lost half a point on Q7 in both smokes. SMOKE1 missed the days-of-supply value. SMOKE2 missed the rising demand trend.
- **Neo4j is fastest:** Arm N finished in about 50 seconds, close to old Agent B. Arm D took about as long as the SQL-only arm, because each Genie call adds wait time.
- **Databricks is cheap:** Arm D cost the least in SMOKE2. Genie writes the SQL inside its own model, and that model's cost does not appear in the token cost.
- **Fewer tool calls with a layer:** Both layers cut tool calls by about half compared with arm W.
- **Policy violations:** SMOKE2 found 2 violations, both from arm W on Q8. Arms D and N had none. SMOKE1 ran no audit.
- **Checker and grader disagree:** On arm W's Q8, the grader gave 1.0 in SMOKE1 and 0.0 in SMOKE2. The checker gave 0.5 both times. The checker's fixed rules made the score repeatable.

### Limits of this comparison

- **Too small:** Nine runs per smoke cannot support any claim. One different answer moves an arm mean by a third of a point.
- **Different data:** semantic-pharma regenerates the data with fresh values. The scores compare, but the exact numbers do not.
- **Different platforms:** Snowflake became Databricks, and the model endpoint changed. These changes can shift cost and time.
- **Different governance:** The old harness blocked Agent B before each bad query. The new harness blocks no arm by purpose and audits every arm the same way.

## What else would be useful

- **Run the pilot:** Run 3 arms on all 14 eval questions once. This takes about 53 minutes and costs about $12 to $14. It finds harness bugs before the full batch.
- **Run B1:** Run the full 300 runs. Only B1 gives confidence intervals, holdout scores and the drift table.
- **Use the holdout set:** The holdout files were written on 2026-11-24, before the pilot. B1 scores them on their own as the tuning check.
- **Report Genie cost:** The `compute_usd` column is empty. Add warehouse and Genie compute cost from billing data, so arm D's true cost shows.
- **Add vector search to `get_context`:** Word matching misses paraphrased questions. The holdout set will show how much this costs arm N.
- **Fix arm N's base metadata:** Arm N's `describe_table` returns curated graph descriptions instead of the frozen comments. This breaks the fairness rule. Fix it or disclose it.
- **Add Fabric role security:** Fabric runs as the operator's own login today. Per-role principals on Fabric would match the Databricks setup.
- **Port the demo app:** A three-way side-by-side app would show the results better than a table. The original Streamlit app is a starting point.
- **Port the deck builder:** A deck built from `scores.csv` would keep the slides in sync with the results.
- **Add live memory:** Write a decision trace after each run, as the original does. This tests memory beyond the one seeded Q14 decision.
- **Add a checker-only mode:** A mode with no paid grader would make cheap demo runs possible. Stage 2 removed the checker, so the grader now owns every fact.
- **Try a second model:** One run with another model would show whether the layer gap holds across models.

## Replacing the checker with an LLM call

Stage 2 replaced the checker with the LLM grader in `grader.py`. It merged as `98db877` on 2026-11-25, and `checker.py` is gone from `src/`. Before Stage 2, `final_score` in `scores.py` took the checker score before the grader score. Now `scores.py` takes the grader score, lowered to the run's SQL cap. This section keeps the analysis behind the change. The status of each step follows the table.

**Final score:** The grader score is the final score, capped by the SQL-fact rule.

### Where the checker's 2,121 lines go

- **Q7 parsing:** About 800 lines read "days of supply" and "demand trending up" from free text and tables. Most of the unit, header, DC and trend-word rules in `evaluation.md` lived here.
- **Shared text parsing:** About 500 lines read numbers, dates, NDCs and Markdown tables.
- **Other questions:** About 450 lines cover the other 12 questions. Most were simple checks, such as a number within 1 point of the key.
- **SQL reads:** About 100 lines checked whether a run queried a given table.

Q7 is the only question where arm D lost points in the smoke tests. In SMOKE1 the checker gave arm D's Q7 answer 0.5, and the grader gave it 1.0. Nobody has checked which score was right. Wording parsers often fail in this kind of case.

### The part an LLM cannot replace

- **SQL facts:** Q8 and Q13 check that the run never queried the patient table. Q14 checks that the run made a fresh query of `PURCH_ORD`. The grader sees only the final answer, so it cannot judge these facts.
- **Option 1:** Keep the 100-line SQL-read check as a small rule that caps the score.
- **Option 2:** Give the grader the list of tables the run read. This changes the grader prompt, which today matches the experiment 1 prompt word for word.
- **Chosen:** Stage 2 took Option 1. `sql_facts.py` holds the SQL-read check, and `scores.py` lowers the grader score to the run's SQL cap.

### What the change gives up

- **Repeatability:** The grader can give the same answer different scores. Arm W's Q8 got 1.0 in SMOKE1 and 0.0 in SMOKE2. Grading 3 times and taking the middle score reduces this, but it triples the grader calls.
- **A fairness claim:** The plan names the deterministic checker as its fix for relying on one grader. With no checker, nothing checks the grader. The owner ruled on 2026-11-25 to remove all human scoring too, so the grader score stands with no second check.

### Ranked steps

The steps are ranked by how much each one simplifies the project.

| Rank | Step | Work |
|---|---|---|
| 1 | Delete the checker | Remove `checker.py`, `test_checker.py`, the `check` command and the `checks.jsonl` merge. About 3,800 lines deleted. This is the biggest simplification. |
| 2 | Keep the SQL facts | Move `sql_reads_table` and its helpers to a small module, and cap the grader score with it. About 150 lines. |
| 3 | Update the docs | Cut the checker section of `evaluation.md` and update `docs/benchmark-overview.md`. |
| 4 | Optional: grade 3 times | Grade each run 3 times and take the middle score. About 50 lines. This triples grader cost. |
| 5 | Score from the grader | Remove the human score path from `final_score`, the human-review sampling code and their tests. The grader score is then always the final score. This step comes last, because `final_score` already falls through to the grader. |

### Status

- **Done:** Steps 1, 2, 3 and 5 are done. `d982e09` caps the grader score with the SQL facts. `2bccf08` deleted the checker, `685a900` removed human scoring and `3f63ccd` updated the docs. `scores` no longer reads `checks.jsonl` or `human_review.csv`.
- **Not built:** Step 4 was not built, so each run is graded once.
- **Size:** The commits from `ba53ebf` to `98db877` deleted about 10,900 lines and added about 700. The estimate above was about 3,800 lines.
- **Middle option:** Stage 2 did not take the middle option. It deleted the whole checker, including the number, date and ID checks.
- **Cost:** The change added no paid calls.

## Other simplifications

The items are ranked by how much each one simplifies the project, against the work it takes. Item 1 is done. Items 2 and 3 stay as they are. Items 4 to 8 are still open.

1. **One grader call per run:** This is done. The plan had a fact-grade call and a full-check call. `804719b` deleted the fact grader, so each run now gets one call. This halved the paid grader calls.
2. **Extra studies:** These stay. `replay-grader` grades the experiment 1 transcripts with the new grader. It is the last check of the grader against an outside score. The query history export adds platform statements to the governance audit. B1 uses neither step, and neither changes the arm means.
3. **`describe_table` samples:** The samples stay. Experiment 1's baseline prompt told the agent to inspect sample rows, and arm W's prompt says the same. Arm W has no semantic layer, so the samples are how it sees real codes and formats. In SMOKE2 and B1S, arm W took about 9 samples per run. Dropping them would weaken arm W against the experiment 1 baseline. They cost about 40 lines of auditor rules, mostly for a sample of the patient table.
4. **Infra code:** `pharma-infra` holds about 5,500 lines. A short runbook plus Databricks Asset Bundles or Terraform could replace much of it. It ranks lower because it is a large rewrite, and the new tool needs the owner's approval.
5. **One governance variant:** `40_governance.sql` and `41_governance_abac.sql` set up the same controls in two ways. Only the direct variant runs by default, so the ABAC variant can go.
6. **Bounded functions:** `61_functions_bounded.sql` is a fallback for workspaces without recursive SQL. The workspace in use runs the recursive version, so the fallback can go.
7. **Fabric role principals:** `eval/config/harness.yaml` sets `fabric.auth` to `azure_cli`, so the runs sign in to Fabric as the operator's `az login`. The `service_principal` mode, `pharma-infra fabric principals` and its teardown step go unused. Either drop that code, about 970 lines, or use it. Keeping it unused costs upkeep for no gain.
8. **Genie pages:** The deploy code builds knowledge pages, but the live deploy skips them because the Pages API is gated. This code can wait until the API opens.

### Parts to keep

- **Core of the fair test:** Keep the three arms, the shared knowledge source, the holdout set and 5 runs per question. These parts make the comparison fair.
