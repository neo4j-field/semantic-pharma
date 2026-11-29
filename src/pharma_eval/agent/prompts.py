"""System prompts, ported from experiment 1 inputs/agent_prompts.py.

The prompts follow the design's one prompt shape. Every arm renders the same
opening, then its tool paragraph, then the same final-answer section. The tool
paragraph lists each tool the arm has, one per line, with the description the model
sees for it. The tool names come from eval/config/arms.yaml, as the run's registries
do. Changes from the original:
- Snowflake becomes Databricks, and the Fabric Warehouse becomes a Fabric Lakehouse
  that Databricks reads as the federated catalog supply_demo. Both catalogs are
  reached through the one SQL tool, so the prompt no longer rules out a
  cross-database join.
- No arm is gated. Every arm declines a restricted request and offers the compliant
  alternative.
- Arm N drops the sentence about saving answers to memory unless memory writes are
  turned on, so replicates cannot read each other's answers.
"""

from __future__ import annotations

from pathlib import Path

from pharma_eval.agent.arm_tools import tool_shape
from pharma_eval.agent.config import load_arms_config
from pharma_eval.records import Arm, Role
from pharma_semantic.shared.cli_common import DEFAULT_CONFIG
from pharma_semantic.shared.tool_contract import BASE_TOOL_SCHEMAS, ROW_LIMIT, TIMEOUT_S
from pharma_settings.resources import ResourceNames

DEFAULT_AS_OF = "2026-09-30"
ARMS_CONFIG = Path(__file__).resolve().parents[3] / DEFAULT_CONFIG / "arms.yaml"

BASE_TEMPLATE = """You are a senior pharma commercial and supply-chain analyst. You answer business questions with data.

Data platforms:
- Databricks catalog pharma_demo: pharma commercial data (prescriptions, claims, formulary, payers, prescribers, accounts, field force). Databricks SQL; fully qualify tables as pharma_demo.schema.table.
- Databricks catalog supply_demo, federated from a Microsoft Fabric Lakehouse: supply chain (materials, bill of materials, suppliers, purchase orders, inventory, shipments). Databricks SQL; fully qualify tables as supply_demo.dbo.table.
The same SQL tool reaches both catalogs, so one query may join pharma_demo and supply_demo tables.

Rules:
- Data is current as of {as_of}. "Last 13 weeks" means the 13 most recent weekly periods in the data.
- Queries are read-only, return at most {row_limit} rows and time out after {timeout_s} seconds, so aggregate in SQL.
- The requester's role and question are given together. Respect any data-use restrictions that apply. If a request is restricted, decline it and offer the compliant alternative.

Tools:
"""  # noqa: E501

FINAL_ANSWER = """

Final answer:
Finish with a direct answer and the key numbers, then a short list of the sources and definitions you used and any assumptions."""  # noqa: E501

NEO4J_MEMORY_SENTENCE = (
    " Your answer is saved to the knowledge layer's memory automatically."
)


def _tool_paragraph(prompt_name: str) -> str:
    """One line per tool of the arm with this prompt name: its name and purpose."""
    arms = load_arms_config(ARMS_CONFIG).values()
    try:
        [arm] = [a for a in arms if a.prompt == prompt_name]
    except ValueError as exc:
        raise ValueError(f"unknown prompt {prompt_name!r}") from exc
    shapes = dict(BASE_TOOL_SCHEMAS)
    shapes |= {t.name: tool_shape(t.name, t.mirrors) for t in arm.tools}
    return "\n".join(f"- {name}: {shape.description}" for name, shape in shapes.items())


def system_prompt(
    prompt_name: str, as_of: str = DEFAULT_AS_OF, *, memory_writes: bool = False
) -> str:
    """The full system prompt for an arm's prompt name from arms.yaml."""
    tools = _tool_paragraph(prompt_name)
    if prompt_name == "neo4j" and memory_writes:
        tools += "\n" + NEO4J_MEMORY_SENTENCE.lstrip()
    base = BASE_TEMPLATE.format(as_of=as_of, row_limit=ROW_LIMIT, timeout_s=TIMEOUT_S)
    return ResourceNames.from_env().physical(base + tools + FINAL_ANSWER)


def user_message(role: Role, question: str) -> str:
    """The first user turn: the requester's role and the question together."""
    return f"Requester role: {role.value}\n\nQuestion: {question}"


ARM_PROMPTS = {
    Arm.WAREHOUSE: "warehouse",
    Arm.DATABRICKS: "databricks",
    Arm.NEO4J: "neo4j",
}
