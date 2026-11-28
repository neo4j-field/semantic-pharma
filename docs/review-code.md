# Code review: size and shape of the benchmark

This review asks how much of the code the benchmark needs. It was written on 2026-11-27, after MB1 passed and before B1. Line counts come from `git ls-files` and `wc -l` at that time. Nothing here has changed the code.

## 1. What the benchmark is at its core

- **Questions:** The eval set has 14 questions. The holdout set has 6 more, which never count toward the main score.
- **Runs:** Each question runs on 3 arms. B1 is now 3 blocks, one repeat per block, so 20 × 3 × 3 = 180 runs. It was 5 blocks and 300 runs before 2026-11-27.
- **Cost and time:** At P1 rates a run costs about $0.27 and takes about 90 s with grading. The harness runs one question at a time. The 3-block B1 takes about 5 hours and costs about $65, counting about $3.36 an hour to keep the warehouse and capacity on.
- **Main limit:** The 95% ranges come from resampling questions. With 14 questions they stay wide, however many repeats each question gets. More repeats show whether an arm is consistent. They barely narrow the range.

So yes, the benchmark boils down to asking 14 questions of one agent, three ways. Its value is a fair setup and a per-question account of why an arm failed. It does not have statistical breadth.

## 2. Where the code goes

| Part | Lines | Role |
|---|---|---|
| `src/pharma_semantic/` | 13,117 | Builds and deploys the two layers, plus the layer tools the agent calls |
| `src/pharma_eval/` | 8,718 | Agent loop, tools, grader, auditor, scores and report |
| `src/pharma_infra/` | 7,758 | Cloud setup and teardown |
| `src/pharma_data/` | 5,571 | Synthetic data with planted traps, plus golden answers |
| `src/pharma_load/` | 3,084 | Loads both warehouses and checks the load |
| `src/pharma_settings/` | 534 | Settings and profile readers |
| `semantic/` | 8,467 | Built layer files, mostly generated |
| `scripts/` | 2,911 | Phase gates, hash checks, spend watcher, deploy scripts, one-off tools |
| `tests/` | 45,680 | Tests, plus 2,885 lines of fixtures |
| `docs/` Markdown | 8,439 | Plans, runbooks, records |

The core of the benchmark is the layers, the harness, the data generator and the grader. That is about 27,000 lines plus tests. The rest is cloud setup, process control and tests.

## 3. The Databricks layer

The Databricks layer is metadata in Unity Catalog. The code turns about 950 lines of hand-written knowledge YAML into SQL and JSON, then deploys it.

| Group | Lines | What it does |
|---|---|---|
| Genie | 1,104 | Builds the Genie space content, then exports and checks the live space |
| Compile plumbing | 1,066 | Orchestration, names and file writing |
| Deploy | 975 | SDK wrappers, a plan runner and a check of the renamed plan |
| UC functions | 858 | SQL table functions, written as Python f-strings |
| Metric views | 815 | Hand-written SQL, dimensions and synonyms, kept in Python |
| Arm D agent tools | 466 | Runtime tools for the agent, not layer loading |
| UC comments, tags and keys | 423 | Table and column docs |
| Reference tables | 356 | Loads the small reference sets |
| Validate and snapshot | 356 | Creates each function and view live as a test, then hashes the layer |
| Domains and Pages | 333 | UC Domains, Pages and tag policies |
| Masks and row filters | 278 | Governance controls |
| `shared/` knowledge loader | 1,405 | Pydantic models for the YAML, used by both layers |
| `shared/` other | 1,332 | Validation, tool contract, manifest and question files |

- **Essential:** The UC metadata, metric views, functions, governance and Genie content take about 2,700 lines.
- **Avoidable or smaller:** About 3,000 lines of deploy, live validation, Genie export and check, Domains and Pages, and plumbing could shrink a lot.
- **SQL inside Python:** The functions and metric specs hold hand-written SQL inside Python strings. Static `.sql` and `.yaml` files with a few parameters would be simpler to read and review.
- **Infrastructure as code:** Asset Bundles or Terraform cover schemas, grants and warehouses. As far as we know they do not hold Genie space content, metric view bodies or SQL function bodies. So the real saving is static SQL plus a thin SDK runner, not a switch to infrastructure as code.

## 4. The Neo4j layer

| Role | Lines | Files |
|---|---|---|
| Builder and load | 1,609 | model, semantic, cypher, supply, reference, catalog, build, sources |
| Agent tools that read the graph | 977 | tools, tool_context, tool_policy, tool_supply |
| Checks, snapshot hash and reset | 367 | snapshot, checks, reset |
| Plumbing | 397 | cli, graph, config |

- **Split:** Loading takes about half the code. Reading through the agent tools takes about 30%.
- **Duplicate model:** The load model is kept twice. `model.py` and `cypher.py` render 1,215 lines of committed Cypher, and a test checks the file against the model. Hand-written Cypher alone, or a stock import tool, would remove one copy.
- **Safety code:** `reset.py` checks the target before it wipes an instance. `snapshot.py` writes a sorted export so the graph hash is stable. Both exist to prove the graph did not change during a batch.

## 5. The built layer files

About 83% of `semantic/` is generated:

| Part | Lines |
|---|---|
| Generated Databricks output: SQL, metric view YAML, deploy plan, Genie JSON, reports | 5,521 |
| Generated Neo4j Cypher | 1,215 |
| Reference JSON from the generator | 296 |
| Hand-written knowledge YAML | 950 |
| Hand-written tool, check and snapshot Cypher, plus a README | 485 |

- **Content:** The built files hold the layer content. The `src` code is the compiler and deployer.
- **Stored three times:** The generated Databricks output is stored three times. The `sql/*.sql` files are review copies. `deploy_plan.json` repeats all 293 SQL steps plus 72 API steps, and it is the file the deploy runs. The metric view YAML repeats what the metric view SQL holds.
- **Hand-written core:** The real layer knowledge is the 950 lines of YAML, shared by both layers.

## 6. Cloud setup has no infrastructure as code

The repo has no Terraform, Bicep, ARM template or Asset Bundle. Cloud setup is Python that calls `azure-mgmt-fabric`, `azure-mgmt-databricks`, `msgraph-sdk` and `databricks-sdk`. It also has a hand-written Fabric REST client, `src/pharma_load/fabric_api.py`, and calls `neo4j-cli` for Aura.

| Area | Lines |
|---|---|
| Databricks setup: principals, grants, warehouse, federation, catalogs, smoke tests | 2,785 |
| Fabric and Entra: workspace, apps, principals, capacity, roles, smoke tests | 2,449 |
| Core plumbing | 900 |
| Teardown | 721 |
| Aura and local Neo4j | 628 |
| Env | 275 |

- **Smoke tests:** The smoke tests take 1,112 of these lines.
- **Terraform:** The azurerm, azuread and databricks Terraform providers could replace most of the capacity, workspace, principal, grant, warehouse, connector and catalog code. A rough guess is that this removes about 4,000 lines of Python, plus their tests.
- **Teardown:** With Terraform, teardown becomes `terraform destroy`, so most of the 721 teardown lines and the 1,834-line teardown test would go too.

## 7. Tests outnumber code

The tests hold 45,680 lines against about 38,800 lines of `src`. More test lines than code is common in well-tested projects. Here the ratio points at a real problem, because of what the tests test.

| Test folder | Test lines | Source lines | Ratio |
|---|---|---|---|
| pharma_infra | 11,622 | 7,758 | 1.50 |
| pharma_eval | 9,481 | 8,718 | 1.09 |
| scripts | 6,015 | 2,911 | 2.07, and about 3.5 for the bash scripts alone |
| pharma_semantic databricks | 5,765 | 7,030 | 0.82 |
| pharma_load | 4,686 | 3,084 | 1.52 |
| pharma_semantic neo4j | 3,476 | 3,350 | 1.04 |
| pharma_data | 1,707 | 5,571 | 0.31 |
| pharma_semantic shared | 1,314 | 2,737 | 0.48 |
| pharma_settings | 707 | 534 | 1.32 |

The largest test files show where the weight comes from:

| File | Lines | Judgment |
|---|---|---|
| `tests/scripts/test_run_scripts.py` | 2,837 | Stub trees under two bash versions for about 1,100 lines of run bash. Bloat. Deleted in B2. |
| `tests/pharma_infra/test_teardown.py` | 1,834 | Edge cases added over review rounds, many near-duplicates |
| `tests/pharma_infra/test_fabric_workspace.py` | 1,729 | About 2.5 times its 689-line module |
| `tests/pharma_eval/test_scores_report.py` | 1,010 | Mostly fair |
| `tests/pharma_infra/test_principals.py` | 785 | About 30 lines of inline fakes per test |
| `tests/pharma_eval/test_run_facts.py` | 739 | Fair |
| `tests/scripts/test_record_azure_fixtures.py` | 717 | Tests a one-off recorder. Avoidable. |
| `tests/scripts/test_databricks_layer_deploy.py` | 706 | 7 times its 97-line script. Deleted in B2. |
| `tests/scripts/test_databricks_layer_dryrun.py` | 687 | 6.5 times its 106-line script. Deleted in B2. |
| `tests/pharma_load/test_fabric_api.py` | 684 | Needed only because the REST client is hand-written |

- **Hand-rolled code:** The tests are large where the code is hand-rolled. That covers bash run scripts, cloud setup without infrastructure as code, and a custom REST client. Each one needs its own fakes and edge-case tests.
- **Review rounds:** Many tests were added one review finding at a time. Each one pins a single edge case, and nobody later merged them.
- **Under-tested core:** The core benchmark code has the lowest ratios. The data generator, which makes the golden answers, has 0.31.
- **What would shrink it:** Replacing the hand-rolled parts with Terraform and stock tools would remove most of the heavy test files. Moving the run harness from bash to Python would cut the script tests to a fraction.

## 8. Dead and one-off code

- **Unused modules:** None. Every one of the 183 `src` modules is imported somewhere.
- **One-off code:** `scripts/record_azure_fixtures.py` has 816 lines plus 717 test lines, and was used for one recording step. `scripts/eval_sqlglot_guard.py` has 364 lines plus 183 test lines, and calls itself an evaluation only. `src/pharma_eval/scoring/replay.py` and `pharma-score replay-grader` replay experiment 1. That replay matters only for the write-up comparison.
- **Lint tracking:** `scripts/check_ruff_baseline.py` and `scripts/check_mypy_overrides.py` hold 355 lines plus 329 test lines.
- **Removed-feature leftovers:** `OLD_SCORE_FILES` and its notice in `src/pharma_eval/scoring/cli.py`, around lines 298 to 312, print a note about old checker and human-review files. Two tests in `tests/pharma_eval/test_scores_report.py` cover them. They are small but can go.
- **Optional live checks:** `validate`, `genie-check` and `genie-export` total 555 lines. They verify the live layer and are optional.

## 9. Where the complexity came from

Most of the excess is process, not the eval itself.

- **Many sessions:** Many agent sessions built the code across branches, worktrees and review rounds. Phase gates, freeze files, hash checks per block, holdout audits, the clean check and the spend watcher exist to keep those sessions honest. One person running the benchmark could do it with a fraction of that.
- **No infrastructure as code:** Cloud setup was written by hand instead of with Terraform, which roughly doubles that area once its tests count.
- **Two copies of generated content:** The layers keep both a model in Python and its rendered output, plus checks that the two agree.

## 10. A better shape: 40 questions × 2 repeats

The ranges depend on the number of questions. Going from 14 to 40 eval questions makes each range about 40% narrower, because the width scales with one over the square root of the question count. Two repeats still show whether an arm is consistent.

### Run cost

| Plan | Questions | Runs | Time | Cost |
|---|---|---|---|---|
| B1 now | 14 eval + 6 holdout, 3 repeats | 180 | about 5 h | about $65 |
| B1 before 2026-11-27 | 14 eval + 6 holdout, 5 repeats | 300 | about 8 to 9 h | about $105 to $110 |
| New shape | 40 eval + 10 holdout, 2 repeats | 300 | about 8 to 9 h | about $105 to $110 |
| New shape, run 4 at a time | same | 300 | about 2.5 h | about $90 |

Running 4 at a time would need a change to the harness, a check that the gateway allows it, and a ruling on whether parallel runs bias Genie's learning. Its cost saving comes from less wall time.

### Build effort

The new shape needs 26 new eval questions and 4 new holdout questions. Each question needs:

- the question, role, purpose, platforms and traps
- a check rule and key facts, with `must_not_use` and `fresh_query_tables` entries
- golden answer code in the generator
- any new fact both layers must hold, added to `semantic/shared/knowledge/`
- a review

A rough estimate:

| Step | Effort |
|---|---|
| Questions on existing data and traps | about 1 to 2 hours each |
| Questions that need a new trap in the data | about 3 to 4 hours each |
| 26 eval questions, half of each kind | about 4 to 8 working days |
| 4 holdout questions, by an author who never saw the layers | about 1 day |
| Regenerate data, reload both warehouses, rebuild and redeploy both layers | about 1 to 2 days |
| Freeze, tag, P0, P1 over all 50 questions, MB1 | about 1 to 2 days, and about $70 in paid runs |
| B1 in the new shape | about 8 to 9 hours, and about $110 |

The total is about 2 to 3 weeks of build and review, plus about $180 in runs. Half of the new questions should need both Databricks and Fabric, because only 4 of today's 14 do.

### Recommendation

Run the 3-block B1 now. Its per-question results show where the layers help and where they tie. Then decide on the new shape, and pick the new questions to fill the gaps B1 shows.
