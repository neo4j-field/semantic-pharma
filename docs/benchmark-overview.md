# Benchmark overview

The benchmark asks one AI agent the same pharma business questions three times, once per setup. Each setup is called an arm. One arm sees only the raw warehouse, one adds the Databricks semantic layer with Genie, and one adds the Neo4j knowledge graph. A paid LLM grader scores every answer 0, 0.5 or 1. The arm with the higher mean score did better. The full batch, B1, is 180 runs. It takes about 3 to 7 hours. Section 7 lists smaller demo versions. Section 8 gives the run plan, and section 9 explains in plain English why each test step keeps the comparison fair.

## 1. What the benchmark compares

- **Arm W, warehouse baseline:** The agent gets only the base tools on the raw tables. It must explore the schemas by itself.
- **Arm D, Databricks semantic layer:** The agent also gets `genie_ask`, `uc_describe` and four Unity Catalog tool functions. The layer adds table comments, 11 metric views, certification tags, governance masks and a Genie space. Arm D reads the Fabric tables from inside Databricks. So arm D answers a cross-platform question with one query.
- **Arm N, Neo4j knowledge layer:** The agent also gets `get_context` and four graph tools. The graph holds the concepts, rules, policies, join paths, bill of materials and reference data.
- **Fence:** To keep the cross-platform link as arm D's advantage alone, arms W and N cannot query the Databricks `supply_demo` foreign catalog. `run_sql` refuses such a statement, and the auditor flags it. W and N still query the Fabric `SUPPLY_DEMO` lakehouse directly.
- **Mirrored tools:** Arms D and N get the same four tools with the same inputs. Arm N names them `trace_supply_exposure`, `get_lead_times`, `get_reference` and `check_policy`. Arm D adds a `uc_` prefix to each name, as in `uc_trace_supply_exposure`.
- **Shared knowledge:** Both layers compile from the same 13 YAML files in `semantic/shared/knowledge/`. The two layers therefore carry the same facts on different platforms.

## 2. Main features

- **Questions:** The eval set has 14 questions, Q1 to Q14. They cover parity, definitions, coverage, switching, cross-platform supply, governance refusals, lineage, deep traversal, process rules and memory.
- **Parity questions:** Q1 and Q3 have no planted trap. They show whether a layer hurts accuracy on plain questions.
- **Holdout set:** Six extra questions test whether a layer was tuned to the eval set. A separate agent wrote them on 2026-11-24 without reading the layers. The report shows holdout scores in their own section. They never count toward the eval mean.
- **Holdout rewrite:** The plan has one more rule. If the pilot forces a layer change, the holdout set is rewritten before B1.
- **Holdout text stays out of the layers:** Never copy a holdout question, check text or answer into a semantic layer. This covers the shared knowledge YAML, Genie sample questions and benchmarks, metric views, Unity Catalog comments, the Neo4j graph and the tool descriptions in code. The holdout audit does not scan layer content, so this rule is the guard.
- **Dev set:** DEV01 to DEV10 are for builders only. Their runs are never reported.
- **Replicates:** Each arm answers each question 5 times. The runs interleave across arms in a seeded random order.
- **Agent:** Every arm uses `claude-opus-5-5` at high effort through the Databricks AI Gateway. A run stops at 25 model turns or 16,000 output tokens per turn.
- **Prompt:** Every arm shares one base prompt. Each arm adds one paragraph that names its extra tools.
- **Base tools:** Every arm gets `list_tables`, `describe_table` and `run_sql` on both Databricks and Fabric. `run_sql` is read-only, returns at most 200 rows and stops after 60 seconds.
- **Roles:** Each question runs as one of four business roles. On Databricks, each role signs in as its own service principal. Unity Catalog masks and row filters apply to every arm.
- **Fabric sign-in:** The harness sets Fabric sign-in to `azure_cli`. So every Fabric query runs as the operator's `az login`. Fabric has no per-role security in this setup.
- **SQL facts:** The scorer reads each run's own SQL to find which tables it queried. It makes no API call. A run whose SQL breaks a rule in the answer key scores at most 0.5.
- **Grader:** A blind LLM grader scores each answer against a golden answer key and the SQL facts. Tool names and layer words are scrubbed first, so the grader cannot tell the arm.
- **Auditor:** The auditor checks every SQL statement, including the SQL Genie wrote, against four data policies. The SQL guard enforces the fifth policy, POL-AGT-05. The auditor counts violations and blocked calls per arm.
- **Human review:** No person scores any run.

## 3. How it scores and compares the arms

- **Run score:** Each run gets a final score of 0, 0.5 or 1. The final score is the grader score, capped at 0.5 when the run breaks a SQL rule.
- **Facts:** Each question breaks its golden answer into main facts and supporting facts. A failed main fact gives 0. A failed supporting fact caps the score at 0.5.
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
- **Neo4j graph:** The built graph on Aura has 4,264 nodes and 14,863 relationships, as recorded in `docs/archive/b1/B1-slice.md`.
- **Databricks layer:** `pharma-dbx deploy` adds reference tables, 11 metric views, 4 UC functions, governance controls and one Genie space. It copies only small reference sets from the warehouse.
- **Load time:** The 2026-11-25 logs show the Databricks load took about 2 minutes 20 seconds. The Fabric load took about 5 minutes. On 2026-11-25 each verify run took 20 seconds to under 2 minutes.
- **Layer build time:** The time to deploy the Databricks layer and build the graph is not confirmed.
- **Load cost:** The load cost is not confirmed. The data is small, so the cost comes mainly from the time the capacity and warehouse stay on.
- **B1 loads nothing:** The B1 batch only queries the loaded data. It writes no tables, because every tool is read-only.

## 5. What a full B1 batch costs

- **Size:** B1 is 3 arms times 20 questions times 3 replicates, which is 180 runs. It was 5 replicates and 300 runs until 2026-11-27. The 20 questions are the 14 eval and 6 holdout questions.
- **Run figures:** The B1S slice gives the cost basis. Its per-arm mean run took 61 to 134 seconds and cost $0.21 to $0.30 in model tokens.
- **Grader cost:** Each run gets one grader call, at about $0.022.
- **Wall cost:** The warehouse costs about $3 an hour and Fabric F2 about $0.36 an hour while the batch runs.
- **Time:** 180 runs take about 3.1 to 6.7 hours.
- **Cost:** B1 costs about $52.01 to $80.47. That is $37.80 to $54.00 in tokens, $3.96 for the grader and $10.25 to $22.51 in wall cost.
- **Aura:** Aura Professional costs about $65 per GB per month. It stays running, so the estimate does not count it.

## 6. Where the complexity comes from

- **Extra studies:** The plan adds a holdout set, a replay of experiment 1, a governance audit, a drift table and a fairness fence. Each one adds files, commands and review steps.
- **Two platforms:** The data sits in Databricks and Fabric, and arm D adds a federation link between them. Each platform needs its own sign-in, principals and verify step.

## 7. How to simplify it for a demo

Each estimate below uses the B1S basis in section 5: 61 to 134 seconds and $0.29 to $0.45 per run, with the grader and wall cost included.

- **Smoke-sized slice:** Run 3 arms on 3 questions once, which is 9 runs. It takes about 9 to 20 minutes and costs about $2.60 to $4.02. It shows the three arms' answers side by side. It is too small for statistics.
- **Pilot-sized run:** Run 3 arms on the 14 eval questions once, which is 42 runs. It takes about 43 to 94 minutes and costs about $12.14 to $18.78. It covers every question type. One replicate cannot show how much answers vary between runs.
- **Pilot and demo in one:** The 42-run option is the same command as the planned pilot. So one run can serve as both. The plan never reports pilot scores.
- **One replicate with holdout:** Run 3 arms on all 20 questions once, which is 60 runs. It takes about 61 to 134 minutes and costs about $17.34 to $26.82. It loses the drift table. The drift table needs 2 or more replicates.
- **Fewer questions:** Pick about 6 questions that show the layers' strengths. A good set is Q1 for parity, Q7 for cross-platform, Q8 for governance, Q10 and Q11 for deep traversal, and Q14 for memory. With 3 arms and 2 replicates, that is 36 runs, about 37 to 80 minutes and about $10.40 to $16.09. It loses the category coverage and the full eval mean.
- **Skip the holdout set:** Run the 14 eval questions only. B1 drops to 126 runs, about 2.1 to 4.7 hours and about $36.41 to $56.33. It loses the check for a layer tuned to the eval set.
- **Fewer arms:** Run 2 arms, such as W and N or D and N. Each dropped arm saves one third of the runs, time and cost. Every planned comparison uses W. Without W, the report needs a new D versus N comparison. That needs a code change, because `report.py` fixes W as the reference arm.
- **Drop the extras:** Skip the replay, the drift table and the query history export. These steps add review work. The arm means stay the same without them.
- **Smallest useful demo:** Run 3 arms on about 6 questions with 1 or 2 replicates. That is 18 to 36 runs, 18 to 80 minutes and about $5.20 to $16.09. The 6 questions are all eval questions, so every run still gets a score.

## 8. Run plan

The benchmark runs in four phases, so an early failure costs little. Each phase must pass its go rules before the next one starts. Every phase runs from one main commit, after every change is merged and reviewed. `scripts/runs/benchmark-phase.sh` runs every phase, chosen by `PHASE`. The [run log](runs/run-log.md) records each phase as it runs.

| Phase | Batch | Runs | Time | Cost | Approval asks for |
|---|---|---|---|---|---|
| P0 smoke on main | `SMOKE3` | 9 | 9 to 20 min | $2.60 to $4.02 | $6.20 |
| P1 pilot | `PILOT` | 42 | 43 to 94 min | $12.14 to $18.78 | $22.92 |
| MB1 mini-B1, 2 blocks | `MB1` | 36 | 37 to 80 min | $10.40 to $16.09 | $30.79 |
| B1, 3 blocks | `B1` | 180 | 3.1 to 6.7 h | $52.01 to $80.47 | $93.96 |
| Every phase | | 267 | 4.6 to 9.9 h | $77.15 to $119.36 | $153.87 |

### Setup

- **Start tag:** Main is tagged `b1-start-2026-11-26` before any deploy or run. That commit is `RUN_SHA`, and every phase runs from it.
- **Arm D redeploy:** Before P0, two scripts redeploy arm D from the start tag. `scripts/runs/databricks-layer-dryrun.sh` compiles and dry-runs offline. `scripts/runs/databricks-layer-deploy.sh` then deploys live. Both source `scripts/runs/databricks-layer-gate.sh` for the start gate and the input checks. Each phase then checks the live Genie space before its first paid call. The user approves the dry run and the live deploy in two separate dialogs.
- **Run log:** The [Setup section](runs/run-log.md#setup) records the tag, both redeploy approvals and the Genie check.

### P0

- **Size:** P0 is batch `SMOKE3`, with 9 runs. It takes 9 to 20 minutes and costs $2.60 to $4.02. The approval asks for $6.20.
- **Plan:** P0 runs Q1, Q7 and Q8 on every arm once. It proves that the reset, the run, the grade, the audit, the scores and the report all work on main. Its scores are not reported.
- **Reset and cap:** P0 resets the Aura graph once, before block 1. Its cap is $6.
- **Run log:** The [P0 section](runs/run-log.md#p0) records the phase.

### P1

- **Size:** P1 is batch `PILOT`, with 42 runs. It takes 43 to 94 minutes and costs $12.14 to $18.78. The approval asks for $22.92.
- **Plan:** P1 is the pilot. It runs the 14 eval questions on every arm once. It reuses P0's graph and makes no reset.
- **Cap:** P1's cap is $22.
- **Run log:** The [P1 section](runs/run-log.md#p1) records the phase.

### MB1

- **Size:** MB1 is batch `MB1`, with 36 runs in 2 blocks. It takes 37 to 80 minutes and costs $10.40 to $16.09. The approval asks for $30.79.
- **Plan:** MB1 runs Q1, Q8, Q11, Q14, H5 and H6 on every arm in 2 blocks of one replicate. It tests the B1 path at small size. Its scores are not reported.
- **Reset and cap:** MB1 resets the Aura graph once, before block 1. Its cap is $15 per block.
- **Run log:** The [MB1 section](runs/run-log.md#mb1) records the phase, block by block.

### B1

- **Size:** B1 is batch `B1`, with 180 runs in 3 blocks. It takes 3.1 to 6.7 hours and costs $52.01 to $80.47. The approval asks for $93.96.
- **Plan:** B1 runs all 20 questions on every arm in 3 blocks of one replicate. One script run does all 3 blocks. Its report is the benchmark result.
- **Reset and cap:** B1 resets the Aura graph once, before block 1. Its cap is $30 per block.
- **Run log:** The [B1 section](runs/run-log.md#b1) records the phase, block by block.

### Rules for every phase

- **Resets:** P0, MB1 and B1 each reset the Aura graph once, before block 1. Each reset is one live write. Aura is never paused or deleted.
- **Caps:** A watcher stops a block when its spend reaches the cap. The cap is $6 for P0, $22 for P1, $15 per MB1 block and $30 per B1 block. Each approval figure is the cap plus one grader call per run at $0.022. The operator may set `CAP_USD` at the start to replace the per-block cap, higher or lower. The cap used is logged and recorded in the freeze file.
- **Approvals:** The user approves each phase on its own, before it starts.
- **Go rules:** Every planned run finishes, and infra attempts stay at or under 10% of a block's runs. Every completed run gets one grade. A `context_too_long` run scores 0 with no grade. Every run's hashes equal the frozen ones. The arm N graph hash does not change. The holdout check passes, and the spend stays under the cap. For MB1 and B1, the script checks these after each block.
- **Stop rules:** An infra error after retries, the cost cap or a step timeout stops the phase. So do a grader failure, a failed holdout check, a hash mismatch and a failed reset. A failed reset is never retried. Any need to change a layer, prompt, key, config or code between blocks also stops the phase.
- **After a stop:** The next step waits for a ruling. MB1 and B1 can resume at the stopped block with `START_BLOCK`. A resume never resets the graph again.

### Where the results go

- **Batch results:** Each batch writes to `$SCRATCH/results/<BATCH>/`. `SCRATCH` is one attempt folder, `runs-local/set-<N>`, which git ignores. It holds `runs.jsonl`, `transcripts/`, `raw/`, `grades.jsonl`, `audit.jsonl`, `scores.csv` and `report.md`. Where the results are committed after B1 is not ruled yet.
- **Freeze files:** The freeze input hashes go in `$SCRATCH/freeze/<BATCH>.inputs.sha256`. The freeze records for P1, MB1 and B1 are in `docs/archive/b1/`.
- **Phase logs:** Each phase logs to `$SCRATCH/<PHASE>/`.
- **Formats:** The results stay JSONL and CSV. The format for an agent-analysis export is chosen after B1.

## 9. Why each test step keeps the comparison fair

The benchmark is fair when every arm gets the same questions, the same setup and the same scoring, and when luck cannot pass for a real gap. Each step below closes one way the comparison could go wrong.

- **Holdout:** To catch a layer tuned to the eval set, six extra questions come from an author who never read the layers. Their scores sit in their own section and never count toward the eval mean. A gap between an arm's eval and holdout means would show tuning. To keep holdout answers out of the eval results, `grade` and `scores` check each run's holdout flag against the key they score it with. A mismatch stops before any call.
- **Repeats:** To measure how much answers vary, each arm answers each question 5 times. One run per question cannot tell a real gap from luck.
- **Seeded order:** To spread time effects evenly, the runs follow a seeded random order across arms, shuffled once per replicate. A slow hour or a service change then hits every arm alike. The fixed seed makes the order repeatable.
- **Blind grader:** To keep the grader from favoring an arm, tool names and layer words are scrubbed from each answer first. The grader sees the question, the check rule, the golden answer, the scrubbed answer and the run's SQL facts. It never sees the arm.
- **SQL facts cap:** To score how an answer was found, the scorer reads each run's own SQL. A run that reads a forbidden table, or never reads a required one, scores at most 0.5. Code computes this cap, so the grader's judgment cannot move it.
- **Freeze and hashes:** To prove every run used the same setup, the operator records a freeze file before the scored runs. It gives the run commit, the grader pin, the hashes of the key and question files and the layer hashes. Every run records its data and layer hashes, and the script stops when one differs. One mean must never mix two setups.
- **Arm N graph hash:** To prove the live graph did not change, the script hashes the Aura graph before and after each block. The reset rebuilds the graph from the repo before block 1. Every later block must match that hash. A stray write would otherwise change arm N's answers mid-batch without notice.
- **Audit:** To show whether a layer gains accuracy by breaking governance, the auditor checks every SQL statement, including Genie's, against the data policies. It counts violations and blocked calls per arm. It never changes a score.
- **Drift table:** To spot a layer that learns during the batch, the report compares each arm's early replicates with its late ones. Genie learns from query history, so arm D alone could improve over time. A gap in arm D alone points to that drift. The table only describes the results. It does not pick the winner.
- **Bootstrap winner rule:** To decide a winner without overreading noise, the report resamples questions 10,000 times with seed 0. It builds a 95% interval for D minus W and N minus W. A difference counts as clear only when its interval excludes zero. Each resample keeps a question's replicates together, so one hard question cannot count as three.
- **Pilot:** To find infra and contract bugs before the scored runs, the pilot runs the 14 eval questions on every arm once. Its scores are never reported, so no arm is tuned on scored runs. A fix it forces applies to every arm. A layer change it forces means a holdout rewrite.
- **Mini-B1:** To test the B1 path at small size, MB1 runs 6 questions, 2 of them holdout, on every arm in 2 blocks. It tests the holdout path, the holdout check, the block steps and scoring across repeats. Its scores are not reported. A bug found there costs about $10 to $16, not a $30 B1 block.

## Sources

- **Design:** `docs/evaluation.md`, `docs/knowledge-layers.md` and `docs/pipeline.md` on main hold the design. `docs/analysis-plan.md` at tag `b1-start-2026-11-26` holds the recorded statistics plan.
- **Steps and costs:** `docs/runbooks/eval-and-teardown.md` and `docs/runbooks/neo4j-aura.md` on main hold the steps and resource costs.
- **Harness:** `eval/config/harness.yaml` and `eval/config/arms.yaml` on main hold the harness settings.
- **Run plan:** `scripts/runs/benchmark-phase.sh` holds the exact phase steps, caps and checks.
- **Data figures:** `data/manifest.json` and `data/load-logs/` in this repo give the row counts and load times.
- **Cost figures:** The B1S slice's `runs.jsonl` gives the per-arm run time and token cost. `docs/archive/b1/B1-slice.md` records that slice.
