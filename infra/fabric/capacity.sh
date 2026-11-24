#!/usr/bin/env bash
# Create, suspend, resume, show or delete the Fabric capacity with az fabric capacity.
# The az "microsoft-fabric" extension is in preview (1.0.0b1 when this was written).
# Cost: an F2 capacity bills about $0.36 per hour while active. Suspend stops the bill.
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/common.sh"

usage() {
  cat <<'EOF'
Usage: infra/fabric/capacity.sh create|suspend|resume|show|delete [--dry-run] [--yes]

  create   Create the capacity at FABRIC_CAPACITY_SKU (default F2). It starts active and billing.
  suspend  Pause the capacity. Billing stops. Workspaces on it become unavailable.
  resume   Start the capacity again. Billing restarts.
  show     Print the capacity state and SKU.
  delete   Delete the capacity. Workspaces on it lose their capacity.

Needs: AZURE_SUBSCRIPTION_ID AZURE_RESOURCE_GROUP AZURE_LOCATION FABRIC_CAPACITY_NAME
       FABRIC_CAPACITY_ADMINS (create only, comma separated UPNs or object ids)
EOF
}

parse_common_flags "$@"
load_env
action="${ARGS[0]:-}"
[[ -n "$action" ]] || {
  usage
  exit 2
}

require_cmd az jq
require_env AZURE_SUBSCRIPTION_ID AZURE_RESOURCE_GROUP FABRIC_CAPACITY_NAME
default_env FABRIC_CAPACITY_SKU F2

az_cap=(az fabric capacity)
target=(--resource-group "$AZURE_RESOURCE_GROUP" --capacity-name "$FABRIC_CAPACITY_NAME" --subscription "$AZURE_SUBSCRIPTION_ID")

capacity_exists() {
  probe "${az_cap[@]}" show "${target[@]}"
}

case "$action" in
  create)
    require_env AZURE_LOCATION FABRIC_CAPACITY_ADMINS
    if capacity_exists; then
      log "Capacity $FABRIC_CAPACITY_NAME already exists. Nothing to create."
      exit 0
    fi
    # Shorthand list syntax for --administration, e.g. {members:[a@x.com,b@x.com]}.
    admins="{members:[${FABRIC_CAPACITY_ADMINS// /}]}"
    confirm "Create Fabric capacity $FABRIC_CAPACITY_NAME ($FABRIC_CAPACITY_SKU) in $AZURE_LOCATION? It bills while active (F2 is about \$0.36 per hour)."
    run "${az_cap[@]}" create "${target[@]}" \
      --location "$AZURE_LOCATION" \
      --sku "{name:$FABRIC_CAPACITY_SKU,tier:Fabric}" \
      --administration "$admins" \
      --tags project=semantic-pharma
    log "Created. Suspend it when idle: infra/fabric/capacity.sh suspend"
    ;;
  suspend)
    run "${az_cap[@]}" suspend "${target[@]}"
    ;;
  resume)
    confirm "Resume Fabric capacity $FABRIC_CAPACITY_NAME? Billing restarts."
    run "${az_cap[@]}" resume "${target[@]}"
    ;;
  show)
    run "${az_cap[@]}" show "${target[@]}" --query "{name:name, state:properties.state, sku:sku.name, location:location}" -o json
    ;;
  delete)
    if ! capacity_exists && ((!DRY_RUN)); then
      log "Capacity $FABRIC_CAPACITY_NAME does not exist. Nothing to delete."
      exit 0
    fi
    confirm "Delete Fabric capacity $FABRIC_CAPACITY_NAME? Workspaces on it stop working until reassigned."
    run "${az_cap[@]}" delete "${target[@]}" --yes
    ;;
  *)
    usage
    exit 2
    ;;
esac
