# Fabric and Databricks runbook

This runbook stands up the Fabric and Databricks side of semantic-pharma from nothing. It loads the data, federates the Fabric tables into Unity Catalog, creates the role principals, grants access and deploys the arm D layer. Each step lists who must run it, what it adds to `infra/.env`, what it costs and how to stop it.

The data lives in two places. Databricks holds 29 tables in the Unity Catalog catalog `pharma_demo`. Fabric holds 14 supply tables in the Lakehouse `SUPPLY_DEMO`, schema `dbo`. Databricks reads the Fabric tables through the OneLake foreign catalog `supply_demo`. Arm D adds its semantic layer in the catalog `pharma_semantic`.

![Data split and federation](../images/data-federation.svg)

![Setup order](../images/setup-order.svg)

- **Detail guides:** `fabric-commands.md` covers every Fabric command. `setup-databricks.md` covers the Databricks build and the deploy design. `fabric-test.md` covers the small load tests. `infra/README.md` holds the full script list, costs and open decisions.
- **Other runbooks:** `local-dev.md` sets up the machine. `neo4j-aura.md` stands up arm N. `eval-and-teardown.md` runs the evaluation and deletes everything.
- **Design docs:** `../architecture.md` explains the three arms. `../pipeline.md` explains the data flow. `../knowledge-layers.md` explains what each layer holds. `../evaluation.md` explains the scoring.

## Current state

- **Done for real:** The Fabric capacity, the workspace, the Lakehouse, both Fabric smoke tests and the full 14-table Fabric load have run against the real tenant. The load verify passed 143 checks with 0 failures.
- **Federation done:** The Access Connector `pharma-onelake-connector`, the credential `onelake_supply_cred`, the connection `onelake_supply_demo` and the catalog `supply_demo` exist. `pharma-infra databricks smoke-federation` passed.
- **Blocked:** `pharma-infra fabric principals create` waits on an Entra admin. Step 10 explains the fix.
- **Checked only by dry run:** The other Databricks scripts and the live `pharma-dbx deploy` have been checked with `--dry-run` and `bash -n` only. Expect first-run fixes there.

## Who needs to be an admin

Some steps need rights that a normal user does not have. Ask for them before you start.

- **Fabric admin:** A Fabric admin turns on three tenant settings in step 2. A Fabric admin also allows the group `pharma-fabric-sps` to call Fabric APIs after step 10.
- **Entra admin:** An Entra admin creates the four role apps and the group `pharma-fabric-sps` in step 10. The other option is to give you the Application Developer role.
- **Databricks account admin:** An account admin runs step 9, which creates the role principals and groups.
- **Databricks workspace and metastore admin:** You need workspace admin to create the warehouse, load data and deploy. You need `CREATE CATALOG`, `CREATE CONNECTION` and `CREATE STORAGE CREDENTIAL` on the metastore for steps 8 and 11. A metastore admin has all three.
- **Azure Contributor:** You need Contributor on the resource group `rg-semantic-pharma` to create the capacity and the Access Connector.
- **Fabric workspace admin:** You need Admin on the workspace `semantic-pharma` to give the connector identity a role in step 11. The user who creates the workspace is its admin.

## Prerequisites

### Tools

- **Azure CLI:** `az` 2.93.0 creates the capacity and the Access Connector. Add the preview extension with `az extension add --name microsoft-fabric`.
- **Fabric CLI:** `fab` 1.9.0 creates the workspace and the Lakehouse and sets workspace roles.
- **Databricks CLI:** `databricks` v1.27.0 runs the Databricks shell scripts.
- **uv:** `uv` runs `pharma-infra`, `pharma-data`, `pharma-load` and `pharma-dbx` from the locked environment.
- **Helpers:** `jq`, `perl` and bash 3.2 or later must be on the path.
- **OpenSSL on macOS:** The ODBC driver in `mssql-python` needs OpenSSL 3. The repo `.envrc` sets `DYLD_LIBRARY_PATH` to `$(brew --prefix openssl@3)/lib`. Without direnv, export it yourself.

`local-dev.md` covers the install in detail.

### Logins

```bash
az login
az account set --subscription <AZURE_SUBSCRIPTION_ID>
fab auth login
databricks auth login --host <workspace URL> --profile <workspace-profile>
databricks auth login --host https://accounts.azuredatabricks.net --account-id <id> --profile <account-profile>
```

- **Azure token:** `az login` gives the Python tools their token through `DefaultAzureCredential`. The OneLake upload and the SQL endpoint use it.
- **Fabric CLI:** `fab` keeps its own login.
- **Workspace profile:** Put the workspace profile name in `DATABRICKS_CONFIG_PROFILE`.
- **Account profile:** Put the account profile name in `DATABRICKS_ACCOUNT_PROFILE`. Only step 9 uses it.

### Databricks workspace

- **Cloud:** The workspace must be Azure Databricks. OneLake federation authenticates only with an Azure identity.
- **Region:** The Fabric capacity and the workspace must be in the same Azure region. This project uses `eastus`.
- **Tier:** The workspace must be Premium, with Unity Catalog and a metastore attached.
- **Compute:** Serverless SQL warehouses must be on.
- **Previews:** Turn on OneLake catalog federation, the Genie Agents API, metric view agent metadata, UC Domains and Pages on the workspace Previews page. `setup-databricks.md` lists what each one is for.

### The settings file

```bash
cp infra/env.example infra/.env
```

- **First values:** Fill in the Azure names, `FABRIC_CAPACITY_NAME`, `FABRIC_CAPACITY_ADMINS`, `FABRIC_WORKSPACE_NAME`, `DATABRICKS_CONFIG_PROFILE`, `DATABRICKS_HOST`, `DATABRICKS_WORKSPACE_ID` and `DATABRICKS_ACCOUNT_PROFILE`. Leave the others empty for now.
- **Defaults:** An empty value takes the script default. For example, `FABRIC_LAKEHOUSE_NAME` defaults to `SUPPLY_DEMO`.
- **Shell overrides:** An empty line in `infra/.env` overrides a value exported in your shell. Delete the lines you set elsewhere.
- **Secrets:** Secrets never go in `infra/.env`. The scripts write them to `$PHARMA_SECRETS_DIR`, which defaults to `~/.config/semantic-pharma`.
- **Who reads it:** `pharma-infra` and the shell scripts read `infra/.env` on their own. `pharma-load` and `pharma-dbx` read only the shell environment. Export the file before you run them, as shown in step 13.

## Common behavior

- **Dry run:** Every `pharma-infra` command, every `infra/databricks/*.sh` script and `pharma-dbx deploy` take `--dry-run`. A dry run prints each command with a `+` prefix and runs nothing.
- **Confirmation:** A command asks before it creates cost or deletes anything. `--yes` answers for you. An agent or a script without a terminal must pass `--yes`.
- **Safe to repeat:** Each create step checks first whether the object exists. Run a step again after a partial failure.
- **Exit codes:** `pharma-infra` and `pharma-dbx` exit 0 on success, 1 when a check or a cloud call fails, and 2 when a setting or an input is missing or malformed.
- **Flag order:** Put the flags after the command, for example `uv run pharma-infra fabric capacity resume --dry-run`.

## Steps

### 1. Create the Fabric capacity

```bash
uv run pharma-infra fabric capacity create --dry-run
uv run pharma-infra fabric capacity create
uv run pharma-infra fabric capacity show
```

- **Who:** A user with Contributor on the resource group runs this step.
- **Creates:** The command creates the capacity `pharmacap` at SKU F2 in `eastus`. It starts active.
- **Adds to infra/.env:** This step adds nothing.
- **Cost:** An active F2 capacity bills about $0.36 per hour.
- **Stop:** `uv run pharma-infra fabric capacity suspend` stops the bill and keeps every item.
- **Check:** `capacity show` prints the state `Active`.

### 2. Turn on the Fabric tenant settings

A Fabric admin does this step by hand in the Fabric Admin portal. No script changes tenant settings. OneLake federation fails without these settings.

- **External apps:** The admin turns on "Allow apps running outside of Fabric to access data via OneLake".
- **Short-lived SAS:** The admin turns on "Use short-lived user-delegated SAS tokens".
- **Service principal APIs:** The admin turns on "Service principals can call Fabric public APIs" for the group `pharma-fabric-sps`. This one can wait until the group exists after step 10.
- **Cost:** Tenant settings cost nothing.

`fabric-commands.md` shows where each setting lives in the web UI.

### 3. Create the workspace and the Lakehouse

```bash
uv run pharma-infra fabric workspace create
uv run pharma-infra fabric workspace show
```

- **Who:** You run this step. You become the workspace admin.
- **Creates:** The command creates the workspace `semantic-pharma` on the capacity. It then creates the Lakehouse `SUPPLY_DEMO` with schemas turned on.
- **Adds to infra/.env:** Copy `FABRIC_WORKSPACE_ID`, `FABRIC_LAKEHOUSE_ID` and `FABRIC_SQL_ENDPOINT` from the `workspace show` output.
- **Cost:** The capacity covers it. Storage is close to free.
- **Stop:** Suspend the capacity. `uv run pharma-infra fabric workspace delete` deletes the workspace and everything in it.

### 4. Turn on the workspace SAS setting

A workspace admin does this step by hand in the Fabric web UI.

- **Setting:** Open Workspace settings, then Delegated Settings, then OneLake settings. Turn on "Authenticate with OneLake user-delegated SAS tokens".
- **Timing:** The setting exists only after step 3 creates the workspace.
- **Cost:** The setting costs nothing.

### 5. Run the Fabric smoke tests

```bash
uv run pharma-infra fabric smoke-load
uv run pharma-infra fabric smoke-tsql
```

- **smoke-load:** The test loads one parquet file into `dbo.MATERIAL_NDC_XREF` and checks that it landed in `dbo`. It then calls the SQL endpoint refreshMetadata API so the table shows at once.
- **smoke-tsql:** The test checks two traps on the SQL endpoint. A recursive CTE must fail, and every NDC must keep its dashes.
- **Adds to infra/.env:** This step adds nothing.
- **Cost:** The tests draw a little capacity time.
- **Check:** Each test writes a log to `infra/smoke/logs/`. A line that starts with `RESULT PASS` is a pass.

`fabric-test.md` describes the two small data sets for load tests.

### 6. Generate the data

```bash
uv run pharma-data generate --seed 42 --out data/
```

- **Creates:** The generator writes the parquet files and `data/manifest.json` on your machine.
- **Adds to infra/.env:** This step adds nothing.
- **Cost:** This step runs locally and costs nothing.

### 7. Load the 14 Fabric tables

```bash
uv run pharma-infra fabric load --dry-run
uv run pharma-infra fabric load
```

- **Loads:** The command runs `pharma-load fabric` for every Fabric table in the manifest. It uploads each file with the OneLake DFS API and loads it with the Load Schema Table beta API.
- **Refresh:** The loader calls the SQL endpoint refreshMetadata API after the tables land. This makes the tables show on the endpoint at once.
- **Verify:** The command then runs `pharma-load verify --platform fabric`. Verify checks data only. It runs five checks against the manifest: `exists`, `types`, `row_count`, `fingerprint` and `extra_tables`.
- **Run log:** The loader writes a JSON run log to `data/load-logs`.
- **Adds to infra/.env:** This step adds nothing.
- **Cost:** The load draws Fabric capacity. The capacity must be active.
- **Check:** The verify summary reports 0 failed checks. The last real run passed 143 checks.

### 8. Create the warehouse and catalogs

```bash
infra/databricks/catalogs_warehouse.sh create --dry-run
infra/databricks/catalogs_warehouse.sh create
infra/databricks/catalogs_warehouse.sh show
```

- **Who:** A workspace admin with `CREATE CATALOG` on the metastore runs this step.
- **Creates:** The script creates the serverless warehouse `pharma-serverless`, the catalogs `pharma_demo` and `pharma_semantic`, their schemas and the staging volume.
- **Adds to infra/.env:** Copy `DATABRICKS_WAREHOUSE_ID` and `PHARMA_STAGING_VOLUME_PATH` from the output.
- **Cost:** A 2X-Small warehouse bills about $3 per hour while it runs. It starts on create.
- **Stop:** The warehouse stops by itself after 5 idle minutes. `infra/databricks/catalogs_warehouse.sh stop` stops it at once.
- **Storage root:** Set `DATABRICKS_CATALOG_STORAGE_ROOT` first if the metastore has no default storage root.

### 9. Create the Databricks role principals

```bash
infra/databricks/principals.sh create --dry-run
infra/databricks/principals.sh create
infra/databricks/principals.sh show
```

- **Who:** A Databricks account admin runs this step with the account profile.
- **Creates:** The script creates one account group and one service principal per role. The roles are FIELD_SALES, COMP_ANALYST, MARKET_ACCESS and SUPPLY_PLANNER. It assigns each group to the workspace.
- **Secrets:** The script writes one OAuth profile per role to `$PHARMA_SECRETS_DIR/databrickscfg`. The secrets expire after `DATABRICKS_SP_SECRET_LIFETIME_SECONDS`, which defaults to 90 days.
- **Adds to infra/.env:** This step adds nothing.
- **Cost:** Principals and groups cost nothing.
- **Stop:** `infra/databricks/principals.sh delete` removes them and their secrets file.

### 10. Create the Fabric role principals

```bash
uv run pharma-infra fabric principals create --dry-run
uv run pharma-infra fabric principals create
uv run pharma-infra fabric principals show
```

- **Why:** The Databricks principals from step 9 cannot sign in to Fabric. Each role needs its own Entra app to read the Fabric SQL endpoint.
- **Who:** This step needs rights to create Entra apps and groups. It is blocked today.
- **Fix the block:** An Entra admin creates the four apps and the group `pharma-fabric-sps` with you as owner. The other option is to give you the Application Developer role. `principals create` then reuses those objects.
- **App names:** The apps are `pharma-sp-field-sales`, `pharma-sp-comp-analyst`, `pharma-sp-market-access` and `pharma-sp-supply-planner`. The names come from `eval/config/principals.yaml`.
- **Creates:** The command adds each app to `pharma-fabric-sps` and gives each one Viewer on the workspace.
- **Secrets:** The command writes the tenant id, client ids and secrets to `$PHARMA_SECRETS_DIR/fabric_principals.env` with mode 600. The secrets expire after `FABRIC_PRINCIPAL_SECRET_DAYS`, which defaults to 30.
- **After:** A Fabric admin must allow `pharma-fabric-sps` under "Service principals can call Fabric public APIs".
- **Adds to infra/.env:** This step adds nothing.
- **Cost:** Entra objects and workspace roles cost nothing.
- **Stop:** `uv run pharma-infra fabric principals delete` removes the roles, the apps, the group and the secrets file. It deletes only objects you own.

### 11. Federate the Fabric tables

```bash
infra/databricks/federation.sh create --dry-run
infra/databricks/federation.sh create
infra/databricks/federation.sh show
```

- **Who:** This step needs Azure Contributor, Fabric workspace admin, and the metastore rights listed above.
- **Before:** Steps 2 and 4 must be done. The capacity must be active.
- **Creates:** The script creates the Access Connector `pharma-onelake-connector`. It gives the connector identity Contributor on the Fabric workspace. It then creates the storage credential `onelake_supply_cred`, the connection `onelake_supply_demo` and the foreign catalog `supply_demo`.
- **Names:** The foreign catalog lowercases table names. `dbo.MATERIAL_NDC_XREF` in Fabric is `supply_demo.dbo.material_ndc_xref` in Unity Catalog.
- **Adds to infra/.env:** This step adds nothing.
- **Cost:** These objects cost nothing by themselves. Each federated read uses warehouse time and Fabric capacity.
- **Stop:** `infra/databricks/federation.sh delete` removes all four objects and the workspace role.

### 12. Grant the role groups

```bash
infra/databricks/grants.sh --dry-run
infra/databricks/grants.sh
```

- **Who:** A catalog owner or a metastore admin runs this step.
- **Grants:** The script grants each role group read access to `pharma_demo` and to `supply_demo` when it exists. It grants the parts of `pharma_semantic` that arm D uses. It also grants `CAN_USE` on the warehouse.
- **Repeat:** Run it again after step 11 and after step 15. The script grants on objects only when they exist. A second run is safe.
- **Adds to infra/.env:** This step adds nothing.
- **Cost:** The grants use a few warehouse minutes.

`setup-databricks.md` explains why roles get no direct SELECT on `pharma_semantic.ref` or `pharma_semantic.memory`.

### 13. Run the Databricks smoke tests

```bash
uv run pharma-infra databricks smoke-federation
infra/databricks/smoke_recursive_cte.sh
infra/databricks/smoke_genie.sh
```

- **smoke-federation:** The test logs the warehouse version, which must be 2025.40 or later. It checks that the row count of `supply_demo.dbo.material_ndc_xref` matches the Lakehouse. It also checks that every NDC keeps its dashes.
- **smoke_recursive_cte:** The test runs a recursive CTE on the warehouse. A failure records the error and the version for the BOM trace decision.
- **smoke_genie:** The test creates a smoke table and a smoke Genie space. A role principal then asks the space one question over one UC table and one federated table.
- **Adds to infra/.env:** This step adds nothing.
- **Cost:** The tests use warehouse minutes and some Fabric capacity.
- **Cleanup:** `infra/smoke/teardown_smoke.sh --keep-fabric-table` removes the smoke objects and keeps the real `MATERIAL_NDC_XREF`.

### 14. Load the 29 Databricks tables

```bash
set -a; . infra/.env; set +a
uv run pharma-load databricks --manifest data/manifest.json
uv run pharma-load verify --manifest data/manifest.json --platform all
```

- **Environment:** `pharma-load` reads only the shell environment. The `set -a` line exports every value in `infra/.env` into the shell.
- **Loads:** The loader stages the parquet files in the UC volume and loads the 29 `pharma_demo` tables.
- **Verify:** `--platform all` checks Databricks, Fabric and the `supply_demo` foreign catalog. The foreign catalog has no `information_schema`, so verify lists its tables with `SHOW TABLES` and reads its columns with `DESCRIBE TABLE`. The foreign check also compares each federated table's fingerprint with the Lakehouse.
- **Governed skips:** Verify skips the checks that governance changes. The `pharma_demo.core.ic_goal` row filter skips that table's `row_count` and `fingerprint`. The `pharma_demo.raw_3p.pathpt_lvl.pat_key` mask leaves that column out of the fingerprint. The admin sees governed values, so verify reports these checks as skipped.
- **Last live result:** The last live run reported "337 checks, 0 failed, 3 skipped (governed)".
- **Adds to infra/.env:** This step adds nothing.
- **Cost:** The load uses warehouse minutes.
- **Reload rule:** A reload replaces the tables and removes the comments, tags, masks and row filters. Run `pharma-dbx deploy --only metadata` after every reload.

### 15. Deploy the arm D layer

```bash
uv run pharma-dbx compile --manifest data/manifest.json --data data/ --out data/semantic/databricks
uv run pharma-dbx deploy --plan data/semantic/databricks/deploy_plan.json --dry-run \
  --var WAREHOUSE_ID=<id> --var PARENT_PATH=<path> --var PAGE_OWNER_ID=<id>
uv run pharma-dbx deploy --plan data/semantic/databricks/deploy_plan.json \
  --var WAREHOUSE_ID=<id> --var PARENT_PATH=<path> --var PAGE_OWNER_ID=<id>
```

- **Who:** A workspace admin runs this step. The Domains build on account-level governed tags, so the user also needs the right to create governed tags.
- **Compile:** `compile` writes the layer into `data/semantic/databricks`. Do not compile into the committed `semantic/databricks`, because a test checks that tree against the test fixtures.
- **Dry run:** The dry run prints every step and makes no calls. Read it before the live run.
- **Phases:** The deploy runs three phases in order. `build` creates the schemas, reference tables, UC functions and metric views. `metadata` writes comments, constraints, certification tags, masks, row filters and domain tags. `knowledge` creates the governed tags, Domains, Pages and the Genie space.
- **Variables:** `WAREHOUSE_ID` is always required. `PARENT_PATH` is the workspace folder for the Genie space. `PAGE_OWNER_ID` is the owner of the 28 knowledge pages.
- **Profile:** Deploy uses `DATABRICKS_CONFIG_PROFILE`. Pass `--profile <name>` to use another one.
- **Governance:** The default `--governance direct` applies direct masks and row filters. Apply only one variant to a workspace, because a direct mask and an ABAC mask on the same column conflict.
- **Genie space id:** The first live run creates the Genie space and prints its id. Pass `--var GENIE_SPACE_ID=<id>` on later runs so deploy updates the same space.
- **Adds to infra/.env:** Set `PHARMA_GENIE_SPACE_ID` to the printed id. The harness reads that name from `eval/config/harness.yaml`.
- **Cost:** The deploy uses warehouse minutes.
- **Stop on error:** Deploy stops at the first failed step and names its index and section. Fix the cause and run it again, because deploy is safe to repeat.
- **One step at a time:** `--section <name>` runs one plan section. `--step <index>` runs one step. Use `--step` to probe the first Pages call, because the Pages request shape is unverified.

`semantic/databricks/README.md` describes every deploy option and the idempotency rules.

### 16. Grant again and take the snapshot

```bash
infra/databricks/grants.sh
uv run pharma-dbx snapshot --dir data/semantic/databricks
```

- **Grants:** The second grants run adds SELECT on the `pharma_semantic` tables that the Genie space lists. Those tables exist only after step 15.
- **Snapshot:** `snapshot` prints the layer hash. The hash covers the Genie space, the UC metadata dump and the metric view YAML. The evaluation records it.
- **Cost:** The grants use a few warehouse minutes. The snapshot runs locally.

### 17. Stop the bill

```bash
uv run pharma-infra fabric capacity suspend
infra/databricks/catalogs_warehouse.sh stop
```

- **Fabric:** Suspend keeps the workspace, the Lakehouse, the tables and the settings. Resume with `uv run pharma-infra fabric capacity resume`.
- **Databricks:** The warehouse stops by itself after 5 idle minutes. The `stop` command ends the bill at once.
- **Federation:** Federated reads fail while the capacity is suspended. Resume the capacity before any run that reads `supply_demo`.

## Cost summary

All figures are rough. Check current pricing for `eastus`.

- **Fabric capacity:** The F2 capacity bills about $0.36 per hour while active. Suspending it stops the bill.
- **SQL warehouse:** The 2X-Small serverless warehouse bills about $3 per hour while it runs. It stops after 5 idle minutes.
- **Everything else:** Catalogs, principals, groups, grants, the Access Connector and the federation objects cost nothing or close to nothing.
- **Largest risk:** A capacity left active is the largest cost risk. Suspend it at the end of each session.
- **Full teardown:** `infra/smoke/teardown_all.sh` deletes every resource. `eval-and-teardown.md` covers it.

## Verification checks

Run these after the setup to confirm each part works.

```bash
uv run pharma-infra fabric capacity show
uv run pharma-infra fabric workspace show
uv run pharma-infra fabric smoke-tsql
infra/databricks/catalogs_warehouse.sh show
infra/databricks/federation.sh show
uv run pharma-infra databricks smoke-federation
uv run pharma-load verify --manifest data/manifest.json --platform all
uv run pharma-infra fabric principals show
```

- **Capacity:** `capacity show` prints `Active`.
- **Endpoint:** `smoke-tsql` logs `RESULT PASS` for both traps.
- **Federation:** `federation.sh show` prints the connector, credential, connection and catalog. `smoke-federation` logs `RESULT PASS`.
- **Data:** `pharma-load verify` reports 0 failed checks on all three targets. Verify checks data only, so it does not compare comments or tags. Expect 3 skipped checks for the `ic_goal` row filter and the `pathpt_lvl.pat_key` mask.
- **Principals:** `principals show` lists four apps with future secret expiry dates. It never prints a secret.
- **Layer:** A second `pharma-dbx deploy` run with the same variables finishes with no errors and prints `Genie space updated`.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| "OpenSSL library could not be loaded" | The Homebrew `openssl` alias points to OpenSSL 4. The ODBC driver loads only OpenSSL 1.0, 1.1 or 3. | Export `DYLD_LIBRARY_PATH="$(brew --prefix openssl@3)/lib"`, or allow the repo `.envrc` with direnv. |
| "Invalid object name 'dbo.<table>'" after a load | The SQL endpoint metadata has not synced yet. | Run the refreshMetadata call in `fabric-commands.md`, or pass `--wait-seconds` to `pharma-load verify`. |
| A Fabric command hangs or fails with capacity errors | The capacity is suspended. | Run `uv run pharma-infra fabric capacity resume`. |
| `UnsupportedOperationForSchemasEnabledLakehouse` | `--method fab` does not support a Lakehouse with schemas. | Use the default `--method api`. |
| Federated read fails with 401 "Access token validation failed" | A OneLake SAS setting is off. | Check the tenant settings in step 2 and the workspace setting in step 4. |
| Federated read fails while Fabric works | The capacity is suspended, or the connector lost its workspace role. | Resume the capacity. Run `infra/databricks/federation.sh show` and check the workspace role. |
| `supply_demo` table not found | The foreign catalog lowercases table names. | Query `supply_demo.dbo.material_ndc_xref`, not `MATERIAL_NDC_XREF`. |
| "Insufficient privileges" from `fabric principals create` | The tenant blocks app and group creation for your account. | Ask an Entra admin to create the apps and the group with you as owner, or to give you Application Developer. |
| `principals.sh create` fails on auth | The account profile is missing or you are not an account admin. | Log in with the account profile and set `DATABRICKS_ACCOUNT_PROFILE`. |
| A role principal gets "permission denied" on `supply_demo` or `pharma_semantic` | `grants.sh` ran before the catalog or the layer existed. | Run `infra/databricks/grants.sh` again. |
| `pharma-load` says a setting is missing | `pharma-load` reads only the shell environment. | Run `set -a; . infra/.env; set +a` first. |
| "live deploy needs --var ..." | A placeholder in the plan has no value. | Pass the named `--var KEY=VALUE` flags. |
| Deploy stops on two matching Genie spaces | Two spaces share the same title and parent path. | Pass `--var GENIE_SPACE_ID=<id>` for the space to keep. |
| Arm D refuses to start after a reload | The reload removed the masks and row filters. | Run `pharma-dbx deploy --only metadata` with the same variables. |
| "Confirmation needed and stdin is not a terminal" | A script or an agent ran the command. | Add `--yes`. |
| A setting from your shell is ignored | An empty line for it in `infra/.env` overrides the shell. | Delete that line from `infra/.env`. |
