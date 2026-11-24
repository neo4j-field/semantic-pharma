#!/usr/bin/env bash
# Smoke test: a Genie space answers one question over one UC table and one
# federated table, called as a role service principal.
#   1. Creates pharma_demo.p1_smoke.product_smoke (SQL file) as the admin profile.
#   2. Creates the Genie space "semantic-pharma P1 smoke" over that table and
#      supply_demo.dbo.material_ndc_xref, and gives the role group CAN_RUN.
#   3. Asks one question as the role's service principal through its OAuth profile.
# This tests the Genie Agents API directly. Whether arm D uses Genie One instead
# is Open 3. The smoke result holds for either entry point only as far as access goes.
# Cost: Genie runs its SQL on the warehouse. No separate Genie charge is assumed.
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/common.sh"

usage() {
  cat <<'EOF'
Usage: infra/databricks/smoke_genie.sh [--dry-run] [--yes]

Needs: DATABRICKS_CONFIG_PROFILE (admin) DATABRICKS_WAREHOUSE_ID
       GENIE_SMOKE_ROLE (default SUPPLY_PLANNER)
       GENIE_PARENT_PATH (optional workspace folder for the space)
The role profile comes from $PHARMA_SECRETS_DIR/databrickscfg, written by principals.sh.
Run after federation.sh, grants.sh and uv run pharma-infra fabric smoke-load.
EOF
}

parse_common_flags "$@"
load_env
require_cmd databricks jq perl
require_env DATABRICKS_WAREHOUSE_ID
default_env GENIE_SMOKE_ROLE SUPPLY_PLANNER
uc_table="$PHARMA_DEMO_CATALOG.$SMOKE_SCHEMA.product_smoke"
fed_table="$SUPPLY_FOREIGN_CATALOG.dbo.material_ndc_xref"
question="For each MATERIAL_ID in material_ndc_xref, what is the brand_name of the product whose prod_ndc11 equals the NDC with the dashes removed?"

start_log "databricks_smoke_genie"
confirm "Run the Genie smoke test? It creates a smoke table and a Genie space, and runs Genie SQL on warehouse $DATABRICKS_WAREHOUSE_ID."

# 1. Smoke table
dbx_sql_file "$INFRA_DIR/databricks/sql/smoke_genie_setup.sql"

# 2. Genie space. Tables in serialized_space must be sorted by identifier.
spaces="$(capture '{"spaces":[]}' databricks genie list-spaces -o json)"
space_id="$(jq -r --arg t "$SMOKE_GENIE_TITLE" '(.spaces // .)[]? | select(.title == $t) | .space_id' <<<"$spaces" | head -n 1)"
if [[ -n "$space_id" ]]; then
  log "Genie space '$SMOKE_GENIE_TITLE' exists with id $space_id."
else
  serialized="$(jq -cn --arg a "$uc_table" --arg b "$fed_table" \
    '{version: 2, data_sources: {tables: ([{identifier: $a}, {identifier: $b}] | sort_by(.identifier))}}')"
  parent_args=()
  [[ -n "${GENIE_PARENT_PATH:-}" ]] && parent_args=(--parent-path "$GENIE_PARENT_PATH")
  created="$(capture '{"space_id":"<space-id>"}' databricks genie create-space "$DATABRICKS_WAREHOUSE_ID" "$serialized" \
    --title "$SMOKE_GENIE_TITLE" --description "P1 smoke test. Safe to delete." \
    ${parent_args[@]+"${parent_args[@]}"} -o json)"
  space_id="$(jq -r '.space_id' <<<"$created")"
fi
result INFO "Genie space id: $space_id"
run databricks permissions update genie "$space_id" \
  --json "{\"access_control_list\":[{\"group_name\":\"$GENIE_SMOKE_ROLE\",\"permission_level\":\"CAN_RUN\"}]}"

# 3. Ask as the role principal. Unset other auth variables so only the profile is used.
role_cfg="$(role_config_file)"
role_prof="$(role_profile "$GENIE_SMOKE_ROLE")"
if ((!DRY_RUN)) && ! grep -q "^\[$role_prof\]$" "$role_cfg" 2>/dev/null; then
  die "Profile [$role_prof] not found in $role_cfg. Run infra/databricks/principals.sh create."
fi
log "Asking as $(role_sp_name "$GENIE_SMOKE_ROLE") through profile [$role_prof]: $question"
answer="$(capture '{"status":"COMPLETED","attachments":[{"query":{"query":"<dry-run>"}}]}' \
  env -u DATABRICKS_HOST -u DATABRICKS_TOKEN -u DATABRICKS_CLIENT_ID -u DATABRICKS_CLIENT_SECRET \
  -u DATABRICKS_AUTH_TYPE DATABRICKS_CONFIG_FILE="$role_cfg" DATABRICKS_CONFIG_PROFILE="$role_prof" \
  databricks genie start-conversation "$space_id" "$question" --timeout 10m -o json)" || answer='{"status":"ERROR"}'

status="$(jq -r '.status // .message.status // "unknown"' <<<"$answer")"
sql="$(jq -r '[.. | objects | select(has("query") and (.query | type) == "string") | .query] | join("\n---\n")' <<<"$answer")"
text="$(jq -r '[.. | objects | .text? | objects | .content? // empty] | join(" ")' <<<"$answer")"
log "Status: $status"
log "Genie SQL:"
printf '%s\n' "$sql"
[[ -n "$text" ]] && log "Genie text: $text"
if ((DRY_RUN)); then
  exit 0
fi

if [[ "$status" == "COMPLETED" && -n "$sql" ]]; then
  if grep -qi 'product_smoke' <<<"$sql" && grep -qi 'material_ndc_xref' <<<"$sql"; then
    result PASS "Genie answered as $GENIE_SMOKE_ROLE with SQL over both the UC table and the federated table"
  else
    result FAIL "Genie answered, but its SQL does not reference both tables"
    exit 1
  fi
else
  result FAIL "Genie did not complete with SQL. Status: $status. Check grants, CAN_RUN and warehouse CAN_USE."
  printf '%s\n' "$answer" | jq . || printf '%s\n' "$answer"
  exit 1
fi
