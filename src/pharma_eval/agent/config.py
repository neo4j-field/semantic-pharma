"""Harness, arm and principal configuration from eval/config/*.yaml."""

from __future__ import annotations

import configparser
import os
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import yaml

from pharma_eval.records import Arm, Role
from pharma_semantic.shared import errors


class ConfigError(errors.ConfigError):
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


def normalize_host(value: str) -> str:
    """The bare workspace host: no scheme, no path and no trailing slash."""
    host = value.strip()
    for scheme in ("https://", "http://"):
        if host.lower().startswith(scheme):
            host = host[len(scheme) :]
    host = host.rstrip("/")
    if not host or "/" in host:
        raise ConfigError(f"Databricks host {value!r} is not a workspace host or URL")
    return host


WAREHOUSE_HTTP_PATH = "/sql/1.0/warehouses/{}"


@dataclass(frozen=True)
class DatabricksEndpoint:
    """The workspace host and SQL warehouse path, normalized once."""

    host: str
    http_path: str

    @property
    def url(self) -> str:
        return f"https://{self.host}"


DEPLOYED_GOVERNANCE_SQL = "data/semantic/databricks/sql/40_governance.sql"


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
    # The deployed compile's governance, which the arm D guard checks.
    governance_sql: str = DEPLOYED_GOVERNANCE_SQL
    genie: GenieSettings = field(default_factory=GenieSettings)
    # Extra attempts for a run that ends with an infra error. See runner.
    infra_retries: int = 2

    def databricks_endpoint(
        self, env: Mapping[str, str] | None = None
    ) -> DatabricksEndpoint:
        """The host comes from host_env and may be a bare host or a URL.

        The HTTP path comes from http_path_env. When that is unset, it is built from
        warehouse_id_env as /sql/1.0/warehouses/<id>.
        """
        env = os.environ if env is None else env
        host_env = self.databricks.get("host_env", "DATABRICKS_HOST")
        host = env.get(host_env)
        if not host:
            raise ConfigError(f"environment variable {host_env} is not set")
        path_env = self.databricks.get("http_path_env", "DATABRICKS_HTTP_PATH")
        id_env = self.databricks.get("warehouse_id_env", "DATABRICKS_WAREHOUSE_ID")
        http_path = env.get(path_env)
        if not http_path:
            warehouse_id = env.get(id_env)
            if not warehouse_id:
                raise ConfigError(f"set {path_env} or {id_env}")
            http_path = WAREHOUSE_HTTP_PATH.format(warehouse_id.strip())
        return DatabricksEndpoint(host=normalize_host(host), http_path=http_path)


def _retries(value: Any) -> int:
    retries = int(value)
    if retries < 0:
        raise ConfigError(f"infra_retries must be 0 or more, got {retries}")
    return retries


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
        governance_sql=str(data.get("governance_sql", DEPLOYED_GOVERNANCE_SQL)),
        genie=GenieSettings(**data.get("genie", {})),
        infra_retries=_retries(data.get("infra_retries", 2)),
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


DEFAULT_SECRETS_DIR = "~/.config/semantic-pharma"


@dataclass(frozen=True)
class DatabricksProfile:
    """One OAuth profile in the databrickscfg file that infra writes per role."""

    profile: str
    config_file: Path

    def _section(self) -> dict[str, str]:
        if not self.config_file.is_file():
            raise ConfigError(f"Databricks config file {self.config_file} is missing")
        parser = configparser.ConfigParser(interpolation=None)
        try:
            parser.read(self.config_file, encoding="utf-8")
        except configparser.Error as exc:
            raise ConfigError(f"cannot parse {self.config_file}") from exc
        if not parser.has_section(self.profile):
            raise ConfigError(f"{self.config_file} has no profile [{self.profile}]")
        return dict(parser.items(self.profile))

    def client_id(self) -> str:
        """The service principal's application id, read offline without auth."""
        client_id = self._section().get("client_id", "").strip()
        if not client_id:
            raise ConfigError(
                f"profile [{self.profile}] in {self.config_file} has no client_id"
            )
        return client_id

    def sdk_config(self, host_url: str | None = None) -> Any:
        """A databricks.sdk Config for this profile. host_url overrides its host."""
        from databricks.sdk.core import Config

        self._section()
        kwargs: dict[str, Any] = {}
        if host_url is not None:
            kwargs["host"] = host_url
        try:
            return Config(
                profile=self.profile, config_file=str(self.config_file), **kwargs
            )
        except ValueError as exc:
            # The SDK masks secret attributes in its messages.
            raise ConfigError(
                f"Databricks profile [{self.profile}] in {self.config_file}: {exc}"
            ) from exc


def read_env_file(path: Path) -> dict[str, str]:
    """Parse KEY=VALUE lines. Blank lines and # comments are skipped.

    A leading "export " and matching outer quotes are removed. Errors name the file
    and the line number, never a value.
    """
    if not path.is_file():
        raise ConfigError(f"credential file {path} is missing")
    values: dict[str, str] = {}
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.removeprefix("export ").partition("=")
        key = key.strip()
        if not sep or not key.isidentifier():
            raise ConfigError(f"{path}:{number} is not a KEY=VALUE line")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        values[key] = value
    return values


@dataclass(frozen=True)
class FabricCredentials:
    """Key names of one role's Entra app registration in fabric_principals.env."""

    env_file: Path
    tenant_id_key: str
    client_id_key: str
    client_secret_key: str

    def values(self) -> tuple[str, str, str]:
        """The tenant id, client id and client secret, in that order."""
        values = read_env_file(self.env_file)
        keys = (self.tenant_id_key, self.client_id_key, self.client_secret_key)
        missing = [k for k in keys if not values.get(k)]
        if missing:
            raise ConfigError(f"{self.env_file} does not set {', '.join(missing)}")
        return values[keys[0]], values[keys[1]], values[keys[2]]


@dataclass(frozen=True)
class Principal:
    """The service principal a run uses for every tool call.

    name is the display name that infra creates. application_id is the OAuth client
    id from the role's Databricks profile. system.query.history records it in
    executed_by for a service principal. It is resolved at startup.
    """

    role: Role
    name: str
    databricks: DatabricksProfile | None = None
    fabric: FabricCredentials | None = None
    application_id: str | None = None

    @property
    def identities(self) -> tuple[str, ...]:
        """Every name the platforms may record for this principal."""
        return tuple(i for i in (self.application_id, self.name) if i)


def secrets_dir(settings: Mapping[str, Any], env: Mapping[str, str]) -> Path:
    """The directory infra writes credentials to. Nothing is read here."""
    dir_env = str(settings.get("dir_env", "PHARMA_SECRETS_DIR"))
    raw = env.get(dir_env) or str(settings.get("default_dir", DEFAULT_SECRETS_DIR))
    return Path(raw).expanduser()


def _fabric(
    entry: Mapping[str, Any] | None, env_file: Path
) -> FabricCredentials | None:
    if not entry:
        return None
    return FabricCredentials(
        env_file=env_file,
        tenant_id_key=str(entry["tenant_id"]),
        client_id_key=str(entry["client_id"]),
        client_secret_key=str(entry["client_secret"]),
    )


def principals_secrets_dir(path: Path, env: Mapping[str, str] | None = None) -> Path:
    """The secrets dir that principals.yaml names, for aura.env and the like."""
    secrets = _load_yaml(path).get("secrets") or {}
    return secrets_dir(secrets, os.environ if env is None else env)


def load_principals(
    path: Path, env: Mapping[str, str] | None = None
) -> dict[Role, Principal]:
    """Load principals.yaml. File paths resolve now; secrets are read on use."""
    data = _load_yaml(path)
    secrets = data.get("secrets") or {}
    root = secrets_dir(secrets, os.environ if env is None else env)
    databricks_file = root / str(secrets.get("databricks_config", "databrickscfg"))
    fabric_file = root / str(secrets.get("fabric_env", "fabric_principals.env"))
    principals: dict[Role, Principal] = {}
    for key, entry in data.get("principals", {}).items():
        role = Role(key)
        profile = entry.get("databricks_profile")
        principals[role] = Principal(
            role=role,
            name=str(entry["name"]),
            databricks=(
                DatabricksProfile(str(profile), databricks_file) if profile else None
            ),
            fabric=_fabric(entry.get("fabric"), fabric_file),
        )
    missing = set(Role) - principals.keys()
    if missing:
        raise ConfigError(f"{path} has no principal for {sorted(missing)}")
    return principals


def resolve_application_ids(
    principals: Mapping[Role, Principal],
) -> dict[Role, Principal]:
    """Fill application_id from each role's Databricks profile, offline."""
    return {
        role: (
            replace(p, application_id=p.databricks.client_id())
            if p.databricks is not None
            else p
        )
        for role, p in principals.items()
    }
