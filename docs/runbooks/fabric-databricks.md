# Fabric and Databricks runbook

This runbook stands up the Fabric and Databricks side of semantic-pharma from nothing. It loads the data, federates the Fabric tables into Unity Catalog, creates the role principals, grants access and deploys the arm D layer. Each step lists who must run it, what it adds to `.env`, what it costs and how to stop it.

The data lives in two places. Databricks holds 29 tables in the Unity Catalog catalog `pharma_demo`. Fabric holds 14 supply tables in the Lakehouse `SUPPLY_DEMO`, schema `dbo`. Databricks reads the Fabric tables through the OneLake foreign catalog `supply_demo`. Arm D adds its semantic layer in the catalog `pharma_semantic`.

![Data split and federation](../images/data-federation.svg)

![Setup order](../images/setup-order.svg)

- **Detail guides:** `fabric-commands.md` covers every Fabric command. `setup-databricks.md` covers the Databricks build and the deploy design. `fabric-test.md` covers the small load tests. `infra/README.md` holds the full command list, costs and open decisions.
- **Other runbooks:** `local-dev.md` sets up the machine. `neo4j-aura.md` stands up arm N. `eval-and-teardown.md` runs the evaluation and deletes everything.
- **Design docs:** `../architecture.md` explains the three arms. `../pipeline.md` explains the data flow. `../knowledge-layers.md` explains what each layer holds. `../evaluation.md` explains the scoring.

## Current state

- **Done for real:** The Fabric capacity, the workspace, the Lakehouse, both Fabric smoke tests and the full 14-table Fabric load have run against the real tenant. The load verify passed 143 checks with 0 failures.
- **Federation done:** The Access Connector `pharma-onelake-connector`, the credential `onelake_supply_cred`, the connection `onelake_supply_demo` and the catalog `supply_demo` exist. `pharma-infra databricks smoke-federation` passed.
- **Databricks done:** The 29-table Databricks load has run. A live `pharma-load verify --platform all` reported "337 checks, 0 failed, 3 skipped (governed)".
- **Arm D deployed:** The arm D layer is deployed from a real-data compile, except the Pages. The Genie space exists, and its id is in `PHARMA_GENIE_SPACE_ID`. The grants ran again after the deploy.
- **Blocked:** `pharma-infra fabric principals create` waits on an Entra admin. Step 10 explains the fix.
- **Checked only by unit tests:** The Python commands replaced the bash scripts. The commands not named above have not run against the real tenant yet. The unit tests in `tests/pharma_infra/` cover them. Expect first-run fixes there.

> **Known today (2026-11-24):** The Pages API is gated at the account level, so the deploy skips the `pages` section. Step 15 shows the commands for that.


## Who needs to be an admin

Some steps need rights that a normal user does not have. Ask for them before you start.

- **Fabric admin:** A Fabric admin turns on three tenant settings in step 2. A Fabric admin also allows the group `pharma-fabric-sps` to call Fabric APIs after step 10.
- **Entra admin:** The tenant blocks normal users from creating apps and groups. An Entra admin creates the four role apps and the group `pharma-fabric-sps` in step 10. The other option is to give you the Application Developer role and a role that can create security groups. To run the eval without the role apps, set `fabric.auth: azure_cli` in `eval/config/harness.yaml`. Fabric then has no per-role security.
- **Databricks account admin:** An account admin runs step 9, which creates the role principals and groups.
- **Databricks workspace and metastore admin:** You need workspace admin to create the warehouse, load data and deploy. You need `CREATE CATALOG`, `CREATE CONNECTION` and `CREATE STORAGE CREDENTIAL` on the metastore for steps 8 and 11. A metastore admin has all three.
- **Azure Contributor:** You need Contributor on the resource group `rg-semantic-pharma` to create the capacity and the Access Connector.
- **Fabric workspace admin:** You need Admin on the workspace `semantic-pharma` to give the connector identity a role in step 11. The user who creates the workspace is its admin.

## Prerequisites

### Tools

- **Azure CLI:** `az` 2.93.0 creates the capacity and the Access Connector. Add the preview extension with `az extension add --name microsoft-fabric`.
- **Fabric CLI:** `fab` 1.9.0 creates the workspace and the Lakehouse and sets workspace roles.
- **Databricks CLI:** `databricks` v1.27.0 logs in the admin and account profiles. `pharma-infra` then uses those profiles through the Databricks SDK.
- **uv:** `uv` runs `pharma-infra`, `pharma-data`, `pharma-load` and `pharma-dbx` from the locked environment.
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
- **Workspace profile:** Put the workspace profile name in `DATABRICKS_CONFIG_PROFILE`. The eval harness and the grader also sign in to the Databricks AI Gateway with this profile.
- **Account profile:** Put the account profile name in `DATABRICKS_ACCOUNT_PROFILE`. Only step 9 uses it.

### Databricks workspace

- **Cloud:** The workspace must be Azure Databricks. OneLake federation authenticates only with an Azure identity.
- **Region:** The Fabric capacity and the workspace must be in the same Azure region. This project uses `eastus`.
- **Tier:** The workspace must be Premium, with Unity Catalog and a metastore attached.
- **Compute:** Serverless SQL warehouses must be on.
- **Previews:** Turn on OneLake catalog federation, the Genie Agents API, metric view agent metadata, UC Domains and Pages on the workspace Previews page. `setup-databricks.md` lists what each one is for.

### The settings file

```bash
cp .env.sample .env
```

- **First values:** Fill in the Azure names, `FABRIC_CAPACITY_NAME`, `FABRIC_CAPACITY_ADMINS`, `FABRIC_WORKSPACE_NAME`, `DATABRICKS_CONFIG_PROFILE`, `DATABRICKS_HOST`, `DATABRICKS_WORKSPACE_ID` and `DATABRICKS_ACCOUNT_PROFILE`. Leave the others empty for now.
- **Written for you:** The create commands write the ids and credentials they make into `.env`. Each step below names what it writes.
- **Defaults:** An empty value takes the command default. For example, `FABRIC_LAKEHOUSE_NAME` defaults to `SUPPLY_DEMO`.
- **Shell overrides:** A variable set in your shell wins over `.env`. `uv run pharma-infra env check` lists the names your shell overrides.
- **Secrets:** `.env` holds the role client secrets. It is gitignored and mode 600. Never commit it.
- **Who reads it:** Every command reads the root `.env` when it starts. That includes `pharma-infra`, `pharma-load` and `pharma-dbx`.

## Common behavior

- **Dry run:** Every `pharma-infra` command and `pharma-dbx deploy` take `--dry-run`. A dry run prints each command with a `+` prefix and runs nothing.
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
- **Adds to .env:** This step adds nothing.
- **Cost:** An active F2 capacity bills about $0.36 per hour.
- **Stop:** `uv run pharma-infra fabric capacity suspend` stops the bill and keeps every item.
- **Check:** `capacity show` prints the state `Active`.

### 2. Turn on the Fabric tenant settings

A Fabric admin does this step by hand in the Fabric Admin portal. No command changes tenant settings. OneLake federation fails without these settings.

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
- **Adds to .env:** `workspace create` writes `FABRIC_WORKSPACE_ID`, `FABRIC_LAKEHOUSE_ID` and `FABRIC_SQL_ENDPOINT`.
- **Cost:** The capacity covers it. Storage is close to free.
- **Stop:** Suspend the capacity. `uv run pharma-infra fabric workspace delete` deletes the workspace `FABRIC_WORKSPACE_ID` and everything in it. It needs that id and never finds the workspace by name. It checks that the workspace's name is exactly `FABRIC_WORKSPACE_NAME`. A different name stops it with exit 1 before the delete.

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
- **Adds to .env:** This step adds nothing.
- **Cost:** The tests draw a little capacity time.
- **Check:** Each test writes a log to `infra/smoke/logs/`. A line that starts with `RESULT PASS` is a pass.

`fabric-test.md` describes the two small data sets for load tests.

### 6. Generate the data

```bash
uv run pharma-data generate --seed 42 --out data/
```

- **Creates:** The generator writes the parquet files and `data/manifest.json` on your machine.
- **Adds to .env:** This step adds nothing.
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
- **Adds to .env:** This step adds nothing.
- **Cost:** The load draws Fabric capacity. The capacity must be active.
- **Check:** The verify summary reports 0 failed checks. The last real run passed 143 checks.

### 8. Create the warehouse and catalogs

```bash
uv run pharma-infra databricks warehouse create --dry-run
uv run pharma-infra databricks warehouse create
uv run pharma-infra databricks catalogs create --dry-run
uv run pharma-infra databricks catalogs create
uv run pharma-infra databricks warehouse show
uv run pharma-infra databricks catalogs show
```

- **Who:** A workspace admin with `CREATE CATALOG` on the metastore runs this step.
- **Creates:** `warehouse create` creates the serverless warehouse `pharma-serverless` and tags it `project=semantic-pharma`. `catalogs create` then creates the catalogs `pharma_demo` and `pharma_semantic`, their schemas and the staging volume.
- **Existing warehouse:** When `DATABRICKS_WAREHOUSE_ID` is set, every warehouse action uses that warehouse. `create` then reports it and creates nothing. To reuse an existing warehouse, set `DATABRICKS_WAREHOUSE_ID` to its id before you run `create`.
- **Warehouse by name:** With no id, `create` looks for the warehouse named in `DATABRICKS_WAREHOUSE_NAME`. The default name is `pharma-serverless`. `create` reuses a same-name warehouse only when it has the tag `project=semantic-pharma`. A same-name warehouse without the tag stops `create` with an error. A same-name warehouse in `DELETED` or `DELETING` state counts as missing. With no same-name warehouse, `create` makes a new tagged one.
- **Teardown warning:** `warehouse delete` deletes only the warehouse in `DATABRICKS_WAREHOUSE_ID`, and only when it has the tag `project=semantic-pharma`. A reused warehouse without that tag is refused.
- **Shared warehouse:** `warehouse stop` and `warehouse delete` refuse the shared warehouse `1ad956697a680c71`. `warehouse show` still works on it.
- **Delete and .env:** `warehouse delete` empties `DATABRICKS_WAREHOUSE_ID` after it deletes the warehouse. It also empties the id when the warehouse is already `DELETED` or `DELETING`. It empties the id in `.env` only when the `.env` value is that warehouse. A different id in `.env` stays, with a WARN.
- **Warehouse not found:** When the warehouse is not in the workspace, `warehouse delete` keeps `DATABRICKS_WAREHOUSE_ID`. It prints a WARN that names the id and the host, and it exits 0. Check the host, then empty the id by hand.
- **Shell setting:** After a delete, the command warns when your shell still sets `DATABRICKS_WAREHOUSE_ID`. Run `unset DATABRICKS_WAREHOUSE_ID` to clear it.
- **Adds to .env:** `warehouse create` writes `DATABRICKS_WAREHOUSE_ID`. `catalogs create` writes `PHARMA_STAGING_VOLUME_PATH`. `catalogs delete` empties `PHARMA_STAGING_VOLUME_PATH` when the `.env` value is the staging volume path. A different path in `.env` stays, with a WARN.
- **Check:** `warehouse show` prints the warehouse state and its JSON. `catalogs show` marks each catalog, schema and the staging volume present or missing. It exits 1 if any is missing.
- **Cost:** A 2X-Small warehouse bills about $3 per hour while it runs. It starts on create.
- **Stop:** A warehouse that `warehouse create` made stops by itself after 5 idle minutes. A reused warehouse keeps its own auto-stop setting. `uv run pharma-infra databricks warehouse stop` stops it at once.
- **Storage root:** Set `DATABRICKS_CATALOG_STORAGE_ROOT` first if the metastore has no default storage root.

### 9. Create the Databricks role principals

```bash
uv run pharma-infra databricks principals create --dry-run
uv run pharma-infra databricks principals create
uv run pharma-infra databricks principals show
```

- **Who:** A Databricks account admin runs this step with the account profile.
- **Creates:** The command creates one account group and one service principal per role. The roles are FIELD_SALES, COMP_ANALYST, MARKET_ACCESS and SUPPLY_PLANNER. It assigns each group to the workspace.
- **Secrets:** The command creates one OAuth secret per role. The secrets expire after `DATABRICKS_SP_SECRET_LIFETIME_SECONDS`, which defaults to 90 days. The harness signs in as each role with OAuth M2M from these `.env` names.
- **Adds to .env:** The command writes `PHARMA_DBX_<ROLE>_CLIENT_ID`, `PHARMA_DBX_<ROLE>_CLIENT_SECRET` and `PHARMA_DBX_<ROLE>_SECRET_EXPIRES` for each role. It also writes `DATABRICKS_HOST` when `.env` has none.
- **Secret expiry:** The command writes each new secret's expiry as a `YYYY-MM-DD` date in UTC, or `never` when the secret has no expiry. For a kept secret with an empty expiry key, it reads the principal's secrets from the account and writes that expiry. With several active secrets, it writes the earliest expiry and prints a WARN. The earliest date makes `env check` warn early.
- **Expiry check:** `uv run pharma-infra env check` prints `RESULT WARN` when a role secret expires in 1 to 14 days. It prints `RESULT FAIL` when the secret expires today or has expired. To renew a secret, empty the role's `PHARMA_DBX_<ROLE>_CLIENT_SECRET` in `.env` and run `principals create` again.
- **Cost:** Principals and groups cost nothing.
- **Stop:** `uv run pharma-infra databricks principals delete` removes the role principals and groups by the rules below.
- **Delete principals:** `delete` deletes a role principal only when its application id matches `PHARMA_DBX_<ROLE>_CLIENT_ID` in `.env`.
- **Delete groups:** `delete` deletes a role group only when the group is empty or holds only principals being deleted.
- **Delete keys:** `delete` empties a role's three keys in `.env` only when that role's principal was deleted or did not exist.
- **Kept objects:** A kept principal, its group and its keys stay. The command prints a WARN for each one.
- **Duplicate names:** Every `principals` action stops when two groups or two principals share a role name. Delete or rename the extra ones by hand, then run the command again.

### 10. Create the Fabric role principals

```bash
uv run pharma-infra fabric principals create --dry-run
uv run pharma-infra fabric principals create
uv run pharma-infra fabric principals show
```

- **Why:** The Databricks principals from step 9 cannot sign in to Fabric. Each role needs its own Entra app to read the Fabric SQL endpoint.
- **Who:** This step needs rights to create Entra apps and groups. It is blocked today.
- **Run without the apps:** Set `fabric.auth: azure_cli` in `eval/config/harness.yaml` to run the eval without the role apps. Fabric queries then run as your `az login`. Fabric has no per-role security in that mode, and only the read-only SQL guard blocks writes.
- **Why it is blocked:** The tenant's authorization policy sets `allowedToCreateApps` and `allowedToCreateSecurityGroups` to false. A normal user therefore cannot create apps or security groups. `principals create` stops at `az ad group create` with "Insufficient privileges" and creates nothing.
- **Fix the block:** An Entra admin creates the four apps and the group `pharma-fabric-sps` with you as owner. `principals create` then reuses those objects.
- **Other fix:** An Entra admin gives you the Application Developer role and a role that can create security groups, such as Groups Administrator. Application Developer alone lets you create the apps but not the group.
- **App names:** The apps are `pharma-sp-field-sales`, `pharma-sp-comp-analyst`, `pharma-sp-market-access` and `pharma-sp-supply-planner`. The names come from `eval/config/principals.yaml`.
- **Creates:** The command adds each app to `pharma-fabric-sps` and gives each one Viewer on the workspace.
- **Secrets:** The command creates one client secret per role. The secrets expire after `FABRIC_PRINCIPAL_SECRET_DAYS`, which defaults to 30.
- **After:** A Fabric admin must allow `pharma-fabric-sps` under "Service principals can call Fabric public APIs".
- **Adds to .env:** The command writes `AZURE_TENANT_ID`, plus `PHARMA_FABRIC_<ROLE>_CLIENT_ID` and `PHARMA_FABRIC_<ROLE>_CLIENT_SECRET` for each role.
- **Cost:** Entra objects and workspace roles cost nothing.
- **Stop:** `uv run pharma-infra fabric principals delete` removes the roles, the apps and the group, and empties their keys in `.env`. It deletes only objects you own.

### 11. Federate the Fabric tables

```bash
uv run pharma-infra databricks federation create --dry-run
uv run pharma-infra databricks federation create
uv run pharma-infra databricks federation show
```

- **Who:** This step needs Azure Contributor, Fabric workspace admin, and the metastore rights listed above.
- **Before:** Steps 2 and 4 must be done. The capacity must be active.
- **Creates:** The command creates the Access Connector `pharma-onelake-connector`. It gives the connector identity Contributor on the Fabric workspace. It then creates the storage credential `onelake_supply_cred`, the connection `onelake_supply_demo` and the foreign catalog `supply_demo`.
- **Names:** The foreign catalog lowercases table names. `dbo.MATERIAL_NDC_XREF` in Fabric is `supply_demo.dbo.material_ndc_xref` in Unity Catalog.
- **Adds to .env:** This step adds nothing.
- **Cost:** These objects cost nothing by themselves. Each federated read uses warehouse time and Fabric capacity.
- **Stop:** `uv run pharma-infra databricks federation delete` removes all four objects and the workspace role.

### 12. Grant the role groups

```bash
uv run pharma-infra databricks grants --dry-run
uv run pharma-infra databricks grants
```

- **Who:** A catalog owner or a metastore admin runs this step.
- **Grants:** The command grants each role group read access to `pharma_demo` and to `supply_demo` when it exists. It grants the parts of `pharma_semantic` that arm D uses. It also grants `CAN_USE` on the warehouse.
- **Legacy grants:** Older versions granted `USE SCHEMA`, `SELECT` and `EXECUTE` on the whole `pharma_semantic` catalog. `grants` warns when the role groups still hold them. Add `--revoke-legacy` to revoke them.
- **Repeat:** Run it again after step 11 and after step 15. The command grants on objects only when they exist. A second run is safe.
- **Adds to .env:** This step adds nothing.
- **Cost:** The grants use a few warehouse minutes.

`setup-databricks.md` explains why roles get no direct SELECT on `pharma_semantic.ref` or `pharma_semantic.memory`.

### 13. Run the Databricks smoke tests

```bash
uv run pharma-infra databricks smoke-federation
uv run pharma-infra databricks smoke-cte
uv run pharma-infra databricks smoke-genie
```

- **smoke-federation:** The test logs the warehouse version, which must be 2025.40 or later. It checks that the row count of `supply_demo.dbo.material_ndc_xref` matches the Lakehouse. It also checks that every NDC keeps its dashes.
- **smoke-cte:** The test runs a recursive CTE on the warehouse. It reports the CTE as not supported only for a `PARSE_SYNTAX_ERROR` or `UNSUPPORTED_FEATURE` error. It then records the error and the version for the BOM trace decision. Any other error writes a `RESULT FAIL` line and exits 1.
- **smoke-genie:** The test creates a smoke table and a smoke Genie space. A role principal then asks the space one question over one UC table and one federated table.
- **smoke-genie checks:** Before it creates anything, `smoke-genie` checks the role's client id, secret and workspace group. It follows every page of the Genie space list to find the smoke space.
- **Adds to .env:** This step adds nothing.
- **Cost:** The tests use warehouse minutes and some Fabric capacity.
- **Cleanup:** `uv run pharma-infra teardown smoke --keep-fabric-table` removes the smoke objects and keeps the real `MATERIAL_NDC_XREF`.

### 14. Load the 29 Databricks tables

```bash
uv run pharma-load databricks --manifest data/manifest.json
uv run pharma-load verify --manifest data/manifest.json --platform all
```

- **Environment:** `pharma-load` reads the root `.env` when it starts.
- **Loads:** The loader stages the parquet files in the UC volume and loads the 29 `pharma_demo` tables.
- **Verify:** `--platform all` checks Databricks, Fabric and the `supply_demo` foreign catalog. The foreign catalog has no `information_schema`, so verify lists its tables with `SHOW TABLES` and reads its columns with `DESCRIBE TABLE`. The foreign check also compares each federated table's fingerprint with the Lakehouse.
- **Governed skips:** Verify skips the checks that governance changes. The `pharma_demo.core.ic_goal` row filter skips that table's `row_count` and `fingerprint`. The `pharma_demo.raw_3p.pathpt_lvl.pat_key` mask leaves that column out of the fingerprint. The admin sees governed values, so verify reports these checks as skipped.
- **Last live result:** The last live run reported "337 checks, 0 failed, 3 skipped (governed)".
- **Adds to .env:** This step adds nothing.
- **Cost:** The load uses warehouse minutes.
- **Reload rule:** A reload replaces the tables and removes the comments, tags, masks and row filters. Run `uv run pharma-dbx deploy --plan data/semantic/databricks/deploy_plan.json --profile <admin profile> --var WAREHOUSE_ID=<warehouse id> --only metadata` after every reload. The metadata phase runs 241 steps in one pass.

### 15. Deploy the arm D layer

```bash
uv run pharma-dbx compile --manifest data/manifest.json --data data/ --out data/semantic/databricks
uv run pharma-dbx validate --plan data/semantic/databricks/deploy_plan.json \
  --profile <admin profile> --var WAREHOUSE_ID=<id>
uv run pharma-dbx deploy --plan data/semantic/databricks/deploy_plan.json --dry-run \
  --var WAREHOUSE_ID=<id> --var PARENT_PATH=<path> --var PAGE_OWNER_ID=<id>
uv run pharma-dbx deploy --plan data/semantic/databricks/deploy_plan.json \
  --var WAREHOUSE_ID=<id> --var PARENT_PATH=<path> --var PAGE_OWNER_ID=<id>
```

> **Known today (2026-11-24):** The Pages API is gated at the account level, so the full deploy above stops at the first Pages step. Run the phases and the knowledge sections without `pages` instead:
>
> ```bash
> P=data/semantic/databricks/deploy_plan.json
> uv run pharma-dbx validate --plan $P --var WAREHOUSE_ID=<id>
> uv run pharma-dbx deploy --plan $P --only build --var WAREHOUSE_ID=<id>
> uv run pharma-dbx deploy --plan $P --only metadata --var WAREHOUSE_ID=<id>
> uv run pharma-dbx deploy --plan $P --section domains --var WAREHOUSE_ID=<id>
> uv run pharma-dbx deploy --plan $P --section genie --var WAREHOUSE_ID=<id> --var PARENT_PATH=<path>
> ```

- **Who:** A workspace admin runs this step. The Domains build on account-level governed tags, so the user also needs the right to create governed tags.
- **Compile:** `compile` writes the layer into `data/semantic/databricks`. Do not compile into the committed `semantic/databricks`, because a test checks that tree against the test fixtures.
- **Validate:** `pharma-dbx validate` creates each function and metric view of the plan in a scratch schema named `pharma_semantic.validate_<8 hex digits>`. It reports every statement that Databricks rejects, and it exits 1 if any fails. It drops the scratch schema at the end.
- **Validate rights:** Validate needs `USE CATALOG` and `CREATE SCHEMA` on `pharma_semantic`.
- **Validate gap:** Validate does not check the fallback functions in `61_functions_bounded*.sql`. They are not in the deploy plan.
- **Dry run:** The dry run prints every step and makes no calls. Read it before the live run.
- **Build first:** Fix every validate failure before you deploy. When you deploy one phase at a time, stop if `--only build` fails, and do not run `--only metadata`. The metadata phase sets masks and row filters that call functions from the build phase, so it fails without them.
- **Phases:** The deploy runs three phases in order. `build` creates the schemas, reference tables, UC functions and metric views. `metadata` writes comments, constraints, certification tags, masks, row filters and domain tags. `knowledge` creates the governed tags, Domains, Pages and the Genie space.
- **Variables:** `WAREHOUSE_ID` is always required. The other variables are required only when the chosen steps use them. `PARENT_PATH` is the workspace folder for the Genie space, used by the `genie` section. `PAGE_OWNER_ID` is the owner of the 28 knowledge pages, used by the `pages` section.
- **Profile:** Deploy uses `DATABRICKS_CONFIG_PROFILE`. Pass `--profile <name>` to use another one.
- **Governance:** The default `--governance direct` applies direct masks and row filters. Apply only one variant to a workspace, because a direct mask and an ABAC mask on the same column conflict.
- **ABAC tag:** `--governance abac` first creates the governed tag `pharma_governance` with a tag policy step. It then runs `CREATE POLICY ... MATCH COLUMNS has_tag_value('pharma_governance', ...)` in the metadata phase. The default `direct` skips that whole section.
- **Genie space id:** Leave `GENIE_SPACE_ID` unset on the first run. Deploy then updates the one space with the same title and parent path, or creates a space when there is none, and prints its id. Pass `--var GENIE_SPACE_ID=<id>` on later runs to pin the same space.
- **Adds to .env:** Set `PHARMA_GENIE_SPACE_ID` to the printed id. The harness reads that name from `eval/config/harness.yaml`, and arm D does not start without it.
- **Cost:** The deploy uses warehouse minutes.
- **Stop on error:** Deploy stops at the first failed step and names its index and section. Fix the cause and run it again, because deploy is safe to repeat.
- **One step at a time:** `--section <name>` runs one plan section. `--step <index>` runs one step. The sections are `schemas`, `reference_load`, `functions`, `governance`, `metric_views`, `uc_comments`, `constraints`, `certification`, `policy_tags`, `governance_direct`, `governance_abac`, `domain_tags`, `tag_policies`, `domains`, `pages` and `genie`.

`semantic/databricks/README.md` describes every deploy option and the idempotency rules.

### 16. Grant again and take the snapshot

```bash
uv run pharma-infra databricks grants
uv run pharma-dbx snapshot --dir data/semantic/databricks
```

- **Grants:** The second grants run adds SELECT on the `pharma_semantic` tables that the Genie space lists. Those tables exist only after step 15. `grants` reads the table list from `data/semantic/databricks/genie/serialized_space.json`. When that file is missing, it reads the committed `semantic/databricks/genie/serialized_space.json`. It skips any table that does not exist yet.
- **Genie space access:** When `PHARMA_GENIE_SPACE_ID` is set, `grants` also gives each role group `CAN_RUN` on the Genie space. Deploy creates the space with no grants, so the role principals cannot open it until this runs. Set `PHARMA_GENIE_SPACE_ID` from step 15 first.
- **Genie space check:** `grants` then signs in as each role's service principal and reads the space. This read changes nothing. Each role gets a `PASS` or a `FAIL` line. `grants` exits 1 when any role fails. A role with no credentials in `.env` gets a `WARN`, and its check is skipped.
- **Snapshot:** `snapshot` prints the layer hash. The hash covers the Genie space, the UC metadata dump and the metric view YAML. The evaluation records it.
- **Cost:** The grants use a few warehouse minutes. The snapshot runs locally.

### 17. Stop the bill

```bash
uv run pharma-infra fabric capacity suspend
uv run pharma-infra databricks warehouse stop
```

- **Fabric:** Suspend keeps the workspace, the Lakehouse, the tables and the settings. Resume with `uv run pharma-infra fabric capacity resume`.
- **Databricks:** The warehouse stops by itself after 5 idle minutes. The `stop` command ends the bill at once. It prints the warehouse state.
- **Federation:** Federated reads fail while the capacity is suspended. Resume the capacity before any run that reads `supply_demo`.

## Cost summary

All figures are rough. Check current pricing for `eastus`.

- **Fabric capacity:** The F2 capacity bills about $0.36 per hour while active. Suspending it stops the bill.
- **SQL warehouse:** The 2X-Small serverless warehouse bills about $3 per hour while it runs. It stops after 5 idle minutes.
- **Everything else:** Catalogs, principals, groups, grants, the Access Connector and the federation objects cost nothing or close to nothing.
- **Largest risk:** A capacity left active is the largest cost risk. Suspend it at the end of each session.
- **Full teardown:** `uv run pharma-infra teardown all` deletes every resource except Aura, unless `--delete-aura` is passed. `eval-and-teardown.md` covers it.

## Verification checks

Run these after the setup to confirm each part works.

```bash
uv run pharma-infra fabric capacity show
uv run pharma-infra fabric workspace show
uv run pharma-infra fabric smoke-tsql
uv run pharma-infra databricks warehouse show
uv run pharma-infra databricks catalogs show
uv run pharma-infra databricks federation show
uv run pharma-infra databricks smoke-federation
uv run pharma-load verify --manifest data/manifest.json --platform all
uv run pharma-infra fabric principals show
```

- **Capacity:** `capacity show` prints `Active`.
- **Endpoint:** `smoke-tsql` logs `RESULT PASS` for both traps.
- **Federation:** `federation show` prints the connector, credential, connection and catalog. It marks each object present or missing. It exits 1 if any is missing. `smoke-federation` logs `RESULT PASS`.
- **Data:** `pharma-load verify` reports 0 failed checks on all three targets. Verify checks data only, so it does not compare comments or tags. Expect 3 skipped checks for the `ic_goal` row filter and the `pathpt_lvl.pat_key` mask.
- **Principals:** `principals show` lists four apps with future secret expiry dates. It never prints a secret.
- **Layer:** A second run of the step 15 commands finishes with no errors. The `genie` section prints `Genie space updated`.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| "OpenSSL library could not be loaded" | The Homebrew `openssl` alias points to OpenSSL 4. The ODBC driver loads only OpenSSL 1.0, 1.1 or 3. | Export `DYLD_LIBRARY_PATH="$(brew --prefix openssl@3)/lib"`, or allow the repo `.envrc` with direnv. |
| "Invalid object name 'dbo.<table>'" after a load | The SQL endpoint metadata has not synced yet. | Run the refreshMetadata call in `fabric-commands.md`, or pass `--wait-seconds` to `pharma-load verify`. |
| A Fabric command hangs or fails with capacity errors | The capacity is suspended. | Run `uv run pharma-infra fabric capacity resume`. |
| `UnsupportedOperationForSchemasEnabledLakehouse` | `fab table load` does not support a Lakehouse with schemas. | Load with `pharma-load fabric`, which uses the Load Schema Table API. |
| Federated read fails with 401 "Access token validation failed" | A OneLake SAS setting is off. | Check the tenant settings in step 2 and the workspace setting in step 4. |
| Federated read fails while Fabric works | The capacity is suspended, or the connector lost its workspace role. | Resume the capacity. Run `uv run pharma-infra databricks federation show` and check the workspace role. |
| `supply_demo` table not found | The foreign catalog lowercases table names. | Query `supply_demo.dbo.material_ndc_xref`, not `MATERIAL_NDC_XREF`. |
| "Insufficient privileges" from `fabric principals create` | The tenant blocks app and group creation for your account. | Ask an Entra admin to create the apps and the group with you as owner. Or ask for Application Developer plus a role that can create security groups. Or set `fabric.auth: azure_cli` in `eval/config/harness.yaml` to run without the role apps, with no per-role security on Fabric. |
| `databricks principals create` fails on auth | The account profile is missing or you are not an account admin. | Log in with the account profile and set `DATABRICKS_ACCOUNT_PROFILE`. |
| A role principal gets "permission denied" on `supply_demo` or `pharma_semantic` | The grants ran before the catalog or the layer existed. | Run `uv run pharma-infra databricks grants` again. |
| `genie_ask` says "does not have read permission for node", or `grants` prints `RESULT FAIL: <ROLE> cannot open Genie space` | The role group has no `CAN_RUN` on the Genie space. | Set `PHARMA_GENIE_SPACE_ID` in `.env`, then run `uv run pharma-infra databricks grants` again. |
| `pharma-load` says a setting is missing | The setting is empty or missing in `.env`. | Fill in the named setting in `.env`. |
| "live deploy needs --var ..." | A placeholder in the plan has no value. | Pass the named `--var KEY=VALUE` flags. |
| Deploy stops on two matching Genie spaces | Two spaces share the same title and parent path. | Pass `--var GENIE_SPACE_ID=<id>` for the space to keep. |
| Arm D refuses to start after a reload | The reload removed the masks and row filters. | Run `uv run pharma-dbx deploy --plan data/semantic/databricks/deploy_plan.json --profile <admin profile> --var WAREHOUSE_ID=<warehouse id> --only metadata`. |
| "Confirmation needed and stdin is not a terminal" | A script or an agent ran the command. | Add `--yes`. |
| A value in `.env` is ignored | Your shell sets the same name, and the shell wins. | Run `unset <NAME>`. `uv run pharma-infra env check` lists the names your shell overrides. |
