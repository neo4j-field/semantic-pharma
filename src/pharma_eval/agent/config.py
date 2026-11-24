"""Harness, arm and principal configuration from eval/config/*.yaml."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from pharma_eval.records import Arm, Role


class ConfigError(ValueError):
    """Raised when a config file is malformed or an environment variable is unset."""


def _load_yaml(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ConfigError(f"{path} must hold a mapping")
    return data


def require_env(name: str) -> str:
    """Return an environment variable or raise ConfigError naming it."""
    value = os.environ.get(name)
    if not value:
        raise ConfigError(f"environment variable {name} is not set")
    return value


@dataclass(frozen=True)
class Prices:
    """USD per million tokens."""

    input: float = 4.0
    output: float = 20.0
    cache_read: float = 0.20
    cache_write: float = 5.0


@dataclass(frozen=True)
class GenieSettings:
    timeout_s: float = 180.0
    poll_initial_s: float = 1.0
    poll_max_s: float = 10.0
    poll_backoff: float = 2.0


@dataclass(frozen=True)
class HarnessConfig:
    """Settings shared by every arm."""

    model: str = "claude-opus-5-5"
    effort: str = "high"
    max_turns: int = 25
    max_tokens: int = 16000
    thinking_display: str = "summarized"
    prices: Prices = field(default_factory=Prices)
    databricks: dict[str, str] = field(default_factory=dict)
    fabric: dict[str, str] = field(default_factory=dict)
    table_catalog: str = "contracts/tables.json"
    describe_sample_rows: int = 3
    genie: GenieSettings = field(default_factory=GenieSettings)


def load_harness_config(path: Path) -> HarnessConfig:
    data = _load_yaml(path)
    return HarnessConfig(
        model=str(data.get("model", "claude-opus-5-5")),
        effort=str(data.get("effort", "high")),
        max_turns=int(data.get("max_turns", 25)),
        max_tokens=int(data.get("max_tokens", 16000)),
        thinking_display=str(data.get("thinking_display", "summarized")),
        prices=Prices(**data.get("prices", {})),
        databricks=dict(data.get("databricks", {})),
        fabric=dict(data.get("fabric", {})),
        table_catalog=str(data.get("table_catalog", "contracts/tables.json")),
        describe_sample_rows=int(data.get("describe_sample_rows", 3)),
        genie=GenieSettings(**data.get("genie", {})),
    )


@dataclass(frozen=True)
class ArmToolConfig:
    name: str
    impl: str
    mirrors: str | None = None


@dataclass(frozen=True)
class ArmConfig:
    arm: Arm
    prompt: str
    tools: tuple[ArmToolConfig, ...] = ()


def load_arms_config(path: Path) -> dict[Arm, ArmConfig]:
    data = _load_yaml(path)
    arms: dict[Arm, ArmConfig] = {}
    for key, entry in data.get("arms", {}).items():
        try:
            arm = Arm(key)
        except ValueError as exc:
            raise ConfigError(f"unknown arm {key!r} in {path}") from exc
        tools = tuple(
            ArmToolConfig(
                name=str(t["name"]), impl=str(t["impl"]), mirrors=t.get("mirrors")
            )
            for t in entry.get("tools") or ()
        )
        arms[arm] = ArmConfig(arm=arm, prompt=str(entry["prompt"]), tools=tools)
    return arms


@dataclass(frozen=True)
class Credentials:
    """Environment variable names for one principal on one platform."""

    client_id_env: str
    client_secret_env: str
    tenant_id_env: str | None = None

    def client_id(self) -> str:
        return require_env(self.client_id_env)

    def client_secret(self) -> str:
        return require_env(self.client_secret_env)

    def tenant_id(self) -> str:
        if self.tenant_id_env is None:
            raise ConfigError("tenant_id_env is not configured")
        return require_env(self.tenant_id_env)


@dataclass(frozen=True)
class Principal:
    """The service principal a run uses for every tool call."""

    role: Role
    name: str
    databricks: Credentials | None = None
    fabric: Credentials | None = None


def load_principals(path: Path) -> dict[Role, Principal]:
    data = _load_yaml(path)
    principals: dict[Role, Principal] = {}
    for key, entry in data.get("principals", {}).items():
        role = Role(key)
        dbx = entry.get("databricks")
        fab = entry.get("fabric")
        principals[role] = Principal(
            role=role,
            name=str(entry["name"]),
            databricks=Credentials(**dbx) if dbx else None,
            fabric=Credentials(**fab) if fab else None,
        )
    missing = set(Role) - principals.keys()
    if missing:
        raise ConfigError(f"{path} has no principal for {sorted(missing)}")
    return principals
