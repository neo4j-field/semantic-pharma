"""The identity gate for ``pharma-neo reset``, which wipes and rebuilds one instance.

``check_target`` refuses, before connecting, when ``PHARMA_NEO4J_INSTANCE`` is
unset or the URI's host is local. ``check_identity`` reads ``db.info()`` and
refuses unless exactly one row comes back and its id is exactly the expected
one. ``pharma_semantic.neo4j.cli.run_reset`` runs both before any write.
``reset_out`` refuses a dev reset that would write in the scored snapshot
directory, so a dev reset never changes the snapshot the scored arm hashes. It
compares paths and also file identity, because on a case-insensitive filesystem
such as macOS APFS one directory has many spellings.
"""

from __future__ import annotations

import ipaddress
import os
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


def _stat(path: Path) -> os.stat_result | None:
    """``path``'s stat, or None when it does not exist. Any other failure raises
    ResetRefusedError, so an ``out`` that cannot be checked is never written."""
    try:
        return path.stat()
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError as exc:
        raise ResetRefusedError(
            f"cannot check --out {path.as_posix()}: {exc.strerror}"
        ) from exc


def _writes_into(out: Path, snapshot_out: Path) -> bool:
    """True when writing ``out`` could change the scored snapshot.

    The path check catches ``..`` and symlinks. An existing ancestor of ``out``
    that is the snapshot directory by stat identity catches another spelling of
    it. ``out`` that is the snapshot file by stat identity catches a hard link.
    """
    directory = snapshot_out.parent
    resolved = out.resolve()
    if resolved.is_relative_to(directory.resolve()):
        return True
    target = _stat(directory)
    if target is not None:
        for path in (resolved, *resolved.parents):
            found = _stat(path)
            if found is not None and os.path.samestat(found, target):
                return True
    scored = _stat(snapshot_out)
    found = _stat(resolved)
    return scored is not None and found is not None and os.path.samestat(found, scored)


def reset_out(settings: Neo4jSettings, out: Path | None, snapshot_out: Path) -> Path:
    """Where reset writes the snapshot, checked before connecting. A scored
    reset defaults to ``snapshot_out``. A dev reset needs an ``out`` outside
    ``snapshot_out``'s directory, by path and by file identity, that is not
    ``snapshot_out`` under another name."""
    check_target(settings)
    if settings.instance is Neo4jInstance.SCORED:
        return out or snapshot_out
    if out is None or _writes_into(out, snapshot_out):
        raise ResetRefusedError(
            f"a dev reset needs --out outside {snapshot_out.parent.as_posix()}/"
        )
    return out
