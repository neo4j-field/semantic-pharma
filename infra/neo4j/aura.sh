#!/usr/bin/env bash
# Create, inspect, pause, resume, smoke-test or delete the Aura instance with neo4j-cli.
# Open 6 decides the tier. The recommendation is Free for development and the
# smallest Professional instance for the pilot and full runs.
# Credentials never enter the repo. neo4j-cli stores them as a dbms credential in its
# own config, and this script also writes $PHARMA_SECRETS_DIR/aura.env with mode 600.
# Cost: Free is $0 and pauses when idle. Professional is roughly $65 per GB per month
# while running. Check current Aura pricing for paused instances.
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/common.sh"

usage() {
  cat <<'EOF'
Usage: infra/neo4j/aura.sh create|show|pause|resume|smoke|delete [--dry-run] [--yes]

  create  Create the instance and store its credentials outside the repo.
  show    Print the instance status and connection URL.
  pause   Pause the instance.
  resume  Resume the instance.
  smoke   Run RETURN 1 against the instance with the stored dbms credential.
  delete  Delete the instance and the stored credential file.

Needs: AURA_ORGANIZATION_ID AURA_PROJECT_ID
       AURA_TIER (free or professional, default free) AURA_INSTANCE_NAME (default semantic-pharma)
       AURA_CLOUD_PROVIDER (default azure) AURA_REGION AURA_MEMORY (default 1GB), professional only
       AURA_CLIENT_CREDENTIAL (optional name of a stored neo4j-cli aura-client credential)
       AURA_INSTANCE_ID (show, pause, resume, delete; printed by create)
       AURA_DBMS_CREDENTIAL (default semantic-pharma-aura, the neo4j-cli dbms credential name)
EOF
}

parse_common_flags "$@"
load_env
action="${ARGS[0]:-}"
[[ -n "$action" ]] || {
  usage
  exit 2
}

require_cmd neo4j-cli jq
require_env AURA_ORGANIZATION_ID AURA_PROJECT_ID
default_env AURA_TIER free
default_env AURA_INSTANCE_NAME semantic-pharma
default_env AURA_CLOUD_PROVIDER azure
default_env AURA_MEMORY 1GB
default_env AURA_DBMS_CREDENTIAL semantic-pharma-aura
# Scope flags go after the subcommand, where neo4j-cli lists them.
scope=(--organization-id "$AURA_ORGANIZATION_ID" --project-id "$AURA_PROJECT_ID")
if [[ -n "${AURA_CLIENT_CREDENTIAL:-}" ]]; then
  scope+=(--credential "$AURA_CLIENT_CREDENTIAL")
fi
secrets_file="$PHARMA_SECRETS_DIR/aura.env"

instance_id_by_name() {
  capture '{"data":[]}' neo4j-cli aura instance list "${scope[@]}" --format json |
    jq -r --arg n "$AURA_INSTANCE_NAME" '(.data // .)[]? | select(.name == $n) | .id' | head -n 1
}

case "$action" in
  create)
    existing="$(instance_id_by_name)"
    if [[ -n "$existing" ]]; then
      log "Aura instance $AURA_INSTANCE_NAME already exists with id $existing."
      printf 'AURA_INSTANCE_ID=%s\n' "$existing"
      exit 0
    fi
    size_args=()
    if [[ "$AURA_TIER" == "free" ]]; then
      cost="Aura Free costs nothing but pauses when idle."
    else
      require_env AURA_REGION
      size_args=(--cloud-provider "$AURA_CLOUD_PROVIDER" --region "$AURA_REGION" --memory "$AURA_MEMORY")
      cost="Aura $AURA_TIER at $AURA_MEMORY bills roughly \$65 per GB per month while running."
    fi
    confirm "Create Aura $AURA_TIER instance $AURA_INSTANCE_NAME? $cost"
    # The JSON output holds the initial password. It goes only into the secrets file.
    out="$(capture '{"data":{"id":"<instance-id>","connection_url":"<neo4j+s://...>","username":"neo4j","password":"<secret>"}}' \
      neo4j-cli aura instance create "${scope[@]}" --rw --wait --format json \
      --name "$AURA_INSTANCE_NAME" --type "$AURA_TIER" \
      --credential-name "$AURA_DBMS_CREDENTIAL" ${size_args[@]+"${size_args[@]}"})"
    instance_id="$(jq -r '.data.id // .id' <<<"$out")"
    uri="$(jq -r '.data.connection_url // .connection_url' <<<"$out")"
    user="$(jq -r '.data.username // .username // "neo4j"' <<<"$out")"
    if ((DRY_RUN)); then
      log "[dry-run] Would write NEO4J_URI, NEO4J_USERNAME, NEO4J_PASSWORD and AURA_INSTANCE_ID to $secrets_file"
    else
      umask 077
      mkdir -p "$PHARMA_SECRETS_DIR"
      {
        printf 'AURA_INSTANCE_ID=%s\n' "$instance_id"
        printf 'NEO4J_URI=%s\n' "$uri"
        printf 'NEO4J_USERNAME=%s\n' "$user"
        printf 'NEO4J_PASSWORD=%s\n' "$(jq -r '.data.password // .password' <<<"$out")"
      } >"$secrets_file"
      chmod 600 "$secrets_file"
      log "Wrote credentials to $secrets_file"
    fi
    log "Copy into infra/.env (no password there):"
    printf 'AURA_INSTANCE_ID=%s\nNEO4J_URI=%s\nNEO4J_USERNAME=%s\n' "$instance_id" "$uri" "$user"
    ;;
  show)
    require_env AURA_INSTANCE_ID
    run neo4j-cli aura instance get "$AURA_INSTANCE_ID" "${scope[@]}" --format json
    ;;
  pause)
    require_env AURA_INSTANCE_ID
    run neo4j-cli aura instance pause "$AURA_INSTANCE_ID" "${scope[@]}" --rw
    ;;
  resume)
    require_env AURA_INSTANCE_ID
    confirm "Resume Aura instance $AURA_INSTANCE_ID? A Professional instance bills at the full rate again."
    run neo4j-cli aura instance resume "$AURA_INSTANCE_ID" "${scope[@]}" --wait --rw
    ;;
  smoke)
    start_log "neo4j_smoke_aura"
    if out="$(capture '{"rows":[{"ok":1}]}' neo4j-cli query "RETURN 1 AS ok" --credential "$AURA_DBMS_CREDENTIAL" --format json)"; then
      log "$out"
      result PASS "Aura instance answers RETURN 1 with credential $AURA_DBMS_CREDENTIAL"
    else
      result FAIL "Aura query failed. A Free instance may be paused. Run: infra/neo4j/aura.sh resume"
      exit 1
    fi
    ;;
  delete)
    require_env AURA_INSTANCE_ID
    confirm "Delete Aura instance $AURA_INSTANCE_ID and all its data?"
    run neo4j-cli aura instance delete "$AURA_INSTANCE_ID" "${scope[@]}" --rw --yes --force
    run rm -f "$secrets_file"
    ;;
  *)
    usage
    exit 2
    ;;
esac
