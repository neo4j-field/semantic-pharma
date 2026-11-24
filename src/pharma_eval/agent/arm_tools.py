"""Arm D and arm N tool definitions, stubs and the registry builder for each arm.

The input schemas follow the inputs agent B sent in the original experiment 1
transcripts, because the original tools.yaml lists names only. Arm D's mirrored
tools reuse the schema of their arm N counterpart, as C3 requires.

eval/config/arms.yaml names each tool's implementation. "py:<module>:<attr>" is a
factory that takes the tool name and returns a handler; pharma_eval.agent.arm_adapters
and pharma_semantic.databricks.tools provide them. "stub" returns a C3 error envelope,
for tests and dry runs.
"""

from __future__ import annotations

import importlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pharma_eval.agent.base_tools import BaseTools
from pharma_eval.agent.config import ArmConfig, ConfigError
from pharma_eval.agent.genie import GENIE_ASK_DESCRIPTION, GENIE_ASK_SCHEMA
from pharma_eval.agent.registry import ToolContext, ToolHandler, ToolRegistry, ToolSpec
from pharma_semantic.shared.tool_contract import ToolResult

STUB_ERROR = "this tool is a stub in this configuration"


def _schema(properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": False,
    }


_ROLE = {"type": "string", "description": "The requester role."}

# The sets in semantic/shared/knowledge/reference_sets.yaml. A test keeps them in step.
REFERENCE_SETS: tuple[str, ...] = (
    "supply_contracts",
    "dc_service_regions",
    "list_prices",
    "lead_times",
    "approved_substitutes",
    "prior_decisions",
    "market_definition",
    "reject_codes",
    "channels",
    "territories",
    "ndc_crosswalk",
)

ARM_N_SCHEMAS: dict[str, tuple[str, dict[str, Any]]] = {
    "get_context": (
        "Get the business context for a question: the entities, metrics, tables, "
        "business rules and policies that apply, and any related prior decisions.",
        _schema(
            {
                "question": {"type": "string"},
                "role": _ROLE,
                "focus": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional topics to focus the context on.",
                },
            },
            ["question", "role"],
        ),
    ),
    "trace_supply_exposure": (
        "Trace a supplier's exposure through materials and the bill of materials to "
        "finished goods, products and customers.",
        _schema(
            {"supplier_id": {"type": "string"}, "material_id": {"type": "string"}},
            ["supplier_id"],
        ),
    ),
    "get_lead_times": (
        "Get the lead times from a material to a finished good at the distribution "
        "centers.",
        _schema(
            {"material_id": {"type": "string"}, "finished_good": {"type": "string"}},
            ["material_id", "finished_good"],
        ),
    ),
    "get_reference": (
        "Get a reference data set that the warehouses do not hold, optionally filtered "
        "by key.",
        _schema(
            {
                "set_name": {"type": "string", "enum": list(REFERENCE_SETS)},
                "key": {"type": "string"},
            },
            ["set_name"],
        ),
    ),
    "check_policy": (
        "Check the data-use policies that apply to a set of tables for a role and a "
        "purpose. Returns whether the use is allowed and the compliant alternative.",
        _schema(
            {
                "tables": {"type": "array", "items": {"type": "string"}},
                "role": _ROLE,
                "purpose": {"type": "string"},
            },
            ["tables", "role", "purpose"],
        ),
    ),
}

UC_DESCRIBE = (
    "Describe a Unity Catalog object in the semantic layer: a table, a metric view or "
    "a function, with its comments, tags and definition.",
    _schema(
        {
            "object": {
                "type": "string",
                "description": (
                    "Full object name, for example pharma_semantic.metrics.x."
                ),
            }
        },
        ["object"],
    ),
)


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


def tool_shape(name: str, mirrors: str | None) -> tuple[str, dict[str, Any]]:
    if name == "uc_describe":
        return UC_DESCRIBE
    if name == "genie_ask":
        return GENIE_ASK_DESCRIPTION, GENIE_ASK_SCHEMA
    source = mirrors or name
    if source not in ARM_N_SCHEMAS:
        raise ConfigError(f"no input schema for tool {name}")
    description, schema = ARM_N_SCHEMAS[source]
    if mirrors:
        description = f"{description} Served by a Unity Catalog function."
    return description, schema


@dataclass
class ArmDeps:
    """What an arm's registry needs. genie is built only for arm D."""

    base: BaseTools
    genie_handler: ToolHandler | None = None


def build_registry(arm: ArmConfig, deps: ArmDeps) -> ToolRegistry:
    """Base tools plus the arm's configured tools."""
    registry = ToolRegistry()
    deps.base.register(registry)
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
