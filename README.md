# semantic-pharma

semantic-pharma tests which semantic layer helps an AI agent answer pharma business questions correctly and safely. One generated dataset is split across Azure Databricks and Microsoft Fabric. Three agents answer the same questions over that data. Each agent gets a different layer, and a shared harness scores every answer.

![Architecture](docs/images/architecture.svg)

## What it compares

Each agent is called an **arm**. The arms differ only in the semantic layer. The model, the questions, the data and the base tools stay the same.

- **Arm W:** Arm W is the control. It sees only the warehouses and the base SQL tools.
- **Arm D:** Arm D uses a Databricks-only semantic layer. The layer holds Unity Catalog metadata, metric views, UC functions, a Genie space and a foreign catalog that reads the Fabric data through OneLake.
- **Arm N:** Arm N uses a Neo4j Aura knowledge graph that spans both platforms. Its tools are `get_context`, `trace_supply_exposure`, `get_lead_times`, `get_reference` and `check_policy`.

## Highlights

- **One knowledge source:** Both layers compile from the same files in `semantic/shared/knowledge/`. Neither layer holds business knowledge that the other lacks.
- **Two platforms:** Databricks holds 29 tables in `pharma_demo`. Fabric holds 14 supply tables in the Lakehouse `SUPPLY_DEMO`.
- **Planted traps:** The generator plants the traps each question checks and computes the golden answers with DuckDB.
- **Equal governance:** Every run signs in as its role's service principal. Unity Catalog masks and row filters apply to every arm, and one auditor reads every query.
- **Fair scoring:** A deterministic checker scores first. A blind LLM grader follows, and a human reviews a 10% sample.
- **Frozen layers:** Both layers freeze before the full runs. A holdout question set is written after the freeze.
- **Comparable output:** Results land in `scores.csv`. The file keeps the original experiment's columns and adds new ones.

## Quick start

These commands run on a laptop with no cloud account and no cost.

```bash
uv sync
uv run pharma-data generate
uv run pharma-data golden
uv run pytest
```

The project needs Python 3.13 and [uv](https://docs.astral.sh/uv/). The cloud steps cost money, so each runbook lists the cost and the stop command for every step.

## Commands

- **`pharma-data`:** This command generates the parquet dataset and the golden answers.
- **`pharma-load`:** This command loads the data into Databricks and Fabric. It verifies that each table exists and checks its types, row count and fingerprint, plus any extra tables.
- **`pharma-knowledge`:** This command validates and compiles the shared knowledge source.
- **`pharma-dbx`:** This command builds and deploys the Databricks layer for arm D.
- **`pharma-neo`:** This command builds and loads the Neo4j graph for arm N.
- **`pharma-eval`:** This command runs the agents and records each run.
- **`pharma-score`:** This command scores the runs and writes `scores.csv`.
- **`pharma-infra`:** This command creates, checks, pauses and deletes the cloud resources.

## Documentation

Overviews:

- [Project walkthrough](docs/walkthrough.md): a tour of the folders, the packages and their main components.
- [Architecture](docs/architecture.md): the components, the platforms, the arms and the governance model.
- [Pipeline](docs/pipeline.md): each stage from data generation to the write-up, with phases P0 to P8.
- [Knowledge layers](docs/knowledge-layers.md): how one knowledge source becomes the Databricks layer and the graph.
- [Evaluation](docs/evaluation.md): how one run is scored, audited and reported.

Runbooks:

- [Local development](docs/runbooks/local-dev.md): generate, compile and test with no cloud.
- [Fabric and Databricks](docs/runbooks/fabric-databricks.md): stand up both platforms, load, federate and deploy arm D.
- [Neo4j Aura](docs/runbooks/neo4j-aura.md): create the instance and build the graph for arm N.
- [Eval and teardown](docs/runbooks/eval-and-teardown.md): run the pilot and the full batch, score, then stop and delete every resource.
- [Fabric commands](docs/runbooks/fabric-commands.md), [Databricks setup](docs/runbooks/setup-databricks.md) and [Fabric test data](docs/runbooks/fabric-test.md): the detailed command references.

Plans:

- [Semantic plan](docs/semantic-plan.md): the design, the fairness rules and the decisions.
- [Analysis plan](docs/analysis-plan.md): the statistics and the re-run rule.
- [Pharma schema](docs/pharma-schema.md): the tables and the columns.
- [Infra README](infra/README.md): the run order, the costs and the settings.

## Credentials

Settings and secrets live in one `.env` file at the repo root. Git ignores it, so it is never committed. Run `cp .env.sample .env` and fill in the account settings. The create commands write the ids and credentials they make into `.env`. Run `uv run pharma-infra env check` to find problems with the file.
