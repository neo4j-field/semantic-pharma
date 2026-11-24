# Neo4j Aura runbook

This runbook sets up the graph for arm N. You create one Aura instance, load the knowledge layer into it, check the counts and take a snapshot. You then pause or delete the instance to stop the cost.

The graph comes from two inputs. The first input is the shared knowledge in `semantic/shared/knowledge/`. The second input is the generated data in `data/`, read through `data/manifest.json`.

![Knowledge compile](../images/knowledge-compile.svg)

## Key facts

- **Instance script:** `infra/neo4j/aura.sh` creates, shows, pauses, resumes, smoke-tests and deletes the Aura instance through `neo4j-cli`.
- **Graph command:** `uv run pharma-neo` renders the Cypher files, builds the graph, checks it, snapshots it and serves the tools.
- **Tier:** Open 6 in `../semantic-plan.md` picks Aura Free for development and the smallest Aura Professional instance for the pilot and the full runs.
- **Graph size:** The plan expects about 5,100 nodes and 20,300 relationships. This size fits Aura Free.
- **Build source:** `pharma-neo build` reads the local parquet files under `data/`. It does not query Databricks or Fabric.
- **Table metadata:** The Table and Column nodes come from `data/manifest.json`. A live reader over the warehouse `information_schema` is planned but not built.
- **Tool data path:** The five arm N tools read only the graph. Each tool result has `meta.platform` set to `null` and an empty `meta.sql`.
- **Warehouse access:** Arm N reaches the warehouses only through the base tools `list_tables`, `describe_table` and `run_sql`, which every arm gets. The harness replaces each table comment in arm N's `list_tables` and `describe_table` with the graph's description.
- **Safe reruns:** Every load statement uses `MERGE` on a key. Running `build` twice gives the same graph.
- **Pruning:** Each build deletes the nodes of every managed label that the new plan no longer holds. Nodes with other labels stay.

## Prerequisites

- **Repo setup:** The Python environment must exist. Run `uv sync` from the repo root. See `local-dev.md`.
- **neo4j-cli:** The `neo4j-cli` binary and `jq` must be on your `PATH`. `aura.sh` stops with an error when either is missing.
- **Aura API client:** You need an Aura API client ID and secret from the Aura console. `neo4j-cli` stores them as an `aura-client` credential.
- **Aura IDs:** You need your Aura organization ID and project ID. Both go into `infra/.env`.
- **Generated data:** `data/manifest.json` and the parquet files under `data/` must exist. `uv run pharma-data generate` writes them.
- **Knowledge compile:** The imported reference sets must exist under `semantic/shared/knowledge/reference/`. `uv run pharma-knowledge import-reference` writes them. `pharma-neo build` stops with an error when they are missing.
- **Warehouse load:** The graph build does not need the Databricks and Fabric load. The eval run needs it, because arm N's `run_sql` queries both platforms. See `fabric-databricks.md`.

## Settings

`aura.sh` sources `infra/.env` on every run. Copy `infra/env.example` to `infra/.env` if the file does not exist yet.

- **`AURA_ORGANIZATION_ID`:** This variable names your Aura organization. It is required.
- **`AURA_PROJECT_ID`:** This variable names your Aura project. It is required.
- **`AURA_TIER`:** This variable picks `free` or `professional`. The default is `free`.
- **`AURA_INSTANCE_NAME`:** This variable names the instance. The default is `semantic-pharma`.
- **`AURA_CLOUD_PROVIDER`:** This variable picks the cloud for Professional. The default is `azure`.
- **`AURA_REGION`:** This variable picks the region for Professional, for example `eastus`. Professional requires it.
- **`AURA_MEMORY`:** This variable sets the Professional memory size. The default is `1GB`.
- **`AURA_CLIENT_CREDENTIAL`:** This variable names a stored `aura-client` credential. Leave it empty to use the default credential.
- **`AURA_DBMS_CREDENTIAL`:** This variable names the stored Bolt profile that `smoke` uses. The default is `semantic-pharma-aura`.
- **`AURA_INSTANCE_ID`:** This variable holds the instance ID. `create` prints it, and `show`, `pause`, `resume` and `delete` need it.
- **`NEO4J_URI` and `NEO4J_USERNAME`:** These variables hold the connection URL and user. `create` prints both for you to copy into `infra/.env`.
- **`NEO4J_PASSWORD`:** This secret lives only in `$PHARMA_SECRETS_DIR/aura.env`. Never put it in `infra/.env`.
- **`NEO4J_DATABASE`:** This optional variable picks the database. The default is `neo4j`.
- **`PHARMA_SECRETS_DIR`:** This variable points to the secrets folder outside the repo. The default is `~/.config/semantic-pharma`.

## Create and load the graph

Run every command from the repo root.

1. Store the Aura API client in `neo4j-cli`. Use the credentials file that the Aura console exports. The first credential you add becomes the default.

   ```bash
   neo4j-cli credential aura-client add --name semantic-pharma --env ~/Downloads/aura-client-creds.txt --rw
   ```

2. Fill the Aura settings in `infra/.env`. Set `AURA_ORGANIZATION_ID` and `AURA_PROJECT_ID`. Set `AURA_TIER=professional` and `AURA_REGION` for a pilot or full run.

   ```bash
   grep -n '^AURA_\|^NEO4J_' infra/.env | cut -d= -f1
   ```

3. Preview the create. The dry run prints each `neo4j-cli` command and calls nothing.

   ```bash
   infra/neo4j/aura.sh create --dry-run
   ```

4. Create the instance. The script asks you to type `yes` and shows the cost first. It waits until the instance runs. It then writes `$PHARMA_SECRETS_DIR/aura.env` with mode 600 and stores a `neo4j-cli` Bolt profile named by `AURA_DBMS_CREDENTIAL`.

   ```bash
   infra/neo4j/aura.sh create
   ```

5. Copy the three lines that `create` prints into `infra/.env`. These lines are `AURA_INSTANCE_ID`, `NEO4J_URI` and `NEO4J_USERNAME`. The password is not among them.

   ```bash
   infra/neo4j/aura.sh show
   ```

6. Smoke-test the instance. The script runs `RETURN 1` with the stored Bolt profile. It prints `RESULT PASS` and writes a log under `infra/smoke/logs/`.

   ```bash
   infra/neo4j/aura.sh smoke
   ```

7. Generate the data if `data/manifest.json` is missing. The default seed is 42 and the default output folder is `data/`.

   ```bash
   uv run pharma-data generate
   ```

8. Validate the shared knowledge against the manifest. The command must report `0 errors`. Warnings are allowed.

   ```bash
   uv run pharma-knowledge validate --manifest data/manifest.json
   ```

9. Import the reference sets. The command checks each file hash in the manifest. It then writes one JSON file per set and an `index.json` to `semantic/shared/knowledge/reference/`.

   ```bash
   uv run pharma-knowledge import-reference
   ```

10. Preview the build. The dry run prints the expected count per label and relationship. It also lists skipped dangling links. It does not connect.

    ```bash
    uv run pharma-neo build --dry-run
    ```

11. Load the connection settings into your shell. `pharma-neo` reads only environment variables. It does not read `infra/.env` or `aura.env` by itself.

    ```bash
    set -a
    source infra/.env
    source "${PHARMA_SECRETS_DIR:-$HOME/.config/semantic-pharma}/aura.env"
    set +a
    ```

12. Build the graph. The build applies `semantic/neo4j/schema.cypher` first. It then runs the node and relationship statements from `semantic/neo4j/load.cypher` in batches of 1,000 rows. Last, it prunes nodes the plan no longer holds. It prints the number of statements it ran.

    ```bash
    uv run pharma-neo build
    ```

13. Run the graph checks. The checks compare every label and relationship count with the plan. They also compare the supply and reference nodes with the row counts of their source tables. The command prints `N of N count checks pass` and exits 0 when all pass.

    ```bash
    uv run pharma-neo check
    ```

14. Call one tool through the stdio server. The server reads one JSON request per line and prints one JSON result per line. A result with `"error": null` means the tool works.

    ```bash
    echo '{"tool": "get_reference", "input": {"set_name": "channels"}}' | uv run pharma-neo serve
    ```

15. Write the C4 snapshot. The command writes `semantic/neo4j/snapshot/layer.cypher` and prints its SHA-256. The same graph always gives the same hash. Record the hash with the run.

    ```bash
    uv run pharma-neo snapshot
    ```

## What lands where

- **Aura instance:** The instance holds the graph in the database `neo4j`, or in `NEO4J_DATABASE` when you set it.
- **`$PHARMA_SECRETS_DIR/aura.env`:** This file holds `AURA_INSTANCE_ID`, `NEO4J_URI`, `NEO4J_USERNAME` and `NEO4J_PASSWORD`. The eval harness reads it to connect arm N.
- **`neo4j-cli` config:** The config holds the `aura-client` credential and the Bolt profile `semantic-pharma-aura`.
- **`infra/.env`:** This file holds the Aura IDs, the URI and the user name. It holds no password.
- **`semantic/shared/knowledge/reference/`:** This folder holds the imported reference sets and `index.json`. The index records the manifest hash the rows came from.
- **`semantic/neo4j/snapshot/layer.cypher`:** This file holds the layer snapshot.
- **`infra/smoke/logs/`:** This folder holds one log per smoke test.

## Rebuild

A rebuild is the same build command. The `MERGE` statements update existing nodes. The prune step removes nodes that left the sources.

1. Re-import the reference sets if `data/` changed. Skip this step when only the knowledge YAML changed.

   ```bash
   uv run pharma-knowledge import-reference
   ```

2. Re-render the Cypher files if you changed `src/pharma_semantic/neo4j/model.py`. The command rewrites `schema.cypher` and `load.cypher`. Never edit those two files by hand.

   ```bash
   uv run pharma-neo render
   ```

3. Load the connection settings, then build, check and snapshot again.

   ```bash
   set -a
   source infra/.env
   source "${PHARMA_SECRETS_DIR:-$HOME/.config/semantic-pharma}/aura.env"
   set +a
   uv run pharma-neo build
   uv run pharma-neo check
   uv run pharma-neo snapshot
   ```

4. Wipe the graph first only when you want a clean start. This statement deletes every node and relationship. The constraints stay, and the next build reuses them.

   ```bash
   neo4j-cli query "MATCH (n) DETACH DELETE n" --credential semantic-pharma-aura --rw
   ```

## Pause and resume

Pause the instance between working sessions. A paused instance keeps its data.

1. Pause the instance.

   ```bash
   infra/neo4j/aura.sh pause
   ```

2. Resume the instance before a build or an eval batch. The script asks you to confirm, because Professional bills at the full rate again. It waits until the instance runs.

   ```bash
   infra/neo4j/aura.sh resume
   ```

3. Confirm the instance answers.

   ```bash
   infra/neo4j/aura.sh smoke
   ```

## Delete

Delete the instance when the runs are done. The delete cannot be undone.

1. Preview the delete.

   ```bash
   infra/neo4j/aura.sh delete --dry-run
   ```

2. Delete the instance. The script asks you to type `yes`. It deletes the instance and removes `$PHARMA_SECRETS_DIR/aura.env`.

   ```bash
   infra/neo4j/aura.sh delete
   ```

3. Remove the stored Bolt profile. `aura.sh delete` leaves this profile in the `neo4j-cli` config.

   ```bash
   neo4j-cli credential dbms remove semantic-pharma-aura --rw
   ```

4. Clear `AURA_INSTANCE_ID`, `NEO4J_URI` and `NEO4J_USERNAME` in `infra/.env`. A later `create` prints new values.

   ```bash
   grep -n '^AURA_INSTANCE_ID\|^NEO4J_' infra/.env | cut -d= -f1
   ```

See `eval-and-teardown.md` for the teardown order across all platforms.

## Costs

These figures come from `../semantic-plan.md` and `aura.sh`. Check current Aura pricing before you create a Professional instance.

- **Aura Free:** Free costs nothing. It pauses itself when idle. A pause during an eval batch counts as an infra failure, so use Free only for development.
- **Aura Professional:** Professional bills roughly $65 per GB per month while it runs. The default 1GB instance costs roughly $65 per month. One month covers the pilot and the runs.
- **Paused Professional:** A paused instance can still bill at a reduced rate. Check the current Aura pricing page for the paused rate.
- **Stop the cost:** Run `infra/neo4j/aura.sh pause` between sessions. Run `infra/neo4j/aura.sh delete` when the runs are done.

## Verification

- **Instance:** `infra/neo4j/aura.sh show` prints the instance status. The status must be `running`.
- **Connection:** `infra/neo4j/aura.sh smoke` prints `RESULT PASS`.
- **Counts:** `uv run pharma-neo check` prints `N of N count checks pass` and exits 0.
- **Tools:** A `pharma-neo serve` request returns a result with `"error": null`.
- **Snapshot:** `uv run pharma-neo snapshot` prints a SHA-256. Two snapshots of the same graph print the same hash.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `missing environment variables: NEO4J_PASSWORD` | Your shell lacks the variables from `aura.env`. | Run the `set -a` and `source` lines from step 11. |
| `imported reference sets missing: ...` | The reference import has not run. | Run `uv run pharma-knowledge import-reference`. |
| `parquet file ... does not exist` or `... is not in the manifest` | `data/` is missing or does not match the manifest. | Run `uv run pharma-data generate`, or pass `--data` and `--manifest`. |
| `import-reference` reports a hash error | A file in `data/knowledge/` changed after the manifest was written. | Regenerate the data with `uv run pharma-data generate`. |
| `Confirmation needed and stdin is not a terminal` | `aura.sh` needs a `yes` answer and has no terminal. | Re-run the command with `--yes`. |
| `create` fails and asks for `AURA_REGION` | The Professional tier needs a region. | Set `AURA_REGION` in `infra/.env`, for example `eastus`. |
| `create` prints `already exists with id ...` | An instance with the same name exists. The script does not rewrite `aura.env`. | Copy the printed ID into `infra/.env`. If `aura.env` is gone, reset the password in the Aura console or delete and recreate the instance. |
| `smoke` prints `RESULT FAIL` | The instance is paused, or the Bolt profile is wrong. | Run `infra/neo4j/aura.sh resume`, then run `smoke` again. |
| `pharma-neo` exits 2 with a connection error | The instance is paused, or `NEO4J_URI` is wrong. | Run `infra/neo4j/aura.sh show`, resume the instance and reload the settings. |
| `check` prints `MISMATCH` lines | The graph and the current plan differ. A build may have stopped midway, or `data/` changed after the build. | Run `uv run pharma-neo build` again, then `uv run pharma-neo check`. |
| A tool returns `the graph has no Layer node; run pharma-neo build` | The graph is empty or was wiped. | Run `uv run pharma-neo build`. |
| A syntax error near `CYPHER 25` | The Neo4j server is older than Cypher 25 support. | Use Aura or a current Neo4j image. See `local-dev.md` for the Docker test. |
| The eval run cannot connect arm N | The harness reads `aura.env` from the secrets folder that `eval/config/principals.yaml` names. | Check that `aura.env` exists in that folder. See `../evaluation.md`. |

## Related docs

- **Architecture:** `../architecture.md` shows where arm N sits among the arms.
- **Pipeline:** `../pipeline.md` shows the order of data generation, warehouse load and layer builds.
- **Knowledge layers:** `../knowledge-layers.md` explains the shared knowledge and the graph model.
- **Evaluation:** `../evaluation.md` explains how the harness runs arm N.
- **Local development:** `local-dev.md` covers the Python setup and the local Neo4j Docker test.
- **Warehouses:** `fabric-databricks.md` covers the Databricks and Fabric load.
- **Teardown:** `eval-and-teardown.md` covers the eval run and the full teardown.
