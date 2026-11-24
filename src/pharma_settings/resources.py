"""Physical resource names for a deployment of the frozen C1 contract."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from pharma_settings import EnvFileError

_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_DISPLAY = re.compile(r"[A-Za-z0-9_-]+")
BENCHMARK_ROLES = ("FIELD_SALES", "COMP_ANALYST", "MARKET_ACCESS", "SUPPLY_PLANNER")
DEFAULT_FABRIC_ROLE_GROUP = "pharma-fabric-sps"


def _display_name(name: str, fallback: str, env: Mapping[str, str]) -> str:
    value = env.get(name) or fallback
    if not _DISPLAY.fullmatch(value):
        raise EnvFileError(f"{name} must contain only letters, digits, _ or -.")
    return value


def same_workspace_path(first: str, second: str) -> bool:
    """Compare workspace paths with or without the /Workspace prefix."""

    def normalize(path: str) -> str:
        path = path.rstrip("/")
        if path == "/Workspace" or path.startswith("/Workspace/"):
            return path.removeprefix("/Workspace")
        return path

    return normalize(first) == normalize(second)


def principal_name(
    role: str, configured: str, env: Mapping[str, str] = os.environ
) -> str:
    """Resolve a role's display name and accept existing literal YAML names."""
    key = f"PHARMA_PRINCIPAL_{role}_NAME"
    default = f"pharma-sp-{role.lower().replace('_', '-')}"
    if configured == f"${{{key}}}":
        configured = default
    if not env.get(key):
        return configured
    return _display_name(key, configured, env)


@dataclass(frozen=True)
class ResourceNames:
    """Names read after the command loads its environment file."""

    data_catalog: str = "pharma_demo"
    semantic_catalog: str = "pharma_semantic"
    foreign_catalog: str = "supply_demo"
    lakehouse: str = "SUPPLY_DEMO"
    genie_title: str = "Pharma semantic layer"
    smoke_genie_title: str = "semantic-pharma P1 smoke"
    role_groups: tuple[str, ...] = BENCHMARK_ROLES
    fabric_role_group: str = DEFAULT_FABRIC_ROLE_GROUP

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> ResourceNames:
        names = cls(
            data_catalog=env.get("PHARMA_DBX_DATA_CATALOG") or cls.data_catalog,
            semantic_catalog=env.get("PHARMA_DBX_SEMANTIC_CATALOG")
            or cls.semantic_catalog,
            foreign_catalog=env.get("PHARMA_DBX_FOREIGN_CATALOG")
            or cls.foreign_catalog,
            lakehouse=env.get("FABRIC_LAKEHOUSE_NAME") or cls.lakehouse,
            genie_title=env.get("PHARMA_GENIE_SPACE_TITLE") or cls.genie_title,
            smoke_genie_title=env.get("PHARMA_SMOKE_GENIE_SPACE_TITLE")
            or cls.smoke_genie_title,
            role_groups=tuple(
                _display_name(f"PHARMA_DBX_{role}_GROUP", role, env)
                for role in BENCHMARK_ROLES
            ),
            fabric_role_group=_display_name(
                "FABRIC_PRINCIPALS_GROUP", cls.fabric_role_group, env
            ),
        )
        identifiers = {
            key: value
            for key, value in names.catalog_settings().items()
            if not _IDENT.fullmatch(value)
        }
        if identifiers:
            raise EnvFileError("Expected SQL identifiers for " + ", ".join(identifiers))
        catalogs = (names.data_catalog, names.semantic_catalog, names.foreign_catalog)
        if len({name.lower() for name in catalogs}) != len(catalogs):
            raise EnvFileError("The three Databricks catalog names must be distinct.")
        if any(name != name.lower() for name in catalogs):
            raise EnvFileError("Databricks catalog names must be lower case.")
        if len({group.lower() for group in names.role_groups}) != len(BENCHMARK_ROLES):
            raise EnvFileError("The Databricks role group names must be distinct.")
        return names

    def group(self, role: str) -> str:
        return self.role_groups[BENCHMARK_ROLES.index(role)]

    def compiled_settings(self) -> dict[str, str]:
        """The deployment settings embedded in a non-default compile."""
        return {
            **self.catalog_settings(),
            **{
                f"PHARMA_DBX_{role}_GROUP": self.group(role) for role in BENCHMARK_ROLES
            },
            "PHARMA_GENIE_SPACE_TITLE": self.genie_title,
        }

    def catalog_settings(self) -> dict[str, str]:
        return {
            "PHARMA_DBX_DATA_CATALOG": self.data_catalog,
            "PHARMA_DBX_SEMANTIC_CATALOG": self.semantic_catalog,
            "PHARMA_DBX_FOREIGN_CATALOG": self.foreign_catalog,
            "FABRIC_LAKEHOUSE_NAME": self.lakehouse,
        }

    def render(self, text: str) -> str:
        """Fill the catalog placeholders in an authored asset."""
        values = self.catalog_settings()
        return _TEMPLATE.sub(lambda match: values[match[1]], text)

    def physical(self, text: str) -> str:
        """Resolve C1 catalog identifiers in a compiled or historical artifact."""
        values = dict(
            zip(
                DEFAULT_NAMES.catalog_settings().values(),
                self.catalog_settings().values(),
                strict=True,
            )
        )
        return _CATALOG.sub(lambda match: values[match[0]], text)

    def logical(self, text: str) -> str:
        """Resolve physical identifiers against the frozen knowledge graph."""
        values = {
            name: DEFAULT_NAMES.catalog_settings()[key]
            for key, name in self.catalog_settings().items()
        }
        pattern = re.compile(r"\b(" + "|".join(map(re.escape, values)) + r")\b")
        return pattern.sub(lambda match: values[match[0]], text)

    def physical_value(self, value: Any) -> Any:
        """Resolve catalog identifiers in a structured tool result."""
        if isinstance(value, str):
            return self.physical(value)
        if isinstance(value, dict):
            return {
                self.physical(key)
                if isinstance(key, str)
                else key: self.physical_value(item)
                for key, item in value.items()
            }
        if isinstance(value, list):
            return [self.physical_value(item) for item in value]
        return value


DEFAULT_NAMES = ResourceNames()
_TEMPLATE = re.compile(r"\$\{(" + "|".join(DEFAULT_NAMES.catalog_settings()) + r")\}")
_CATALOG = re.compile(
    r"\b(" + "|".join(DEFAULT_NAMES.catalog_settings().values()) + r")\b"
)
