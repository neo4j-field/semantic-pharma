"""Environment requirements by evaluation arm and role."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from pharma_eval.agent import arm_adapters, cli
from pharma_eval.agent.config import (
    BASE_TOOL_PLATFORMS,
    NEO4J_KEYS,
    ArmConfig,
    ArmToolConfig,
    ConfigError,
    Principal,
    Service,
    arm_services,
    load_arms_config,
    load_principals,
    require_environment,
    resolve_application_ids,
)
from pharma_eval.questions import load_questions
from pharma_eval.records import Arm, Role
from pharma_semantic.shared.tool_contract import Platform

from ._harness_fakes import (
    DBX_PATH,
    ENDPOINT_NAMES,
    ENDPOINTS,
    EVERY_ROLE,
    EVERYTHING,
    HOST,
    SECRET,
    _harness,
    _keys_of,
    _PassedCheckError,
    _role_env,
    _run_args,
)
from ._harness_fakes import no_credentials as no_credentials
from ._harness_fakes import prepared_harness as prepared_harness


def test_require_environment_names_every_missing_key(root: Path) -> None:
    principals = load_principals(root / "eval/config/principals.yaml")
    harness = _harness(root)
    env = (
        _role_env(principals)
        | ENDPOINTS
        | {key: f"value-of-{key}" for key in NEO4J_KEYS}
    )
    require_environment(EVERYTHING, principals, harness, env)
    for key in (
        "AZURE_TENANT_ID",
        "PHARMA_DBX_FIELD_SALES_CLIENT_SECRET",
        "PHARMA_FABRIC_SUPPLY_PLANNER_CLIENT_ID",
        "NEO4J_PASSWORD",
        "DATABRICKS_HOST",
        "FABRIC_SQL_ENDPOINT",
    ):
        del env[key]
    with pytest.raises(ConfigError) as exc:
        require_environment(EVERYTHING, principals, harness, env)
    message = str(exc.value)
    # Each service's endpoint, then its keys, in Service order.
    assert message.startswith(
        "environment variables not set: DATABRICKS_HOST, "
        "PHARMA_DBX_FIELD_SALES_CLIENT_SECRET, FABRIC_SQL_ENDPOINT, "
        "AZURE_TENANT_ID, PHARMA_FABRIC_SUPPLY_PLANNER_CLIENT_ID, NEO4J_PASSWORD. "
    )
    assert "value-of-" not in message
    with pytest.raises(ConfigError) as empty:
        require_environment(EVERYTHING, principals, harness, {})
    keys = {k for p in principals.values() for k in p.credential_keys}
    assert len(keys) == 17
    assert _keys_of(str(empty.value)) == keys | set(NEO4J_KEYS) | {
        "DATABRICKS_HOST",
        DBX_PATH,
        "PHARMA_GENIE_SPACE_ID",
        "FABRIC_SQL_ENDPOINT",
        "DATABRICKS_CONFIG_PROFILE",
    }


def test_endpoints_are_required_only_for_needed_services(root: Path) -> None:
    principals = load_principals(root / "eval/config/principals.yaml")
    harness = _harness(root)
    creds = _role_env(principals) | {key: SECRET for key in NEO4J_KEYS}
    cases = {
        Service.DATABRICKS_SQL: {"DATABRICKS_HOST", DBX_PATH},
        Service.GENIE: {"DATABRICKS_HOST", "PHARMA_GENIE_SPACE_ID"},
        Service.FABRIC_SQL: {"FABRIC_SQL_ENDPOINT"},
        Service.NEO4J: None,
        Service.AI_GATEWAY: {"DATABRICKS_HOST", "DATABRICKS_CONFIG_PROFILE"},
    }
    for service, expected in cases.items():
        needs = {service: EVERY_ROLE}
        if expected is None:
            require_environment(needs, principals, harness, creds)
            continue
        with pytest.raises(ConfigError) as exc:
            require_environment(needs, principals, harness, creds)
        # Exactly this service's endpoint names, none of another service's.
        assert _keys_of(str(exc.value)) == expected, service
        require_environment(needs, principals, harness, creds | ENDPOINTS)


@pytest.mark.parametrize(
    "path", [{"DATABRICKS_HTTP_PATH": "/sql/x"}, {"DATABRICKS_WAREHOUSE_ID": "abc"}]
)
def test_either_warehouse_setting_meets_the_path(
    root: Path, path: dict[str, str]
) -> None:
    principals = load_principals(root / "eval/config/principals.yaml")
    env = _role_env(principals) | {"DATABRICKS_HOST": HOST} | path
    needs = {Service.DATABRICKS_SQL: EVERY_ROLE}
    require_environment(needs, principals, _harness(root), env)
    # A blank value counts as unset, as it does for credentials.
    blank = {key: "  " for key in path}
    with pytest.raises(ConfigError) as exc:
        require_environment(needs, principals, _harness(root), env | blank)
    assert _keys_of(str(exc.value)) == {DBX_PATH}


def test_endpoint_names_follow_harness_yaml(root: Path) -> None:
    harness = replace(
        _harness(root),
        databricks={"host_env": "MY_HOST", "genie_space_id_env": "MY_SPACE"},
        fabric={"server_env": "MY_FABRIC", "database": "D"},
    )
    assert harness.endpoint_env(Service.GENIE) == (("MY_HOST",), ("MY_SPACE",))
    assert harness.endpoint_env(Service.DATABRICKS_SQL) == (
        ("MY_HOST",),
        ("DATABRICKS_HTTP_PATH", "DATABRICKS_WAREHOUSE_ID"),
    )
    assert harness.endpoint_env(Service.FABRIC_SQL) == (("MY_FABRIC",),)
    assert harness.endpoint_env(Service.NEO4J) == ()
    assert harness.endpoint_env(Service.AI_GATEWAY) == (("MY_HOST",),)


def test_resolve_application_ids(root: Path) -> None:
    principals = load_principals(root / "eval/config/principals.yaml")
    resolved = resolve_application_ids(principals, _role_env(principals))
    field_sales = resolved[Role.FIELD_SALES]
    assert field_sales.application_id == "value-of-PHARMA_DBX_FIELD_SALES_CLIENT_ID"
    assert field_sales.identities == (field_sales.application_id, field_sales.name)


def test_resolve_application_ids_reads_only_the_given_roles(root: Path) -> None:
    principals = load_principals(root / "eval/config/principals.yaml")
    env = {"PHARMA_DBX_FIELD_SALES_CLIENT_ID": "0000-app-id"}
    resolved = resolve_application_ids(principals, env, roles={Role.FIELD_SALES})
    assert resolved[Role.FIELD_SALES].application_id == "0000-app-id"
    assert resolved[Role.SUPPLY_PLANNER].application_id is None


# ------------------------------------------------------------ needed services


def _arms(root: Path) -> dict[Arm, ArmConfig]:
    return load_arms_config(root / "eval/config/arms.yaml")


def test_every_arm_reaches_both_sql_platforms_through_its_base_tools(
    root: Path,
) -> None:
    """The platform map: the base tools take any platform, and every arm has them."""
    assert frozenset(Platform) == BASE_TOOL_PLATFORMS
    sql = {Service.DATABRICKS_SQL, Service.FABRIC_SQL}
    arms = _arms(root)
    assert arm_services(arms[Arm.WAREHOUSE]) == sql
    assert arm_services(arms[Arm.DATABRICKS]) == sql | {Service.GENIE}
    assert arm_services(arms[Arm.NEO4J]) == sql | {Service.NEO4J}


def test_run_needs_signs_in_as_the_question_roles(root: Path) -> None:
    roles = {Role.FIELD_SALES}
    # Every run calls the model through the AI Gateway, which signs in as no role.
    assert cli.run_needs(_arms(root), [Arm.WAREHOUSE], roles) == {
        Service.AI_GATEWAY: frozenset(),
        Service.DATABRICKS_SQL: frozenset(roles),
        Service.FABRIC_SQL: frozenset(roles),
    }
    # Arm D's governance guard reads Unity Catalog as every principal.
    assert cli.run_needs(_arms(root), [Arm.DATABRICKS], roles) == {
        Service.AI_GATEWAY: frozenset(),
        Service.DATABRICKS_SQL: EVERY_ROLE,
        Service.FABRIC_SQL: frozenset(roles),
        Service.GENIE: frozenset(roles),
    }
    assert Service.NEO4J in cli.run_needs(_arms(root), [Arm.NEO4J], roles)


def test_unneeded_services_need_no_keys(root: Path) -> None:
    principals = load_principals(root / "eval/config/principals.yaml")
    dbx_only = {
        k: "x"
        for p in principals.values()
        if p.databricks is not None
        for k in p.databricks.keys
    }
    dbx_only |= ENDPOINTS
    harness = _harness(root)
    require_environment(
        {Service.DATABRICKS_SQL: EVERY_ROLE}, principals, harness, dbx_only
    )
    with pytest.raises(ConfigError, match="AZURE_TENANT_ID"):
        require_environment(
            {Service.FABRIC_SQL: EVERY_ROLE}, principals, harness, dbx_only
        )


def test_arm_d_without_fabric_keys_fails_and_lists_them(root: Path) -> None:
    """Arm D's base tools reach Fabric, so a run of arm D needs the Fabric keys of
    its question roles, and only those."""
    principals = load_principals(root / "eval/config/principals.yaml")
    needs = cli.run_needs(_arms(root), [Arm.DATABRICKS], {Role.SUPPLY_PLANNER})
    env = {
        k: SECRET
        for p in principals.values()
        if p.databricks is not None
        for k in p.databricks.keys
    } | {name: SECRET for name in ENDPOINT_NAMES if name != "FABRIC_SQL_ENDPOINT"}
    with pytest.raises(ConfigError) as exc:
        require_environment(needs, principals, _harness(root), env)
    message = str(exc.value)
    assert _keys_of(message) == {
        "FABRIC_SQL_ENDPOINT",
        "AZURE_TENANT_ID",
        "PHARMA_FABRIC_SUPPLY_PLANNER_CLIENT_ID",
        "PHARMA_FABRIC_SUPPLY_PLANNER_CLIENT_SECRET",
    }
    assert SECRET not in message


def test_arm_n_lists_the_missing_neo4j_keys(root: Path) -> None:
    principals = load_principals(root / "eval/config/principals.yaml")
    needs = cli.run_needs(_arms(root), [Arm.NEO4J], {Role.FIELD_SALES})
    env = _role_env(principals) | ENDPOINTS | {"NEO4J_PASSWORD": SECRET}
    harness = _harness(root)
    with pytest.raises(ConfigError) as exc:
        require_environment(needs, principals, harness, env)
    message = str(exc.value)
    assert _keys_of(message) == {"NEO4J_URI", "NEO4J_USERNAME"}
    assert SECRET not in message
    assert "value-of-" not in message
    # Arms W and D never connect to Neo4j.
    no_neo = cli.run_needs(_arms(root), [Arm.WAREHOUSE, Arm.DATABRICKS], EVERY_ROLE)
    require_environment(no_neo, principals, harness, _role_env(principals) | ENDPOINTS)


@pytest.mark.parametrize("missing", NEO4J_KEYS)
def test_neo4j_keys_match_what_the_graph_settings_require(missing: str) -> None:
    env = {key: "x" for key in NEO4J_KEYS if key != missing}
    with pytest.raises(ConfigError, match=missing):
        arm_adapters.neo4j_settings(env)


def test_needed_services_follow_the_arms_config(root: Path, tmp_path: Path) -> None:
    path = tmp_path / "arms.yaml"
    path.write_text(
        "arms:\n"
        "  W:\n    prompt: warehouse\n    tools:\n"
        "      - {name: genie_ask, impl: genie}\n"
        "  D:\n    prompt: databricks\n    tools:\n"
        "      - {name: get_context, impl: stub}\n"
        "  N:\n    prompt: neo4j\n    tools: []\n",
        encoding="utf-8",
    )
    arms = load_arms_config(path)
    roles = {Role.COMP_ANALYST}
    assert Service.GENIE in cli.run_needs(arms, [Arm.WAREHOUSE], roles)
    assert Service.GENIE not in cli.run_needs(arms, [Arm.DATABRICKS], roles)
    # Arm N reads its catalog from Neo4j at start-up, with or without its tools.
    assert Service.NEO4J in cli.run_needs(arms, [Arm.NEO4J], roles)
    unknown = ArmConfig(
        Arm.WAREHOUSE, "warehouse", (ArmToolConfig("x", "py:some.module:factory"),)
    )
    with pytest.raises(ConfigError, match="TOOL_IMPL_SERVICES"):
        cli.run_needs({Arm.WAREHOUSE: unknown}, [Arm.WAREHOUSE], roles)


def test_a_principal_without_a_needed_block_is_named(
    root: Path, principal: Principal
) -> None:
    with pytest.raises(ConfigError, match=f"{principal.name} for the Fabric"):
        require_environment(
            {Service.FABRIC_SQL: frozenset({principal.role})},
            {principal.role: principal},
            _harness(root),
            {},
        )


def test_cmd_run_requires_only_what_the_run_uses(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    no_credentials: dict[Role, Principal],
) -> None:
    """An arm W run of one question needs the two SQL endpoints, that role's keys
    and the AI Gateway profile, and nothing else: no Genie space and no Neo4j."""
    role = load_questions(root / "eval/questions/questions.yaml").by_id("Q1").role
    args = _run_args(root, tmp_path, "--arms", "W", "--ids", "Q1")
    with pytest.raises(ConfigError) as exc:
        cli.cmd_run(args)
    keys = {*no_credentials[role].credential_keys}
    assert _keys_of(str(exc.value)) == keys | {
        "DATABRICKS_HOST",
        DBX_PATH,
        "FABRIC_SQL_ENDPOINT",
        "DATABRICKS_CONFIG_PROFILE",
    }
    # With them set, the check passes and the run goes on to build its backends.
    for key in keys | {
        "DATABRICKS_WAREHOUSE_ID",
        "FABRIC_SQL_ENDPOINT",
        "DATABRICKS_CONFIG_PROFILE",
    }:
        monkeypatch.setenv(key, SECRET)
    monkeypatch.setenv("DATABRICKS_HOST", HOST)

    def passed_the_check(endpoint: object) -> None:
        raise _PassedCheckError

    monkeypatch.setattr(cli, "databricks_backend", passed_the_check)
    with pytest.raises(_PassedCheckError):
        cli.cmd_run(args)


def test_cmd_run_arm_n_lists_neo4j_keys(
    root: Path, tmp_path: Path, no_credentials: dict[Role, Principal]
) -> None:
    args = _run_args(root, tmp_path, "--arms", "N", "--ids", "Q1")
    with pytest.raises(ConfigError) as exc:
        cli.cmd_run(args)
    listed = _keys_of(str(exc.value))
    assert set(NEO4J_KEYS) <= listed
    assert "PHARMA_GENIE_SPACE_ID" not in listed


def test_cmd_run_arm_d_lists_the_genie_space_without_values(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    no_credentials: dict[Role, Principal],
) -> None:
    """Endpoint names go in the same error as the credentials, and a set value
    is never shown."""
    for name in ("DATABRICKS_HOST", "DATABRICKS_HTTP_PATH", "FABRIC_SQL_ENDPOINT"):
        monkeypatch.setenv(name, SECRET)
    args = _run_args(root, tmp_path, "--arms", "D", "--ids", "Q1")
    with pytest.raises(ConfigError) as exc:
        cli.cmd_run(args)
    message = str(exc.value)
    listed = _keys_of(message)
    assert "PHARMA_GENIE_SPACE_ID" in listed
    assert {"DATABRICKS_HOST", DBX_PATH, "FABRIC_SQL_ENDPOINT"}.isdisjoint(listed)
    # Arm D's guard signs in to the warehouse as every role.
    every_dbx_key = {
        k
        for p in no_credentials.values()
        if p.databricks is not None
        for k in p.databricks.keys
    }
    assert every_dbx_key <= listed
    assert SECRET not in message
