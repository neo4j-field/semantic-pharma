"""The identity gate for ``pharma-neo reset``, which wipes and rebuilds one instance.

``check_target`` refuses, before connecting, when ``PHARMA_NEO4J_INSTANCE`` is
unset or the URI's host is local. ``check_identity`` reads ``db.info()`` and
refuses unless exactly one row comes back and its id is exactly the expected
one. ``pharma_semantic.neo4j.cli.run_reset`` runs both before any write.
``reset_out`` refuses a dev reset that would write in the scored snapshot
directory, so a dev reset never changes the snapshot the scored arm hashes.
"""

from __future__ import annotations

import ipaddress
from collections.abc import Callable
from contextlib import AbstractContextManager
from pathlib import Path
from urllib.parse import urlsplit

from pharma_semantic.neo4j.config import Neo4jSettings, SettingsError
from pharma_semantic.neo4j.graph import Graph
from pharma_settings.neo4j_instance import INSTANCE_VAR, Neo4jInstance

DB_ID_QUERY = "CALL db.info() YIELD id RETURN id"
WIPE_QUERY = "MATCH (n) DETACH DELETE n"

Connect = Callable[[Neo4jSettings], AbstractContextManager[Graph]]


class ResetRefusedError(SettingsError):
    """The reset target failed a check, so nothing was written."""


def _is_local(host: str | None) -> bool:
    """True for no host, localhost, or a loopback address such as 127.0.0.1."""
    if host is None or host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def check_identity(graph: Graph, expected_id: str) -> str:
    """The database id, when db.info() returns one row whose id is exactly
    ``expected_id``. Anything else raises ResetRefusedError."""
    rows = graph.read(DB_ID_QUERY)
    if len(rows) != 1:
        raise ResetRefusedError(f"db.info() returned {len(rows)} rows, expected 1")
    db_id = rows[0].get("id")
    if not isinstance(db_id, str) or db_id != expected_id:
        raise ResetRefusedError(
            f"database id {db_id!r} is not --expect-db-id {expected_id!r}"
        )
    return db_id


def check_target(settings: Neo4jSettings) -> None:
    """Refuse, before connecting, an unset selector or a local URI host."""
    if settings.instance is None:
        raise ResetRefusedError(f"reset needs {INSTANCE_VAR}=scored or dev")
    if _is_local(urlsplit(settings.uri).hostname):
        raise ResetRefusedError("reset refuses a localhost URI")


def reset_out(settings: Neo4jSettings, out: Path | None, snapshot_out: Path) -> Path:
    """Where reset writes the snapshot, checked before connecting. A scored
    reset defaults to ``snapshot_out``. A dev reset needs an ``out`` that
    resolves outside ``snapshot_out``'s directory."""
    check_target(settings)
    if settings.instance is Neo4jInstance.SCORED:
        return out or snapshot_out
    if out is None or out.resolve().is_relative_to(snapshot_out.parent.resolve()):
        raise ResetRefusedError(
            f"a dev reset needs --out outside {snapshot_out.parent.as_posix()}/"
        )
    return out
