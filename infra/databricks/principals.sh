#!/usr/bin/env bash
# Create one service principal per role and one account group per role:
# FIELD_SALES, COMP_ANALYST, MARKET_ACCESS and SUPPLY_PLANNER (Open 5).
# Each principal joins its group. Each group is assigned to the workspace as USER.
# Each principal gets an OAuth secret, written to a Databricks config file outside
# the repo with one profile per role: $PHARMA_SECRETS_DIR/databrickscfg.
# Account groups are used because workspace-local groups cannot be granted UC privileges.
# Needs a Databricks account admin. Cost: none.
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/common.sh"

usage() {
  cat <<'EOF'
Usage: infra/databricks/principals.sh create|show|delete [--dry-run] [--yes]

  create  Create the groups and principals, assign them, and write OAuth profiles.
  show    List the groups and principals.
  delete  Delete the principals and groups, and remove the secrets file.

Needs: DATABRICKS_ACCOUNT_PROFILE  profile for https://accounts.azuredatabricks.net with account_id
       DATABRICKS_WORKSPACE_ID     numeric workspace id, for the workspace assignment
       DATABRICKS_HOST             workspace URL, written into each role profile
       DATABRICKS_SP_SECRET_LIFETIME_SECONDS (default 7776000, which is 90 days)
EOF
}

parse_common_flags "$@"
load_env
action="${ARGS[0]:-}"
[[ -n "$action" ]] || {
  usage
  exit 2
}

require_cmd databricks jq
require_env DATABRICKS_ACCOUNT_PROFILE
default_env DATABRICKS_SP_SECRET_LIFETIME_SECONDS 7776000
acct=(databricks account -p "$DATABRICKS_ACCOUNT_PROFILE")
config_file="$(role_config_file)"

group_id() {
  capture '[]' "${acct[@]}" groups list --filter "displayName eq \"$1\"" -o json |
    jq -r '(if type == "array" then . else (.Resources // []) end)[0].id // empty'
}

sp_json() {
  capture '[]' "${acct[@]}" service-principals list --filter "displayName eq \"$1\"" -o json |
    jq -c '(if type == "array" then . else (.Resources // []) end)[0] // empty'
}

profile_exists() {
  [[ -f "$config_file" ]] && grep -q "^\[$1\]$" "$config_file"
}

create_role() {
  local role="$1" sp_name gid sp sp_id app_id profile secret_json
  sp_name="$(role_sp_name "$role")"
  profile="$(role_profile "$role")"

  gid="$(group_id "$role")"
  if [[ -z "$gid" ]]; then
    gid="$(capture "{\"id\":\"<group-id-$role>\"}" "${acct[@]}" groups create --display-name "$role" -o json | jq -r '.id')"
  else
    log "Group $role exists with id $gid."
  fi

  sp="$(sp_json "$sp_name")"
  if [[ -z "$sp" ]]; then
    sp="$(capture "{\"id\":\"<sp-id-$role>\",\"applicationId\":\"<app-id-$role>\"}" \
      "${acct[@]}" service-principals create --display-name "$sp_name" -o json)"
  else
    log "Service principal $sp_name exists."
  fi
  sp_id="$(jq -r '.id' <<<"$sp")"
  app_id="$(jq -r '.applicationId' <<<"$sp")"

  # SCIM add is a no-op when the principal is already a member.
  run "${acct[@]}" groups patch "$gid" --json "$(jq -cn --arg m "$sp_id" \
    '{schemas: ["urn:ietf:params:scim:api:messages:2.0:PatchOp"], Operations: [{op: "add", path: "members", value: [{value: $m}]}]}')"

  run "${acct[@]}" workspace-assignment update "$DATABRICKS_WORKSPACE_ID" "$gid" --json '{"permissions":["USER"]}'

  if profile_exists "$profile"; then
    log "Profile [$profile] already exists in $config_file. Not creating a new secret."
    return 0
  fi
  # The secret is read from the command output and written straight to the file.
  # It is never passed as an argument or printed.
  secret_json="$(capture '{"secret":"<secret>"}' "${acct[@]}" service-principal-secrets create "$sp_id" \
    --lifetime "${DATABRICKS_SP_SECRET_LIFETIME_SECONDS}s" -o json)"
  if ((DRY_RUN)); then
    log "[dry-run] Would append profile [$profile] with host, client_id and client_secret to $config_file"
    return 0
  fi
  umask 077
  mkdir -p "$PHARMA_SECRETS_DIR"
  {
    printf '\n[%s]\n' "$profile"
    printf 'host          = %s\n' "$DATABRICKS_HOST"
    printf 'client_id     = %s\n' "$app_id"
    printf 'client_secret = %s\n' "$(jq -r '.secret' <<<"$secret_json")"
  } >>"$config_file"
  chmod 600 "$config_file"
  log "Wrote profile [$profile] to $config_file"
}

case "$action" in
  create)
    require_env DATABRICKS_WORKSPACE_ID DATABRICKS_HOST
    confirm "Create account groups and service principals for: $PHARMA_ROLES? They cost nothing."
    for role in $PHARMA_ROLES; do
      create_role "$role"
    done
    log "Next: infra/databricks/grants.sh"
    ;;
  show)
    for role in $PHARMA_ROLES; do
      printf '%s group=%s sp=%s\n' "$role" "$(group_id "$role")" "$(sp_json "$(role_sp_name "$role")" | jq -r '.applicationId? // empty')"
    done
    ;;
  delete)
    confirm "Delete the role service principals and groups ($PHARMA_ROLES), and remove $config_file?"
    for role in $PHARMA_ROLES; do
      sp="$(sp_json "$(role_sp_name "$role")")"
      if [[ -n "$sp" ]]; then
        run "${acct[@]}" service-principals delete "$(jq -r '.id' <<<"$sp")"
      elif ((DRY_RUN)); then
        run "${acct[@]}" service-principals delete "<sp-id-$role>"
      fi
      gid="$(group_id "$role")"
      if [[ -n "$gid" ]]; then
        run "${acct[@]}" groups delete "$gid"
      elif ((DRY_RUN)); then
        run "${acct[@]}" groups delete "<group-id-$role>"
      fi
    done
    run rm -f "$config_file"
    ;;
  *)
    usage
    exit 2
    ;;
esac
