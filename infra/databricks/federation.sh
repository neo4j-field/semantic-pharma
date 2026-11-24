#!/usr/bin/env bash
# OneLake catalog federation (Open 2). Creates, in order:
#   1. An Azure Databricks Access Connector with a system-assigned identity (az).
#   2. A Contributor role for that identity on the Fabric workspace (fab acl set).
#   3. A UC storage credential that uses the connector (databricks CLI).
#   4. A UC connection of TYPE onelake (SQL file, run on the warehouse).
#   5. The read-only foreign catalog supply_demo (SQL file, run on the warehouse).
# Treat OneLake federation as preview until the release notes say otherwise.
# The az "databricks access-connector" commands may print a preview notice.
# Prerequisites done by hand first: the Fabric tenant and workspace settings in infra/README.md.
# Cost: the connector and the UC objects are free. Queries on supply_demo run on the
# SQL warehouse and also draw Fabric capacity for the OneLake reads.
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/common.sh"

usage() {
  cat <<'EOF'
Usage: infra/databricks/federation.sh create|show|delete [--dry-run] [--yes]

Needs: AZURE_SUBSCRIPTION_ID AZURE_RESOURCE_GROUP AZURE_LOCATION
       AZURE_ACCESS_CONNECTOR_NAME (default pharma-onelake-connector)
       FABRIC_WORKSPACE_NAME FABRIC_WORKSPACE_ID FABRIC_LAKEHOUSE_ID
       DATABRICKS_CONFIG_PROFILE (metastore admin, or CREATE CONNECTION, CREATE STORAGE CREDENTIAL, CREATE CATALOG)
       DATABRICKS_WAREHOUSE_ID
       DATABRICKS_ONELAKE_CREDENTIAL (default onelake_supply_cred)
       DATABRICKS_ONELAKE_CONNECTION (default onelake_supply_demo)
EOF
}

parse_common_flags "$@"
load_env
action="${ARGS[0]:-}"
[[ -n "$action" ]] || {
  usage
  exit 2
}

require_cmd az fab databricks jq perl
require_env AZURE_SUBSCRIPTION_ID AZURE_RESOURCE_GROUP FABRIC_WORKSPACE_NAME
default_env AZURE_ACCESS_CONNECTOR_NAME pharma-onelake-connector
default_env FABRIC_LAKEHOUSE_NAME SUPPLY_DEMO
default_env DATABRICKS_ONELAKE_CREDENTIAL onelake_supply_cred
default_env DATABRICKS_ONELAKE_CONNECTION onelake_supply_demo
connector=(--name "$AZURE_ACCESS_CONNECTOR_NAME" --resource-group "$AZURE_RESOURCE_GROUP" --subscription "$AZURE_SUBSCRIPTION_ID")
ws="$(fabric_ws_path)"

connector_json() {
  capture '{"id":"<access-connector-resource-id>","identity":{"principalId":"<connector-principal-id>"}}' \
    az databricks access-connector show "${connector[@]}" -o json
}

case "$action" in
  create)
    require_env AZURE_LOCATION FABRIC_WORKSPACE_ID FABRIC_LAKEHOUSE_ID DATABRICKS_WAREHOUSE_ID
    confirm "Create the access connector, storage credential, OneLake connection and foreign catalog $SUPPLY_FOREIGN_CATALOG? They are free. Queries on them cost warehouse and Fabric capacity time."

    # 1. Access connector
    if probe az databricks access-connector show "${connector[@]}"; then
      log "Access connector $AZURE_ACCESS_CONNECTOR_NAME already exists."
    else
      run az databricks access-connector create "${connector[@]}" \
        --location "$AZURE_LOCATION" --identity-type SystemAssigned --tags project=semantic-pharma
    fi
    cj="$(connector_json)"
    connector_id="$(jq -r '.id' <<<"$cj")"
    principal_id="$(jq -r '.identity.principalId' <<<"$cj")"
    log "Connector identity principal id: $principal_id"

    # 2. Fabric workspace role. Setting the same role twice is harmless.
    run fab acl set "$ws" -I "$principal_id" -R Contributor -f

    # 3. Storage credential
    if probe databricks storage-credentials get "$DATABRICKS_ONELAKE_CREDENTIAL"; then
      log "Storage credential $DATABRICKS_ONELAKE_CREDENTIAL already exists."
    else
      # CLI 1.27 rejects a positional name together with --json, so the name goes in the body.
      run databricks storage-credentials create --json "$(jq -cn \
        --arg name "$DATABRICKS_ONELAKE_CREDENTIAL" \
        --arg comment "Access connector for OneLake federation to $FABRIC_LAKEHOUSE_NAME" \
        --arg id "$connector_id" \
        '{name: $name, comment: $comment, azure_managed_identity: {access_connector_id: $id}}')"
    fi

    # 4. Connection. CREATE CONNECTION has no IF NOT EXISTS in the OneLake doc, so check first.
    if probe databricks connections get "$DATABRICKS_ONELAKE_CONNECTION"; then
      log "Connection $DATABRICKS_ONELAKE_CONNECTION already exists."
    else
      dbx_sql_file "$INFRA_DIR/databricks/sql/federation_connection.sql"
    fi

    # 5. Foreign catalog (IF NOT EXISTS)
    dbx_sql_file "$INFRA_DIR/databricks/sql/federation_catalog.sql"
    log "Next: infra/databricks/grants.sh, then uv run pharma-infra databricks smoke-federation"
    ;;
  show)
    run az databricks access-connector show "${connector[@]}" --query "{id:id, principalId:identity.principalId, location:location}" -o json
    run fab acl get "$ws" || true
    run databricks storage-credentials get "$DATABRICKS_ONELAKE_CREDENTIAL" -o json
    run databricks connections get "$DATABRICKS_ONELAKE_CONNECTION" -o json
    run databricks catalogs get "$SUPPLY_FOREIGN_CATALOG" -o json
    ;;
  delete)
    confirm "Delete foreign catalog $SUPPLY_FOREIGN_CATALOG, connection, storage credential, the Fabric role and the access connector?"
    if probe databricks catalogs get "$SUPPLY_FOREIGN_CATALOG" || ((DRY_RUN)); then
      run databricks catalogs delete "$SUPPLY_FOREIGN_CATALOG" --force
    fi
    if probe databricks connections get "$DATABRICKS_ONELAKE_CONNECTION" || ((DRY_RUN)); then
      run databricks connections delete "$DATABRICKS_ONELAKE_CONNECTION"
    fi
    if probe databricks storage-credentials get "$DATABRICKS_ONELAKE_CREDENTIAL" || ((DRY_RUN)); then
      run databricks storage-credentials delete "$DATABRICKS_ONELAKE_CREDENTIAL" --force
    fi
    if probe az databricks access-connector show "${connector[@]}" || ((DRY_RUN)); then
      principal_id="$(connector_json | jq -r '.identity.principalId')"
      if fab_exists "$ws" || ((DRY_RUN)); then
        run fab acl rm "$ws" -I "$principal_id" -f
      fi
      run az databricks access-connector delete "${connector[@]}"
    fi
    ;;
  *)
    usage
    exit 2
    ;;
esac
