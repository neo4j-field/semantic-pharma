"""``pharma-infra databricks catalogs``: the UC catalogs, schemas and staging volume.

``create`` makes pharma_demo and pharma_semantic with their C1 schemas, the
staging schema and the managed staging volume, and writes
PHARMA_STAGING_VOLUME_PATH to the root ``.env``. Every step skips what exists.
``show`` reports each of those objects as present or missing. ``delete`` drops
both catalogs and empties PHARMA_STAGING_VOLUME_PATH when it holds the staging
volume path.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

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
from pharma_infra.databricks.warehouse import empty_setting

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
  show    Print both catalogs as JSON and report every catalog, schema and the
          volume as present or missing. Exits 1 when any is missing.
  delete  Drop both catalogs with every schema, table and volume in them. Empties
          PHARMA_STAGING_VOLUME_PATH in .env when it holds {STAGING_VOLUME_PATH}.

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


def _volume_path(ctx: Context) -> str:
    return f"/Volumes/{ctx.resources.data_catalog}/{STAGING_SCHEMA}/{STAGING_VOLUME}"


def _create_volume(ctx: Context) -> None:
    from databricks.sdk.service.catalog import VolumeType

    full_name = f"{ctx.resources.data_catalog}.{STAGING_SCHEMA}.{STAGING_VOLUME}"
    if exists(
        ctx, f"get volume {full_name}", lambda: ctx.workspace().volumes.read(full_name)
    ):
        ctx.log(f"Volume {full_name} already exists.")
        return
    ctx.change(
        f"create managed volume {full_name}",
        lambda: ctx.workspace().volumes.create(
            ctx.resources.data_catalog,
            STAGING_SCHEMA,
            STAGING_VOLUME,
            VolumeType.MANAGED,
            comment=VOLUME_COMMENT,
        ),
    )


def _create(ctx: Context) -> None:
    _create_catalog(ctx, ctx.resources.data_catalog, DEMO_COMMENT)
    for schema in (*PHARMA_DEMO_SCHEMAS, STAGING_SCHEMA):
        _create_schema(ctx, ctx.resources.data_catalog, schema)
    _create_catalog(ctx, ctx.resources.semantic_catalog, SEMANTIC_COMMENT)
    for schema in PHARMA_SEMANTIC_SCHEMAS:
        _create_schema(ctx, ctx.resources.semantic_catalog, schema)
    _create_volume(ctx)
    ctx.save_env({"PHARMA_STAGING_VOLUME_PATH": _volume_path(ctx)}, ENV_NOTE)


def _report(ctx: Context, kind: str, full_name: str, found: bool) -> None:
    """Log whether an object exists. A dry run checks nothing, so it reports none."""
    if not ctx.dry_run:
        ctx.log(f"{kind} {full_name}: {'present' if found else 'missing'}")


def _show_catalog(ctx: Context, name: str) -> bool:
    from databricks.sdk.errors import NotFound

    def get() -> dict[str, Any] | None:
        try:
            return ctx.workspace().catalogs.get(name).as_dict()
        except NotFound:
            return None

    placeholder: dict[str, Any] | None = {"name": name}
    info = ctx.read(f"get catalog {name}", get, placeholder)
    _report(ctx, "Catalog", name, info is not None)
    if info is not None:
        print(json.dumps(info, indent=2))
    return info is not None


def _show_schema(ctx: Context, catalog: str, schema: str) -> bool:
    full_name = f"{catalog}.{schema}"
    found = exists(
        ctx, f"get schema {full_name}", lambda: ctx.workspace().schemas.get(full_name)
    )
    _report(ctx, "Schema", full_name, found)
    return found


def _show(ctx: Context) -> None:
    missing: list[str] = []
    if not _show_catalog(ctx, ctx.resources.data_catalog):
        missing.append(ctx.resources.data_catalog)
    for schema in (*PHARMA_DEMO_SCHEMAS, STAGING_SCHEMA):
        if not _show_schema(ctx, ctx.resources.data_catalog, schema):
            missing.append(f"{ctx.resources.data_catalog}.{schema}")
    if not _show_catalog(ctx, ctx.resources.semantic_catalog):
        missing.append(ctx.resources.semantic_catalog)
    for schema in PHARMA_SEMANTIC_SCHEMAS:
        if not _show_schema(ctx, ctx.resources.semantic_catalog, schema):
            missing.append(f"{ctx.resources.semantic_catalog}.{schema}")
    volume = f"{ctx.resources.data_catalog}.{STAGING_SCHEMA}.{STAGING_VOLUME}"
    found = exists(
        ctx, f"get volume {volume}", lambda: ctx.workspace().volumes.read(volume)
    )
    _report(ctx, "Volume", volume, found)
    if not found:
        missing.append(volume)
    if missing and not ctx.dry_run:
        raise InfraError(
            f"Missing: {', '.join(missing)}. "
            "Run pharma-infra databricks catalogs create."
        )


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
        f"Drop catalogs {ctx.resources.data_catalog} and "
        f"{ctx.resources.semantic_catalog} with "
        "every schema, table and volume in them?"
    )
    for name in (ctx.resources.semantic_catalog, ctx.resources.data_catalog):
        _delete_catalog(ctx, name)
    empty_setting(
        ctx, "PHARMA_STAGING_VOLUME_PATH", _volume_path(ctx), "volume path", ENV_NOTE
    )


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
