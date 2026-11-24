#!/usr/bin/env bash
# Delete every resource the infra/ scripts create, in reverse dependency order:
#   smoke objects, Aura instance, federation objects and access connector,
#   role principals and groups, UC catalogs and warehouse, Fabric workspace, Fabric capacity.
# Each step runs the owning script with "delete". A failed step is reported and
# the rest still run. Data in the catalogs, the Lakehouse and Aura is lost.
# Cost: stops every charge. A suspended capacity is resumed first so the Fabric
# workspace can be deleted, which bills for the few minutes the teardown takes.
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/common.sh"

usage() {
  cat <<'EOF'
Usage: infra/smoke/teardown_all.sh [--dry-run] [--yes]

Uses the same variables as the scripts it calls. Steps whose variables are missing fail
and are reported at the end. Set AURA_INSTANCE_ID to delete the Aura instance.
EOF
}

parse_common_flags "$@"
load_env

if ((!DRY_RUN && !ASSUME_YES)); then
  [[ -t 0 ]] || die "Run from a terminal, or pass --yes."
  read -r -p "This deletes every semantic-pharma resource and its data. Type 'delete everything' to continue: " answer
  [[ "$answer" == "delete everything" ]] || die "Stopped by user."
fi

# The child scripts get --yes so they do not ask again, and --dry-run when set.
child_flags=(--yes)
((DRY_RUN)) && child_flags+=(--dry-run)
failed=()

step() {
  local name="$1"
  shift
  log ""
  log "=== $name"
  if ! "$@" "${child_flags[@]}"; then
    warn "Step failed: $name"
    failed+=("$name")
  fi
}

# Fabric calls need an active capacity. Resume it if it is paused.
if [[ -n "${FABRIC_CAPACITY_NAME:-}" && -n "${AZURE_RESOURCE_GROUP:-}" ]]; then
  state="$(capture 'Active' az fabric capacity show --resource-group "$AZURE_RESOURCE_GROUP" \
    --capacity-name "$FABRIC_CAPACITY_NAME" --query properties.state -o tsv 2>/dev/null || true)"
  if [[ "$state" == "Paused" ]]; then
    step "Resume Fabric capacity for teardown" uv run --project "$REPO_DIR" pharma-infra fabric capacity resume
  fi
fi

step "Smoke objects" "$INFRA_DIR/smoke/teardown_smoke.sh"
if [[ -n "${AURA_INSTANCE_ID:-}" ]] || ((DRY_RUN)); then
  step "Aura instance" "$INFRA_DIR/neo4j/aura.sh" delete
else
  warn "AURA_INSTANCE_ID is not set. Skipping the Aura instance."
fi
step "OneLake federation" "$INFRA_DIR/databricks/federation.sh" delete
step "Role principals and groups" "$INFRA_DIR/databricks/principals.sh" delete
step "UC catalogs and warehouse" "$INFRA_DIR/databricks/catalogs_warehouse.sh" delete
step "Fabric workspace and Lakehouse" uv run --project "$REPO_DIR" pharma-infra fabric workspace delete
step "Fabric capacity" uv run --project "$REPO_DIR" pharma-infra fabric capacity delete

log ""
if ((${#failed[@]})); then
  warn "Teardown finished with failures: ${failed[*]}"
  warn "Check each one by hand. A resource left running keeps billing."
  exit 1
fi
log "Teardown finished. Check the Azure portal, the Databricks account console and the Aura console for leftovers."
