#!/usr/bin/env bash
# Create the Fabric workspace and the SUPPLY_DEMO Lakehouse with schemas, using fab.
# Cost: no charge of its own. Everything in the workspace runs on the capacity.
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/common.sh"

usage() {
  cat <<'EOF'
Usage: infra/fabric/workspace_lakehouse.sh create|show|delete [--dry-run] [--yes]

  create  Create the workspace on FABRIC_CAPACITY_NAME, then the Lakehouse with schemas enabled.
  show    Print the ids and the SQL analytics endpoint. Copy them into infra/.env.
  delete  Delete the workspace and everything in it, including the Lakehouse.

Needs: FABRIC_CAPACITY_NAME FABRIC_WORKSPACE_NAME
       FABRIC_LAKEHOUSE_NAME (default SUPPLY_DEMO)
Run "fab auth login" first. The workspace name must not contain spaces or slashes.
EOF
}

parse_common_flags "$@"
load_env
action="${ARGS[0]:-}"
[[ -n "$action" ]] || {
  usage
  exit 2
}

require_cmd fab
require_env FABRIC_WORKSPACE_NAME
default_env FABRIC_LAKEHOUSE_NAME SUPPLY_DEMO
ws="$(fabric_ws_path)"
lh="$(fabric_lh_path)"

# fab_get PLACEHOLDER PATH QUERY prints one property without JSON quotes.
fab_get() {
  capture "$1" fab get "$2" -q "$3" | tr -d '"'
}

show_ids() {
  log "Copy these values into infra/.env:"
  printf 'FABRIC_WORKSPACE_ID=%s\n' "$(fab_get '<workspace-id>' "$ws" id)"
  printf 'FABRIC_LAKEHOUSE_ID=%s\n' "$(fab_get '<lakehouse-id>' "$lh" id)"
  printf 'FABRIC_SQL_ENDPOINT=%s\n' \
    "$(fab_get '<sql-endpoint>' "$lh" properties.sqlEndpointProperties.connectionString)"
}

case "$action" in
  create)
    require_env FABRIC_CAPACITY_NAME
    if fab_exists "$ws"; then
      log "Workspace $ws already exists."
    else
      confirm "Create Fabric workspace $ws on capacity $FABRIC_CAPACITY_NAME? It adds no charge beyond the capacity."
      run fab mkdir "$ws" -P "capacityName=$FABRIC_CAPACITY_NAME"
    fi
    if fab_exists "$lh"; then
      log "Lakehouse $lh already exists. Check that schemas are enabled with: fab get $lh -q properties.defaultSchema"
    else
      # enableSchemas=true sends creationPayload.enableSchemas to the Fabric create item API.
      run fab mkdir "$lh" -P enableSchemas=true
    fi
    show_ids
    log "Next: set the workspace OneLake SAS setting by hand. See infra/README.md, Fabric settings."
    ;;
  show)
    show_ids
    ;;
  delete)
    if ! fab_exists "$ws" && ((!DRY_RUN)); then
      log "Workspace $ws does not exist. Nothing to delete."
      exit 0
    fi
    confirm "Delete Fabric workspace $ws and every item in it, including $FABRIC_LAKEHOUSE_NAME?"
    run fab rm "$ws" -f
    ;;
  *)
    usage
    exit 2
    ;;
esac
