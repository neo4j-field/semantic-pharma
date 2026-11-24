#!/usr/bin/env bash
# Smoke test: the T-SQL traps on the SUPPLY_DEMO SQL analytics endpoint.
#   1. A recursive CTE fails with "Recursive CTEs are unsupported in this version of Synapse SQL".
#   2. MATERIAL_NDC_XREF keeps dashed NDCs, and REPLACE(NDC, '-', '') gives 11 digits.
# Run infra/fabric/smoke_load.sh first so dbo.MATERIAL_NDC_XREF exists.
# Uses go-sqlcmd with Microsoft Entra ID (az login), because neither az nor fab runs T-SQL.
# Cost: draws a little Fabric capacity. The capacity must be active.
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/common.sh"

usage() {
  cat <<'EOF'
Usage: infra/fabric/smoke_tsql.sh [--dry-run] [--yes]

Needs: FABRIC_SQL_ENDPOINT FABRIC_LAKEHOUSE_NAME (default SUPPLY_DEMO)
       FABRIC_SMOKE_EXPECTED_ROWS (default 5, the smoke file's row count)
EOF
}

parse_common_flags "$@"
load_env
require_cmd sqlcmd
require_env FABRIC_SQL_ENDPOINT
default_env FABRIC_LAKEHOUSE_NAME SUPPLY_DEMO
default_env FABRIC_SMOKE_EXPECTED_ROWS 5

start_log "fabric_smoke_tsql"
confirm "Run the T-SQL smoke test on $FABRIC_SQL_ENDPOINT? It uses the active Fabric capacity."
failures=0

# 1. Recursive CTE. A failure here is the expected outcome.
log "Check 1: recursive CTE"
if ((DRY_RUN)); then
  fabric_tsql_file "$INFRA_DIR/fabric/sql/tsql_recursive_cte.sql"
else
  set +e
  cte_out="$(fabric_tsql_file "$INFRA_DIR/fabric/sql/tsql_recursive_cte.sql" 2>&1)"
  cte_rc=$?
  set -e
  printf '%s\n' "$cte_out"
  if ((cte_rc != 0)) && grep -qi 'Recursive CTEs are unsupported' <<<"$cte_out"; then
    result PASS "Recursive CTE rejected with the expected message"
  elif ((cte_rc == 0)); then
    result FAIL "Recursive CTE ran. The trap no longer holds on this endpoint. Record it and review Open 1."
    failures=$((failures + 1))
  else
    result FAIL "Recursive CTE failed with a different message. Record the message above."
    failures=$((failures + 1))
  fi
fi

# 2. Dashed NDC.
log "Check 2: dashed NDC"
fabric_tsql_file "$INFRA_DIR/fabric/sql/tsql_dashed_ndc.sql" || failures=$((failures + 1))
total="$(fabric_tsql_value "SELECT COUNT(*) FROM dbo.MATERIAL_NDC_XREF;")" || total=error
dashed="$(fabric_tsql_value "SELECT COUNT(*) FROM dbo.MATERIAL_NDC_XREF WHERE NDC LIKE '_____-____-__';")" || dashed=error
digits="$(fabric_tsql_value "SELECT COUNT(*) FROM dbo.MATERIAL_NDC_XREF WHERE LEN(REPLACE(NDC, '-', '')) = 11;")" || digits=error
log "rows=$total dashed=$dashed eleven_digits_after_replace=$digits"
if ((DRY_RUN)); then
  log "[dry-run] Would compare the counts with FABRIC_SMOKE_EXPECTED_ROWS=$FABRIC_SMOKE_EXPECTED_ROWS."
elif [[ "$total" == "$FABRIC_SMOKE_EXPECTED_ROWS" && "$dashed" == "$total" && "$digits" == "$total" ]]; then
  result PASS "All $total NDC values are dashed, and REPLACE gives 11 digits"
else
  result FAIL "Dashed NDC check failed: rows=$total dashed=$dashed eleven_digits=$digits"
  failures=$((failures + 1))
fi

((failures == 0)) || exit 1
