"""Harness, arm and principal configuration from eval/config/*.yaml."""

from __future__ import annotations

import os
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum
from pathlib import Path
from types import MappingProxyType
from typing import Any

import yaml

from pharma_eval.agent.infra import error_text
from pharma_eval.records import Arm, Role
from pharma_semantic.shared import errors
from pharma_semantic.shared.tool_contract import BASE_TOOL_SCHEMAS, Platform
from pharma_settings.resources import ResourceNames, principal_name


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


class Service(StrEnum):
    """A service a run connects to. Each one signs in with its own keys."""

    DATABRICKS_SQL = "Databricks SQL warehouse"
    GENIE = "Genie"
    FABRIC_SQL = "Fabric SQL analytics endpoint"
    NEO4J = "Neo4j"
    AI_GATEWAY = "Databricks AI Gateway"


NEO4J_KEYS = ("NEO4J_URI", "NEO4J_USERNAME", "NEO4J_PASSWORD")
"""The variables pharma_semantic.neo4j.config.Neo4jSettings.from_env requires."""

EnvRequirement = tuple[str, ...]
"""Environment variable names of which at least one must be set. Most hold one."""


@dataclass(frozen=True)
class Prices:
    """USD per million tokens."""

    input: float = 4.0
    output: float = 20.0
    cache_read: float = 0.20
    cache_write: float = 5.0


@dataclass(frozen=True)
class LLMSettings:
    """Where the model calls go. endpoint is the model name the Databricks AI
    Gateway serves. harness.yaml model stays the name the results record."""

    endpoint: str = "system.ai.claude-opus-5-5"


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

# The env names harness.yaml's databricks block may override.
DATABRICKS_ENV_DEFAULTS = MappingProxyType(
    {
        "host_env": "DATABRICKS_HOST",
        "http_path_env": "DATABRICKS_HTTP_PATH",
        "warehouse_id_env": "DATABRICKS_WAREHOUSE_ID",
        "genie_space_id_env": "PHARMA_GENIE_SPACE_ID",
    }
)
FABRIC_SERVER_ENV = "FABRIC_SQL_ENDPOINT"
# The operator's profile in ~/.databrickscfg. The model calls sign in to the AI
# Gateway with it.
DATABRICKS_PROFILE_ENV = "DATABRICKS_CONFIG_PROFILE"


class FabricAuth(StrEnum):
    """How the harness signs in to the Fabric SQL analytics endpoint.

    service_principal signs in as each role's Entra app registration from
    principals.yaml. azure_cli signs in as the operator's az login for every role.
    """

    AZURE_CLI = "azure_cli"
    SERVICE_PRINCIPAL = "service_principal"


def parse_fabric_auth(value: object) -> FabricAuth:
    """The sign-in mode in harness.yaml's fabric.auth. A missing key means
    service_principal."""
    if value is None:
        return FabricAuth.SERVICE_PRINCIPAL
    try:
        return FabricAuth(str(value))
    except ValueError as exc:
        allowed = ", ".join(mode.value for mode in FabricAuth)
        raise ConfigError(
            f"harness.yaml fabric.auth is {value!r}; use one of {allowed}"
        ) from exc


@dataclass(frozen=True)
class HarnessConfig:
    """Settings shared by every arm."""

    model: str = "claude-opus-5-5"
    effort: str = "high"
    max_turns: int = 25
    max_tokens: int = 16000
    thinking_display: str = "summarized"
    llm: LLMSettings = field(default_factory=LLMSettings)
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

    def databricks_env(self, key: str) -> str:
        """The env name in harness.yaml's databricks block, or its default."""
        return str(self.databricks.get(key, DATABRICKS_ENV_DEFAULTS[key]))

    @property
    def fabric_server_env(self) -> str:
        return str(self.fabric.get("server_env", FABRIC_SERVER_ENV))

    @property
    def fabric_auth(self) -> FabricAuth:
        return parse_fabric_auth(self.fabric.get("auth"))

    def endpoint_env(self, service: Service) -> tuple[EnvRequirement, ...]:
        """The env names a service's endpoint is read from, without credentials.

        Neo4j reads its URI with its credentials, so it has none here.
        """
        host = (self.databricks_env("host_env"),)
        match service:
            case Service.DATABRICKS_SQL:
                path = (
                    self.databricks_env("http_path_env"),
                    self.databricks_env("warehouse_id_env"),
                )
                return host, path
            case Service.GENIE:
                return host, (self.databricks_env("genie_space_id_env"),)
            case Service.FABRIC_SQL:
                return ((self.fabric_server_env,),)
            case Service.NEO4J:
                return ()
            case Service.AI_GATEWAY:
                return (host,)

    def databricks_host(self, env: Mapping[str, str] | None = None) -> str:
        """The bare workspace host from host_env, which may be a host or a URL."""
        env = os.environ if env is None else env
        host_env = self.databricks_env("host_env")
        host = env.get(host_env)
        if not host:
            raise ConfigError(f"environment variable {host_env} is not set")
        return normalize_host(host)

    def databricks_endpoint(
        self, env: Mapping[str, str] | None = None
    ) -> DatabricksEndpoint:
        """The host comes from host_env and may be a bare host or a URL.

        The HTTP path comes from http_path_env. When that is unset, it is built from
        warehouse_id_env as /sql/1.0/warehouses/<id>.
        """
        env = os.environ if env is None else env
        host = self.databricks_host(env)
        path_env = self.databricks_env("http_path_env")
        id_env = self.databricks_env("warehouse_id_env")
        http_path = env.get(path_env)
        if not http_path:
            warehouse_id = env.get(id_env)
            if not warehouse_id:
                raise ConfigError(f"set {path_env} or {id_env}")
            http_path = WAREHOUSE_HTTP_PATH.format(warehouse_id.strip())
        return DatabricksEndpoint(host=host, http_path=http_path)


def _retries(value: Any) -> int:
    retries = int(value)
    if retries < 0:
        raise ConfigError(f"infra_retries must be 0 or more, got {retries}")
    return retries


def _fabric_database(config: dict[str, Any]) -> str:
    names = ResourceNames.from_env()
    if os.environ.get("FABRIC_LAKEHOUSE_NAME"):
        return names.lakehouse
    return names.render(str(config.get("database", names.lakehouse)))


def load_harness_config(path: Path) -> HarnessConfig:
    data = _load_yaml(path)
    config = HarnessConfig(
        model=str(data.get("model", "claude-opus-5-5")),
        effort=str(data.get("effort", "high")),
        max_turns=int(data.get("max_turns", 25)),
        max_tokens=int(data.get("max_tokens", 16000)),
        thinking_display=str(data.get("thinking_display", "summarized")),
        llm=LLMSettings(**data.get("llm", {})),
        prices=Prices(**data.get("prices", {})),
        databricks=dict(data.get("databricks", {})),
        fabric={
            **data.get("fabric", {}),
            "database": _fabric_database(data.get("fabric", {})),
        },
        table_catalog=str(data.get("table_catalog", "contracts/tables.json")),
        describe_sample_rows=int(data.get("describe_sample_rows", 3)),
        governance_sql=str(data.get("governance_sql", DEPLOYED_GOVERNANCE_SQL)),
        genie=GenieSettings(**data.get("genie", {})),
        infra_retries=_retries(data.get("infra_retries", 2)),
    )
    # An unknown fabric.auth stops the load, not the first Fabric connection.
    parse_fabric_auth(config.fabric.get("auth"))
    return config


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


DATABRICKS_HOST_ENV = "DATABRICKS_HOST"
# The databricks-sdk name of OAuth M2M, the oauth_service_principal strategy. With
# it set, the SDK uses only the client id and secret, even when the environment also
# holds DATABRICKS_CONFIG_PROFILE or DATABRICKS_TOKEN. Without it, the SDK refuses
# a config with more than one authorization method.
DATABRICKS_AUTH_TYPE = "oauth-m2m"
CREDENTIALS_HINT = (
    "Fill them in .env (see .env.sample). `uv run pharma-infra fabric principals "
    "create` writes the Fabric keys, and `uv run pharma-infra env migrate` copies "
    "keys from the old credential files."
)


def missing_credentials_error(
    names: Iterable[str], label: str = "credentials"
) -> ConfigError:
    """One error that lists every unset credential name. It never holds a value."""
    listed = ", ".join(dict.fromkeys(names))
    return ConfigError(f"{label} not set: {listed}. {CREDENTIALS_HINT}")


def _unset(keys: Iterable[str], env: Mapping[str, str]) -> list[str]:
    return [k for k in keys if not env.get(k, "").strip()]


def _env_values(keys: Sequence[str], env: Mapping[str, str] | None) -> list[str]:
    """The values of keys in env, os.environ by default, or one error naming the
    unset ones."""
    env = os.environ if env is None else env
    if missing := _unset(keys, env):
        raise missing_credentials_error(missing)
    return [env[k].strip() for k in keys]


@dataclass(frozen=True)
class DatabricksCredentials:
    """The env names of one role's Databricks service principal, for OAuth M2M."""

    client_id_key: str
    client_secret_key: str

    @property
    def keys(self) -> tuple[str, str]:
        return self.client_id_key, self.client_secret_key

    def client_id(self, env: Mapping[str, str] | None = None) -> str:
        """The service principal's application id. The secret is not read."""
        [client_id] = _env_values([self.client_id_key], env)
        return client_id

    def sdk_config(
        self, host_url: str | None = None, env: Mapping[str, str] | None = None
    ) -> Any:
        """A databricks.sdk Config that signs in as this principal with OAuth M2M.

        The host is DATABRICKS_HOST. host_url overrides it; the harness passes its
        normalized endpoint URL.
        """
        from databricks.sdk.core import Config

        names = [*self.keys] if host_url else [*self.keys, DATABRICKS_HOST_ENV]
        client_id, client_secret, *host = _env_values(names, env)
        url = host_url or f"https://{normalize_host(host[0])}"
        try:
            return Config(
                host=url,
                client_id=client_id,
                client_secret=client_secret,
                auth_type=DATABRICKS_AUTH_TYPE,
            )
        except ValueError as exc:
            # The SDK masks secret attributes, but its config dump still names the
            # host and client id, so error_text drops the dump.
            raise ConfigError(
                f"Databricks config for {self.client_id_key}: {error_text(exc)}"
            ) from exc


@dataclass(frozen=True)
class FabricCredentials:
    """The env names of one role's Entra app registration for Fabric."""

    tenant_id_key: str
    client_id_key: str
    client_secret_key: str

    @property
    def keys(self) -> tuple[str, str, str]:
        return self.tenant_id_key, self.client_id_key, self.client_secret_key

    def values(self, env: Mapping[str, str] | None = None) -> tuple[str, str, str]:
        """The tenant id, client id and client secret, in that order."""
        tenant_id, client_id, client_secret = _env_values(self.keys, env)
        return tenant_id, client_id, client_secret


@dataclass(frozen=True)
class Principal:
    """The service principal a run uses for every tool call.

    name is the display name that infra creates. application_id is the OAuth client
    id of the role's Databricks service principal. system.query.history records it
    in executed_by for a service principal. It is resolved at startup.
    """

    role: Role
    name: str
    databricks: DatabricksCredentials | None = None
    fabric: FabricCredentials | None = None
    application_id: str | None = None

    @property
    def identities(self) -> tuple[str, ...]:
        """Every name the platforms may record for this principal."""
        return tuple(i for i in (self.application_id, self.name) if i)

    @property
    def credential_keys(self) -> tuple[str, ...]:
        """The env names this principal signs in with. Never their values."""
        return tuple(
            key
            for creds in (self.databricks, self.fabric)
            if creds is not None
            for key in creds.keys
        )


def _databricks(entry: Any, where: str) -> DatabricksCredentials | None:
    if not entry:
        return None
    try:
        return DatabricksCredentials(
            client_id_key=str(entry["client_id"]),
            client_secret_key=str(entry["client_secret"]),
        )
    except (KeyError, TypeError) as exc:
        raise ConfigError(
            f"{where}: the databricks block needs client_id and client_secret"
        ) from exc


def _fabric(entry: Any, where: str) -> FabricCredentials | None:
    if not entry:
        return None
    try:
        return FabricCredentials(
            tenant_id_key=str(entry["tenant_id"]),
            client_id_key=str(entry["client_id"]),
            client_secret_key=str(entry["client_secret"]),
        )
    except (KeyError, TypeError) as exc:
        raise ConfigError(
            f"{where}: the fabric block needs tenant_id, client_id and client_secret"
        ) from exc


def load_principals(path: Path) -> dict[Role, Principal]:
    """Load principals.yaml. It names env keys; secrets are read on use."""
    data = _load_yaml(path)
    principals: dict[Role, Principal] = {}
    for key, entry in data.get("principals", {}).items():
        role = Role(key)
        where = f"{path} {key}"
        principals[role] = Principal(
            role=role,
            name=principal_name(role.value, str(entry["name"])),
            databricks=_databricks(entry.get("databricks"), where),
            fabric=_fabric(entry.get("fabric"), where),
        )
    missing = set(Role) - principals.keys()
    if missing:
        raise ConfigError(f"{path} has no principal for {sorted(missing)}")
    return principals


Needs = Mapping[Service, frozenset[Role]]
"""Each service a run connects to, with the roles whose principals it signs in as.
Neo4j signs in with NEO4J_* and the AI Gateway with DATABRICKS_CONFIG_PROFILE,
whatever the role."""

PLATFORM_SERVICES = MappingProxyType(
    {Platform.DATABRICKS: Service.DATABRICKS_SQL, Platform.FABRIC: Service.FABRIC_SQL}
)

BASE_TOOL_PLATFORMS = frozenset(
    Platform(value)
    for schema in BASE_TOOL_SCHEMAS.values()
    for value in schema.input_schema["properties"].get("platform", {}).get("enum", ())
)
"""Every platform the model may pick in a base tool call. Every arm has the base
tools, and describe_table and run_sql run SQL on the platform picked."""

TOOL_IMPL_SERVICES: Mapping[str, frozenset[Service]] = MappingProxyType(
    {
        "stub": frozenset(),
        # pharma_eval.agent.genie: SdkGenieClient signs in as the run's principal.
        "genie": frozenset({Service.GENIE}),
        # The uc_ tools run SQL on the Databricks backend; see configure_arm_d.
        "py:pharma_semantic.databricks.tools:tool_handler": frozenset(
            {Service.DATABRICKS_SQL}
        ),
        "py:pharma_eval.agent.arm_adapters:neo_tool": frozenset({Service.NEO4J}),
    }
)
"""The services each tool impl in arms.yaml connects to. An impl missing here
stops the run, so a new impl cannot skip the credential check."""


def arm_services(arm: ArmConfig) -> frozenset[Service]:
    """The services an arm's tools connect to: its base tools and its own tools."""
    services = {PLATFORM_SERVICES[p] for p in BASE_TOOL_PLATFORMS}
    for tool in arm.tools:
        try:
            services |= TOOL_IMPL_SERVICES[tool.impl]
        except KeyError as exc:
            raise ConfigError(
                f"arm {arm.arm} tool {tool.name}: impl {tool.impl!r} has no entry "
                "in TOOL_IMPL_SERVICES, so its credentials cannot be checked"
            ) from exc
    return frozenset(services)


def _role_credentials(
    service: Service, principal: Principal
) -> DatabricksCredentials | FabricCredentials | None:
    match service:
        case Service.DATABRICKS_SQL | Service.GENIE:
            return principal.databricks
        case Service.FABRIC_SQL:
            return principal.fabric
        case _:
            raise ValueError(f"{service} does not sign in as a role")


def needed_env(
    needs: Needs, principals: Mapping[Role, Principal], harness: HarnessConfig
) -> list[EnvRequirement]:
    """The env names the needed services connect with, in a stable order: each
    service's endpoint, then its sign-in keys.

    A needed role whose principal has no block for a service is a ConfigError. In
    azure_cli mode Fabric signs in as the operator's az login, so it needs only its
    endpoint. The AI Gateway signs in as the operator's
    Databricks profile.
    """
    required: list[EnvRequirement] = []
    no_block: list[str] = []
    for service in Service:
        if service not in needs:
            continue
        required += harness.endpoint_env(service)
        if service is Service.NEO4J:
            required += [(key,) for key in NEO4J_KEYS]
            continue
        if service is Service.AI_GATEWAY:
            required.append((DATABRICKS_PROFILE_ENV,))
            continue
        if (
            service is Service.FABRIC_SQL
            and harness.fabric_auth is FabricAuth.AZURE_CLI
        ):
            continue
        for role in (r for r in Role if r in needs[service]):
            principal = principals[role]
            creds = _role_credentials(service, principal)
            if creds is None:
                no_block.append(f"{principal.name} for the {service}")
            else:
                required += [(key,) for key in creds.keys]
    if no_block:
        raise ConfigError(
            f"principals.yaml gives no credentials to {', '.join(no_block)}"
        )
    return list(dict.fromkeys(required))


def require_environment(
    needs: Needs,
    principals: Mapping[Role, Principal],
    harness: HarnessConfig,
    env: Mapping[str, str] | None = None,
) -> None:
    """Raise one ConfigError that names every unset variable the needed services
    connect with, endpoints and credentials alike. It never holds a value.

    Services the run does not connect to are not checked. A requirement that any
    of several names meets is listed as "A or B".
    """
    env = os.environ if env is None else env
    missing = [
        " or ".join(names)
        for names in needed_env(needs, principals, harness)
        if len(_unset(names, env)) == len(names)
    ]
    if missing:
        raise missing_credentials_error(missing, label="environment variables")


def resolve_application_ids(
    principals: Mapping[Role, Principal],
    env: Mapping[str, str] | None = None,
    roles: Collection[Role] | None = None,
) -> dict[Role, Principal]:
    """Fill application_id from each role's Databricks client id, offline.

    Only the given roles are resolved, every role by default. The others keep
    application_id None.
    """
    return {
        role: (
            replace(p, application_id=p.databricks.client_id(env))
            if p.databricks is not None and (roles is None or role in roles)
            else p
        )
        for role, p in principals.items()
    }
