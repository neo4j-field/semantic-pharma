# Running the Fabric commands

This guide covers the Microsoft Fabric side of semantic-pharma: the capacity, the workspace and Lakehouse, the loads, the smoke tests and the role principals. `infra/README.md` has the full run order, the costs and the open decisions.

## Quick start

### 1. Log in

```bash
az login
az account set --subscription <AZURE_SUBSCRIPTION_ID>
fab auth login
```

The Fabric commands sign in to OneLake and the SQL analytics endpoint with `DefaultAzureCredential`, so `az login` is enough for them. `fab` keeps its own login.

### 2. Check `.env`

Every `pharma-infra` command reads the root `.env`. Copy `.env.sample` to `.env` to start one. For this project it already holds these names:

| Variable | Value |
|---|---|
| `AZURE_RESOURCE_GROUP` | `rg-semantic-pharma` |
| `AZURE_LOCATION` | `eastus` |
| `FABRIC_CAPACITY_NAME` | `pharmacap` |
| `FABRIC_WORKSPACE_NAME` | `semantic-pharma` |
| `FABRIC_LAKEHOUSE_NAME` | empty, so the default `SUPPLY_DEMO` applies |
| `FABRIC_WORKSPACE_ID`, `FABRIC_LAKEHOUSE_ID`, `FABRIC_SQL_ENDPOINT` | written by `pharma-infra fabric workspace create` |

### 3. Start, work, stop

The capacity bills about $0.36 per hour while it is active. Resume it before you work and suspend it when you finish.

```bash
uv run pharma-infra fabric capacity resume       # billing starts
uv run pharma-infra fabric capacity show

uv run pharma-infra fabric smoke-tsql            # quick check that the endpoint answers

uv run pharma-infra fabric capacity suspend      # billing stops
```

Suspending keeps everything: the workspace, the Lakehouse, the tables and the workspace settings. Nothing needs to be recreated. While it is suspended, the workspace, the SQL endpoint and federation reads are unavailable.

### 4. Set the OpenSSL variable on macOS

Any command that opens the SQL analytics endpoint needs this on macOS today. That includes `smoke-tsql`, `smoke-federation`, `pharma-load verify` and the harness. The repo `.envrc` sets it when direnv is active. Without direnv, export it yourself:

```bash
export DYLD_LIBRARY_PATH="$(brew --prefix openssl@3)/lib"
```

Homebrew moved its `openssl` alias to OpenSSL 4. The ODBC driver bundled in `mssql-python` loads only OpenSSL 1.0, 1.1 or 3 from that alias, so it fails with "OpenSSL library could not be loaded" (mssql-python issue #826). The variable points it at the installed `openssl@3`.

## Command reference

Every `pharma-infra` command exits 0 on success, 1 when a check or a cloud call fails, and 2 when a setting, a config file or an input is missing or malformed.

Every `pharma-infra` command takes `--dry-run` and `--yes` after the command name. `--dry-run` prints each command with a `+` prefix and runs nothing. A command asks before it creates cost or deletes anything. `--yes` answers for you. Add `-h` to any command for its settings and cost.

### Capacity

| Command | What it does |
|---|---|
| `uv run pharma-infra fabric capacity create` | Creates the capacity at `FABRIC_CAPACITY_SKU`. The default is F2. It starts active and billing. |
| `uv run pharma-infra fabric capacity resume` | Starts a suspended capacity. Billing restarts. |
| `uv run pharma-infra fabric capacity suspend` | Pauses the capacity. Billing stops. |
| `uv run pharma-infra fabric capacity show` | Prints the name, state, SKU and region. A running capacity shows `Active`. |
| `uv run pharma-infra fabric capacity delete` | Deletes the capacity. The workspace loses its capacity. |

The Azure portal also shows the capacity, with Pause and Resume buttons. Search the portal for `pharmacap`.

### Workspace and Lakehouse

| Command | What it does |
|---|---|
| `uv run pharma-infra fabric workspace create` | Creates the workspace on the capacity, then the Lakehouse with schemas enabled. Writes `FABRIC_WORKSPACE_ID`, `FABRIC_LAKEHOUSE_ID` and `FABRIC_SQL_ENDPOINT` to `.env`. |
| `uv run pharma-infra fabric workspace show` | Prints the ids and the SQL analytics endpoint. It writes nothing. |
| `uv run pharma-infra fabric workspace delete` | Deletes the workspace `FABRIC_WORKSPACE_ID` and every item in it. It never finds the workspace by name. It checks that the workspace's name is exactly `FABRIC_WORKSPACE_NAME`. A different name stops it with exit 1 before the delete. With no `FABRIC_WORKSPACE_ID`, it stops with exit 2 before any call. Get it from the read-only `pharma-infra fabric workspace show` with `FABRIC_WORKSPACE_ID` empty, or from the Fabric portal. |

### Loads

| Command | What it does |
|---|---|
| `uv run pharma-infra fabric smoke-load` | Loads one parquet file into `dbo.MATERIAL_NDC_XREF` and checks that it landed in `dbo`. |
| `uv run pharma-infra fabric load` | Loads every Fabric table in `data/manifest.json`, then runs `pharma-load verify --platform fabric`. |
| `uv run pharma-load fabric --manifest data/manifest.json` | The loader on its own. It writes a JSON run log to `data/load-logs`. |
| `uv run pharma-load verify --platform fabric` | Checks the row count of every Fabric table against the manifest. |

The loads upload with the OneLake DFS API and load with the Load Schema Table API.

### Smoke tests

| Command | What it checks |
|---|---|
| `uv run pharma-infra fabric smoke-load` | One table, `MATERIAL_NDC_XREF`, loads into `dbo` in the Lakehouse. |
| `uv run pharma-infra fabric smoke-tsql` | A recursive CTE fails on the endpoint, and every NDC in `MATERIAL_NDC_XREF` keeps its dashes. |
| `uv run pharma-infra databricks smoke-federation` | `supply_demo.dbo.material_ndc_xref` reads through OneLake federation, and its count matches the Lakehouse. |

`smoke-load` uses `data/fabric/dbo/MATERIAL_NDC_XREF.parquet` when the generator has written it. If not, it writes a 5-row file with `infra/smoke/make_smoke_parquet.py`. It uploads with the OneLake DFS API and loads with the Load Schema Table API, because `fab table load` does not support schema-enabled Lakehouses. It needs `FABRIC_WORKSPACE_NAME`, `FABRIC_WORKSPACE_ID`, `FABRIC_LAKEHOUSE_ID` and `az login`. The capacity must be active. `--dry-run` shows the steps without running them. The test checks the upload and load commands, not the `pharma-load` code.

Each smoke test writes a log to `infra/smoke/logs/<test>_<UTC time>.log`. Lines that start with `RESULT PASS`, `RESULT FAIL` or `RESULT INFO` are the outcome.

### Role principals

| Command | What it does |
|---|---|
| `uv run pharma-infra fabric principals create` | Creates or reuses one Entra app and service principal per role, adds them to the group `pharma-fabric-sps`, and gives each one Viewer on the workspace. Writes `AZURE_TENANT_ID`, plus `PHARMA_FABRIC_<ROLE>_CLIENT_ID` and `PHARMA_FABRIC_<ROLE>_CLIENT_SECRET` for each role, to `.env` with mode 600. |
| `uv run pharma-infra fabric principals show` | Prints each app, its service principal, its secret expiry dates and the workspace roles. It never prints a secret. |
| `uv run pharma-infra fabric principals delete` | Removes the workspace roles, the apps and the group, and empties their keys in `.env`. It deletes only objects you own. |

The app names and the key names come from `eval/config/principals.yaml`. Secrets expire after `FABRIC_PRINCIPAL_SECRET_DAYS`, which defaults to 30.

The tenant blocks normal users from creating apps and security groups, so `principals create` fails with "Insufficient privileges" and creates nothing. Two fixes work:

- **Admin creates them:** An Entra admin creates the four apps and the group with you as owner. `principals create` then reuses those objects.
- **Admin grants roles:** An Entra admin gives you the Application Developer role and a role that can create security groups, such as Groups Administrator. Application Developer alone covers the apps but not the group.

`fabric.auth: azure_cli` in `eval/config/harness.yaml` lets the eval run without the role apps. Fabric queries then run as your `az login`, so Fabric has no per-role security.

## Common references

### Names

| Object | Name |
|---|---|
| Resource group | `rg-semantic-pharma`, in `eastus` |
| Capacity | `pharmacap`, F2 |
| Workspace | `semantic-pharma` |
| Lakehouse | `SUPPLY_DEMO`, with schemas enabled. Tables live in `dbo`. |
| Smoke table | `dbo.MATERIAL_NDC_XREF` |
| Role apps | `pharma-sp-field-sales`, `pharma-sp-comp-analyst`, `pharma-sp-market-access`, `pharma-sp-supply-planner` |
| Role group | `pharma-fabric-sps` |
| Databricks foreign catalog | `supply_demo`. UC lowercases the table names. |

### Fabric web UI

Open **https://app.fabric.microsoft.com** and sign in with your neo4j account. The page at fabric.microsoft.com that offers "Microsoft Fabric free" is a license sign-up, and you do not need it.

| Task | Where |
|---|---|
| Open the workspace | Workspaces, then `semantic-pharma` |
| OneLake SAS setting | Workspace settings, then Delegated Settings, then OneLake settings. "Authenticate with OneLake user-delegated SAS tokens" is On. |
| Workspace roles | Workspace, then Manage access |
| Tenant settings | Gear icon, then Admin portal, then Tenant settings. Only a Fabric admin can open it. |

### Settings a Fabric admin must turn on

| Level | Setting | Status |
|---|---|---|
| Tenant | Service principals can call Fabric public APIs. Allow the group `pharma-fabric-sps`. | Not checked. It needs a Fabric admin. |
| Tenant | Allow apps running outside of Fabric to access data via OneLake | Works. `smoke-federation` passed on 2026-11-24. |
| Tenant | Use short-lived user-delegated SAS tokens | Works. `smoke-federation` passed on 2026-11-24. |
| Workspace | Authenticate with OneLake user-delegated SAS tokens | On |

### `fab` commands

`fab` paths use the form `<workspace>.Workspace/<item>.<type>`.

```bash
fab ls semantic-pharma.Workspace
fab ls semantic-pharma.Workspace/SUPPLY_DEMO.Lakehouse/Tables/dbo
fab get semantic-pharma.Workspace/SUPPLY_DEMO.Lakehouse -q properties.sqlEndpointProperties
fab acl ls semantic-pharma.Workspace
fab exists semantic-pharma.Workspace
```

### Refresh the SQL endpoint metadata

A table can take several minutes to appear on the SQL analytics endpoint after a load. Until then, a query fails with "Invalid object name". The refresh call makes it appear at once. `pharma-load fabric` and `smoke-load` run it after every load. To run it by hand:

```bash
fab api -X post "workspaces/<FABRIC_WORKSPACE_ID>/sqlEndpoints/<sql-endpoint-id>/refreshMetadata" -i '{}'
```

Get the SQL endpoint id with:

```bash
fab get semantic-pharma.Workspace/SUPPLY_DEMO.Lakehouse -q properties.sqlEndpointProperties.id
```

### Run an ad hoc query

No `sqlcmd` install is needed. This uses the same `mssql-python` connection as the smoke tests:

```bash
DYLD_LIBRARY_PATH="$(brew --prefix openssl@3)/lib" uv run python - <<'EOF'
from pharma_infra.core.context import Context
from pharma_infra.core.sql import fabric_sql

ctx = Context.create(dry_run=False, assume_yes=True)
ctx.default_env("FABRIC_LAKEHOUSE_NAME", "SUPPLY_DEMO")
with fabric_sql(ctx.env) as engine:
    for row in engine.query("SELECT TOP 3 * FROM dbo.MATERIAL_NDC_XREF"):
        print(row)
EOF
```

The endpoint speaks T-SQL. Use `TOP`, not `LIMIT`. Recursive CTEs are not supported.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| "OpenSSL library could not be loaded" | The macOS OpenSSL alias points to version 4 | Set `DYLD_LIBRARY_PATH` as in step 4 |
| "Invalid object name 'dbo.<table>'" right after a load | The endpoint metadata has not synced | Run the refresh call above |
| A command hangs or fails with capacity errors | The capacity is suspended | `uv run pharma-infra fabric capacity resume` |
| `UnsupportedOperationForSchemasEnabledLakehouse` | `fab table load` on a schema-enabled Lakehouse | Load with `pharma-load fabric`, which uses the Load Schema Table API |
| Federation read fails with 401 "Access token validation failed" | A OneLake SAS setting is off | Check the four settings above |
| "Insufficient privileges" from `principals create` | The tenant blocks app and group creation | Ask an Entra admin, as in Role principals |
| "Confirmation needed and stdin is not a terminal" | A script or agent ran the command | Add `--yes` |
| A value in `.env` is ignored | Your shell sets the same name, and the shell wins | Run `unset <NAME>`. `uv run pharma-infra env check` lists the names your shell overrides. |

## Sources

- `infra/README.md`: the run order, costs, open decisions and fallbacks.
- `setup-databricks.md`: the Databricks side, including OneLake federation.
- `uv run pharma-infra fabric -h`: the current command list.
