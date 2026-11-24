#!/usr/bin/env bash
# Create the serverless SQL warehouse, the UC catalogs pharma_demo and
# pharma_semantic with their C1 schemas, and the staging volume.
# Cost: the warehouse bills about 4 DBU per hour at 2X-Small (roughly $3 per hour)
# while running. It starts on create and stops after DATABRICKS_WAREHOUSE_AUTO_STOP_MINS idle.
# Catalogs, schemas and the volume cost only the storage they hold.
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/common.sh"

usage() {
  cat <<'EOF'
Usage: infra/databricks/catalogs_warehouse.sh create|show|stop|delete [--dry-run] [--yes]

  create  Create the warehouse, both catalogs, their schemas and the staging volume.
  show    Print the warehouse id and state, and list the catalogs.
  stop    Stop the warehouse now instead of waiting for auto-stop.
  delete  Drop both catalogs with everything in them, and delete the warehouse.

Needs: DATABRICKS_CONFIG_PROFILE (or DATABRICKS_HOST with auth) for a workspace admin
       DATABRICKS_WAREHOUSE_NAME (default pharma-serverless)
       DATABRICKS_WAREHOUSE_SIZE (default 2X-Small)
       DATABRICKS_WAREHOUSE_AUTO_STOP_MINS (default 5)
       DATABRICKS_CATALOG_STORAGE_ROOT (optional, only if the metastore has no root storage)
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
default_env DATABRICKS_WAREHOUSE_NAME pharma-serverless
default_env DATABRICKS_WAREHOUSE_SIZE 2X-Small
default_env DATABRICKS_WAREHOUSE_AUTO_STOP_MINS 5

create_catalog() {
  local name="$1" comment="$2" root_args=()
  if probe databricks catalogs get "$name"; then
    log "Catalog $name already exists."
    return 0
  fi
  if [[ -n "${DATABRICKS_CATALOG_STORAGE_ROOT:-}" ]]; then
    root_args=(--storage-root "${DATABRICKS_CATALOG_STORAGE_ROOT%/}/$name")
  fi
  run databricks catalogs create "$name" --comment "$comment" ${root_args[@]+"${root_args[@]}"}
}

create_schema() {
  local catalog="$1" schema="$2"
  if probe databricks schemas get "$catalog.$schema"; then
    log "Schema $catalog.$schema already exists."
    return 0
  fi
  run databricks schemas create "$schema" "$catalog"
}

case "$action" in
  create)
    wh_id="$(warehouse_id_by_name "$DATABRICKS_WAREHOUSE_NAME")"
    if [[ -n "$wh_id" ]]; then
      log "Warehouse $DATABRICKS_WAREHOUSE_NAME already exists with id $wh_id."
    else
      confirm "Create serverless SQL warehouse $DATABRICKS_WAREHOUSE_NAME ($DATABRICKS_WAREHOUSE_SIZE, auto-stop $DATABRICKS_WAREHOUSE_AUTO_STOP_MINS min)? It bills about \$3 per hour while running."
      run databricks warehouses create \
        --name "$DATABRICKS_WAREHOUSE_NAME" \
        --cluster-size "$DATABRICKS_WAREHOUSE_SIZE" \
        --auto-stop-mins "$DATABRICKS_WAREHOUSE_AUTO_STOP_MINS" \
        --enable-serverless-compute \
        --warehouse-type PRO \
        --min-num-clusters 1 \
        --max-num-clusters 1 \
        --no-wait
      wh_id="$(warehouse_id_by_name "$DATABRICKS_WAREHOUSE_NAME")"
    fi
    create_catalog "$PHARMA_DEMO_CATALOG" "semantic-pharma demo data (C1)"
    for schema in $PHARMA_DEMO_SCHEMAS "$STAGING_SCHEMA"; do
      create_schema "$PHARMA_DEMO_CATALOG" "$schema"
    done
    create_catalog "$PHARMA_SEMANTIC_CATALOG" "semantic-pharma Databricks semantic layer"
    for schema in $PHARMA_SEMANTIC_SCHEMAS; do
      create_schema "$PHARMA_SEMANTIC_CATALOG" "$schema"
    done
    if probe databricks volumes read "$PHARMA_DEMO_CATALOG.$STAGING_SCHEMA.$STAGING_VOLUME"; then
      log "Volume $PHARMA_DEMO_CATALOG.$STAGING_SCHEMA.$STAGING_VOLUME already exists."
    else
      run databricks volumes create "$PHARMA_DEMO_CATALOG" "$STAGING_SCHEMA" "$STAGING_VOLUME" MANAGED \
        --comment "Parquet staging for the Databricks loader"
    fi
    log "Copy into infra/.env:"
    printf 'DATABRICKS_WAREHOUSE_ID=%s\n' "${wh_id:-<warehouse-id>}"
    printf 'PHARMA_STAGING_VOLUME_PATH=/Volumes/%s/%s/%s\n' "$PHARMA_DEMO_CATALOG" "$STAGING_SCHEMA" "$STAGING_VOLUME"
    ;;
  show)
    wh_id="$(warehouse_id_by_name "$DATABRICKS_WAREHOUSE_NAME")"
    [[ -n "$wh_id" ]] || wh_id="<warehouse-id>"
    run databricks warehouses get "$wh_id" -o json
    run databricks catalogs get "$PHARMA_DEMO_CATALOG" -o json
    run databricks catalogs get "$PHARMA_SEMANTIC_CATALOG" -o json
    ;;
  stop)
    wh_id="$(warehouse_id_by_name "$DATABRICKS_WAREHOUSE_NAME")"
    [[ -n "$wh_id" ]] || {
      ((DRY_RUN)) && wh_id="<warehouse-id>" || die "No warehouse called $DATABRICKS_WAREHOUSE_NAME."
    }
    run databricks warehouses stop "$wh_id" --no-wait
    ;;
  delete)
    confirm "Drop catalogs $PHARMA_DEMO_CATALOG and $PHARMA_SEMANTIC_CATALOG with every schema, table and volume in them, and delete warehouse $DATABRICKS_WAREHOUSE_NAME?"
    for catalog in "$PHARMA_SEMANTIC_CATALOG" "$PHARMA_DEMO_CATALOG"; do
      if probe databricks catalogs get "$catalog" || ((DRY_RUN)); then
        run databricks catalogs delete "$catalog" --force
      else
        log "Catalog $catalog does not exist."
      fi
    done
    wh_id="$(warehouse_id_by_name "$DATABRICKS_WAREHOUSE_NAME")"
    if [[ -n "$wh_id" ]]; then
      run databricks warehouses delete "$wh_id"
    elif ((DRY_RUN)); then
      run databricks warehouses delete "<warehouse-id>"
    else
      log "Warehouse $DATABRICKS_WAREHOUSE_NAME does not exist."
    fi
    ;;
  *)
    usage
    exit 2
    ;;
esac
