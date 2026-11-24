#!/usr/bin/env bash
# Grant each role group read access to pharma_demo, pharma_semantic and, once it
# exists, the supply_demo foreign catalog. Also grant CAN_USE on the warehouse.
# Grants are idempotent, so the script can run again after federation.sh.
# Cost: runs a few statements on the warehouse, which starts it if stopped.
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/common.sh"

usage() {
  cat <<'EOF'
Usage: infra/databricks/grants.sh [--dry-run] [--yes]

Needs: DATABRICKS_CONFIG_PROFILE (or DATABRICKS_HOST with auth) for a catalog owner or metastore admin
       DATABRICKS_WAREHOUSE_ID
Run after catalogs_warehouse.sh and principals.sh. Run again after federation.sh.
EOF
}

parse_common_flags "$@"
load_env
require_cmd databricks jq perl
require_env DATABRICKS_WAREHOUSE_ID

confirm "Run the UC grants on warehouse $DATABRICKS_WAREHOUSE_ID? This starts the warehouse if it is stopped."

has_supply=0
if probe databricks catalogs get "$SUPPLY_FOREIGN_CATALOG"; then
  has_supply=1
else
  log "Catalog $SUPPLY_FOREIGN_CATALOG not found yet. Skipping its grants. Re-run after federation.sh."
fi

acl='[]'
for role in $PHARMA_ROLES; do
  export ROLE="$role"
  dbx_sql_file "$INFRA_DIR/databricks/sql/grants_pharma.sql"
  if ((has_supply)); then
    dbx_sql_file "$INFRA_DIR/databricks/sql/grants_supply_demo.sql"
  fi
  acl="$(jq -c --arg g "$role" '. + [{group_name: $g, permission_level: "CAN_USE"}]' <<<"$acl")"
done

run databricks permissions update warehouses "$DATABRICKS_WAREHOUSE_ID" --json "{\"access_control_list\":$acl}"
