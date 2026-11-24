#!/usr/bin/env bash
# Smoke test: load one parquet file into the SUPPLY_DEMO Lakehouse as dbo.<table>.
#
# Default path: "fab cp" uploads the file to Files/smoke, then "fab table load"
# loads it into Tables/dbo/<table>. "fab table load" calls the Fabric Load Table
# REST API, which is in preview. That API takes no schema name, so this test
# checks which schema the table lands in.
#
# --fallback path: upload with the OneLake DFS API, then call the Load Table API
# directly through "fab api". The upload uses curl because no installed CLI
# talks to the OneLake DFS endpoint except fab itself, and the fallback must not
# depend on "fab cp". azcopy would also work but is not a prerequisite here.
#
# Cost: draws a little Fabric capacity. The capacity must be active.
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/common.sh"

usage() {
  cat <<'EOF'
Usage: infra/fabric/smoke_load.sh [--fallback] [--dry-run] [--yes]

Loads data/fabric/dbo/<FABRIC_SMOKE_TABLE>.parquet if the generator has written it.
Otherwise it writes the five-row MATERIAL_NDC_XREF smoke file with uv.

Needs: FABRIC_WORKSPACE_NAME FABRIC_LAKEHOUSE_NAME
       FABRIC_WORKSPACE_ID FABRIC_LAKEHOUSE_ID (--fallback only)
       FABRIC_SMOKE_TABLE (default MATERIAL_NDC_XREF)
EOF
}

parse_common_flags "$@"
load_env
mode="${ARGS[0]:-default}"
case "$mode" in
  default | --fallback) ;;
  *)
    usage
    exit 2
    ;;
esac

require_cmd fab jq uv
require_env FABRIC_WORKSPACE_NAME
default_env FABRIC_LAKEHOUSE_NAME SUPPLY_DEMO
default_env FABRIC_SMOKE_TABLE MATERIAL_NDC_XREF
lh="$(fabric_lh_path)"
table="$FABRIC_SMOKE_TABLE"
remote_file="Files/$SMOKE_FABRIC_DIR/$table.parquet"

start_log "fabric_smoke_load"
confirm "Run the Fabric load smoke test? It uses the active Fabric capacity."

# 1. Find or make the parquet file.
parquet="$REPO_DIR/data/fabric/dbo/$table.parquet"
if [[ ! -f "$parquet" ]]; then
  [[ "$table" == "MATERIAL_NDC_XREF" ]] ||
    die "$parquet does not exist and only MATERIAL_NDC_XREF has a built-in smoke file."
  work_dir="${TMPDIR:-/tmp}/semantic-pharma-smoke"
  parquet="$work_dir/$table.parquet"
  run mkdir -p "$work_dir"
  run uv run --project "$REPO_DIR" python "$INFRA_DIR/smoke/make_smoke_parquet.py" "$parquet"
fi
log "Parquet file: $parquet"

check_landing() {
  log "Checking where the table landed."
  run fab ls "$lh/Tables" || true
  run fab ls "$lh/Tables/dbo" || true
  if fab_exists "$lh/Tables/dbo/$table"; then
    result PASS "Table landed in dbo as $lh/Tables/dbo/$table"
    run fab table schema "$lh/Tables/dbo/$table" || true
    return 0
  fi
  if fab_exists "$lh/Tables/$table"; then
    result FAIL "Table landed outside a schema at $lh/Tables/$table. The Load Table API ignored dbo."
    return 1
  fi
  result FAIL "Table not found under $lh/Tables/dbo or $lh/Tables."
  return 1
}

if [[ "$mode" == "default" ]]; then
  log "Mode: fab cp and fab table load"
  if ! fab_exists "$lh/Files/$SMOKE_FABRIC_DIR"; then
    run fab mkdir "$lh/Files/$SMOKE_FABRIC_DIR"
  fi
  run fab cp "$parquet" "$lh/$remote_file" -f
  run fab table load "$lh/Tables/dbo/$table" --file "$lh/$remote_file" \
    --format format=parquet --mode overwrite
  if ((DRY_RUN)); then
    log "[dry-run] Would check that the table landed in dbo."
  elif ! check_landing; then
    log "Default path did not pass. Try: infra/fabric/smoke_load.sh --fallback"
    exit 1
  fi
  exit 0
fi

# --fallback
require_cmd az curl
require_env FABRIC_WORKSPACE_ID FABRIC_LAKEHOUSE_ID
log "Mode: OneLake DFS upload with curl, then Load Table API with fab api"

dfs_url="https://onelake.dfs.fabric.microsoft.com/$FABRIC_WORKSPACE_ID/$FABRIC_LAKEHOUSE_ID/$remote_file"
if [[ -f "$parquet" ]]; then
  size="$(wc -c <"$parquet" | tr -d ' ')"
else
  size="<file-size>" # dry run: the parquet file was not generated
fi
header_file=""
if ((!DRY_RUN)); then
  header_file="$(mktemp)"
  chmod 600 "$header_file"
  trap 'rm -f "$header_file"' EXIT
  # The token goes into a header file so it never appears in the process list.
  token="$(az account get-access-token --resource https://storage.azure.com --query accessToken -o tsv)"
  printf 'Authorization: Bearer %s\nx-ms-version: 2023-11-03\n' "$token" >"$header_file"
  unset token
else
  log "+ az account get-access-token --resource https://storage.azure.com --query accessToken -o tsv"
  header_file="<header-file-with-token>"
fi

# ADLS Gen2 path API: create the file, append the bytes, then flush.
run curl -sS --fail-with-body -X PUT -H "@$header_file" -H 'Content-Length: 0' "$dfs_url?resource=file&overwrite=true"
run curl -sS --fail-with-body -X PATCH -H "@$header_file" -H 'Content-Type: application/octet-stream' \
  --data-binary "@$parquet" "$dfs_url?action=append&position=0"
run curl -sS --fail-with-body -X PATCH -H "@$header_file" -H 'Content-Length: 0' "$dfs_url?action=flush&position=$size"
result INFO "Uploaded $size bytes to $remote_file through OneLake DFS"

body="$(jq -cn --arg p "$remote_file" \
  '{relativePath: $p, pathType: "File", mode: "Overwrite", recursive: false, formatOptions: {format: "Parquet"}}')"
run fab api -X post "workspaces/$FABRIC_WORKSPACE_ID/lakehouses/$FABRIC_LAKEHOUSE_ID/tables/$table/load" -i "$body"

if ((DRY_RUN)); then
  log "[dry-run] Would wait for the load and check where the table landed."
  exit 0
fi
# The Load Table API is a long-running operation. Wait for the table to appear.
for _ in 1 2 3 4 5 6 7 8 9 10 11 12; do
  if fab_exists "$lh/Tables/dbo/$table" || fab_exists "$lh/Tables/$table"; then
    break
  fi
  sleep 10
done
check_landing || {
  log "Fallback did not land the table in dbo. Next options are in infra/README.md, Fallbacks."
  exit 1
}
