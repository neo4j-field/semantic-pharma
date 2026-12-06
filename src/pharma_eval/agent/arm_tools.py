"""Arm D and arm N tool shapes, stubs and the registry builder for each arm.

The descriptions and input schemas live in pharma_semantic.shared.tool_contract.
Arm D's mirrored tools reuse the schema of their arm N counterpart, as C3 requires.

eval/config/arms.yaml names each tool's implementation. "py:<module>:<attr>" is a
factory that takes the tool name and returns a handler; pharma_eval.agent.arm_adapters
and pharma_semantic.databricks.tools provide them. "stub" returns a C3 error envelope,
for tests and dry runs.
"""

from __future__ import annotations

import importlib
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

from pharma_eval.agent.base_tools import BaseTools
from pharma_eval.agent.config import ArmConfig, ConfigError
from pharma_eval.agent.registry import ToolContext, ToolHandler, ToolRegistry, ToolSpec
from pharma_eval.agent.sql_guard import semantic_fence
from pharma_eval.records import Arm
from pharma_semantic.shared.tool_contract import (
    ARM_D_FIXED_TOOL_SCHEMAS,
    ARM_N_TOOL_SCHEMAS,
    ToolResult,
    ToolSchema,
)

STUB_ERROR = "this tool is a stub in this configuration"
RUN_SQL_FENCED_ARMS = frozenset({Arm.DATABRICKS})
"""Arms whose run_sql refuses the semantic layer, as the arms policies.yaml fences
do, though the auditor does not flag their own tools' reads of it (contract M1)."""


def stub_handler(name: str) -> ToolHandler:
    def handler(tool_input: dict[str, Any], ctx: ToolContext) -> ToolResult:
        return ToolResult(result=None, error=f"{name}: {STUB_ERROR}")

    return handler


def load_factory(impl: str) -> Callable[[str], ToolHandler]:
    """Resolve "py:<module>:<attr>" to a handler factory."""
    try:
        _, module_name, attr = impl.split(":", 2)
    except ValueError as exc:
        raise ConfigError(f"bad impl {impl!r}; expected py:<module>:<attr>") from exc
    module = importlib.import_module(module_name)
    factory = getattr(module, attr, None)
    if not callable(factory):
        raise ConfigError(f"{impl} is not callable")
    return factory  # type: ignore[no-any-return]


def tool_shape(name: str, mirrors: str | None) -> ToolSchema:
    if name in ARM_D_FIXED_TOOL_SCHEMAS:
        return ARM_D_FIXED_TOOL_SCHEMAS[name]
    source = mirrors or name
    if source not in ARM_N_TOOL_SCHEMAS:
        raise ConfigError(f"no input schema for tool {name}")
    description, schema = ARM_N_TOOL_SCHEMAS[source]
    if mirrors:
        description = f"{description} Served by a Unity Catalog function."
    return ToolSchema(description, schema)


@dataclass
class ArmDeps:
    """What an arm's registry needs: the base tools, and the Genie handler for an arm
    with a genie tool."""

    base: BaseTools
    genie_handler: ToolHandler | None = None


def build_registry(arm: ArmConfig, deps: ArmDeps) -> ToolRegistry:
    """The base tools, unless the arm has none, plus the arm's configured tools."""
    registry = ToolRegistry()
    base = deps.base
    if arm.arm in RUN_SQL_FENCED_ARMS and base.fence is None:
        base = replace(base, fence=semantic_fence())
    if arm.base_tools:
        base.register(registry)
    for tool in arm.tools:
        description, schema = tool_shape(tool.name, tool.mirrors)
        if tool.impl == "stub":
            handler = stub_handler(tool.name)
        elif tool.impl == "genie":
            if deps.genie_handler is None:
                raise ConfigError("arm uses genie but no Genie adapter is configured")
            handler = deps.genie_handler
        elif tool.impl.startswith("py:"):
            handler = load_factory(tool.impl)(tool.name)
        else:
            raise ConfigError(f"unknown impl {tool.impl!r} for {tool.name}")
        registry.register(ToolSpec(tool.name, description, schema, handler))
    return registry
