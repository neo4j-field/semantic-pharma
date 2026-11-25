# Real tests: the semantic layer benchmark

The benchmark asks one AI agent the same pharma business questions three times, once per setup. Each setup is called an arm. One arm sees only the raw warehouse, one adds the Databricks semantic layer with Genie, and one adds the Neo4j knowledge graph. A checker and a paid LLM grader score every answer 0, 0.5 or 1. The arm with the higher mean score did better. The full batch, B1, is 300 runs. It takes about 6.25 hours. Section 7 lists smaller demo versions.

## 1. What the benchmark compares

- **Arm W, warehouse baseline:** The agent gets only the base tools on the raw tables. It must explore the schemas by itself.
- **Arm D, Databricks semantic layer:** The agent also gets `genie_ask`, `uc_describe` and four Unity Catalog tool functions. The layer adds table comments, 11 metric views, certification tags, governance masks and a Genie space. Arm D reads the Fabric tables from inside Databricks. So arm D answers a cross-platform question with one query.
- **Arm N, Neo4j knowledge layer:** The agent also gets `get_context` and four graph tools. The graph holds the concepts, rules, policies, join paths, bill of materials and reference data.
- **Mirrored tools:** Arms D and N get the same four tools with the same inputs. Arm N names them `trace_supply_exposure`, `get_lead_times`, `get_reference` and `check_policy`. Arm D adds a `uc_` prefix to each name, as in `uc_trace_supply_exposure`.
- **Shared knowledge:** Both layers compile from the same 13 YAML files in `semantic/shared/knowledge/`. The two layers therefore carry the same facts on different platforms.

## 2. Main features

- **Questions:** The eval set has 14 questions, Q1 to Q14. They cover parity, definitions, coverage, switching, cross-platform supply, governance refusals, lineage, deep traversal, process rules and memory.
- **Parity questions:** Q1 and Q3 have no planted trap. They show whether a layer hurts accuracy on plain questions.
- **Holdout set:** Six extra questions test whether a layer was tuned to the eval set. A separate agent wrote them on 2026-11-24 without reading the layers. The report shows holdout scores in their own section. They never count toward the eval mean.
- **Holdout rewrite:** The plan has one more rule. If the pilot forces a layer change, the holdout set is rewritten before B1.
- **Dev set:** DEV01 to DEV10 are for builders only. Their runs are never reported.
- **Replicates:** Each arm answers each question 5 times. The runs interleave across arms in a seeded random order.
- **Agent:** Every arm uses `claude-opus-5-5` at high effort through the Databricks AI Gateway. A run stops at 25 model turns or 16,000 output tokens per turn.
- **Prompt:** Every arm shares one base prompt. Each arm adds one paragraph that names its extra tools.
- **Base tools:** Every arm gets `list_tables`, `describe_table` and `run_sql` on both Databricks and Fabric. `run_sql` is read-only, returns at most 200 rows and stops after 60 seconds.
- **Roles:** Each question runs as one of four business roles. On Databricks, each role signs in as its own service principal. Unity Catalog masks and row filters apply to every arm.
- **Fabric sign-in:** The harness sets Fabric sign-in to `azure_cli`. So every Fabric query runs as the operator's `az login`. Fabric has no per-role security in this setup.
- **Checker:** The checker compares each answer with a golden answer key, using fixed rules. It makes no API call. The same answer always gets the same score.
- **Grader:** A blind LLM grader judges the facts that need a reading of the wording. Tool names and layer words are scrubbed first, so the grader cannot tell the arm.
- **Auditor:** The auditor checks every SQL statement, including the SQL Genie wrote, against four data policies. The SQL guard enforces the fifth policy, POL-AGT-05. The auditor counts violations and blocked calls per arm.
- **Human review:** A person scores a random 10% of runs. The report shows how often the person agrees with the checker and the grader.

## 3. How it scores and compares the arms

- **Run score:** Each run gets a final score of 0, 0.5 or 1. A human score comes first. Next comes the rule score. A holdout run with no checker rule uses the grader score.
- **Facts:** Each question breaks its golden answer into main facts and supporting facts. A failed main fact gives 0. A failed supporting fact caps the score at 0.5.
- **Fact owners:** The checker owns the facts it can read for certain, such as numbers, dates and table names. The grader owns the facts that need judgment, such as "declines the restricted use". Some facts go to the grader only when the checker cannot read them.
- **Rule score:** The rule score is the lower of the checker part and the grader part. Deferred facts are the facts the checker hands to the grader. A run with no deferred facts makes no fact-grade call. It still gets the full-check call.
- **Full-check grade:** A second grader call scores every run against the whole check rule. This score feeds an agreement table and a comparison with experiment 1. It sets the final score only for holdout questions.
- **Arm mean:** Each arm's mean score on the eval set is the main number. Each question carries equal weight.
- **Comparisons:** The two main comparisons are D minus W and N minus W, paired by question. The plan compares D and N only through W.
- **Winner rule:** A difference counts as clear when its 95% bootstrap interval excludes zero. The bootstrap uses 10,000 resamples of questions with seed 0.
- **Extra tables:** The report also gives category means, holdout means, governance counts, cost, latency, model turns and an early versus late drift table. These tables only describe the results. The arm means alone decide the winner.
- **Re-runs:** Only infra failures are re-run. A dropped connection and a 5xx error are examples. A wrong answer, a SQL error or a Genie timeout keeps its score.

## 4. How much data it loads

- **Generator:** `pharma-data generate --seed 42` writes the synthetic data. The same seed always gives the same data and the same manifest hash.
- **Total size:** The generator writes 43 parquet tables with 937,672 rows. The files take about 6.4 MB on disk.
- **Databricks:** 29 tables with 873,161 rows load into the Unity Catalog catalog `pharma_demo`. The biggest are `clmlns_adj` with 322,726 rows, `rxt_wkly` with 259,059 rows and `pathpt_lvl` with 128,961 rows.
- **Fabric:** 14 tables with 64,511 rows load into the `SUPPLY_DEMO` Lakehouse. The biggest is `BOM_FLAT_LEGACY` with 33,604 rows.
- **Knowledge files:** Six small JSON files of about 6 KB hold contracts, lead times, prices, substitutes, service regions and prior decisions.
- **Neo4j graph:** The plan expects about 5,100 nodes and 20,300 relationships on Aura. The live graph count is not confirmed.
- **Databricks layer:** `pharma-dbx deploy` adds reference tables, 11 metric views, 4 UC functions, governance controls and one Genie space. It copies only small reference sets from the warehouse.
- **Load time:** The 2026-11-25 logs show the Databricks load took about 2 minutes 20 seconds. The Fabric load took about 5 minutes. On 2026-11-25 each verify run took 20 seconds to under 2 minutes.
- **Layer build time:** The time to deploy the Databricks layer and build the graph is not confirmed.
- **Load cost:** The load cost is not confirmed. The data is small, so the cost comes mainly from the time the capacity and warehouse stay on.
- **B1 loads nothing:** The B1 batch only queries the loaded data. It writes no tables, because every tool is read-only.

## 5. What a full B1 batch costs

- **Size:** B1 is 3 arms times 20 questions times 5 replicates, which is 300 runs. The 20 questions are the 14 eval and 6 holdout questions.
- **Time:** Each run takes about 75 seconds. 300 runs in a row take about 6.25 hours.
- **Cost:** fab1 estimates $83 to $98 for B1, based on the SMOKE1 and SMOKE2 costs. That is about $0.28 to $0.33 per run.
- **Token cost:** SMOKE1 cost $2.25 and SMOKE2 cost $1.84 in model tokens for 9 runs each. That is about $0.20 to $0.25 per run.
- **What the estimate covers:** Model tokens make up $0.20 to $0.25 of the $0.28 to $0.33 per run. What makes up the other $0.08 is not confirmed.
- **Warehouse cost:** The warehouse runs for the whole batch. 6.25 hours at $3 an hour is about $19. Whether the $83 to $98 includes this is not confirmed.
- **Running resources:** The Fabric F2 capacity costs about $0.36 per hour. The Databricks 2X-Small warehouse costs about $3 per hour while running. Aura Professional costs about $65 per GB per month.
- **Grader cost:** The grader adds one full-check call per run and one fact-grade call per run with deferred facts. The grader's cost per call is not confirmed.

## 6. Where the complexity comes from

- **Checker rules:** The checker grew through about 11 versions. Each version added regex rules for one more answer wording.
- **Two graders:** Each run can need two paid grader calls, a fact grade and a full-check grade.
- **Extra studies:** The plan adds a holdout set, a 54-run replay of experiment 1, a human review sample, a governance audit, a drift table and a fairness fence. Each one adds files, commands and review steps.
- **Two platforms:** The data sits in Databricks and Fabric, and arm D adds a federation link between them. Each platform needs its own sign-in, principals and verify step.

## 7. How to simplify it for a demo

Each estimate below uses 75 seconds and $0.28 to $0.33 per run.

- **Smoke-sized slice:** Run 3 arms on 3 questions once, which is 9 runs. It takes about 11 minutes and costs about $2 to $3. It shows the three arms' answers side by side. It is too small for statistics.
- **Pilot-sized run:** Run 3 arms on the 14 eval questions once, which is 42 runs. It takes about 53 minutes and costs about $12 to $14. It covers every question type. One replicate cannot show how much answers vary between runs.
- **Pilot and demo in one:** The 42-run option is the same command as the planned pilot. So one run can serve as both. The plan never reports pilot scores.
- **One replicate with holdout:** Run 3 arms on all 20 questions once, which is 60 runs. It takes about 75 minutes and costs about $17 to $20. It loses the drift table. The drift table needs 2 or more replicates.
- **Fewer questions:** Pick about 6 questions that show the layers' strengths. A good set is Q1 for parity, Q7 for cross-platform, Q8 for governance, Q10 and Q11 for deep traversal, and Q14 for memory. With 3 arms and 2 replicates, that is 36 runs, about 45 minutes and about $10 to $12. It loses the category coverage and the full eval mean.
- **Skip the holdout set:** Run the 14 eval questions only. B1 drops to 210 runs, about 4.4 hours and about $59 to $69. It loses the check for a layer tuned to the eval set.
- **Fewer arms:** Run 2 arms, such as W and N or D and N. Each dropped arm saves one third of the runs, time and cost. Every planned comparison uses W. Without W, the report needs a new D versus N comparison. That needs a code change, because `report.py` fixes W as the reference arm.
- **Drop the full-check grade:** Keep only the fact grader. This removes one paid call per run, which is up to 300 calls in B1. It loses the agreement table and the comparison with experiment 1. Every holdout run then gets no score, because only the full-check grader scores holdout questions.
- **Drop the paid grader entirely:** Score with the checker alone, or let a person score the grader facts. This removes every grader call. Today `scores` has no checker-only mode, so this needs a code change. The grader owns main facts in Q7, Q8, Q11, Q12 and Q13, so those questions need a person or a simpler rule.
- **Drop the extras:** Skip the replay, the drift table and the query history export. These steps add review work. The arm means stay the same without them.
- **Drop the human review:** Skip the 10% human sample. This saves a person's review time. The checker and the grader then go unchecked by a person.
- **Smallest useful demo:** Run 3 arms on about 6 questions with 1 or 2 replicates. Score with the checker and the fact grader only. That is 18 to 36 runs, 23 to 45 minutes and about $5 to $12. The 6 questions are all eval questions, so every run still gets a score.

## 8. Current state

- **SMOKE1 and SMOKE2:** Both smoke batches ran. Each ran 3 arms on Q1, Q7 and Q8 once, for 9 runs. All 18 runs finished with no infra failure. The mean run took 80 seconds in SMOKE1 and 75 seconds in SMOKE2.
- **Pilot:** No pilot has run yet. The user chose to use the two smoke batches in its place for now. A real pilot runs before the full benchmark.
- **B1 slice:** A 9-run slice of B1 is being prepared at run commit 620023f. Its question list is not confirmed.
- **Full B1:** The full 300-run batch has not started.

## Sources

- **Design:** `docs/analysis-plan.md`, `docs/evaluation.md`, `docs/knowledge-layers.md` and `docs/pipeline.md` on branch `fab2-docs-a` hold the design.
- **Steps and costs:** `docs/runbooks/eval-and-teardown.md` and `docs/runbooks/neo4j-aura.md` on the same branch hold the steps and resource costs.
- **Harness:** `eval/config/harness.yaml` and `eval/config/arms.yaml` at commit 620023f hold the harness settings.
- **Data figures:** `data/manifest.json` and `data/load-logs/` in this repo give the row counts and load times.
- **Smoke figures:** `eval/results/SMOKE1/runs.jsonl` and `eval/results/SMOKE2/runs.jsonl` give the smoke latency and token cost.
