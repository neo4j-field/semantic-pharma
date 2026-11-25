# Plan: replace the az and fab calls

This plan covers the langgraph.md library track item "Azure and Fabric calls". It is a plan only. No code changes are part of it. Line numbers are at 35ee7d4.

**Goal:** No `pharma_infra` or `pharma_load` module runs `az` or `fab` or parses their output. The OneLake HTTPS calls in `OneLakeApiLoader` go through `azure-storage-file-datalake`. Dry runs, target verification and the identity checks before writes all stay. A failed read raises an error instead of returning an empty value.

## 1. Libraries

| Need | Library | Status |
|---|---|---|
| Sign-in for every call | `azure-identity` `DefaultAzureCredential` | In the main deps today |
| Databricks access connector | `azure-mgmt-databricks` 3.0.0 | Pre-approved |
| Entra apps, groups, service principals | `msgraph-sdk` 1.65.0 | Pre-approved |
| OneLake files and folders | `azure-storage-file-datalake` 12.26.1 | Pre-approved |
| Fabric REST API | `azure-core` `PipelineClient` | Locked through `azure-identity`. The user approved declaring it. See Q2. |
| Fabric capacity, an ARM resource | `azure-mgmt-fabric` 1.0.0 | The user approved it. See Q1. |

**Versions on PyPI, checked 2026-11-24:** `azure-mgmt-databricks` 3.0.0 is the latest release, after 3.0.0b1. `msgraph-sdk` 1.65.0 was released 2026-10-22. `azure-storage-file-datalake` 12.26.1 was released 2026-10-30. `azure-mgmt-fabric` 1.0.0 was released 2024-10-24 and is marked Production/Stable. None is a pre-release. Change A1 checks them again when it adds them.

`azure.core` is already imported directly, at `fabric_target.py:25` and `core/sql.py:30`. Declaring it makes that explicit.

I checked for a Fabric REST SDK. `microsoft-fabric-api` 0.1.0b31 exists, but it is a beta. I do not recommend it. `azure-core` gives the parts a hand-written client would otherwise need: bearer token policy, retries with `Retry-After`, and typed errors such as `ResourceNotFoundError`.

**Sign-in:** `DefaultAzureCredential` stays. It already covers `az login` through `AzureCliCredential`, so the operator's sign-in does not change. That credential runs `az account get-access-token` inside `azure-identity`, which is the library, not our module. `fab auth login` is no longer needed.

## 2. Inventory

"Fixture" names a file under `tests/fixtures/azure/`. Each fixture holds the request method and URL, then the status, headers and JSON body of each response. Section 4 says how they are made.

### 2.1 `src/pharma_infra/fabric/capacity.py`

| Line | Call | Reads or writes | Replacement | Fixture |
|---|---|---|---|---|
| :34 | `require_cmd("az")` | none | Removed | none |
| :51 | `az fabric capacity show` as a probe | Reads whether the capacity exists | `FabricMgmtClient.fabric_capacities.get`. `ResourceNotFoundError` means missing, and any other error raises. | `arm/capacity_get.json`, `arm/capacity_get_404.json` |
| :65-79 | `az fabric capacity create` | Writes the capacity: location, sku F2/Fabric, admin members, tag project=semantic-pharma | `fabric_capacities.begin_create_or_update(...).result()` | `arm/capacity_create_lro.json` |
| :84 | `az fabric capacity suspend` | Writes state Paused | `begin_suspend(...).result()` | `arm/capacity_suspend_lro.json` |
| :87 | `az fabric capacity resume` | Writes state Active | `begin_resume(...).result()` | `arm/capacity_resume_lro.json` |
| :91 | `az fabric capacity show --query {name,state,sku,location}` | Reads and prints | `get`, printed as the same four keys | `arm/capacity_get.json` |
| :100 | `az fabric capacity delete --yes` | Deletes the capacity | `begin_delete(...).result()` | `arm/capacity_delete_lro.json` |

### 2.2 `src/pharma_infra/fabric/workspace.py`

| Line | Call | Reads or writes | Replacement | Fixture |
|---|---|---|---|---|
| :28 | Help text: `Run "fab auth login" first` | none | Change C says `az login` instead. | none |
| :40-46 | `fab exists <path>`, then a regex for "true" on its output | Reads whether a workspace, Lakehouse or OneLake path exists | Removed. Workspaces and Lakehouses use the Fabric lookups below. OneLake paths use `OneLake.exists` in section 2.7. | see those rows |
| :49-54 | `fab get <path> -q <query>`, with quotes stripped | Reads one property | When FABRIC_WORKSPACE_ID is set, `GET /v1/workspaces/{id}`, so a workspace the caller cannot see raises instead of looking absent. Otherwise `GET /v1/workspaces`, filtered on `displayName`. Lakehouses use `GET /v1/workspaces/{id}/lakehouses` the same way. Zero matches is "not found". Two or more raises. The result is a Pydantic model. | `fabric/workspace_get.json`, `fabric/workspaces_list.json`, `fabric/lakehouses_list.json` |
| :57-72 | `_verify_fabric_id`, `verify_workspace_id(s)` through `fab get ... id` | Reads the ids to compare with FABRIC_WORKSPACE_ID and FABRIC_LAKEHOUSE_ID | `GET /v1/workspaces/{id}` and `GET /v1/workspaces/{id}/lakehouses/{id}`. Compare `id`, `displayName` and `workspaceId`, as `OneLakeApiLoader.verify_target` does now. | `fabric/workspace_get.json`, `fabric/lakehouse_get.json` |
| :75-90 | `_ids` through three `fab get` calls | Reads the workspace id, the Lakehouse id and `properties.sqlEndpointProperties.connectionString` | The two lookups above. A Lakehouse whose SQL endpoint is still provisioning raises with a message to rerun `show`. | `fabric/lakehouse_get.json`, `fabric/lakehouse_get_provisioning.json` |
| :98 | `require_cmd("fab")` | none | Removed | none |
| :113 | `fab mkdir <ws>.Workspace -P capacityName=` | Writes the workspace on the capacity | `GET /v1/capacities`, filtered on `displayName`, then `POST /v1/workspaces` with `displayName` and `capacityId`. When the capacity lookup finds nothing, create raises and writes nothing. | `fabric/capacities_list.json`, `fabric/workspace_create.json` |
| :122 | `fab mkdir <lh>.Lakehouse -P enableSchemas=true` | Writes the Lakehouse with schemas on | `POST /v1/workspaces/{id}/lakehouses` with `creationPayload.enableSchemas: true`. A 202 is polled to done. | `fabric/lakehouse_create_202.json`, `fabric/operation_succeeded.json` |
| :117 | A message that tells the user to run `fab get ... properties.defaultSchema` | none | The check moves into code: the Lakehouse lookup reads `properties.defaultSchema` and warns when it is missing. | `fabric/lakehouse_get.json` |
| :138 | `fab rm <ws>.Workspace -f` | Deletes the workspace and its items | `DELETE /v1/workspaces/{id}` | `fabric/workspace_delete.json` |

### 2.3 `src/pharma_infra/fabric/principals.py`

All Entra calls move to `msgraph-sdk`. The Fabric role calls move to the Fabric client.

`_find_app` at :110 keeps only the appId and drops the object id. Graph's `/applications/{id}` path needs the object id, so the rows at :245 and :279 use `/applications(appId='{appId}')` instead. `msgraph-sdk` exposes it as `applications_with_app_id`. The SDK has no `addPassword` builder on that form, so the row at :211 first reads the object id with `GET /applications(appId='{appId}')?$select=id` and then posts to `/applications/{id}/addPassword`. `_find_app` stays as it is.

| Line | Call | Reads or writes | Replacement | Fixture |
|---|---|---|---|---|
| :28 | `from pharma_infra.fabric.workspace import workspace_path` | none | Change D2 drops the import, because the role calls take the workspace id. | none |
| :50-51 | Help text: `"fab auth login"` | none | Change D2 removes it. `az login` stays. | none |
| :76-79 | `_tsv` helper | Any read. It returns "" on every failure, which breaks the "a failed read raises" rule. | Removed. Each lookup returns `None` only on a Graph 404 or an empty filter result, and raises on anything else. | none |
| :86-89 | `az ad signed-in-user show --query id` | Reads my object id | `GET /me` | `graph/me.json` |
| :92-95 | `az ad {app,group} owner list` | Reads the owners, for the ownership check before a write | `GET /applications/{id}/owners`, `GET /groups/{id}/owners` | `graph/app_owners.json`, `graph/group_owners.json` |
| :98-116 | `az ad app list --display-name`, giving `[appId, id]` | Reads the app by name | `GET /applications?$filter=displayName eq '<name>'` | `graph/applications_by_name.json`, `graph/applications_none.json` |
| :119-121 | `az ad group show --group` | Reads the group id | `GET /groups?$filter=displayName eq '<name>'` | `graph/groups_by_name.json` |
| :144-146 | `az account show --query tenantId` | Reads the tenant id | `GET /organization`, taking `id` | `graph/organization.json` |
| :151-168 | `az ad group create` | Writes a security group | `POST /groups` with `securityEnabled: true`, `mailEnabled: false`, `mailNickname` and `description` | `graph/group_create.json` |
| :170 | `az ad group owner add` | Writes an owner | `POST /groups/{id}/owners/$ref` | `graph/no_content.json` |
| :182-187 | `az ad app create --sign-in-audience AzureADMyOrg` | Writes the app | `POST /applications` | `graph/application_create.json` |
| :188, :244, :275 | `az ad sp show --id <appId>` | Reads the service principal | `GET /servicePrincipals?$filter=appId eq '<appId>'` | `graph/service_principals_by_app.json` |
| :190-194 | `az ad sp create` | Writes the service principal | `POST /servicePrincipals` with `appId` | `graph/service_principal_create.json` |
| :196 | `az ad group member check` | Reads membership | `POST /directoryObjects/{spId}/checkMemberGroups` with the group id | `graph/check_member_groups.json` |
| :199 | `az ad group member add` | Writes membership | `POST /groups/{id}/members/$ref` | `graph/no_content.json` |
| :208-214 | `az ad app credential reset --append --display-name pharma-infra --end-date` | Writes a client secret. The secret goes to `.env` only and is never printed. | `GET /applications(appId='{appId}')?$select=id` for the object id, where a 404 raises. Then `POST /applications/{id}/addPassword` with `displayName` and `endDateTime`. | `graph/application_object_id.json`, and `graph/add_password.json`, a docs fixture only, with `secretText` and `hint` set to fake values |
| :245 | `az ad app credential list --query [].endDateTime` | Reads the secret expiry | `GET /applications(appId='{appId}')?$select=passwordCredentials` | `graph/application_passwords.json` |
| :225 | `fab acl set <ws> -I <sp> -R Viewer -f` | Writes the Viewer role | `POST /v1/workspaces/{id}/roleAssignments` with `principal.type: ServicePrincipal`. When the principal already has a role, `PATCH /v1/workspaces/{id}/roleAssignments/{assignmentId}`. | `fabric/role_add.json`, `fabric/role_add_409.json`, `fabric/role_update.json` |
| :255 | `fab acl ls <ws>` | Reads and prints the roles | `GET /v1/workspaces/{id}/roleAssignments`, printed one JSON line per role | `fabric/roles_list.json` |
| :278 | `fab acl rm <ws> -I <sp> -f` | Deletes the role | List, match `principal.id`, then `DELETE .../roleAssignments/{assignmentId}` | `fabric/roles_list.json`, `fabric/role_delete.json` |
| :279 | `az ad app delete` | Deletes the app | `DELETE /applications(appId='{appId}')` | `graph/no_content.json` |
| :282 | `az ad group delete` | Deletes the group | `DELETE /groups/{id}` | `graph/no_content.json` |
| :298 | `require_cmd("az", "fab")` | none | Removed | none |

### 2.4 `src/pharma_infra/databricks/federation.py`

The Unity Catalog objects already use the Databricks SDK. Only the connector and the workspace role change.

| Line | Call | Reads or writes | Replacement | Fixture |
|---|---|---|---|---|
| :91-102 | `az databricks access-connector show -o json`, parsed for `id` and `identity.principalId` | Reads the connector | `AzureDatabricksManagementClient.access_connectors.get`. The SDK model gives `id` and `identity.principal_id`. | `arm/access_connector_get.json` |
| :197, :332 | The same `show` as a probe | Reads whether the connector exists | `get`. `ResourceNotFoundError` means missing, and any other error raises. | `arm/access_connector_get_404.json` |
| :200-204 | `az databricks access-connector create --identity-type SystemAssigned --tags` | Writes the connector | `access_connectors.begin_create_or_update(...).result()` | `arm/access_connector_create_lro.json` |
| :209 | `fab acl set <ws> -I <principal> -R Contributor -f` | Writes the Contributor role | The role add from 2.3, with `principal.type: ServicePrincipal` | `fabric/role_add.json` |
| :279-290 | `show --query {id,principalId,location}`, where exit code 3 means not found (`AZ_NOT_FOUND`, :41) | Reads and prints | `get`, printed as the same three keys. `AZ_NOT_FOUND` goes, since `ResourceNotFoundError` replaces the exit code. | `arm/access_connector_get.json`, `arm/access_connector_get_404.json` |
| :292 | `fab acl ls <ws>` | Reads and prints the roles | The role list from 2.3 | `fabric/roles_list.json` |
| :334 | `fab_exists(ctx, ws)` | Reads whether the workspace exists | The workspace lookup from 2.2 | `fabric/workspaces_list.json` |
| :357 | `fab acl rm <ws> -I <principal> -f` | Deletes the role | The role delete from 2.3 | `fabric/role_delete.json` |
| :358 | `az databricks access-connector delete` | Deletes the connector | `access_connectors.begin_delete(...).result()` | `arm/access_connector_delete_lro.json` |
| :77 | Help text: `Run "az login" and "fab auth login" first` | none | Change E drops `"fab auth login"`. | none |
| :364 | `require_cmd("az", "fab")` | none | Removed | none |

`tests/pharma_infra/test_dbx_federation.py:117-118` fakes `fab get` for `verify_workspace_ids`. Change E's tests stub `verify_workspace_ids` directly, so change C does not edit E's test file.

### 2.5 `src/pharma_infra/fabric/smoke.py`

| Line | Call | Reads or writes | Replacement | Fixture |
|---|---|---|---|---|
| :129-130 | `fab ls <lh>/Tables`, `fab ls <lh>/Tables/dbo` | Reads and prints the table folders | `OneLake.list("Tables")` and `OneLake.list("Tables/dbo")` through `FileSystemClient.get_paths(recursive=False)` | `dfs/list_tables.json`, `dfs/list_tables_dbo.json` |
| :131, :135, :150 | `fab_exists` on `Tables/dbo/<t>` and `Tables/<t>` | Reads where the table landed | `OneLake.exists`, through `DataLakeDirectoryClient.exists()` | `dfs/head_found.json`, `dfs/head_404.json` |
| :30-34, :109-123 | The `fabric_loader` imports, `_NoTokens`, and `default_api_loader` with `UrllibHttpClient` and `AzureTokenSource` | none | Change F2a rewrites the imports and `default_api_loader` to build the loader from `ctx.azure()` with the A2 and F1 clients, and drops `_NoTokens`, so `smoke-load` works at every merge. F2a adds a test that builds the smoke loader over a replay transport. | none |
| :133 | `fab table schema <lh>/Tables/dbo/<t>` | Reads and prints the column schema. It is information only, with `check=False`. | Change G reads the columns with the OneLake Delta metadata API, `GET https://onelake.table.fabric.microsoft.com/delta/{workspace}/{item}/api/2.1/unity-catalog/tables/{item}.{schema}.{table}`, through an azure-core `PipelineClient` with the A1 credential and the `https://storage.azure.com/.default` scope. The read stays information only. On failure, G logs a warning that says the schema read failed, with the HTTP status or the error. It never prints an empty column list. See Q4. | `onelake_table/get_table.json` |
| :157-185 | `_smoke_load_fab`: `fab mkdir Files/smoke` :161, `fab cp` :162, `fab table load` :163-177 | Writes the smoke file and the table | Removed with `--method fab`. See Q3. | none |
| :200-202 | Dry-run lines built from `loader.file_url`, `load_url` and `refresh_url` | none | Change G logs labels that name the REST calls, as section 3 says. The URL helpers stay in `fabric_loader.py` until change C deletes them. | none |
| :223 | `require_cmd("fab")` | none | Removed | none |
| :396 | `--method api\|fab` | none | Removed. See Q3. | none |

`_smoke_load_api` already uses `OneLakeApiLoader`. Apart from the rows above, it changes only through section 2.7.

### 2.6 `src/pharma_infra/teardown.py` and `src/pharma_infra/fabric/load.py`

| Line | Call | Reads or writes | Replacement | Fixture |
|---|---|---|---|---|
| teardown :124 | `require_cmd("fab")` | none | Removed | none |
| teardown :147-148 | `fab_exists`, then `fab rm <lh>/Files/smoke -f` | Deletes the smoke files | `OneLake.exists`, then `OneLake.delete_directory("Files/smoke")` | `dfs/head_found.json`, `dfs/delete.json` |
| teardown :150-152 | `fab_exists`, then `fab rm` on `Tables/dbo/<t>` and `Tables/<t>` | Deletes the smoke table | `OneLake.delete_directory` on the table folder. Q5 covers whether the SQL endpoint needs a metadata refresh after it. | `dfs/delete.json` |
| teardown :190-202 | `_capacity_paused` through `az fabric capacity show --query state -o tsv` | Reads the capacity state. It returns False on any failure. | `capacity.state(ctx)` from change B. Not found returns `None`. Any other error raises. See Q6. | `arm/capacity_get_paused.json` |
| load :42 | `require_cmd("fab")` for `--method fab` | none | Removed with Q3, in change F2b | none |
| load :45 | Passes `--method <method>` to `pharma-load fabric` | none | Removed in change F2b, which removes the flag from `pharma-load`. Both go in one change so the command never passes a flag that no longer exists. | none |
| load :84 | `--method api\|fab` | none | Removed with Q3, in change F2b | none |

`teardown all` catches only `STEP_ERRORS` at teardown :87-94. An SDK error that escapes unwrapped would stop it, so every SDK error is wrapped in `InfraError` or `LoadError`. Change G adds a test that `teardown all` goes on to the next step after a wrapped SDK error.

teardown :183 also runs `rm -rf` through `ctx.run`. That is not `az` or `fab`, so it stays out of scope.

### 2.7 `src/pharma_load`

| Line | Call | Reads or writes | Replacement | Fixture |
|---|---|---|---|---|
| fabric_loader :76-84 | `CommandResult`, `CommandRunner` | none | Removed with Q3, in change F2b | none |
| fabric_loader :87-104 | `SubprocessRunner` | none | Removed with Q3, in change F2b | none |
| fabric_loader :107-151 | `FabCliLoader`: `fab cp` :121, `fab table load` :122-133 | Writes the staged file and the table | Removed with Q3, in change F2b | none |
| fabric_loader :157-195 | `HttpResponse`, `UrllibHttpClient` | Every HTTPS call | `OneLakeApiLoader` stops using them in change F2a. DFS calls use `azure-storage-file-datalake`, and Fabric REST calls use the A2 client. F2a rewrites every caller, so it deletes both classes in the same change. | none |
| fabric_loader :202-211 | `AzureTokenSource` | Reads tokens | The clients take the credential from change A1. F2a deletes the class, for the same reason. | none |
| fabric_loader :256-330 | `verify_target`, `_verify_metadata`: `GET /v1/workspaces/{id}` and `GET .../lakehouses/{id}` | Reads the target before any write | Same checks on the A2 client's typed `Workspace` and `Lakehouse` models | `fabric/workspace_get.json`, `fabric/lakehouse_get.json`, `fabric/lakehouse_get_wrong_name.json` |
| fabric_loader :345-365 | `upload`: DFS `PUT ?resource=file`, `PATCH ?action=append` in 8 MB chunks, `PATCH ?action=flush` | Writes the staged parquet file | `OneLake.upload`: `DataLakeServiceClient("https://onelake.dfs.fabric.microsoft.com").get_file_system_client(workspace_id).get_file_client(f"{lakehouse_id}/{path}").upload_data(data, overwrite=True)`. The library does the chunking. | `dfs/upload.json` |
| fabric_loader :367-386 | `load_table`: `POST .../schemas/{s}/tables/{t}/load?beta=True` | Writes the table | The same call through the A2 client | `fabric/load_table_202.json` |
| fabric_loader :388-405 | `_wait`: polls `Location` with `Retry-After` | Reads the operation status | The A2 client's operation poll. It keeps the timeout and the "Failed" error. | `fabric/operation_running.json`, `fabric/operation_succeeded.json`, `fabric/operation_failed.json` |
| fabric_loader :419-427 | `sql_endpoint_id`: `GET .../lakehouses/{id}` | Reads the SQL endpoint id | The A2 `Lakehouse` model | `fabric/lakehouse_get.json` |
| fabric_loader :429-457 | `refresh_metadata`: `POST sqlEndpoints/{id}/refreshMetadata`, then `GET <location>/result` | Writes a metadata sync and reads its result | The same calls through the A2 client. A "Failure" status still raises. Today :449-451 turn a `value` that is not a list into `[]`. After the change, a missing or malformed `value` raises `LoadError`. | `fabric/refresh_202.json`, `fabric/refresh_result.json`, `fabric/refresh_result_failure.json`, `fabric/refresh_result_malformed.json` |
| cli :85-98 | `default_clients.fabric_loader` picks `FabCliLoader` for `fab`, and builds `OneLakeApiLoader(UrllibHttpClient(), AzureTokenSource(), ...)` at :92-93 | none | Change F2a rewrites the `OneLakeApiLoader` construction, so `pharma-load fabric` works at every merge. It also rewrites the `fabric_api_env` fixture at `tests/pharma_load/test_cli.py:136-139`, which patches `cli.UrllibHttpClient` and `cli.AzureTokenSource`. Change F2b then drops the `FabCliLoader` branch, with Q3. | none |
| cli :143-151 | `--method api\|fab` | none | Removed with Q3, in change F2b | none |
| config | `FabCliSettings` | none | Removed with Q3, in change F2b | none |
| fabric_target :28-34 | `verify_fabric_sql_target` builds `OneLakeApiLoader` with `UrllibHttpClient()` and `AzureTokenSource()`, and catches `ClientAuthenticationError` | Reads the target | Change F2a builds the loader from the A1 credential and the A2 client. It also wraps the A2 client's error type in `LoadError`. | covered above |
| tests/pharma_load/test_load_verify.py :25-54, :331 | `method="fab"` and `platforms.fab_loader()` | none | Change F2b removes the fab cases. | none |

## 3. Shared design

**Credential and clients (change A1):** One module builds the credential. It carries an optional azure-core `transport` for the azure-core, mgmt and DFS clients, and an optional httpx transport for `msgraph-sdk`. Tests pass a replay transport for each. `Context` gets one lazy `azure()` hook, built by a `make_azure` factory, the same way `workspace()` and `account()` work today. Each feature module builds its own SDK client from that hook, so `context.py` changes only once. `make_ctx` in `tests/pharma_infra/conftest.py` gets an Azure seam in A1. By default it holds a fake credential and empty transports, so no test reaches the real credential and any unprepared Azure call fails.

**Graph from sync code (change D1):** `msgraph-sdk` is async. The wrapper runs one `asyncio.run` per action, with a fresh `GraphServiceClient` inside it, because a client shared across runs fails with "Event loop is closed". It uses an async credential from `azure.identity.aio`, since a sync credential inside kiota's auth is blocking I/O in a coroutine. Every list follows `@odata.nextLink`, so a check such as "am I an owner" sees every page. D1 adds a test with an empty `httpx.MockTransport` that proves a Graph dry run makes no calls.

**Fabric REST client (change A2):** One `azure-core` `PipelineClient` for `https://api.fabric.microsoft.com/v1`, with `BearerTokenCredentialPolicy` and `RetryPolicy`. It follows `continuationToken` paging and polls 202 responses through `Location` and `Retry-After`. Errors raise `FabricApiError` with the Fabric `errorCode`, and a 404 becomes "not found". Responses enter as Pydantic models: `Workspace`, `Lakehouse`, `Capacity`, `RoleAssignment` and `Operation`. Name lookups return `None` on zero matches and raise on two or more.

**Where the shared modules live:** `pharma_infra` already imports `pharma_load`, and `pharma_load` never imports `pharma_infra`. So the credential, the Fabric client and the OneLake client go in `pharma_load`. The proposed files are `pharma_load/azure_auth.py`, `pharma_load/fabric_api.py` and `pharma_load/onelake.py`. See Q7.

**Dry runs:** Every new read goes through `ctx.read(label, call, placeholder)`. Every new write goes through `ctx.change(label, call)`. Labels name the REST call, such as `POST /v1/workspaces/{id}/lakehouses`. Each change keeps or adds a test where a replay transport with no recorded responses fails on any request, so a dry run that calls out fails the test.

**Failed reads:** Only an existence check may turn "not found" into `False` or `None`. "Not found" means `ResourceNotFoundError`, a Graph 404, a Fabric 404, or an empty filter result. Every other error raises `InfraError` or `LoadError`. Each change adds a test for a 403 and a 500 on its reads. SDK errors such as `HttpResponseError`, `ClientAuthenticationError` and Graph's `APIError` are always wrapped in `InfraError` or `LoadError`, so `teardown all` can catch them and go on.

**Each `begin_*` call and its `.result()` sit inside the `ctx.change` lambda.** Then a dry run starts no long-running operation.

## 4. Fixtures

A recorded fixture needs a live call, and live calls need the user. So the fixtures come in two passes.

1. **Offline pass, in each change:** Each fixture starts from the response example on the Microsoft Learn REST page for that call. It is marked `"source": "docs"`, and ids are replaced with fixed fake GUIDs.
2. **Live pass, in step L:** A recording transport runs each read once against the live targets. The recordings replace the docs fixtures. Then `"source"` becomes `"recorded"`. Before a recording is saved, these values are swapped for fixed fakes:
   - ids, tenant ids and object ids, with the same fake GUIDs the docs fixtures use;
   - user names, display names, user principal names and emails, in `me`, the owner lists and the capacity admins;
   - any `secretText` and `hint` fields.

   `add_password.json` is never recorded, because addPassword is a write. It stays a docs fixture with fake `secretText` and `hint` values.

`azure-core` clients, the mgmt clients and `azure-storage-file-datalake` all take a `transport=` argument, so one replay transport serves them all. `msgraph-sdk` runs on `httpx`, so its fixtures replay through `httpx.MockTransport` from the same JSON files.

## 5. Changes

No two changes touch the same file at the same time. Where two changes share a file, the order below runs them one after the other, and each later change rebases on the earlier merge. `fabric_loader.py` goes F2a, then F2b, then C. `test_fabric_loader.py` goes F2a, then F2b. `src/pharma_load/cli.py` and `tests/pharma_load/test_cli.py` go F2a, then F2b. `tests/pharma_load/conftest.py` goes F2a, then F2b. `smoke.py` and `test_fabric_smoke.py` go F2a, then G. `tests/pharma_infra/conftest.py` goes A1, then C. Sizes are estimates of changed lines, tests included.

| Change | Files | Depends on | Size |
|---|---|---|---|
| T0. Split `test_fabric.py` | Move `tests/pharma_infra/test_fabric.py` into `test_fabric_capacity.py`, `test_fabric_workspace.py`, `test_fabric_smoke.py` and `test_fabric_load.py`. The three CLI tests go with the command they run. A pure move with no behavior change. Re-key the `test_fabric.py` Ruff ignores in `pyproject.toml`. | none | about 490, all moved. Merged as 0e44266. |
| A1. Credential, replay transport and dependencies | `src/pharma_infra/core/context.py`, new `src/pharma_load/azure_auth.py`, new `tests/azure_replay.py`, new `tests/pharma_load/test_azure_auth.py`, the `make_ctx` seam in `tests/pharma_infra/conftest.py`, and `pyproject.toml` `[project]` plus `uv.lock`. A1 adds `azure-core`, `azure-mgmt-fabric`, `azure-mgmt-databricks`, `msgraph-sdk` and `azure-storage-file-datalake` in one step, after a fresh PyPI version check. | T0 | about 350, not counting `uv.lock` |
| A2. Fabric REST client | new `src/pharma_load/fabric_api.py`, new `tests/pharma_load/test_fabric_api.py`, new `tests/fixtures/azure/fabric/*` | A1 | about 450. It can split into the transport part and the item operations part, as two files, if review asks. |
| B. Capacity | `src/pharma_infra/fabric/capacity.py`, `tests/pharma_infra/test_fabric_capacity.py`, `tests/fixtures/azure/arm/capacity_*` | A1, T0, Q1 | about 300 |
| D1. Entra wrapper | new `src/pharma_infra/fabric/entra.py`, a sync wrapper over `msgraph-sdk` as section 3 says. New `tests/pharma_infra/test_entra.py`, new `tests/fixtures/azure/graph/*` | A1 | about 350 |
| D2. Principals | `src/pharma_infra/fabric/principals.py`, `tests/pharma_infra/test_principals.py`. It drops the `workspace_path` import and the `"fab auth login"` help text. | A2, D1 | about 450. Splitting it is sem4's choice. |
| E. Federation | `src/pharma_infra/databricks/federation.py`, `tests/pharma_infra/test_dbx_federation.py`, `tests/fixtures/azure/arm/access_connector_*`. Its tests stub `verify_workspace_ids` directly. E ran as two commits. E2a added the typed access connector calls and the ARM fixtures, and merged as 57ccecf. E2b moved `federation.py` onto them, and merged as 7c7c29b. The `"fab auth login"` help text at `federation.py:81` stays until C1, because create and delete still call `fab get` through `verify_workspace_id(s)`. | A2 | about 320 |
| F1. OneLake client | new `src/pharma_load/onelake.py`, new `tests/pharma_load/test_onelake.py`, new `tests/fixtures/azure/dfs/*` | A1 | about 250 |
| F2a. Loader switch | `src/pharma_load/fabric_loader.py`, `fabric_target.py`, the loader construction in `src/pharma_load/cli.py:85-98`, the imports and `default_api_loader` and `_NoTokens` at `src/pharma_infra/fabric/smoke.py:30-34` and `:109-123`, `tests/pharma_load/_fabric_fakes.py`, `conftest.py`, `test_fabric_loader.py`, the `fabric_api_env` fixture at `test_cli.py:136-139`, and one new test in `tests/pharma_infra/test_fabric_smoke.py` that builds the smoke loader over a replay transport. F2a rewrites every caller of the old constructor, so no command breaks between waves. `OneLakeApiLoader` moves to the A2 and F1 clients, and `refresh_metadata` raises on a bad `value`. F2a deletes `HttpResponse`, `UrllibHttpClient` and `AzureTokenSource`. The URL helpers stay until C. | A2, F1 | about 420 |
| F2b. CLI and `--method` removal | `src/pharma_load/fabric_loader.py`, `cli.py`, `config.py`, `src/pharma_infra/fabric/load.py`, `tests/pharma_load/test_fabric_loader.py`, `test_cli.py`, `test_load_verify.py`, `conftest.py`, `tests/pharma_infra/test_fabric_load.py`. `tests/pharma_load/conftest.py` imports `FabCliLoader` at :32 and defines `fab_loader()` at :248-262. It removes `FabCliLoader`, `SubprocessRunner`, `CommandRunner`, `CommandResult`, `FabCliSettings` and `--method` in both commands. | F2a, Q3 | about 300. Most of it is deletion. |
| G. Smoke and teardown | `src/pharma_infra/fabric/smoke.py`, `teardown.py`, `tests/pharma_infra/test_fabric_smoke.py`, `test_teardown.py`, new `src/pharma_load/onelake_table.py`, new `tests/pharma_load/test_onelake_table.py`, new `tests/fixtures/azure/onelake_table/*`. It picks up `smoke.py` only after F2a merges. It reads the table schema through the OneLake get-table call, with a Pydantic model for the response, as Q4 decides. When it drops the dry-run lines at `smoke.py:187-189`, it also drops `file_url`, `load_url` and `refresh_url` from the fake loader at `test_fabric_smoke.py:74-86`, so C's deletion leaves no dead fake methods. G1, G2a and G2b merged as 33ec307. G2c, a `teardown all` target preflight, merged as ab93c31. G2d and the low-fix commit are on hold until the main results are done, by the user's choice. | B, F1, F2a, F2b, Q3, Q4, Q6 | about 400 |
| C1. Workspace calls on REST | `src/pharma_infra/fabric/workspace.py`, `tests/pharma_infra/test_fabric_workspace.py`, new `tests/fixtures/azure/fabric/*`, and `src/pharma_load/fabric_items.py` with its test only if a call is missing. Workspace create, show and delete, `_ids` and `verify_workspace_id(s)` move to Fabric REST through `FabricItems`. `require_cmd("fab")` goes, and the help text at `workspace.py:28` says `az login`. A test fails on any `fab` call from create, show or delete. C1 keeps `fab_exists`, `workspace_path` and `lakehouse_path`, because G and D2 still import them. Once `verify_workspace_ids` is on REST, the `az login` help text at `federation.py:81` is correct, so C1 leaves `federation.py` untouched if nothing else there needs `fab`. C1a to C1h and a cross-test merged as 94acde3, straight after G2c. | A2, E | about 300 |
| C2. Workspace, last | `src/pharma_infra/fabric/workspace.py`, `src/pharma_infra/teardown.py`, `src/pharma_load/fabric_loader.py`, `tests/pharma_infra/test_fabric_workspace.py`, `tests/pharma_infra/conftest.py`, `tests/pharma_infra/test_context.py`. It removes `fab_exists`, `_fab_get` and the path helpers, and the stub `az` and `fab` files on PATH in `make_ctx`. It deletes the URL helpers `file_url`, `load_url`, `refresh_url` and `lakehouse_url` from `fabric_loader.py`, after G stops calling them in the dry-run labels. It fixes the `require_cmd("az", "fab")` test at `test_context.py:92-116`. A guard test fails if any module under `src/` still names `fab`. A shared workspace-id helper for `principals.py` and `federation.py` may land here. If it does, C2 also touches `src/pharma_infra/fabric/principals.py`, `src/pharma_infra/databricks/federation.py`, `tests/pharma_infra/test_principals.py` and `tests/pharma_infra/test_dbx_federation.py`. C2 folds the minimal workspace check that G2c added to `teardown.py` into the shared workspace-id helper. It also takes two items from the C1 review: the `fab_exists` regex, and the Lakehouse name in the `_delete` confirm text. In messages this change is "Azure C2", so it is not confused with package A's C2. | C1, D2, G | about 300 |
| H. Docs | `infra/README.md`, `docs/runbooks/fabric-commands.md`, `fabric-test.md`, `teardown.md`, `fabric-databricks.md`, `setup-databricks.md`, `docs/pipeline.md`, `docs/walkthrough.md` | C | about 150 |

**Why C goes last:** C runs as C1 and C2. C1 moves the workspace calls to REST and deletes nothing that another change imports. C2 does the deletions below. `fab_exists` and the path helpers are imported by federation, smoke, teardown and principals. Principals imports `workspace_path` at :28. Each caller drops them in its own change. Then C can delete them without touching another change's files. In the same way, `smoke.py` calls the loader's URL helpers for its dry-run lines until G, so C deletes them from `fabric_loader.py` after G. Until C lands, `workspace.verify_workspace_id(s)` keeps its signature, and E calls it unchanged.

**Order:**

1. Wave 1: T0, then A1. T0 is merged. A1 adds the dependencies on top of it.
2. Wave 2, in parallel: A2, B, D1 and F1.
3. Wave 3, in parallel: D2, E and F2a. F2b follows F2a.
4. Wave 4: G.
5. Wave 5: C, then H.

**Rebase note:** sem2's tests-strict change is merged as 030937b. It edits `tests/pharma_load/test_cli.py`, `test_load_verify.py` and `_fixture_data.py`, and it turns on mypy for tests. F2a and F2b start from an integration head that has it. `tests.pharma_infra.*` stays under `ignore_errors` for now, so new test files there are not type-checked yet.

**Proposed owners:** sem3 takes the Fabric REST and OneLake line: A1, A2, F1, F2, G and C. sem4 takes the ARM and Entra line: T0, B, D1, D2 and E. H goes to whoever owns the runbooks.

**Done check:** After C, `grep -rn '"az"\|"fab"' src/pharma_infra src/pharma_load` finds nothing, `grep -rn "fab auth login" src/` finds nothing, and no test fake answers an `az` or `fab` command.

## 6. Step L: live checks, which need the user

These steps make live calls, so each one needs the user's approval through sem1. None of them writes. The Fabric capacity stays suspended between sessions. So the steps are in two groups.

**With the capacity suspended:**

1. Record the read fixtures from section 4: capacity get, access connector get, Graph me, organization, applications, servicePrincipals, groups and owners, Fabric workspaces, capacities and roleAssignments. Apply the scrub list in section 4 before saving.
2. Run the read-only commands: `pharma-infra fabric capacity show`, `fabric principals show` and `databricks federation show`.
3. Run `--dry-run` for every create and delete: capacity, workspace, principals, federation and `teardown smoke`. Check that each prints REST labels and makes no calls.

**With the capacity active, which bills about $0.36 per hour:**

4. Record the Fabric lakehouses list. The Microsoft Learn pages for List Lakehouses and for pausing a capacity do not say whether item lists work on a paused capacity, so this recording waits for an active one.
5. Run `pharma-infra fabric workspace show`, which reads the SQL endpoint, and `pharma-load verify --platform fabric`, which runs `verify_fabric_sql_target` and its `verify_target` reads before it runs read-only queries. `pharma-load` has no dry-run flag, and this plan does not add one.
6. Record the DFS list and exists fixtures on the Lakehouse.
7. Record the OneLake get-table response for the smoke table, `GET https://onelake.table.fabric.microsoft.com/delta/{workspace}/{item}/api/2.1/unity-catalog/tables/{item}.{schema}.{table}`. Apply the same scrub list. It is the only recording on `onelake.table.fabric.microsoft.com`, so check two things at the same time: whether the Delta metadata API is preview or GA, and whether a tenant setting must be on for it. Until then, `onelake_table/get_table.json` is a docs fixture.

A real load, a smoke load or a teardown is not part of this step. Those stay separate user decisions.

## 7. Questions for sem1

**Q1. Capacity library:** `azure-mgmt-fabric` 1.0.0 is GA and made by Microsoft, but it is not pre-approved. The other way is ARM REST through `azure-mgmt-core`'s `ARMPipelineClient`. `azure-mgmt-core` comes in through `azure-mgmt-databricks`, but our code would then import it directly. I recommend `azure-mgmt-fabric`. It needs the user's approval.

**Q2. `azure-core` as a direct dependency:** The Fabric client imports `azure.core`. It is already locked through `azure-identity`, but it is not on the approved list. I recommend declaring it. It needs the user's approval, or sem1's ruling that a locked transitive dependency counts as present.

**Q3. Remove `--method fab`:** The completion check rules out any module that runs `fab`, and no SDK does what `fab cp` and `fab table load` do. The fab method also always fails on schema-enabled Lakehouses, per fabric-cli issue #279. I recommend removing `--method` from `pharma-load`, `pharma-infra fabric load` and `fabric smoke-load`, along with `FabCliLoader` and `FabCliSettings`. This changes the CLI, so it needs your decision.

**Q4. `fab table schema` in the smoke check:** When this question was written, no known REST call returned a Lakehouse table's columns. The check before G found one. See the Q4 decision in section 8. One option is to drop the line. `smoke-tsql` reads the table right after, so the schema print is information only. The other option is to read `metaData.schemaString` from the table's first `_delta_log` commit through `azure-storage-file-datalake` and print the columns. The Q4 decision in section 8 replaces the earlier recommendation to drop it.

**Q5. Removing the smoke table:** `fab rm` on a table folder deletes the delta folder. Deleting through `azure-storage-file-datalake` does the same. The SQL endpoint may show the table until its metadata syncs. Should teardown call `refreshMetadata` after the delete? I recommend yes, since the A2 client already has the call.

**Q6. `_capacity_paused` must raise:** Today a failed read returns False, so teardown skips the resume step without a word. After the change, only "not found" returns False, and any other error stops `teardown all` before it deletes anything. That changes teardown behavior, so it needs your decision. I recommend raising.

**Q7. Home for the shared clients:** I propose `pharma_load` because of the import direction. The other way is a new package such as `pharma_azure`. That needs a packaging entry in `pyproject.toml`, which is under sem2's `[tool.*]` sections.

**Q8. Output formats of `show`:** `fab acl ls` prints a text table today. After the change, `show` prints one JSON line per role assignment. Capacity and connector `show` keep their keys. Nothing in the repo parses these outputs. Is the format change acceptable?

## 8. Decisions

These were recorded on 2026-11-24. The user's decisions came through sem1.

- **Q1:** The user approved adding `azure-mgmt-fabric`. Change B uses it for the capacity.
- **Q2:** The user approved declaring `azure-core` as a direct dependency. Change A2 declares it.
- **Q3:** The user approved removing `--method fab` and `FabCliLoader`. Changes F2 and G remove them.
- **Q4:** sem1 first decided to drop the `fab table schema` print. After the check before G, sem1 decided that G keeps it. G reads the columns through `GET https://onelake.table.fabric.microsoft.com/delta/{workspace}/{item}/api/2.1/unity-catalog/tables/{item}.{schema}.{table}`. The response follows the Unity Catalog standard, and `columns[]` gives each column's name, type_name, nullable and position. The list call returns `columns: null`, so G needs the get-table call. The API takes the same token audience as the OneLake DFS endpoints, so it needs no new dependency. Sources: Microsoft Learn, "Delta table API samples" (learn.microsoft.com/fabric/onelake/table-apis/delta-table-apis-get-started) and "Overview of OneLake table APIs" (learn.microsoft.com/fabric/onelake/table-apis/table-apis-overview). The read is information only, and nothing downstream uses the value. On failure, G logs a warning that says the schema read failed, with the HTTP status or the error, and the smoke load goes on. G never prints an empty column list, because that would look like a table with no columns.
- **Q5:** sem1 decided that teardown calls `refreshMetadata` after it deletes the smoke table. The call goes through `ctx.change`, so a dry run shows it.
- **Q6:** sem1 decided that `_capacity_paused` raises. Only "not found" returns False.
- **Q7:** sem1 decided that the shared clients go in `pharma_load`, with no new package.
- **Q8:** sem1 accepted JSON lines for the role list.

**Owners:** sem3 takes A1, A2, F1, F2, G and C, then H after C. sem4 takes T0, B, D1, D2 and E. fab2 reviews this track, and fab1 is the backup.

**Timing:** The work starts now, in parallel with the pilot work. Wave 1 is T0 for sem4 and A1 for sem3. A2 and F1 start once A1 is approved.

### Revision after fab2's review

fab2 reviewed 38e2054 on 2026-11-24, and sem1 decided the fixes. Sections 1 to 6 now include them.

1. **Rows:** The plan adds the missing rows for smoke.py :109-123 and :200-202, load.py :45 and fabric_loader.py :76-84. The fabric_target row is now a real change. The `"fab auth login"` help text is fixed in C, D2 and E.
2. **Dependencies:** A1 adds all five dependencies after T0, and owns `pyproject.toml` `[project]` and `uv.lock` in wave 1. B no longer edits them.
3. **Unlisted files:** A1 owns the `make_ctx` Azure seam, which C edits only after A1 merges. F2b lists `test_load_verify.py`. D2 drops the `workspace_path` import. C owns `test_context.py:92-116`.
4. **The F2 to G gap:** F2a keeps the URL helpers, which C deletes, so `fabric_loader.py` is on C's list. F2a deletes `AzureTokenSource`, `UrllibHttpClient` and `HttpResponse` itself. See the decision below.
5. **Graph app id:** D2 uses `/applications(appId='{appId}')`, through `applications_with_app_id`. `_find_app` stays.
6. **Step L:** It has no writes. `add_password.json` stays a docs fixture. The scrub list covers user names, emails and `hint`. The lakehouses list recording moves to the active group. The read command is `pharma-load verify --platform fabric`.
7. **Failed reads:** The workspace lookup uses GET by FABRIC_WORKSPACE_ID when it is set. Workspace create raises when the capacity is missing. D1 follows `@odata.nextLink`. `refresh_metadata` raises on a bad `value`. SDK errors are wrapped, with a `teardown all` test in G.
8. **D1 async:** D1 runs one `asyncio.run` per action with a fresh client, uses an `azure.identity.aio` credential, and adds an empty `httpx.MockTransport` test.
9. **Sizes:** F2 splits into F2a and F2b. G no longer changes `fabric/load.py`, which moves to F2b with the `pharma-load` flag. A2 stays one change unless review asks for a split. Splitting D2 is sem4's choice.
10. **Q4:** Before G, sem3 checks whether the OneLake table API at `onelake.table.fabric.microsoft.com` returns table schemas. If it does and needs no new dependency, G keeps the schema print. Otherwise it stays dropped. The check found that it does, so G keeps the print. See the Q4 decision.

**Decided after the revision:** `smoke.py:119-123` builds `OneLakeApiLoader(UrllibHttpClient(), tokens, ...)`, so F2a's new constructor would break `smoke-load` until G. sem1 decided that F2a also rewrites `default_api_loader` and `_NoTokens` in `smoke.py`, with a test over a replay transport. `smoke.py` belongs to F2a until F2a merges, and then to G. Keeping the old constructor alive until C was rejected, because it is extra code to review twice.

**Decided after fab2's second review:** fab2 found the same break in `pharma_load/cli.py:92-93`. sem1 extended the decision, and these are the approved fixes:

1. F2a rewrites every caller of the old loader constructor: `cli.py`'s loader construction and the `test_cli.py:136-139` fixture, `smoke.py:30-34` and `:109-123`, and `fabric_target.py`.
2. F2a deletes `HttpResponse`, `UrllibHttpClient` and `AzureTokenSource`, so the loader never runs two code paths. C deletes only the URL helpers.
3. `cli.py` and `test_cli.py` go F2a, then F2b. `smoke.py` goes F2a, then G. Each later change rebases on the earlier merge.
4. F2a at about 420 lines is accepted, because splitting off the caller rewrites would break the commands again.
5. `tests/pharma_load/conftest.py` is on F2b's list. C does not touch `test_fabric_loader.py`, because no test there calls the URL helpers, so the order note drops C for that file.
