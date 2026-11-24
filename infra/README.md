# infra

Phase P1 scripts. They create, suspend and delete every cloud resource for the comparison, and they run one smoke test per risky integration. The Fabric commands except `fabric principals`, `federation.sh` and `pharma-infra databricks smoke-federation` have run against the real tenant. The other scripts were checked only with `bash -n` and `--dry-run`.

`fabric-commands.md` at the repo root is the day-to-day guide for the Fabric commands.

P1 depends on the owner's cost approval and on Open 1, 2, 6 and 9 in `docs/semantic-plan.md`.

## Layout

| Path | What it does |
|---|---|
| `common.sh` | Shared helpers. Every script sources it. |
| `env.example` | Every variable name the scripts read. No values. |
| `pharma-infra fabric capacity` | Creates, suspends, resumes, shows or deletes the Fabric capacity. |
| `pharma-infra fabric workspace` | Creates the Fabric workspace and the `SUPPLY_DEMO` Lakehouse with schemas. Prints their ids and the SQL endpoint. |
| `pharma-infra fabric smoke-load` | Smoke test. Loads one parquet file into `dbo.MATERIAL_NDC_XREF`. |
| `pharma-infra fabric smoke-tsql` | Smoke test. Checks the recursive CTE trap and the dashed NDC trap on the SQL analytics endpoint. |
| `pharma-infra fabric load` | Loads every Fabric table in `data/manifest.json` with `pharma-load fabric`, then runs `pharma-load verify --platform fabric`. |
| `pharma-infra fabric principals` | Creates, shows or deletes one Entra app and service principal per role for the Fabric SQL analytics endpoint. Writes their secrets to `$PHARMA_SECRETS_DIR/fabric_principals.env`. |
| `fabric/sql/` | The T-SQL files that `smoke-tsql` runs. |
| `databricks/catalogs_warehouse.sh` | Creates the serverless SQL warehouse, the catalogs `pharma_demo` and `pharma_semantic` with their schemas, and the staging volume. |
| `databricks/principals.sh` | Creates one account group and one service principal per role. Writes each principal's OAuth profile outside the repo. |
| `databricks/grants.sh` | Grants each role group read access to `pharma_demo`, the parts of `pharma_semantic` that arm D needs (`sql/grants_pharma.sql`), the `pharma_semantic` tables the Genie space lists, and `supply_demo` once it exists. Also grants `CAN_USE` on the warehouse. Run it again after `federation.sh` and after `pharma-dbx deploy`. |
| `databricks/federation.sh` | Creates the Access Connector, the storage credential, the OneLake connection and the `supply_demo` foreign catalog. |
| `pharma-infra databricks smoke-federation` | Smoke test. Counts rows in the federated table and compares the count with the Lakehouse. |
| `databricks/smoke_recursive_cte.sh` | Smoke test. Runs a recursive CTE on the warehouse, or records the limit. |
| `databricks/smoke_genie.sh` | Smoke test. A Genie space answers one question over one UC table and one federated table, called as a role principal. |
| `neo4j/aura.sh` | Creates, shows, pauses, resumes, smoke-tests or deletes the Aura instance. |
| `smoke/make_smoke_parquet.py` | Writes the 5-row smoke parquet file when P0 data is not there yet. |
| `smoke/teardown_smoke.sh` | Removes every smoke-test object and keeps the infrastructure. |
| `smoke/teardown_all.sh` | Deletes every resource, in reverse order. |
| `smoke/logs/` | Each smoke test writes one log here. |

## Common behavior

- Every script takes `--dry-run`, `--yes` and `-h`.
- `pharma-infra` exits 0 on success, 1 when a check or a cloud call fails, and 2 when a setting, a config file or an input is missing or malformed.
- The Fabric commands and the federation smoke test are Python, in `src/pharma_infra/`. Run them with `uv run pharma-infra fabric <command>` or `uv run pharma-infra databricks smoke-federation`, and put the flags after the command, for example `uv run pharma-infra fabric capacity resume --dry-run`. `uv run pharma-infra fabric -h` and `uv run pharma-infra databricks -h` list the commands.
- `pharma-infra` runs SQL through Python drivers, the same ones `pharma_load` and `pharma_eval` use: `mssql-python` with `DefaultAzureCredential` for the Fabric SQL analytics endpoint, and `databricks-sql-connector` with Databricks unified auth for the warehouse. No `sqlcmd` install is needed.
- `--dry-run` prints every command with a `+` prefix and runs none of them. Lookups return placeholders such as `<space-id>`. Missing variables become placeholders such as `<FABRIC_WORKSPACE_NAME>`.
- A script asks for confirmation before it creates anything billable or deletes anything. `--yes` skips the question. Without a terminal and without `--yes`, the script stops.
- Each create step checks first whether the object exists, so a script can run again after a partial failure.
- Configuration comes from the environment. `common.sh` sources `infra/.env` when it exists. Set `PHARMA_ENV_FILE` in the shell to use another file. `pharma-infra` reads the same file. It does not expand `$VAR` references in values.
- An empty line in `infra/.env` overrides a value exported in the shell. Delete the lines you set elsewhere.
- Secrets stay outside the repo in `PHARMA_SECRETS_DIR`. The default is `~/.config/semantic-pharma`. Files there have mode 600.
- Smoke logs are named `<test>_<UTC time>.log`. The root `.gitignore` ignores `*.log`. Use `git add -f infra/smoke/logs/<file>` to commit a log as evidence.

## Prerequisites

### Tools

These versions were installed on the machine where the scripts were written. Other versions may differ in flags.

| Tool | Version | Used by | Notes |
|---|---|---|---|
| Azure CLI `az` | 2.93.0 | Fabric capacity, Access Connector, OneLake token | |
| `az` extension `microsoft-fabric` | 1.0.0b1 | `pharma-infra fabric capacity` | Preview. Install with `az extension add --name microsoft-fabric`. |
| Fabric CLI `fab` | 1.9.0 | Workspace, Lakehouse, file upload, table load, workspace role | |
| Databricks CLI | v1.27.0 | The Databricks shell scripts | |
| neo4j-cli | v1.19.0 | `neo4j/aura.sh` | |
| `jq`, `perl` | any | Helpers, SQL file rendering | |
| `uv` | any | `pharma-infra`, `smoke/make_smoke_parquet.py` | Uses the project's locked environment. |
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
| Tenant | Service principals can call Fabric public APIs. Allow the group `pharma-fabric-sps`. |
| Tenant | Allow apps running outside of Fabric to access data via OneLake |
| Tenant | Use short-lived user-delegated SAS tokens |
| Workspace | Authenticate with OneLake user-delegated SAS tokens |

The workspace setting can only be set after `pharma-infra fabric workspace create`. `federation.sh` gives the Access Connector identity the Contributor role on the workspace.

`pharma-infra fabric principals create` creates the group `pharma-fabric-sps`. In the neo4j tenant, regular users cannot register apps or create security groups. An Entra admin must create the four role apps and the group with you as owner, or give you the Application Developer role. `principals create` then reuses those objects.

### OpenSSL on macOS

The ODBC driver bundled in `mssql-python` loads only OpenSSL 1.0, 1.1 or 3. Homebrew's `openssl` alias now points to OpenSSL 4, so every connection to the SQL analytics endpoint fails with "OpenSSL library could not be loaded" (mssql-python issue #826). The repo `.envrc` sets `DYLD_LIBRARY_PATH` to `$(brew --prefix openssl@3)/lib` on macOS. Without direnv, export it yourself.

### Region

Put the Fabric capacity in the same Azure region as the Databricks workspace. This is Open 9. Set `AZURE_LOCATION` to that region.

## Run order

Copy `env.example` to `infra/.env` and fill in the first values. Later steps print ids to add.

| Step | Command | Adds to `.env` |
|---|---|---|
| 1 | `uv run pharma-infra fabric capacity create` | |
| 2 | Fabric admin enables the tenant settings above | |
| 3 | `uv run pharma-infra fabric workspace create` | `FABRIC_WORKSPACE_ID`, `FABRIC_LAKEHOUSE_ID`, `FABRIC_SQL_ENDPOINT` |
| 4 | Fabric admin enables the workspace setting above | |
| 5 | `uv run pharma-infra fabric smoke-load` | |
| 6 | `uv run pharma-infra fabric smoke-tsql` | |
| 7 | `infra/databricks/catalogs_warehouse.sh create` | `DATABRICKS_WAREHOUSE_ID`, `PHARMA_STAGING_VOLUME_PATH` |
| 8 | `infra/databricks/principals.sh create`, then `uv run pharma-infra fabric principals create` | |
| 9 | `infra/databricks/federation.sh create` | |
| 10 | `infra/databricks/grants.sh` | |
| 11 | `uv run pharma-infra databricks smoke-federation` | |
| 12 | `infra/databricks/smoke_recursive_cte.sh` | |
| 13 | `infra/databricks/smoke_genie.sh` | |
| 14 | `infra/neo4j/aura.sh create`, then `infra/neo4j/aura.sh smoke` | `AURA_INSTANCE_ID`, `NEO4J_URI`, `NEO4J_USERNAME` |
| 15 | `infra/smoke/teardown_smoke.sh` | |
| 16 | `uv run pharma-infra fabric capacity suspend` and, on Professional, `infra/neo4j/aura.sh pause` | |

Run `grants.sh` after `federation.sh`. It grants on `supply_demo` only when that catalog exists. Running it twice is safe.

Once `data/` exists, `uv run pharma-infra fabric load` loads every Fabric table in `data/manifest.json` and verifies the row counts.

Run `teardown_smoke.sh --keep-fabric-table` once P2 has loaded the real `MATERIAL_NDC_XREF`, so the real table is kept.

## Cost per step and how to stop it

All figures are rough. Check current pricing for the chosen region before step 1.

| Step | What bills | Rough cost | How to stop |
|---|---|---|---|
| Fabric capacity | Capacity while active | F2 about $0.36 per hour. F4 about $0.72 per hour. | `pharma-infra fabric capacity suspend`. Delete with `pharma-infra fabric capacity delete`. |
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
| `pharma-infra fabric workspace`, `smoke-load`, `smoke-tsql`, `load` | Open 1: Lakehouse or Warehouse | A Warehouse needs a new create step and a `COPY INTO` load instead of the Load Schema Table API. The T-SQL smoke test still applies. |
| `databricks/federation.sh`, `pharma-infra databricks smoke-federation`, `databricks/smoke_genie.sh` | Open 2: OneLake federation | The fallback copies the 14 supply tables into UC. `federation.sh` is then not run, and the smoke tests point at the copied tables. |
| `databricks/smoke_genie.sh` | Open 3: Genie One or the Genie Agent | The script tests the Genie Agents API directly. Genie One through its MCP server is not tested here. The grant and principal checks hold for both. |
| `databricks/smoke_recursive_cte.sh` | Open 4: UC functions, including the BOM trace | The test shows whether a recursive CTE can implement the trace. |
| `databricks/principals.sh`, `databricks/grants.sh`, `databricks/smoke_genie.sh` | Open 5: one service principal per role | A harness gate instead would make the principals and per-role grants unnecessary. |
| `neo4j/aura.sh` | Open 6: Aura tier | `AURA_TIER` picks Free or Professional. Professional needs `AURA_REGION`. |
| `pharma-infra fabric capacity` | Open 9: Azure region | `AZURE_LOCATION` must match the Databricks workspace region. |

## Fallbacks

- **Table load:** The Lakehouse has schemas enabled. `fab table load` and the schema-less Load Table API do not support that. They fail with `UnsupportedOperationForSchemasEnabledLakehouse` (fabric-cli issue #279). So `smoke-load` and `pharma-load fabric` default to `--method api`: an upload with the OneLake DFS API, then the Load Schema Table (beta) API, which takes the schema in its path. `--method fab` still runs `fab cp` and `fab table load`, to confirm the failure on the tenant. If the API path fails or lands the table outside `dbo`, a loader can write the Delta table straight to `Tables/dbo/<table>`, for example with `uv run --with deltalake`. A Warehouse with `COPY INTO` is the last fallback under Open 1.
- **Federation:** If `pharma-infra databricks smoke-federation` fails after the settings are checked, follow the Open 2 fallback.
- **Recursive CTE:** If it fails on the warehouse, the log records the error and the version. The BOM trace then needs another approach under Open 4.

## Notes and known gaps

- The federated catalog lowercases table names. `MATERIAL_NDC_XREF` in Fabric is `supply_demo.dbo.material_ndc_xref` in UC.
- OneLake federation needs Databricks SQL version 2025.40 or later. `pharma-infra databricks smoke-federation` logs the version.
- Databricks recursive CTEs need Databricks SQL or DBR 17.0 and later. The default limit is 100 levels. The smoke query sets `MAX RECURSION LEVEL 20`.
- The storage credential is not created with `--read-only`. It is not verified whether federation accepts a read-only credential.
- Role principals get workspace access through group assignment as USER. The default workspace `users` group gives them `databricks-sql-access`. Check this if the Genie smoke test fails on access.
- The Fabric workspace name must have no spaces, because `fab` paths use it.
- The Aura create output fields `id`, `connection_url`, `username` and `password` are assumed from the Aura API. They are not verified against a real create.
- The OneLake DFS upload and the Load Schema Table call are direct HTTPS calls from `pharma_load.fabric_loader`. The token comes from `DefaultAzureCredential`, so `az login` is enough.
- A loaded table can take minutes to show on the SQL analytics endpoint. After the tables land, `pharma-load fabric --method api` and `pharma-infra fabric smoke-load` call the Refresh SQL Endpoint Metadata API, so the table shows at once. They fail if any table does not sync. This call has not yet run against the real tenant.
- SQL in the Databricks shell scripts runs through the Statement Execution API with `databricks api post`, because the Databricks CLI has no command that runs a SQL statement. `pharma-infra databricks smoke-federation` uses `databricks-sql-connector` instead.
- The smoke-tsql batches start with `SET NOCOUNT ON`. `mssql-python` returns their rows. This was checked against the live endpoint.

## Preview features

| Feature | Used by | Status |
|---|---|---|
| `az` extension `microsoft-fabric` | `pharma-infra fabric capacity` | Preview extension, 1.0.0b1 |
| Fabric Load Schema Table API | `pharma-infra fabric smoke-load`, `pharma-load fabric` | Beta, called with `?beta=true` |
| Lakehouse schemas | `pharma-infra fabric workspace` | Check the current label in the Fabric docs |
| OneLake catalog federation | `databricks/federation.sh` | Treated as preview |
| `az databricks access-connector` | `databricks/federation.sh` | May print a preview notice |
| Genie Agents API | `databricks/smoke_genie.sh` | Core not labeled as preview |

## Verified against

- Local `--help` output of `az` 2.93.0 with `microsoft-fabric` 1.0.0b1, `databricks` v1.27.0 and `neo4j-cli` v1.19.0.
- The installed `fab` 1.9.0 source for `fab exists`, `fab api`, `fab acl`, `fab cp`, `fab mkdir` and `fab table load`.
- Databricks docs: OneLake query federation, the Genie Agents conversation API, and the recursive CTE reference.
- Microsoft Learn: the Fabric Load Table API, Lakehouse schemas, and the `mssql-python` Microsoft Entra authentication page.
