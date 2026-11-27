# Semantic pharma benchmark: where things stand

## Initial implementation is done

The first version of the project is complete. It sets up Databricks, Fabric and Neo4j, builds a semantic layer on Databricks and on Neo4j, and runs a full benchmark suite against both. The goal is to test whether a semantic layer helps an AI agent answer business questions correctly and safely, and how the Databricks layer compares with the Neo4j layer. The results turned out to be unreliable. The benchmark design had basic flaws. The infrastructure setup and the way each agent reached the data added more problems, and together they skewed the results.

What was built:

- A synthetic eye-care pharma company. Sales and claims data sits in Databricks, and supply chain data sits in Fabric. The data has planted traps, such as stale tables and restricted patient data.
- Cloud setup and data loading for Databricks, Fabric and Neo4j Aura.
- One set of business knowledge files that compiles into both semantic layers. On Databricks the layer is Unity Catalog metadata, metric views, functions and Genie. On Neo4j it is a knowledge graph.
- Three agents, each called an arm, that get the same model and questions: warehouse only, Databricks layer and Neo4j layer.
- A benchmark harness with an agent loop, an AI grader, a policy auditor, cost and time tracking, and reports.

## The first benchmark run was inconclusive

The first small run, MB1, is written up in the [MB1 report](https://github.com/neo4j-field/semantic-pharma/blob/main/docs/runs/mb1-report.md). It showed no real difference between the Neo4j and Databricks layers. Both scored 100% on every question, so the test hit its ceiling and could not tell them apart. The warehouse-only agent lost only on questions whose answer exists only in the layers. That gap is built into the design, so it is not a finding. In short, the run proved nothing either way.

## What a deep look at the benchmark setup found

- The questions were reused from the earlier demo, where they were written alongside the graph. So they test what that graph was built to answer, rather than a neutral set of business needs.
- The test was tuned to its own questions. In the earlier demo, the graph was fixed after the first run to answer the questions it had missed, and those questions were then run again. Grading rules were loosened after seeing the agents' answers. The port rewrote 11 of the 14 grading rules again.
- There was no proper holdout. The earlier demo had none. Our holdout questions spelled out every definition, and all three agents scored 100% on them, the warehouse-only agent included. So the holdout could not show whether a layer was tuned to the test.
- Very few questions needed data from both Databricks and Fabric. Only 4 of 14 did. This was the biggest gap, because guiding an agent across several sources is one of the main values of a semantic layer.
- The set was too small and the scoring too coarse. It had 14 questions, scores of 0, 0.5 or 1 and a single AI grader.
- The arms were not equal. Each layer's prompt told the agent how to work, for example to start with one context call, while the warehouse agent got different advice. Some Neo4j tools did a whole cross-platform walk in one call. The Databricks arm joined the two platforms in one federated query. Only the warehouse agent had to work out which source to read and how to combine them.

A code review found more issues in the setup:

- Some Fabric data was copied into the Neo4j graph. So the Neo4j arm could answer supply questions without reading Fabric at all.
- Generated layer output was stored two or three times. One example is the Databricks output, kept as SQL files, as a deploy plan and as metric view YAML.
- Much of the code was process control for the agent sessions, not the benchmark itself.

The full review of all these challenges is in [fix-benchmarking.md](https://github.com/neo4j-field/semantic-pharma/blob/main/docs/plans/fix-benchmarking.md).

## The larger benchmark run, B1, just finished

B1 ran the same benchmark at a larger scale, with 180 runs in three blocks. So far the results are as expected. They are inconclusive, and both layers show the same results. I let it run to the end to measure how much the scores vary from one run to the next. That variance will feed into the new benchmark design.

## Next steps

I am working with Claude to redesign the benchmark setup and questions and to run a much more comprehensive test. The plan, at a high level:

- **One lead session runs the build:** A single long-running Claude lead session works through the plan on its own. It starts builder, reviewer, question author and key checker agents as it needs them. A plain watcher script checks for stalls and restarts the lead if it exits.
- **Fixed limits instead of prompts:** A permission file, a tested guard hook and fixed live scripts decide what any agent may do. Nothing waits on a person to approve a prompt, and no agent can change its own limits.
- **Business spec and questions:** A business spec and data dictionary come first. Then two models write the questions and answer keys. This is the longest part of the build.
- **Layer changes and parity tests:** Both layers are rebuilt so the Neo4j graph holds metadata only. Tests check that both layers hold the same knowledge, item by item.
- **New scorer and runner:** A new scorer compares extracted facts with the keys in code. A new runner runs the arms and builds the reports. The scorer also re-scores B1's 180 runs.
- **Cleanup:** Dead code from the first version is removed, one small change at a time.
- **Live steps:** Load and deploy, a small pilot on dev questions, the holdout draw and seal, a final freeze, then the scored runs and the write-up.

I am kicking off the build now and will leave it running through the day. Hopefully it is done by the end of the day. Then I will run the benchmarks overnight and hopefully have results by morning.

## The new benchmark design

- **Two questions:** Does a semantic layer guide an agent to the right source, and across sources, better than the warehouse alone? And how does the Databricks layer compare with the Neo4j layer in how well, and how differently, each one guides the agent?
- **More and harder questions:** The new set has 48 questions. 40 are scored, and 8 of those are a sealed holdout drawn at random. The other 8 are dev questions for the pilot.
- **Most questions cross both platforms:** 24 of the 40 scored questions need data from both Databricks and Fabric. They range from 1 to 4 hops between the sources.
- **Questions written by two different models:** A Claude author writes half of the questions, and GPT, run through Codex, writes the other half. Each question skill is split evenly between them, so a result cannot come from one model's writing style.
- **Each model checks the other's keys:** Each model writes its own answer key for the other model's questions. A mismatch is settled before any scored run. The authors work from the business spec and the data, never the layer code.
- **Equal arms:** Every arm uses the same model, prompt shape, base tools and query engine, and each queries both platforms the same way. The layer is the only difference.
- **Fact-based scoring:** An AI pulls the facts out of each answer, and code compares them with the key. Route keys check which sources each run read. A second model re-extracts a sample of runs to check the extraction. There is no human scoring.
- **Fixed before any scored run:** The hypotheses and statistics are written down first. That includes a set margin for calling the two layers a tie, a safety and cost comparison, and a check of whether a layer was tuned to the test.
- **A pilot catches a ceiling early:** The dev pilot runs before the holdout is sealed. If the questions are too easy or too hard, both authors adjust them before the scored runs.

## Good benchmark design is harder than it looks

Working through this showed how much care a fair benchmark takes:

- **Fair arms:** Every arm needs the same model, prompt shape, base tools and query engine. The layer should be the only difference, and tests should prove it.
- **Separate questions:** The question authors should never see the layer code. A second author should check each answer key on its own. A sealed holdout, drawn at random, shows whether a layer was tuned to the test.
- **Judging:** An AI should only pull the facts out of each answer. Code should then compare those facts with the key and check which sources each run read.
- **Analysis:** The hypotheses and statistics should be fixed before any scored run. The test needs enough questions to detect a real gap, and they must be hard enough to avoid a ceiling.

Each of these takes real work, and that is why this is taking longer than a normal build:

- **Fairness has to be proven, not assumed:** It is easy to give one arm a small edge by accident, through a prompt line, a helper tool or a shortcut query. Each difference has to be found, removed and then covered by a test. Both layers also have to hold the same knowledge. A test checks every fact item by item, and anything one platform cannot express is listed and disclosed.
- **Two good layers are hard to tell apart:** When both layers do well, the gap between them is small. Finding it needs harder questions, more of them and repeated runs. We also have to decide up front how close two scores must be to count as a tie, or the result can be read either way after the fact.
- **Questions and answer keys are slow to write well:** Each question needs a checked answer key, built from the data rather than from what an agent said. The holdout has to stay sealed, even from the people and agents building the layers. Otherwise it proves nothing.
- **Three platforms means three sets of problems:** Databricks, Fabric and Neo4j each have their own login, deploy steps and quirks. The data has to match across all three, and every arm has to reach it the same way.
- **Live runs are slow and cost money:** Every run calls the model, the cloud platforms and the grader. B1 alone took hours for 180 runs. A flaw found after a run means fixing it and running again.
- **The AI builders need guardrails:** Claude agents write much of the code. They need hard limits so they cannot read the holdout, loosen the grading or tune a layer to the test. Building and checking those limits is a project of its own.
- **Review takes rounds:** Every change gets reviewed, and each review tends to find the next gap. Skipping that is how the first version ended up with results we cannot trust.
