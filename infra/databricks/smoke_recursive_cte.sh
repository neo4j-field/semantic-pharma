#!/usr/bin/env bash
# Smoke test: a recursive CTE runs on the chosen Databricks SQL warehouse (Open 4).
# If it fails, the error and the warehouse version are recorded as the limit.
# Cost: one short query on the warehouse, which starts it if stopped.
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/common.sh"

usage() {
  cat <<'EOF'
Usage: infra/databricks/smoke_recursive_cte.sh [--dry-run] [--yes]

Needs: DATABRICKS_CONFIG_PROFILE DATABRICKS_WAREHOUSE_ID
EOF
}

parse_common_flags "$@"
load_env
require_cmd databricks jq perl
require_env DATABRICKS_WAREHOUSE_ID

start_log "databricks_smoke_recursive_cte"
confirm "Run the recursive CTE smoke test on warehouse $DATABRICKS_WAREHOUSE_ID? It starts the warehouse if stopped."

if ((!DRY_RUN)); then
  run databricks warehouses get "$DATABRICKS_WAREHOUSE_ID" -o json |
    jq -c '{name, cluster_size, warehouse_type, enable_serverless_compute, channel, state}' || true
fi
version="$(dbx_sql_value "SELECT current_version().dbsql_version")" || version="unknown"
result INFO "Warehouse DBSQL version: $version"

stmt="$(render_sql "$INFRA_DIR/databricks/sql/smoke_recursive_cte.sql" | split_sql | tr -d '\0')"
if resp="$(dbx_sql "$stmt")"; then
  rows="$(jq -c '.result.data_array' <<<"$resp")"
  log "Rows: $rows"
  if ((DRY_RUN)); then
    exit 0
  fi
  got="$(jq -r '[.result.data_array[][1]] | join(",")' <<<"$resp")"
  if [[ "$got" == "BULK-01,API-01,RM-221" ]]; then
    result PASS "Recursive CTE with MAX RECURSION LEVEL and validity dates returns the expected 3 rows"
  else
    result FAIL "Recursive CTE ran but returned $got, expected BULK-01,API-01,RM-221"
    exit 1
  fi
else
  message="$(jq -r '.status.error.message // .' <<<"$resp")"
  result FAIL "Recursive CTE is not supported on this warehouse. Limit recorded: $message"
  log "Open 4 fallback: the supply exposure trace needs fixed-depth self-joins or the knowledge-layer tool."
  exit 1
fi
