#!/usr/bin/env bash
# Grant each role group read access to pharma_demo, the parts of pharma_semantic
# arm D needs (see sql/grants_pharma.sql) and, once it exists, the supply_demo
# foreign catalog. Also grant CAN_USE on the warehouse.
# Grants are idempotent, so the script can run again after federation.sh and after
# pharma-dbx deploy, which creates the pharma_semantic tables the Genie space reads.
# Cost: runs a few statements on the warehouse, which starts it if stopped.
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/common.sh"

usage() {
  cat <<'EOF'
Usage: infra/databricks/grants.sh [--dry-run] [--yes]

Needs: DATABRICKS_CONFIG_PROFILE (or DATABRICKS_HOST with auth) for a catalog owner or metastore admin
       DATABRICKS_WAREHOUSE_ID
Run after catalogs_warehouse.sh and principals.sh. Run again after federation.sh
and after pharma-dbx deploy.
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

# Tables outside pharma_semantic.metrics that the Genie space lists. Genie reads
# them as the user, so each needs a table grant once deploy has created it.
GENIE_SPACE_FILE="$REPO_DIR/semantic/databricks/genie/serialized_space.json"
layer_tables=()
while IFS= read -r table; do
  if probe databricks tables get "$table"; then
    layer_tables+=("$table")
  else
    log "Table $table not found yet. Skipping its grant. Re-run after pharma-dbx deploy."
  fi
done < <(jq -r '.data_sources.tables[].identifier
  | select(startswith("pharma_semantic.") and (startswith("pharma_semantic.metrics.") | not))' \
  "$GENIE_SPACE_FILE")

acl='[]'
for role in $PHARMA_ROLES; do
  export ROLE="$role"
  dbx_sql_file "$INFRA_DIR/databricks/sql/grants_pharma.sql"
  for LAYER_TABLE in ${layer_tables[@]+"${layer_tables[@]}"}; do
    export LAYER_TABLE
    dbx_sql_file "$INFRA_DIR/databricks/sql/grants_layer_table.sql"
  done
  if ((has_supply)); then
    dbx_sql_file "$INFRA_DIR/databricks/sql/grants_supply_demo.sql"
  fi
  acl="$(jq -c --arg g "$role" '. + [{group_name: $g, permission_level: "CAN_USE"}]' <<<"$acl")"
done

run databricks permissions update warehouses "$DATABRICKS_WAREHOUSE_ID" --json "{\"access_control_list\":$acl}"
