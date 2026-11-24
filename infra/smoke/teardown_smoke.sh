#!/usr/bin/env bash
# Remove every object the P1 smoke tests create. Infrastructure stays in place.
#   Fabric:     Files/smoke in the Lakehouse, and the smoke table dbo.<FABRIC_SMOKE_TABLE>.
#   Databricks: the Genie space "semantic-pharma P1 smoke" and the schema pharma_demo.p1_smoke.
#   Local:      the generated smoke parquet file.
# The smoke logs in infra/smoke/logs are kept as evidence.
# The Aura smoke test runs RETURN 1 only, so it leaves nothing behind.
# Cost: none. The warehouse is not needed. Fabric calls need the capacity active.
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/common.sh"

usage() {
  cat <<'EOF'
Usage: infra/smoke/teardown_smoke.sh [--keep-fabric-table] [--dry-run] [--yes]

  --keep-fabric-table  Leave dbo.<FABRIC_SMOKE_TABLE> in place. Use this after the
                       P2 loader has loaded the real table under the same name.

Needs: FABRIC_WORKSPACE_NAME FABRIC_LAKEHOUSE_NAME DATABRICKS_CONFIG_PROFILE
       FABRIC_SMOKE_TABLE (default MATERIAL_NDC_XREF)
EOF
}

parse_common_flags "$@"
load_env
keep_table=0
case "${ARGS[0]:-}" in
  "") ;;
  --keep-fabric-table) keep_table=1 ;;
  *)
    usage
    exit 2
    ;;
esac

require_cmd fab databricks jq
require_env FABRIC_WORKSPACE_NAME
default_env FABRIC_LAKEHOUSE_NAME SUPPLY_DEMO
default_env FABRIC_SMOKE_TABLE MATERIAL_NDC_XREF
lh="$(fabric_lh_path)"

if ((keep_table)); then
  confirm "Remove the smoke files, Genie space and $PHARMA_DEMO_CATALOG.$SMOKE_SCHEMA? The Fabric table is kept."
else
  confirm "Remove the smoke files, Genie space, $PHARMA_DEMO_CATALOG.$SMOKE_SCHEMA and Fabric table dbo.$FABRIC_SMOKE_TABLE? If P2 has loaded the real table, re-run with --keep-fabric-table."
fi

# Fabric
if fab_exists "$lh/Files/$SMOKE_FABRIC_DIR" || ((DRY_RUN)); then
  run fab rm "$lh/Files/$SMOKE_FABRIC_DIR" -f
fi
if ((!keep_table)); then
  for path in "$lh/Tables/dbo/$FABRIC_SMOKE_TABLE" "$lh/Tables/$FABRIC_SMOKE_TABLE"; do
    if fab_exists "$path" || ((DRY_RUN)); then
      run fab rm "$path" -f
    fi
  done
fi

# Databricks Genie space
spaces="$(capture '{"spaces":[{"space_id":"<space-id>","title":"semantic-pharma P1 smoke"}]}' databricks genie list-spaces -o json)"
for space_id in $(jq -r --arg t "$SMOKE_GENIE_TITLE" '(.spaces // .)[]? | select(.title == $t) | .space_id' <<<"$spaces"); do
  run databricks genie trash-space "$space_id"
done

# Databricks smoke schema
if probe databricks schemas get "$PHARMA_DEMO_CATALOG.$SMOKE_SCHEMA" || ((DRY_RUN)); then
  run databricks schemas delete "$PHARMA_DEMO_CATALOG.$SMOKE_SCHEMA" --force
fi

# Local smoke parquet
run rm -rf "${TMPDIR:-/tmp}/semantic-pharma-smoke"
log "Smoke objects removed. Logs kept in ${SMOKE_LOG_DIR#"$REPO_DIR"/}."
