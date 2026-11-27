# Stop paid resources and tear down the deployment

[Evaluation and scoring runbook](eval-and-teardown.md)

## Daily stop checklist

Run this at the end of every working session. Each command prints what it does and asks for confirmation. Add `--yes` to skip the question.

### 1. Suspend the Fabric capacity

```bash
uv run pharma-infra fabric capacity suspend
uv run pharma-infra fabric capacity show
```

The state reads `Paused`.

### 2. Stop the warehouse

```bash
uv run pharma-infra databricks warehouse stop
uv run pharma-infra databricks warehouse show
```

The `state` field in the JSON reads `STOPPED` or `STOPPING`. Both commands print the warehouse state. Both commands act on the warehouse in `DATABRICKS_WAREHOUSE_ID`. When the id is empty, they act on the warehouse named in `DATABRICKS_WAREHOUSE_NAME`.

### 3. Leave the Aura instances running

Aura is never paused. Run no `aura pause`. Both instances stay running.

### 4. Check the portals

- **Azure portal:** The Fabric capacity shows the status Paused.
- **Databricks workspace:** SQL Warehouses shows the warehouse in `DATABRICKS_WAREHOUSE_ID` as Stopped.
- **Aura console:** Both Aura instances show Running. If one shows Paused, it paused itself. Resume it in the Aura console.

## Delete everything

This procedure deletes every resource and all cloud data. Results in `eval/results/` stay on your disk. Use `--dry-run` first to see every command.

### 1. Save the results

Git does not track `eval/results/` or `runs-local/` yet. The phase results for P0 to B1 live in `runs-local/`. Copy both somewhere safe before you start. Commit any freeze records in `docs/archive/b1/` that are still uncommitted.

```bash
cp -R eval/results ~/semantic-pharma-results-$(date +%Y%m%d)
cp -R runs-local ~/semantic-pharma-runs-local-$(date +%Y%m%d)
```

### 2. Resume the Fabric capacity

The Fabric principal delete needs the workspace, and Fabric calls need an active capacity.

```bash
uv run pharma-infra fabric capacity resume
```

### 3. Delete the Fabric role principals

`pharma-infra teardown all` in step 5 also deletes them, so this step is optional. Run it to delete only the Fabric principals, or to read the dry run first. Run it before the workspace goes away, because it removes the workspace roles first. It deletes the apps and the `pharma-fabric-sps` group. It empties their keys in `.env`.

- **Signed-in account:** The delete needs `az` signed in as a user. Under a service principal `az login`, the step fails. `teardown all` then reports that step as failed and runs the rest.

```bash
uv run pharma-infra fabric principals delete --dry-run
uv run pharma-infra fabric principals delete
```

### 4. Delete the arm D Genie space

`pharma-infra teardown all` does not delete the Genie space that `pharma-dbx deploy` created. This step makes the same `genie trash-space` call that `pharma-infra teardown smoke` makes.

```bash
databricks genie trash-space "$PHARMA_GENIE_SPACE_ID"
```

### 5. Run the full teardown

After you confirm with `delete everything`, `pharma-infra teardown all` checks the Fabric target settings. It then resumes a paused Fabric capacity and deletes, in order: the smoke objects, the Aura instance only with `--delete-aura`, the OneLake federation objects and access connector, the Databricks role principals and groups, the Fabric role principals with the `pharma-fabric-sps` group, both UC catalogs, the SQL warehouse, the Fabric workspace with the Lakehouse, and the Fabric capacity. Aura is kept unless `--delete-aura` is passed. Without the flag, the run and the dry run print `WARN: Step skipped: Aura instance: Aura is kept. Pass --delete-aura to delete it.` The summary lists that skip. `--delete-aura` with an empty `AURA_INSTANCE_ID` stops with exit 2 before anything runs. Aura is never deleted. Before any `teardown all`, the operator confirms that `AURA_INSTANCE_ID` is empty, as a second guard. Run no `teardown all` before scoring. Type `delete everything` when it asks.

Before the first delete, `teardown all` runs these checks in order:

1. It reads the Fabric target from the settings. When `FABRIC_WORKSPACE_ID` is set and `FABRIC_WORKSPACE_NAME` is not, it stops with exit 2 and sends no request. The message ends `Nothing was deleted.` When `FABRIC_WORKSPACE_ID` is unset, it logs one line and skips the target check.
2. It reads the capacity state and resumes a paused capacity. A failed state read stops the teardown with exit 1. A failed resume is a failed step, and the teardown goes on.
3. It runs the `Verify Fabric target` step. It reads the workspace by `FABRIC_WORKSPACE_ID` and the Lakehouse by `FABRIC_LAKEHOUSE_ID`. The ids match in any case. The display names must match `FABRIC_WORKSPACE_NAME` and `FABRIC_LAKEHOUSE_NAME` exactly. A mismatch stops the whole teardown with exit 1, and the message ends `Nothing was deleted.` If the teardown resumed the capacity, it suspends it again before it stops. A failed read, such as a 404, is a failed step, and the deletes still run.

- **Mismatch after a failed resume:** The stop reads the capacity state once. It suspends a capacity that is not `Paused` and sends nothing for a paused one. When the capacity is not found, it logs `The Fabric capacity was not found. Nothing to suspend.` and sends no suspend. When the state read fails, the message ends `Run: pharma-infra fabric capacity suspend. Nothing was deleted.` Run that command by hand.
- **Half-built setup:** `FABRIC_WORKSPACE_ID` is set and `FABRIC_LAKEHOUSE_ID` is unset. The target check then reads the workspace alone. The smoke objects step is skipped with a WARN: `Step skipped: Smoke objects: FABRIC_LAKEHOUSE_ID unset. The local smoke parquet in <temp folder>/semantic-pharma-smoke is not removed.` The summary lists the skip, and it does not count as a failure. Delete the folder the WARN names by hand. The `Smoke Genie space` step still runs and trashes the one smoke Genie space in `GENIE_PARENT_PATH`. The workspace step deletes the Fabric smoke files and table with the workspace. The UC catalogs step drops the smoke schema with its catalog.

- **Kept workspace:** The workspace step keeps the workspace when `FABRIC_WORKSPACE_ID` names a workspace with another name. That step then fails, and the capacity step is skipped. The capacity is kept. A capacity that the teardown resumed is suspended again. The run prints `WARN: Step skipped: Fabric capacity: the Fabric workspace was kept. Fix FABRIC_WORKSPACE_ID or FABRIC_WORKSPACE_NAME, then rerun pharma-infra teardown all.` The summary lists that skip. The target check normally stops the teardown first. This skip shows when that check could not read the workspace, or the name changed after it.

> **Shared warehouse:** `pharma-infra databricks warehouse delete` deletes only the warehouse in `DATABRICKS_WAREHOUSE_ID`. It deletes it only when the warehouse has the tag `project=semantic-pharma`. It never deletes the shared warehouse `1ad956697a680c71`. A reused shared warehouse stays, and the SQL warehouse step reports a failure.

```bash
uv run pharma-infra teardown all --dry-run
uv run pharma-infra teardown all
```

A failed step does not stop the others. The command lists every failed step at the end and exits 1. Run the owning command for each failed step by hand.

```bash
uv run pharma-infra databricks federation delete
uv run pharma-infra databricks principals delete
uv run pharma-infra databricks catalogs delete
uv run pharma-infra databricks warehouse delete
uv run pharma-infra fabric workspace delete
uv run pharma-infra fabric capacity delete
```

- **Principals delete:** `databricks principals delete` deletes a role principal only when its application id matches `PHARMA_DBX_<ROLE>_CLIENT_ID` in `.env`. It deletes a role group only when the group is empty or holds only principals being deleted. It empties a role's three keys in `.env` only when that role's principal was deleted or did not exist. A kept principal, its group and its keys stay, and the command prints a WARN.
- **Duplicate names:** Every `principals` action stops when two groups or two principals share a role name. Delete or rename the extra ones by hand.
- **Catalogs delete:** `catalogs delete` empties `PHARMA_STAGING_VOLUME_PATH` in `.env` only when the `.env` value is the staging volume path. A different path in `.env` stays, with a WARN.
- **Warehouse delete:** `warehouse delete` empties `DATABRICKS_WAREHOUSE_ID` after it deletes the warehouse. It also empties the id when the warehouse is already `DELETED` or `DELETING`. It empties the id in `.env` only when the `.env` value is that warehouse. A different id in `.env` stays, with a WARN.
- **Warehouse not found:** When the warehouse is not in the workspace, `warehouse delete` keeps `DATABRICKS_WAREHOUSE_ID`. It prints a WARN that names the id and the host, and it exits 0. Check the host, then empty the id by hand.
- **Workspace delete:** `fabric workspace delete` deletes the workspace by `FABRIC_WORKSPACE_ID` only. It never looks the workspace up by name. Without the id it stops with exit 2 before any call, and `teardown all` reports the workspace step as failed. Before the delete, it reads the workspace and checks that its display name matches `FABRIC_WORKSPACE_NAME` exactly. A different name stops it with exit 1 before the delete. It does not need `FABRIC_LAKEHOUSE_ID`. To find the id, run the read-only `uv run pharma-infra fabric workspace show` with `FABRIC_WORKSPACE_ID` empty, or look in the Fabric portal. `show` prints `FABRIC_WORKSPACE_ID` even when the Lakehouse is missing, before it fails. `fabric workspace create` writes `FABRIC_WORKSPACE_ID` to `.env` as soon as the workspace exists, before any Lakehouse call. A failed Lakehouse create still leaves the id in `.env`.
- **Shell setting:** After a delete, the command warns when your shell still sets `DATABRICKS_WAREHOUSE_ID`. Run `unset DATABRICKS_WAREHOUSE_ID` to clear it.
- **Crash after resume:** `teardown all` resumes the Fabric capacity before its delete steps. If the command crashes after that, from a code error or Ctrl-C, the capacity can stay running and keep billing. Run `uv run pharma-infra fabric capacity suspend` by hand. Then run `uv run pharma-infra fabric capacity show` and check that the state reads `Paused`. The Azure portal also shows the status. A later change makes teardown suspend the capacity itself in this case.
- **Dry-run exit codes:** A dry run's exit 0 does not mean the real run passes. A dry run sends no request, and it fills a missing setting with a placeholder. With `FABRIC_WORKSPACE_ID` set and `FABRIC_WORKSPACE_NAME` unset, `teardown all --dry-run` warns and exits 0, but the real run stops with exit 2. A dry run also reads no Fabric target, so a target mismatch that stops the real run with exit 1 shows as exit 0. With no `FABRIC_WORKSPACE_ID`, `teardown all --dry-run` exits 1, because the workspace delete step needs the id even in a dry run. Read the dry run's WARN and `Step failed` lines, not only its exit code.

### 6. Check the portals

- **Azure portal:** The resource group holds no Fabric capacity and no `pharma-onelake-connector`. The teardown keeps the resource group itself. Delete it by hand if nothing else uses it.
- **Microsoft Entra admin center:** App registrations shows no `pharma-sp-*` app. Groups shows no `pharma-fabric-sps`.
- **Fabric portal:** The workspace is gone.
- **Databricks account console:** Service principals shows no `pharma-sp-*`. Groups shows no role group. A principal or group that `principals delete` kept still shows, and its WARN names it.
- **Databricks workspace:** Catalog Explorer shows no `pharma_demo`, `pharma_semantic` or `supply_demo`. SQL Warehouses shows no `pharma-serverless`. A reused shared warehouse is still there. Genie shows no semantic-pharma space.
- **Aura console:** Both Aura instances are still there. The teardown never deletes them.
- **Old credential files:** `uv run pharma-infra env check` lists any old credential file that still exists. Delete each one by hand.

```bash
uv run pharma-infra env check
```
