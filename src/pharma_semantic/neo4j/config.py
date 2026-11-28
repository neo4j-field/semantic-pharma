"""Connection settings for the knowledge-layer graph, read from the environment.

``PHARMA_NEO4J_INSTANCE`` picks the names (see ``pharma_settings.neo4j_instance``):
unset or ``scored`` reads NEO4J_URI, NEO4J_USERNAME, NEO4J_PASSWORD and
NEO4J_DATABASE, and ``dev`` reads the same names with a TWO_ prefix. ``dev`` never
falls back to a NEO4J_* name.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field

from pharma_semantic.shared.errors import ConfigError
from pharma_settings.neo4j_instance import (
    Neo4jInstance,
    Neo4jInstanceError,
    neo4j_instance,
)

DEFAULT_DATABASE = "neo4j"
DEV_PREFIX = "TWO_"


class SettingsError(ConfigError):
    """A required connection variable is missing, or the selector is invalid."""


@dataclass(frozen=True)
class Neo4jSettings:
    uri: str
    username: str
    password: str = field(repr=False)
    database: str = DEFAULT_DATABASE
    instance: Neo4jInstance | None = None
    """The instance ``PHARMA_NEO4J_INSTANCE`` selected, None when it is unset."""

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> Neo4jSettings:
        try:
            instance = neo4j_instance(env)
        except Neo4jInstanceError as exc:
            raise SettingsError(str(exc)) from exc
        prefix = DEV_PREFIX if instance is Neo4jInstance.DEV else ""
        names = [f"{prefix}NEO4J_{n}" for n in ("URI", "USERNAME", "PASSWORD")]
        if missing := [n for n in names if not env.get(n)]:
            raise SettingsError(f"missing environment variables: {', '.join(missing)}")
        uri, username, password = (env[n] for n in names)
        database = env.get(f"{prefix}NEO4J_DATABASE") or DEFAULT_DATABASE
        return cls(uri, username, password, database, instance)
