*Semantic pharma benchmark: where things stand*

*Initial implementation is done*
The first version of the project is complete. It sets up Databricks, Fabric and Neo4j, builds a semantic layer on Databricks and on Neo4j, and runs a full benchmark suite against both. The goal is to test whether a semantic layer helps an AI agent answer business questions correctly and safely, and how the Databricks layer compares with the Neo4j layer.

What was built:
- A synthetic eye-care pharma company. Sales and claims data sits in Databricks, and supply chain data sits in Fabric. The data has planted traps, such as stale tables and restricted patient data.
- Cloud setup and data loading for Databricks, Fabric and Neo4j Aura.
- One set of business knowledge files that compiles into both layers. On Databricks the layer is Unity Catalog metadata, metric views, functions and Genie. On Neo4j it is a knowledge graph.
- Three agents, each called an arm, that get the same model and questions: warehouse only, Databricks layer and Neo4j layer.
- A benchmark harness with an agent loop, an AI grader, a policy auditor, cost and time tracking, and reports.

*The first benchmark run was inconclusive*
The first small run, MB1, is written up in `docs/runs/mb1-report.md`. It showed no real difference between the Neo4j and Databricks layers. Both scored 100% on every question, so the test hit its ceiling and could not tell them apart. The warehouse-only agent lost only on questions whose answer exists only in the layers. That gap is built into the design, so it is not a finding. In short, the run proved nothing either way.

*What a deep look at the benchmark setup found*
- The questions came from the original Neo4j demo. The people who built that graph wrote them, so they lean toward what the Neo4j layer does well.
- There was no proper holdout. The original demo had none, and its layer was tuned on its own test questions. Our holdout questions spelled out every definition, so even the warehouse-only agent got them right.
- Very few questions needed data from both Databricks and Fabric. Only 4 of 14 did. This was the biggest gap, because guiding an agent across several sources is one of the main values of a semantic layer.
- The set was too small and the scoring too coarse. It had 14 questions, scores of 0, 0.5 or 1 and a single AI grader. Several grading rules had also been loosened after seeing the agents' answers.
- The arms did not run the same way. The Databricks arm joined the two platforms in one federated query, while the other arms had to join the results themselves.

A code review found more issues in the setup:
- Some Fabric data was copied into the Neo4j graph. So the Neo4j arm could answer supply questions without reading Fabric at all.
- Generated layer output was stored two or three times. One example is the Databricks output, kept as SQL files, as a deploy plan and as metric view YAML.
- Much of the code was process control for the agent sessions, not the benchmark itself.

*Good benchmark design is harder than it looks*
Working through this showed how much care a fair benchmark takes:
- *Fair arms:* Every arm needs the same model, prompt shape, base tools and query engine. The layer should be the only difference, and tests should prove it.
- *Separate questions:* The question authors should never see the layer code. A second author should check each answer key on its own. A sealed holdout, drawn at random, shows whether a layer was tuned to the test.
- *Judging:* An AI should only pull the facts out of each answer. Code should then compare those facts with the key and check which sources each run read.
- *Analysis:* The hypotheses and statistics should be fixed before any scored run. The test needs enough questions to detect a real gap, and they must be hard enough to avoid a ceiling.

*Next steps*
I am working with Claude to redesign the benchmark setup and questions and to run a much more comprehensive test. The new design has 40 scored questions, and 8 of them are a sealed holdout. Most of the 40 need both Databricks and Fabric. Every arm queries both platforms through the same engine, and the Neo4j graph holds metadata only.

I am kicking off the build now and will leave it running through the day. Hopefully it is done by the end of the day. Then I will run the benchmarks overnight and hopefully have results by morning.
