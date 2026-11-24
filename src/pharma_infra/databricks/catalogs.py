"""``pharma-infra databricks catalogs``: the UC catalogs, schemas and staging volume.

``create`` makes pharma_demo and pharma_semantic with their C1 schemas, the
staging schema and the managed staging volume, and writes
PHARMA_STAGING_VOLUME_PATH to the root ``.env``. Every step skips what exists.
"""

from __future__ import annotations

import json
from collections.abc import Callable

from pharma_infra.core.cli import CommandGroup
from pharma_infra.core.context import Context, InfraError
from pharma_infra.core.names import (
    PHARMA_DEMO_CATALOG,
    PHARMA_DEMO_SCHEMAS,
    PHARMA_SEMANTIC_CATALOG,
    PHARMA_SEMANTIC_SCHEMAS,
    STAGING_SCHEMA,
    STAGING_VOLUME,
)

DEMO_COMMENT = "semantic-pharma demo data (C1)"
SEMANTIC_COMMENT = "semantic-pharma Databricks semantic layer"
VOLUME_COMMENT = "Parquet staging for the Databricks loader"
STAGING_VOLUME_PATH = (
    f"/Volumes/{PHARMA_DEMO_CATALOG}/{STAGING_SCHEMA}/{STAGING_VOLUME}"
)
ENV_NOTE = "Written by pharma-infra databricks catalogs create"

EPILOG = f"""\
actions:
  create  Create the catalogs {PHARMA_DEMO_CATALOG} and {PHARMA_SEMANTIC_CATALOG}, their
          C1 schemas, the schema {PHARMA_DEMO_CATALOG}.{STAGING_SCHEMA} and the managed
          volume {PHARMA_DEMO_CATALOG}.{STAGING_SCHEMA}.{STAGING_VOLUME}. Skips what
          exists. Writes PHARMA_STAGING_VOLUME_PATH to .env.
  show    Print both catalogs as JSON.
  delete  Drop both catalogs with every schema, table and volume in them.

Needs: DATABRICKS_CONFIG_PROFILE (or DATABRICKS_HOST with auth) for a workspace admin
       DATABRICKS_CATALOG_STORAGE_ROOT (optional, only if the metastore has no
       root storage)
Cost: catalogs, schemas and the volume cost only the storage they hold.
"""


def exists(ctx: Context, label: str, get: Callable[[], object]) -> bool:
    """Run a read-only existence check. A dry run reports missing."""
    from databricks.sdk.errors import NotFound

    def check() -> bool:
        try:
            get()
        except NotFound:
            return False
        return True

    return ctx.read(f"{label} # existence check", check, False)


def catalog_exists(ctx: Context, name: str) -> bool:
    return exists(
        ctx, f"get catalog {name}", lambda: ctx.workspace().catalogs.get(name)
    )


def _create_catalog(ctx: Context, name: str, comment: str) -> None:
    if catalog_exists(ctx, name):
        ctx.log(f"Catalog {name} already exists.")
        return
    root = ctx.get("DATABRICKS_CATALOG_STORAGE_ROOT")
    storage_root = f"{root.rstrip('/')}/{name}" if root else None
    where = f" at {storage_root}" if storage_root else ""
    ctx.change(
        f"create catalog {name}{where}",
        lambda: ctx.workspace().catalogs.create(
            name, comment=comment, storage_root=storage_root
        ),
    )


def _create_schema(ctx: Context, catalog: str, schema: str) -> None:
    full_name = f"{catalog}.{schema}"
    if exists(
        ctx, f"get schema {full_name}", lambda: ctx.workspace().schemas.get(full_name)
    ):
        ctx.log(f"Schema {full_name} already exists.")
        return
    ctx.change(
        f"create schema {full_name}",
        lambda: ctx.workspace().schemas.create(schema, catalog),
    )


def _create_volume(ctx: Context) -> None:
    from databricks.sdk.service.catalog import VolumeType

    full_name = f"{PHARMA_DEMO_CATALOG}.{STAGING_SCHEMA}.{STAGING_VOLUME}"
    if exists(
        ctx, f"get volume {full_name}", lambda: ctx.workspace().volumes.read(full_name)
    ):
        ctx.log(f"Volume {full_name} already exists.")
        return
    ctx.change(
        f"create managed volume {full_name}",
        lambda: ctx.workspace().volumes.create(
            PHARMA_DEMO_CATALOG,
            STAGING_SCHEMA,
            STAGING_VOLUME,
            VolumeType.MANAGED,
            comment=VOLUME_COMMENT,
        ),
    )


def _create(ctx: Context) -> None:
    _create_catalog(ctx, PHARMA_DEMO_CATALOG, DEMO_COMMENT)
    for schema in (*PHARMA_DEMO_SCHEMAS, STAGING_SCHEMA):
        _create_schema(ctx, PHARMA_DEMO_CATALOG, schema)
    _create_catalog(ctx, PHARMA_SEMANTIC_CATALOG, SEMANTIC_COMMENT)
    for schema in PHARMA_SEMANTIC_SCHEMAS:
        _create_schema(ctx, PHARMA_SEMANTIC_CATALOG, schema)
    _create_volume(ctx)
    ctx.save_env({"PHARMA_STAGING_VOLUME_PATH": STAGING_VOLUME_PATH}, ENV_NOTE)


def _show_catalog(ctx: Context, name: str) -> None:
    info = ctx.read(
        f"get catalog {name}",
        lambda: ctx.workspace().catalogs.get(name).as_dict(),
        {"name": name},
    )
    print(json.dumps(info, indent=2))


def _show(ctx: Context) -> None:
    for name in (PHARMA_DEMO_CATALOG, PHARMA_SEMANTIC_CATALOG):
        _show_catalog(ctx, name)


def _delete_catalog(ctx: Context, name: str) -> None:
    if not catalog_exists(ctx, name) and not ctx.dry_run:
        ctx.log(f"Catalog {name} does not exist.")
        return
    ctx.change(
        f"delete catalog {name} with everything in it (force)",
        lambda: ctx.workspace().catalogs.delete(name, force=True),
    )


def _delete(ctx: Context) -> None:
    ctx.confirm(
        f"Drop catalogs {PHARMA_DEMO_CATALOG} and {PHARMA_SEMANTIC_CATALOG} with "
        "every schema, table and volume in them?"
    )
    for name in (PHARMA_SEMANTIC_CATALOG, PHARMA_DEMO_CATALOG):
        _delete_catalog(ctx, name)


def run(ctx: Context, action: str) -> int:
    """Create, show or delete the UC catalogs, schemas and staging volume."""
    match action:
        case "create":
            _create(ctx)
        case "show":
            _show(ctx)
        case "delete":
            _delete(ctx)
        case _:
            raise InfraError(f"unknown catalogs action {action}")
    return 0


def register(group: CommandGroup) -> None:
    parser = group.command(
        "catalogs",
        "manage the UC catalogs, schemas and staging volume",
        EPILOG,
        lambda args, ctx: run(ctx, args.action),
    )
    parser.add_argument("action", choices=["create", "show", "delete"])
