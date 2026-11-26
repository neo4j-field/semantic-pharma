# Setting up Databricks for semantic-pharma

This guide lists what the Databricks side of the experiment needs and the order to build it in. Nothing in it runs by itself. Each step that creates a billable resource says what it costs and how to stop it.

## How we deploy

The deploy uses the Databricks SDK for Python, plus SQL run through the Statement Execution API. As of November 2026, that is the right fit for this layer:

- **SQL-only objects:** Most of the layer has no declarative resource type in Declarative Automation Bundles, Terraform or the SDK: UC functions, metric views, comments, informational constraints, tags, column masks and row filters. Databricks manages them with SQL DDL. The compiled `deploy_plan.json` already holds that DDL, and the SDK runs it on the SQL warehouse with `w.statement_execution.execute_statement`.
- **Typed API objects:** The Genie space and the Domains have typed SDK calls: `w.genie.create_space`, `w.genie.update_space` and `w.domains.create_domain`. The client uses them, so the SDK checks the request shape.
- **Preview objects:** Pages have no SDK call yet. The client sends them with `w.api_client.do`.
- **Why not bundles for the layer:** Bundles now support `genie_space`, `catalog`, `schema`, `volume` and `sql_warehouse`. They are the better tool for long-lived infrastructure deployed to several environments. This experiment uses one workspace, and it hashes the deployed layer into a snapshot. One SDK client running one compiled plan keeps that simple and reproducible.
- **Where bundles fit:** The warehouse, catalogs, schemas and volume could move to a bundle later. That is an infrastructure choice and does not change the layer deploy.

## What you need before starting

### Workspace

- **Cloud:** The workspace must be **Azure Databricks**. OneLake catalog federation authenticates only with an Azure managed identity or an Azure service principal. The Databricks on AWS docs have no OneLake federation page, as of November 2026. An AWS workspace cannot reach the Fabric data, so the owner chose Azure.
- **Region:** Use the same Azure region as the Fabric capacity. Set `AZURE_LOCATION` to it.
- **Tier:** The workspace needs the Premium tier, with Unity Catalog enabled and a metastore attached.
- **Compute:** Serverless SQL warehouses must be enabled in the workspace.
- **Catalog storage:** If the metastore has no default storage root, set `DATABRICKS_CATALOG_STORAGE_ROOT` to a managed location.

Your `~/.databrickscfg` may already have an Azure workspace profile, `<workspace-profile>`. If that workspace meets the list above, log in again and reuse it. If not, create a new Premium workspace in the Fabric region.

### People and permissions

- **Workspace admin:** You need workspace admin rights to create the warehouse, catalogs and Genie space, and to deploy the layer.
- **Account admin:** You need Databricks account admin rights to create the four role service principals and their groups. Use an account-level profile, `<account-profile>`.
- **Metastore rights:** You need `CREATE CATALOG` and `CREATE CONNECTION` on the metastore.
- **Azure:** You need Contributor on the resource group, to create the Access Connector.
- **Fabric:** You need Admin on the Fabric workspace, to give the connector identity access.

### Preview features to turn on

Turn these on in the workspace **Previews** page, or ask the account admin to. Each one is marked preview in the docs or in our code.

| Feature | Used by | Needed for |
|---|---|---|
| OneLake catalog federation | `pharma-infra databricks federation` | The `supply_demo` foreign catalog |
| Genie Agents API | `pharma-infra databricks smoke-genie`, the harness, `pharma-dbx deploy` | Arm D `genie_ask` and the space deploy |
| Metric view agent metadata | `70_metric_views*.sql` | Display names, synonyms and formats. It needs DBSQL on DBR 17.3 or later. |
| UC Domains | `pharma-dbx deploy` knowledge phase | The 7 domains |
| Pages | `pharma-dbx deploy` knowledge phase | The 28 knowledge pages |

ABAC is not needed, because arm D uses the direct masks and row filters.

### Versions

- **SQL warehouse:** The warehouse must run Databricks SQL 2025.40 or later for OneLake federation. Recursive CTEs need DBSQL or DBR 17.0 or later. The serverless warehouse on the current channel meets both. `uv run pharma-infra databricks smoke-federation` logs the version.
- **CLI:** Databricks CLI v1.27.0 is installed and works.
- **SDK:** `databricks-sdk` 0.170.0 is in the uv lock file.
- **Other tools:** You also need `az`, `fab` and `uv`. See `infra/README.md` for the versions.

## Logins

```bash
databricks auth login --host <workspace URL> --profile pharma-admin
databricks auth login --host https://accounts.azuredatabricks.net --account-id <id> --profile pharma-account
az login && az account set --subscription <id>
```

Put `pharma-admin` in `DATABRICKS_CONFIG_PROFILE` and `pharma-account` in `DATABRICKS_ACCOUNT_PROFILE` in the root `.env`. The eval harness and the grader also sign in to the Databricks AI Gateway with `pharma-admin`. Copy `.env.sample` to `.env` first. The file is gitignored and mode 600. It holds secrets, so never commit it.

## Build order

Run the Fabric steps in `infra/README.md` first, through the Fabric smoke tests. Federation needs the Fabric workspace and Lakehouse.

| Step | Command | Creates | Cost | Adds to `.env` |
|---|---|---|---|---|
| 1 | `uv run pharma-infra databricks warehouse create`, then `uv run pharma-infra databricks catalogs create` | Serverless warehouse `pharma-serverless`, catalogs `pharma_demo` and `pharma_semantic`, their schemas, the staging volume | Warehouse about $3 per hour while running. It auto-stops after 5 idle minutes. Storage is negligible. | `DATABRICKS_WAREHOUSE_ID`, `PHARMA_STAGING_VOLUME_PATH` |
| 2 | `uv run pharma-infra databricks principals create` | 4 role service principals, 4 account groups, workspace assignment, one OAuth secret per role | $0 | `PHARMA_DBX_<ROLE>_CLIENT_ID`, `PHARMA_DBX_<ROLE>_CLIENT_SECRET`, `PHARMA_DBX_<ROLE>_SECRET_EXPIRES`, and `DATABRICKS_HOST` when it is empty |
| 3 | `uv run pharma-infra databricks federation create` | Access Connector, storage credential, OneLake connection, foreign catalog `supply_demo` | $0 by itself | |
| 4 | `uv run pharma-infra databricks grants` | Least-privilege grants per role group, `CAN_USE` on the warehouse | Warehouse minutes | |
| 5 | `uv run pharma-infra databricks smoke-federation` | Nothing. It reads `supply_demo`. | Warehouse minutes and Fabric capacity | |
| 6 | `uv run pharma-infra databricks smoke-cte` | Nothing | Warehouse minutes | |
| 7 | `uv run pharma-infra databricks smoke-genie` | A smoke table and a smoke Genie space | Warehouse minutes | |
| 8 | `uv run pharma-data generate --seed 42 --out data/` | Local files only. The manifest hash must be `f9650b5a…98f1`. | $0 | |
| 9 | `uv run pharma-load databricks` | The 29 `pharma_demo` tables | Warehouse minutes | |
| 10 | `uv run pharma-dbx compile --manifest data/manifest.json --data data/ --out data/semantic/databricks` | Local files only | $0 | |
| 11 | `uv run pharma-dbx deploy --plan data/semantic/databricks/deploy_plan.json --dry-run --var WAREHOUSE_ID=<id> --var PARENT_PATH=<path> --var PAGE_OWNER_ID=<id>` | Nothing. It prints every step. | $0 | |
| 12 | `uv run pharma-dbx deploy --plan data/semantic/databricks/deploy_plan.json --var WAREHOUSE_ID=<id> --var PARENT_PATH=<path> --var PAGE_OWNER_ID=<id>` | The `pharma_semantic` layer, governance, Domains, Pages and the Genie space | Warehouse minutes | `PHARMA_GENIE_SPACE_ID`. Set it by hand to the id deploy prints. |
| 13 | `uv run pharma-infra databricks grants` again | SELECT on the `pharma_semantic` tables the Genie space lists, and `CAN_RUN` on the Genie space for each role group. It then checks that each role can open the space. | Warehouse minutes | |
| 14 | `uv run pharma-dbx snapshot --dir data/semantic/databricks` | Local files only | $0 | |

The commands in steps 1 and 2 write their values into `.env` themselves.

### Step notes

- **Step 2:** The principal names must match `eval/config/principals.yaml`. The infra names, such as `pharma-sp-field-sales`, are the standard. The yaml is being changed to match them.
- **Step 4:** Every arm reads all of `pharma_demo`. In `pharma_semantic`, roles get only what arm D uses: SELECT on the metric views, EXECUTE on the `tools` functions, and BROWSE for `uc_describe`. They get no direct SELECT on `ref` or `memory`, because SQL function and view bodies run with the owner's privileges. Arm D reaches the reference sets and the prior decision through `uc_get_reference`. All arms run as the same role principal, so grants cannot keep arms W and N out of `pharma_semantic`. The auditor flags any arm W or N statement that touches it.
- **Step 3:** Before step 3, a Fabric admin must turn on the Fabric tenant and workspace settings listed in `infra/README.md`.
- **Step 9:** Run `uv run pharma-dbx deploy --plan data/semantic/databricks/deploy_plan.json --profile <admin profile> --var WAREHOUSE_ID=<warehouse id> --only metadata` after every reload. A reload replaces the tables, which removes the comments, tags, constraints, masks and row filters that deploy adds. The harness checks that the masks and row filters are present before it runs arm D, and refuses to start if they are missing.
- **Step 10:** Compile into `data/semantic/databricks`, not the committed `semantic/databricks`. The committed tree is compiled from the test fixtures, and a test checks that it matches them. Its reference rows and the prior decision are fixture data. The real compile differs only in its manifest hash, the reference rows and the prior decision. Both compiles should give the layer snapshot in the committed `semantic/databricks/snapshot.json`. The command `jq -r .layer_snapshot semantic/databricks/snapshot.json` prints it. `scripts/runs/databricks-layer-dryrun.sh` stops if the real compile gives any other snapshot.
- **Step 11:** Run `uv run pharma-dbx validate --plan data/semantic/databricks/deploy_plan.json --profile <admin profile> --var WAREHOUSE_ID=<warehouse id>` before the dry run. It creates the plan's functions and metric views in a scratch schema `pharma_semantic.validate_<8 hex digits>`, reports each statement Databricks rejects, and drops the schema. It needs `USE CATALOG` and `CREATE SCHEMA` on `pharma_semantic`. It does not check the fallback functions in `61_functions_bounded*.sql`. Fix every failure before step 12. When you deploy one phase at a time, stop if `--only build` fails, and do not run `--only metadata`.
- **Step 12:** The first deploy creates the Genie space and prints its id. Pass `--var GENIE_SPACE_ID=<id>` on later runs, so deploy updates the space instead of creating a second one.
- **Step 12, governance:** Step 12 applies the direct masks and row filters. That is the default, `--governance direct`.
- **Step 13:** Set `PHARMA_GENIE_SPACE_ID` before step 13. Deploy creates the Genie space with no grants, and step 13 adds `CAN_RUN` for each role group. Step 13 then reads the space as each role's service principal. It exits 1 when a role cannot open the space.

## Settings the harness reads

The harness runs arm D as each role's service principal. It needs these names set in the shell or in the root `.env`:

| Name | Value |
|---|---|
| `DATABRICKS_HOST` | The workspace URL |
| `DATABRICKS_WAREHOUSE_ID` | From step 1 |
| `DATABRICKS_HTTP_PATH` | Optional. The harness derives `/sql/1.0/warehouses/<id>` from the warehouse id when it is unset. |
| `PHARMA_GENIE_SPACE_ID` | From step 12 |

Role credentials are also names in `.env`:

- **Databricks:** Step 2 writes `PHARMA_DBX_<ROLE>_CLIENT_ID` and `PHARMA_DBX_<ROLE>_CLIENT_SECRET` for each role. The harness signs in as each role with OAuth M2M from those names. Step 2 also writes each secret's expiry date to `PHARMA_DBX_<ROLE>_SECRET_EXPIRES`. `uv run pharma-infra env check` warns when a secret expires in 1 to 14 days.
- **Fabric:** Each role needs its own Entra app registration, because the step 2 principals are Databricks-managed and cannot log into Fabric. `uv run pharma-infra fabric principals create` creates them. It writes `AZURE_TENANT_ID`, plus `PHARMA_FABRIC_<ROLE>_CLIENT_ID` and `PHARMA_FABRIC_<ROLE>_CLIENT_SECRET` for each role. Creating them needs rights to register Entra applications.

`.env` is gitignored and mode 600. Never commit `.env` or `.envrc`.

## Known gaps before the first live deploy

These are open. Each one needs a fix or a decision before step 12 can run cleanly.

1. **Pages request shape:** The Pages body and path in `deploy_plan.json` are assumptions. The live client should send one page first and stop on the first error.
2. **Domains request shape:** The compiled Domains bodies must match the SDK `Domain` type. The client builds the request from the SDK type, so a mismatch shows up in the dry run.
3. **Recursive CTE inside a SQL function:** This is unverified. If step 6 passes but the function fails, deploy uses `61_functions_bounded*.sql`.
4. **Narrowed grants:** The first live run must check two things as a role principal. `uc_describe` must work on a `ref` table with BROWSE alone, and Genie must answer a question that uses `ref.dc_service_regions`.
5. **Fabric credentials for the roles:** The four Entra app registrations do not exist yet. `uv run pharma-infra fabric principals create` creates them. The tenant blocks normal users from creating apps and security groups, so it needs an Entra admin, or the Application Developer role plus a role that can create security groups. Arm W and arm N need them to read Fabric as each role. `fabric.auth: azure_cli` in `eval/config/harness.yaml` lets the eval run without the role apps, with no per-role security on Fabric.

## Teardown

| What | How |
|---|---|
| Stop the warehouse now | `uv run pharma-infra databricks warehouse stop`. It stops the warehouse in `DATABRICKS_WAREHOUSE_ID`. It refuses the shared warehouse `1ad956697a680c71`. |
| Genie space | Delete it in the workspace UI, or with `databricks genie trash-space <id>` |
| Federation objects | `uv run pharma-infra databricks federation delete` |
| Principals and groups | `uv run pharma-infra databricks principals delete`. It deletes a principal only when its application id matches `PHARMA_DBX_<ROLE>_CLIENT_ID`. It keeps the rest with a WARN. |
| Catalogs, schemas, volume | `uv run pharma-infra databricks catalogs delete`. It empties `PHARMA_STAGING_VOLUME_PATH` when the `.env` value is the staging volume path. |
| Warehouse | `uv run pharma-infra databricks warehouse delete`. It deletes only a warehouse with the tag `project=semantic-pharma`. It then empties `DATABRICKS_WAREHOUSE_ID` when the `.env` value is that warehouse. When your shell still sets `DATABRICKS_WAREHOUSE_ID`, run `unset DATABRICKS_WAREHOUSE_ID`. |
| Everything, Fabric included | `uv run pharma-infra teardown all`. It keeps Aura. |
| Everything, Aura included | `uv run pharma-infra teardown all --delete-aura`. It also deletes the instance that `AURA_INSTANCE_ID` names, and it stops with exit 2 when that is empty. `AURA_INSTANCE_ID` stays empty in this project, and Aura is never deleted. |

The largest cost risk is a warehouse left running. It auto-stops after 5 idle minutes, so an idle workspace costs close to nothing.
