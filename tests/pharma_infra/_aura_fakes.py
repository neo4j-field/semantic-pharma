"""CLI responses and environment for the offline Aura tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pharma_infra.core.context import Completed

PASSWORD = "initial-pw-7f3a9c"
INSTANCE = "a1b2c3d4"
AURA_URI = f"neo4j+s://{INSTANCE}.databases.neo4j.io"
LOCAL = {
    "NEO4J_URI": "bolt://127.0.0.1:47687",
    "NEO4J_USERNAME": "neo4j",
    "NEO4J_PASSWORD": "local-pw",
}
SCOPE = ["--organization-id", "org", "--project-id", "proj"]
LIST = ("neo4j-cli", "aura", "instance", "list")
CREATE = ("neo4j-cli", "aura", "instance", "create")
DELETE = ("neo4j-cli", "aura", "instance", "delete")
GET = ("neo4j-cli", "aura", "instance", "get")


def _ok(payload: object) -> Completed:
    return Completed(0, json.dumps(payload) + "\n")


def _created(wrapped: bool = True) -> Completed:
    body = {
        "id": INSTANCE,
        "connection_url": AURA_URI,
        "username": "neo4j",
        "password": PASSWORD,
    }
    return _ok({"data": body} if wrapped else body)


@pytest.fixture
def env(make_ctx, tmp_path: Path) -> dict[str, str]:  # type: ignore[no-untyped-def]
    """Stub neo4j-cli on PATH and the Aura scope settings."""
    stub = tmp_path / "bin" / "neo4j-cli"
    stub.write_text("#!/bin/sh\nexit 0\n")
    stub.chmod(0o755)
    return {"AURA_ORGANIZATION_ID": "org", "AURA_PROJECT_ID": "proj"}


@pytest.fixture
def cloud(shell):  # type: ignore[no-untyped-def]
    """No instance yet. create returns the new login."""
    shell.responses[LIST] = _ok({"data": []})
    shell.responses[CREATE] = _created()
    return shell


def _calls(shell, *prefix: str) -> list[list[str]]:  # type: ignore[no-untyped-def]
    return [c for c in shell.calls if tuple(c[: len(prefix)]) == prefix]


def _after(command: list[str], flag: str) -> str:
    return command[command.index(flag) + 1]
