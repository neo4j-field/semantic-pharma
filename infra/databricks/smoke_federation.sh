#!/usr/bin/env bash
# Smoke test: the federated table supply_demo.dbo.<table> is queryable from the SQL
# warehouse, and its row count matches the Lakehouse.
# The Lakehouse count comes from the SQL analytics endpoint when sqlcmd and
# FABRIC_SQL_ENDPOINT are available. Otherwise it is FABRIC_SMOKE_EXPECTED_ROWS.
# Run after infra/fabric/smoke_load.sh, federation.sh and grants.sh.
# Cost: a few warehouse queries plus Fabric capacity for the OneLake reads.
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/common.sh"

usage() {
  cat <<'EOF'
Usage: infra/databricks/smoke_federation.sh [--dry-run] [--yes]

Needs: DATABRICKS_CONFIG_PROFILE DATABRICKS_WAREHOUSE_ID
       FABRIC_SMOKE_TABLE (default MATERIAL_NDC_XREF) FABRIC_SMOKE_EXPECTED_ROWS (default 5)
       FABRIC_SQL_ENDPOINT FABRIC_LAKEHOUSE_NAME (optional, for the live Lakehouse count)
EOF
}

parse_common_flags "$@"
load_env
require_cmd databricks jq
require_env DATABRICKS_WAREHOUSE_ID
default_env FABRIC_SMOKE_TABLE MATERIAL_NDC_XREF
default_env FABRIC_SMOKE_EXPECTED_ROWS 5
default_env FABRIC_LAKEHOUSE_NAME SUPPLY_DEMO
# UC folds identifiers to lower case, so the foreign table is expected in lower case.
uc_table="$SUPPLY_FOREIGN_CATALOG.dbo.$(lower "$FABRIC_SMOKE_TABLE")"

start_log "databricks_smoke_federation"
confirm "Run the federation smoke test on warehouse $DATABRICKS_WAREHOUSE_ID? It starts the warehouse and reads through Fabric capacity."
failures=0

version="$(dbx_sql_value "SELECT current_version().dbsql_version")" || version="unknown"
result INFO "Warehouse DBSQL version: $version. OneLake federation needs 2025.40 or later."

tables="$(dbx_sql "SHOW TABLES IN $SUPPLY_FOREIGN_CATALOG.dbo")" || tables='{}'
log "Tables in $SUPPLY_FOREIGN_CATALOG.dbo: $(jq -c '[.result.data_array[]?[1]]' <<<"$tables")"

uc_count="$(dbx_sql_value "SELECT COUNT(*) FROM $uc_table")" || uc_count="error"
uc_dashed="n/a"
if [[ "$uc_table" == *material_ndc_xref ]]; then
  uc_dashed="$(dbx_sql_value "SELECT COUNT(*) FROM $uc_table WHERE ndc LIKE '_____-____-__'")" || uc_dashed="error"
fi

lake_count="$FABRIC_SMOKE_EXPECTED_ROWS"
lake_source="FABRIC_SMOKE_EXPECTED_ROWS"
if command -v sqlcmd >/dev/null 2>&1 && [[ -n "${FABRIC_SQL_ENDPOINT:-}" ]]; then
  lake_count="$(fabric_tsql_value "SELECT COUNT(*) FROM dbo.$FABRIC_SMOKE_TABLE;")" || lake_count="error"
  lake_source="SQL analytics endpoint"
fi
log "Lakehouse rows ($lake_source): $lake_count. Foreign table rows: $uc_count. Dashed NDC rows: $uc_dashed."

if ((DRY_RUN)); then
  log "[dry-run] Would compare the counts."
  exit 0
fi
if [[ "$uc_count" =~ ^[0-9]+$ && "$uc_count" == "$lake_count" ]]; then
  result PASS "$uc_table returns $uc_count rows, matching the Lakehouse"
else
  result FAIL "$uc_table count $uc_count does not match the Lakehouse count $lake_count"
  failures=$((failures + 1))
fi
if [[ "$uc_table" == *material_ndc_xref ]]; then
  if [[ "$uc_dashed" == "$uc_count" ]]; then
    result PASS "NDC dashes survive federation"
  else
    result FAIL "Only $uc_dashed of $uc_count NDC values are dashed through federation"
    failures=$((failures + 1))
  fi
fi
((failures == 0)) || exit 1
