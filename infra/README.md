# infra

Phase P1 scripts. They create, suspend and delete every cloud resource for the comparison, and they run one smoke test per risky integration. Nothing here has run against a real tenant yet. Every script was checked only with `bash -n` and `--dry-run`.

P1 depends on the owner's cost approval and on Open 1, 2, 6 and 9 in `docs/semantic-plan.md`.

## Layout

| Path | What it does |
|---|---|
| `common.sh` | Shared helpers. Every script sources it. |
| `env.example` | Every variable name the scripts read. No values. |
| `fabric/capacity.sh` | Creates, suspends, resumes, shows or deletes the Fabric capacity. |
| `fabric/workspace_lakehouse.sh` | Creates the Fabric workspace and the `SUPPLY_DEMO` Lakehouse with schemas. Prints their ids and the SQL endpoint. |
| `fabric/smoke_load.sh` | Smoke test. Loads one parquet file into `dbo.MATERIAL_NDC_XREF`. |
| `fabric/smoke_tsql.sh` | Smoke test. Checks the recursive CTE trap and the dashed NDC trap on the SQL analytics endpoint. |
| `databricks/catalogs_warehouse.sh` | Creates the serverless SQL warehouse, the catalogs `pharma_demo` and `pharma_semantic` with their schemas, and the staging volume. |
| `databricks/principals.sh` | Creates one account group and one service principal per role. Writes each principal's OAuth profile outside the repo. |
| `databricks/grants.sh` | Grants each role group read access to the catalogs and `CAN_USE` on the warehouse. |
| `databricks/federation.sh` | Creates the Access Connector, the storage credential, the OneLake connection and the `supply_demo` foreign catalog. |
| `databricks/smoke_federation.sh` | Smoke test. Counts rows in the federated table and compares the count with the Lakehouse. |
| `databricks/smoke_recursive_cte.sh` | Smoke test. Runs a recursive CTE on the warehouse, or records the limit. |
| `databricks/smoke_genie.sh` | Smoke test. A Genie space answers one question over one UC table and one federated table, called as a role principal. |
| `neo4j/aura.sh` | Creates, shows, pauses, resumes, smoke-tests or deletes the Aura instance. |
| `smoke/make_smoke_parquet.py` | Writes the 5-row smoke parquet file when P0 data is not there yet. |
| `smoke/teardown_smoke.sh` | Removes every smoke-test object and keeps the infrastructure. |
| `smoke/teardown_all.sh` | Deletes every resource, in reverse order. |
| `smoke/logs/` | Each smoke test writes one log here. |

## Common behavior

- Every script takes `--dry-run`, `--yes` and `-h`.
- `--dry-run` prints every command with a `+` prefix and runs none of them. Lookups return placeholders such as `<space-id>`. Missing variables become placeholders such as `<FABRIC_WORKSPACE_NAME>`.
- A script asks for confirmation before it creates anything billable or deletes anything. `--yes` skips the question. Without a terminal and without `--yes`, the script stops.
- Each create step checks first whether the object exists, so a script can run again after a partial failure.
- Configuration comes from the environment. `common.sh` sources `infra/.env` when it exists. Set `PHARMA_ENV_FILE` in the shell to use another file.
- An empty line in `infra/.env` overrides a value exported in the shell. Delete the lines you set elsewhere.
- Secrets stay outside the repo in `PHARMA_SECRETS_DIR`. The default is `~/.config/semantic-pharma`. Files there have mode 600.
- Smoke logs are named `<test>_<UTC time>.log`. The root `.gitignore` ignores `*.log`. Use `git add -f infra/smoke/logs/<file>` to commit a log as evidence.

## Prerequisites

### Tools

These versions were installed on the machine where the scripts were written. Other versions may differ in flags.

| Tool | Version | Used by | Notes |
|---|---|---|---|
| Azure CLI `az` | 2.93.0 | Fabric capacity, Access Connector, OneLake token | |
| `az` extension `microsoft-fabric` | 1.0.0b1 | `fabric/capacity.sh` | Preview. Install with `az extension add --name microsoft-fabric`. |
| Fabric CLI `fab` | 1.9.0 | Workspace, Lakehouse, file upload, table load, workspace role | |
| Databricks CLI | v1.27.0 | Everything on Databricks | |
| go-sqlcmd | any current | `fabric/smoke_tsql.sh`, and the row count in `smoke_federation.sh` | Not installed where these scripts were written. Install with `brew install sqlcmd`. |
| neo4j-cli | v1.19.0 | `neo4j/aura.sh` | |
| `jq`, `perl`, `curl` | any | Helpers, SQL file rendering, the OneLake fallback | |
| `uv` | any | `smoke/make_smoke_parquet.py` | Uses the project's locked environment. |
| bash | 3.2 or later | All scripts | Tested with macOS `/bin/bash` 3.2 and bash 5.3. |

`shellcheck` was not installed, so the scripts have not been linted with it.

### Logins

1. `az login`, then `az account set --subscription <id>`.
2. `fab auth login`.
3. `databricks auth login --host <workspace URL> --profile <name>`. Put that name in `DATABRICKS_CONFIG_PROFILE`.
4. For `principals.sh`, an account-level profile: `databricks auth login --host https://accounts.azuredatabricks.net --account-id <id> --profile <name>`. Put that name in `DATABRICKS_ACCOUNT_PROFILE`. The user must be a Databricks account admin.
5. For `aura.sh`, either log in interactively or store an Aura API client: `neo4j-cli credential aura-client add --name <name> --client-id <id> --client-secret <secret> --rw`. Put that name in `AURA_CLIENT_CREDENTIAL`.

### Fabric settings a Fabric admin must enable by hand

OneLake federation fails without these. No script changes tenant settings.

| Level | Setting |
|---|---|
| Tenant | Service principals can call Fabric public APIs |
| Tenant | Allow apps running outside of Fabric to access data via OneLake |
| Tenant | Use short-lived user-delegated SAS tokens |
| Workspace | Authenticate with OneLake user-delegated SAS tokens |

The workspace setting can only be set after `workspace_lakehouse.sh create`. `federation.sh` gives the Access Connector identity the Contributor role on the workspace.

### Region

Put the Fabric capacity in the same Azure region as the Databricks workspace. This is Open 9. Set `AZURE_LOCATION` to that region.

## Run order

Copy `env.example` to `infra/.env` and fill in the first values. Later steps print ids to add.

| Step | Command | Adds to `.env` |
|---|---|---|
| 1 | `infra/fabric/capacity.sh create` | |
| 2 | Fabric admin enables the tenant settings above | |
| 3 | `infra/fabric/workspace_lakehouse.sh create` | `FABRIC_WORKSPACE_ID`, `FABRIC_LAKEHOUSE_ID`, `FABRIC_SQL_ENDPOINT` |
| 4 | Fabric admin enables the workspace setting above | |
| 5 | `infra/fabric/smoke_load.sh`. If it fails, `infra/fabric/smoke_load.sh --fallback` | |
| 6 | `infra/fabric/smoke_tsql.sh` | |
| 7 | `infra/databricks/catalogs_warehouse.sh create` | `DATABRICKS_WAREHOUSE_ID`, `PHARMA_STAGING_VOLUME_PATH` |
| 8 | `infra/databricks/principals.sh create` | |
| 9 | `infra/databricks/federation.sh create` | |
| 10 | `infra/databricks/grants.sh` | |
| 11 | `infra/databricks/smoke_federation.sh` | |
| 12 | `infra/databricks/smoke_recursive_cte.sh` | |
| 13 | `infra/databricks/smoke_genie.sh` | |
| 14 | `infra/neo4j/aura.sh create`, then `infra/neo4j/aura.sh smoke` | `AURA_INSTANCE_ID`, `NEO4J_URI`, `NEO4J_USERNAME` |
| 15 | `infra/smoke/teardown_smoke.sh` | |
| 16 | `infra/fabric/capacity.sh suspend` and, on Professional, `infra/neo4j/aura.sh pause` | |

Run `grants.sh` after `federation.sh`. It grants on `supply_demo` only when that catalog exists. Running it twice is safe.

Run `teardown_smoke.sh --keep-fabric-table` once P2 has loaded the real `MATERIAL_NDC_XREF`, so the real table is kept.

## Cost per step and how to stop it

All figures are rough. Check current pricing for the chosen region before step 1.

| Step | What bills | Rough cost | How to stop |
|---|---|---|---|
| Fabric capacity | Capacity while active | F2 about $0.36 per hour. F4 about $0.72 per hour. | `fabric/capacity.sh suspend`. Delete with `fabric/capacity.sh delete`. |
| Fabric workspace, Lakehouse, Fabric smoke tests | Capacity time, OneLake storage | Covered by the capacity. Storage is negligible. | Suspend the capacity. |
| SQL warehouse | Serverless compute while running | 2X-Small about 4 DBU per hour, roughly $3 per hour. It starts on create. | Auto-stop after 5 idle minutes. `databricks/catalogs_warehouse.sh stop` stops it at once. |
| Catalogs, schemas, volume | Storage | Negligible | `databricks/catalogs_warehouse.sh delete` |
| Principals, groups, grants | Nothing | $0 | `databricks/principals.sh delete` |
| Access Connector, credential, connection, foreign catalog | Nothing by themselves | $0 | `databricks/federation.sh delete` |
| Federation, recursive CTE and Genie smoke tests | Warehouse minutes. Federated reads also draw Fabric capacity. | A few dollars | Warehouse auto-stop. Suspend the capacity. |
| Aura Free | Nothing | $0. It pauses when idle. | `neo4j/aura.sh delete` |
| Aura Professional | Instance while running | About $65 per GB per month. 1GB is the default. | `neo4j/aura.sh pause` or `neo4j/aura.sh delete` |

The largest risk is a resource left running. `smoke/teardown_all.sh` deletes everything. It asks you to type `delete everything` unless `--yes` is passed. It resumes a suspended capacity first, because the `fab` calls in the teardown expect an active capacity. Check the Azure portal, the Databricks account console and the Aura console afterwards.

## Open decisions each script depends on

| Script | Open decision | What changes if the decision changes |
|---|---|---|
| `fabric/workspace_lakehouse.sh`, `fabric/smoke_load.sh`, `fabric/smoke_tsql.sh` | Open 1: Lakehouse or Warehouse | A Warehouse needs a new create step and a `COPY INTO` load instead of `fab table load`. The T-SQL smoke test still applies. |
| `databricks/federation.sh`, `databricks/smoke_federation.sh`, `databricks/smoke_genie.sh` | Open 2: OneLake federation | The fallback copies the 14 supply tables into UC. `federation.sh` is then not run, and the smoke tests point at the copied tables. |
| `databricks/smoke_genie.sh` | Open 3: Genie One or the Genie Agent | The script tests the Genie Agents API directly. Genie One through its MCP server is not tested here. The grant and principal checks hold for both. |
| `databricks/smoke_recursive_cte.sh` | Open 4: UC functions, including the BOM trace | The test shows whether a recursive CTE can implement the trace. |
| `databricks/principals.sh`, `databricks/grants.sh`, `databricks/smoke_genie.sh` | Open 5: one service principal per role | A harness gate instead would make the principals and per-role grants unnecessary. |
| `neo4j/aura.sh` | Open 6: Aura tier | `AURA_TIER` picks Free or Professional. Professional needs `AURA_REGION`. |
| `fabric/capacity.sh` | Open 9: Azure region | `AZURE_LOCATION` must match the Databricks workspace region. |

## Fallbacks

- **Table load:** If `fab table load` fails or lands the table outside `dbo`, `smoke_load.sh --fallback` uploads with the OneLake DFS API and calls the Load Table API through `fab api`. If both land outside `dbo`, a loader can write the Delta table straight to `Tables/dbo/<table>`, for example with `uv run --with deltalake`. A Warehouse with `COPY INTO` is the last fallback under Open 1.
- **Federation:** If `smoke_federation.sh` fails after the settings are checked, follow the Open 2 fallback.
- **Recursive CTE:** If it fails on the warehouse, the log records the error and the version. The BOM trace then needs another approach under Open 4.

## Notes and known gaps

- The federated catalog lowercases table names. `MATERIAL_NDC_XREF` in Fabric is `supply_demo.dbo.material_ndc_xref` in UC.
- OneLake federation needs Databricks SQL version 2025.40 or later. `smoke_federation.sh` logs the version.
- Databricks recursive CTEs need Databricks SQL or DBR 17.0 and later. The default limit is 100 levels. The smoke query sets `MAX RECURSION LEVEL 20`.
- The storage credential is not created with `--read-only`. It is not verified whether federation accepts a read-only credential.
- Role principals get workspace access through group assignment as USER. The default workspace `users` group gives them `databricks-sql-access`. Check this if the Genie smoke test fails on access.
- The Fabric workspace name must have no spaces, because `fab` paths use it.
- The Aura create output fields `id`, `connection_url`, `username` and `password` are assumed from the Aura API. They are not verified against a real create.
- The `curl` calls in `smoke_load.sh --fallback` are the only direct HTTP calls. No CLI covers the OneLake DFS upload apart from `fab cp`, which the fallback must avoid.
- SQL on Databricks runs through the Statement Execution API with `databricks api post`, because the Databricks CLI has no command that runs a SQL statement.

## Preview features

| Feature | Used by | Status |
|---|---|---|
| `az` extension `microsoft-fabric` | `fabric/capacity.sh` | Preview extension, 1.0.0b1 |
| Fabric Load Table API | `fabric/smoke_load.sh` | Preview |
| Lakehouse schemas | `fabric/workspace_lakehouse.sh` | Check the current label in the Fabric docs |
| OneLake catalog federation | `databricks/federation.sh` | Treated as preview |
| `az databricks access-connector` | `databricks/federation.sh` | May print a preview notice |
| Genie Agents API | `databricks/smoke_genie.sh` | Core not labeled as preview |

## Verified against

- Local `--help` output of `az` 2.93.0 with `microsoft-fabric` 1.0.0b1, `databricks` v1.27.0 and `neo4j-cli` v1.19.0.
- The installed `fab` 1.9.0 source for `fab exists`, `fab api`, `fab acl`, `fab cp`, `fab mkdir` and `fab table load`.
- Databricks docs: OneLake query federation, the Genie Agents conversation API, and the recursive CTE reference.
- Microsoft Learn: the Fabric Load Table API, Lakehouse schemas, and the go-sqlcmd authentication and utility pages.
