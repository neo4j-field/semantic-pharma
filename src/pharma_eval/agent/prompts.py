"""System prompts, ported from experiment 1 inputs/agent_prompts.py.

The prompts follow the design's one prompt shape. Each arm's tool paragraph names
its tools from the run's arms.yaml, with the description the model sees for each.
Changes from the original:
- Snowflake becomes Databricks, and the Fabric Warehouse becomes a Fabric Lakehouse
  that Databricks reads as the federated catalog supply_demo. Both catalogs are
  reached through the one SQL tool, so the prompt no longer rules out a
  cross-database join.
- No arm is gated, and every arm declines a restricted request.
- Arm N drops the sentence about saving answers to memory unless memory writes are
  turned on, so replicates cannot read each other's answers.

Arm K's prompt is arm W's with the shared knowledge files after the tool paragraph,
less their implementation notes, auditor flags and the items no layer serves yet.
"""

from __future__ import annotations

from fnmatch import fnmatchcase
from hashlib import sha256
from pathlib import Path

import yaml

from pharma_eval.agent.arm_tools import tool_shape
from pharma_eval.agent.config import load_arms_config
from pharma_eval.records import Role
from pharma_semantic.shared.cli_common import DEFAULT_CONFIG
from pharma_semantic.shared.knowledge import REPO_KNOWLEDGE_DIR
from pharma_semantic.shared.tool_contract import BASE_TOOL_SCHEMAS, ROW_LIMIT, TIMEOUT_S
from pharma_settings.resources import DEFAULT_NAMES, ResourceNames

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

KNOWLEDGE_HEADER = "\n\nBusiness knowledge, one YAML file per section:\n"
# The knowledge items neither layer serves yet, as <section>:<key> patterns.
KNOWLEDGE_OPEN_GAPS = frozenset(
    {
        "platforms:*",
        "roles:*",
        "standards:*",
        "teams:*",
        "warehouse_metadata:pharma_demo.core.account",
        "warehouse_metadata:pharma_demo.core.call_act",
        "warehouse_metadata:pharma_demo.core.call_plan",
        "warehouse_metadata:pharma_demo.core.territory",
    }
)
_HIDDEN_KEYS = frozenset({"implementation_note", "auditor_flags"})


def _without_hidden_keys(value: object) -> object:
    if isinstance(value, dict):
        return {
            k: _without_hidden_keys(v) for k, v in value.items() if k not in _HIDDEN_KEYS
        }
    if isinstance(value, list):
        return [_without_hidden_keys(v) for v in value]
    return value


def _item_key(item: object) -> object:
    """An item's key: its first id, name or table field. None for any other value."""
    if not isinstance(item, dict):
        return None
    return next((item[k] for k in ("id", "name", "table") if k in item), None)


def _open_gap(sections: tuple[str, ...], key: object) -> bool:
    ids = [f"{s}:{key}" for s in sections if key is not None]
    return any(fnmatchcase(i, p) for i in ids for p in KNOWLEDGE_OPEN_GAPS)


def _served_file(path: Path) -> str:
    """The file as K sees it. An item's section is its top key or the file stem."""
    data = yaml.safe_load(DEFAULT_NAMES.render(path.read_text(encoding="utf-8")))
    served = {}
    for top, value in data.items():
        sections = (top, path.stem)
        if isinstance(value, dict):
            value = {k: v for k, v in value.items() if not _open_gap(sections, k)}
        elif isinstance(value, list):
            value = [v for v in value if not _open_gap(sections, _item_key(v))]
        served[top] = _without_hidden_keys(value)
    body = yaml.safe_dump(served, sort_keys=False, width=float("inf"), allow_unicode=True)
    return f"# {path.name}\n{body}"


def knowledge_text() -> str:
    """Every shared knowledge file as arm K's prompt carries it."""
    files = sorted(REPO_KNOWLEDGE_DIR.glob("*.yaml"))
    return "\n".join(_served_file(p) for p in files).rstrip()


def knowledge_snapshot() -> str:
    """The layer_snapshot of arm K's records: the hash of its knowledge text."""
    return "sha256:" + sha256(knowledge_text().encode()).hexdigest()


def _tool_paragraph(prompt_name: str, arms_config: Path) -> str:
    """One line per tool of the arm with this prompt name: its name and purpose."""
    arms = load_arms_config(arms_config).values()
    try:
        [arm] = [a for a in arms if a.prompt == prompt_name]
    except ValueError as exc:
        raise ValueError(f"unknown prompt {prompt_name!r}") from exc
    shapes = dict(BASE_TOOL_SCHEMAS)
    shapes |= {t.name: tool_shape(t.name, t.mirrors) for t in arm.tools}
    return "\n".join(f"- {name}: {shape.description}" for name, shape in shapes.items())


def system_prompt(
    prompt_name: str,
    as_of: str = DEFAULT_AS_OF,
    *,
    memory_writes: bool = False,
    arms_config: Path = ARMS_CONFIG,
) -> str:
    """The full system prompt for an arm's prompt name from arms.yaml."""
    tools = _tool_paragraph(prompt_name, arms_config)
    if prompt_name == "neo4j" and memory_writes:
        tools += "\n" + NEO4J_MEMORY_SENTENCE.lstrip()
    if prompt_name == "knowledge":
        tools += KNOWLEDGE_HEADER + knowledge_text()
    base = BASE_TEMPLATE.format(as_of=as_of, row_limit=ROW_LIMIT, timeout_s=TIMEOUT_S)
    return ResourceNames.from_env().physical(base + tools + FINAL_ANSWER)


def user_message(role: Role, question: str) -> str:
    """The first user turn: the requester's role and the question together."""
    return f"Requester role: {role.value}\n\nQuestion: {question}"
