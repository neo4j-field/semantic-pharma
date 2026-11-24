"""Connection settings for the knowledge-layer graph, read from the environment."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field

from pharma_semantic.shared.errors import ConfigError

DEFAULT_DATABASE = "neo4j"


class SettingsError(ConfigError):
    """A required connection variable is missing."""


@dataclass(frozen=True)
class Neo4jSettings:
    uri: str
    username: str
    password: str = field(repr=False)
    database: str = DEFAULT_DATABASE

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> Neo4jSettings:
        names = ("NEO4J_URI", "NEO4J_USERNAME", "NEO4J_PASSWORD")
        if missing := [n for n in names if not env.get(n)]:
            raise SettingsError(f"missing environment variables: {', '.join(missing)}")
        return cls(
            uri=env["NEO4J_URI"],
            username=env["NEO4J_USERNAME"],
            password=env["NEO4J_PASSWORD"],
            database=env.get("NEO4J_DATABASE") or DEFAULT_DATABASE,
        )
