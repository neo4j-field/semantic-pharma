"""The Cypher statements of the layer, kept as reviewed files in ``semantic/neo4j/``.

Each file holds named statements. A line ``// name: <name>`` starts a statement,
and the statement runs to the next such line. Values always travel as parameters.
No statement text is ever built from data.

The schema, node upserts, relationship upserts and pruning statements are
rendered from the graph model in ``model.py``. The tool, check and snapshot
statements are written by hand.
"""

from __future__ import annotations

import re
from functools import cache
from pathlib import Path

from pharma_semantic.neo4j.model import (
    INDEXES,
    NODE_SPECS,
    REL_SPECS,
    SUPERSEDED_CONSTRAINTS,
    UNIQUE_PROPS,
    NodeSpec,
    RelSpec,
)

CYPHER_DIR = Path(__file__).resolve().parents[3] / "semantic" / "neo4j"
SCHEMA_FILE = "schema.cypher"
LOAD_FILE = "load.cypher"
LOAD_PARTS = ("load_nodes.cypher", "load_relationships.cypher", "load_prune.cypher")
TOOLS_FILE = "tools.cypher"
CHECKS_FILE = "checks.cypher"
SNAPSHOT_FILE = "snapshot.cypher"
QUERY_FILES = (SCHEMA_FILE, LOAD_FILE, TOOLS_FILE, CHECKS_FILE, SNAPSHOT_FILE)

_NAME_LINE = re.compile(r"^// name: (\S+)\s*$")


class CypherFileError(ValueError):
    """A Cypher file is missing, has a duplicate name or lacks a statement."""


def parse_named(text: str, where: str) -> dict[str, str]:
    """Split a file into ``{name: statement}``.

    Lines before the first name are a header. Comment lines at the start and end
    of a statement document it in the file and are left out of the statement, so
    every statement starts with ``CYPHER 25``.
    """
    out: dict[str, str] = {}
    name: str | None = None
    body: list[str] = []

    def flush() -> None:
        if name is None:
            return
        lines = [line.rstrip() for line in body]
        while lines and (not lines[0].strip() or lines[0].lstrip().startswith("//")):
            lines.pop(0)
        while lines and (not lines[-1].strip() or lines[-1].lstrip().startswith("//")):
            lines.pop()
        statement = "\n".join(lines)
        if not statement:
            raise CypherFileError(f"{where}: statement {name} is empty")
        out[name] = statement

    for line in text.splitlines():
        if match := _NAME_LINE.match(line):
            flush()
            name = match.group(1)
            if name in out:
                raise CypherFileError(f"{where}: duplicate statement {name}")
            body = []
        elif name is not None:
            body.append(line)
    flush()
    return out


@cache
def load_file(file: str, root: Path = CYPHER_DIR) -> dict[str, str]:
    path = root / file
    parts = (
        [root / name for name in LOAD_PARTS]
        if file == LOAD_FILE and (root / LOAD_PARTS[0]).exists()
        else [path]
    )
    try:
        text = "\n".join(part.read_text(encoding="utf-8") for part in parts)
    except FileNotFoundError as exc:
        raise CypherFileError(f"missing Cypher file {exc.filename}") from exc
    return parse_named(text, str(path))


def query(file: str, name: str, root: Path = CYPHER_DIR) -> str:
    statements = load_file(file, root)
    try:
        return statements[name]
    except KeyError as exc:
        raise CypherFileError(f"{file}: no statement named {name}") from exc


def all_statements(root: Path = CYPHER_DIR) -> dict[tuple[str, str], str]:
    return {
        (file, name): text
        for file in QUERY_FILES
        for name, text in load_file(file, root).items()
    }


# ---------------------------------------------------------------- rendering


def _snake(label: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", label).lower()


def node_statement_name(spec: NodeSpec) -> str:
    return f"node_{spec.label}"


def prune_statement_name(spec: NodeSpec) -> str:
    return f"prune_{spec.label}"


def rel_statement_name(spec: RelSpec) -> str:
    return f"rel_{spec.type}_{spec.start}_{spec.end}"


CONCEPT_REL_STATEMENT = "rel_concept_to_concept"

_SCHEMA_HEADER = """\
// Constraints and indexes for the pharma knowledge layer.
// Rendered from src/pharma_semantic/neo4j/model.py by `pharma-neo render`.
// Do not edit by hand. A test checks this file against the model.
// Every node label has one key property with a uniqueness constraint.
// Concept and DataProduct are keyed by their stable id. Their names are unique too.
// The drop statements come first. They remove constraint names that older schemas
// created, so a database built before the id keys gets the current constraints.
"""

_LOAD_HEADER = """\
// Batched, idempotent load statements for the pharma knowledge layer.
// Rendered from src/pharma_semantic/neo4j/model.py by `pharma-neo render`.
// Do not edit by hand. A test checks this file against the model.
// Each statement takes $rows. Nodes MERGE on their constrained key only.
// Concept and DataProduct MERGE on their stable id and SET their name, so a
// rename updates the node in place and keeps its relationships.
// Relationships MERGE between endpoints that are already bound.
// Each prune statement takes $keys, the plan's keys for its label, and deletes
// the nodes of that label the plan does not hold, with their relationships.
"""


def _unique_constraints() -> list[tuple[str, str, str]]:
    """``(name, label, property)`` for every constraint the schema creates."""
    unique = [(s.label, s.key, "key") for s in NODE_SPECS]
    unique += [(label, prop, "unique") for label, prop in UNIQUE_PROPS]
    return [
        (f"{_snake(label)}_{_snake(prop)}_{suffix}", label, prop)
        for label, prop, suffix in unique
    ]


def constraint_names() -> list[str]:
    """The name of every constraint the schema creates, in schema order."""
    return [name for name, _, _ in _unique_constraints()]


def render_schema() -> str:
    """The schema: drop each superseded constraint, then create the current ones.

    The drops come first so that a database built with an older schema ends up
    with the current constraint names. See ``SUPERSEDED_CONSTRAINTS``.
    """
    parts = [_SCHEMA_HEADER]
    current = set(constraint_names())
    for name in SUPERSEDED_CONSTRAINTS:
        if name in current:
            raise CypherFileError(f"superseded constraint {name} is still created")
        parts.append(
            f"// name: drop_constraint_{name}\n"
            f"CYPHER 25\n"
            f"DROP CONSTRAINT {name} IF EXISTS\n"
        )
    for name, label, prop in _unique_constraints():
        parts.append(
            f"// name: constraint_{name}\n"
            f"CYPHER 25\n"
            f"CREATE CONSTRAINT {name} IF NOT EXISTS\n"
            f"FOR (n:{label}) REQUIRE n.{prop} IS UNIQUE\n"
        )
    for label, prop in INDEXES:
        name = f"{_snake(label)}_{_snake(prop)}_index"
        parts.append(
            f"// name: index_{name}\n"
            f"CYPHER 25\n"
            f"CREATE INDEX {name} IF NOT EXISTS\n"
            f"FOR (n:{label}) ON (n.{prop})\n"
        )
    return "\n".join(parts)


def render_load() -> str:
    keys = {s.label: s.key for s in NODE_SPECS}
    parts = [_LOAD_HEADER]
    for spec in NODE_SPECS:
        parts.append(
            f"// name: {node_statement_name(spec)}\n"
            f"CYPHER 25\n"
            f"UNWIND $rows AS row\n"
            f"MERGE (n:{spec.label} {{{spec.key}: row.key}})\n"
            f"SET n += row.props\n"
        )
    for rel in REL_SPECS:
        merge = f" {{{rel.merge_prop}: row.merge}}" if rel.merge_prop else ""
        parts.append(
            f"// name: {rel_statement_name(rel)}\n"
            f"CYPHER 25\n"
            f"UNWIND $rows AS row\n"
            f"MATCH (a:{rel.start} {{{keys[rel.start]}: row.start}})\n"
            f"MATCH (b:{rel.end} {{{keys[rel.end]}: row.end}})\n"
            f"MERGE (a)-[r:{rel.type}{merge}]->(b)\n"
            f"SET r += row.props\n"
        )
    parts.append(
        f"// name: {CONCEPT_REL_STATEMENT}\n"
        "// Concept-to-concept relationship types come from domain.yaml.\n"
        "CYPHER 25\n"
        "UNWIND $rows AS row\n"
        f"MATCH (a:Concept {{{keys['Concept']}: row.start}})\n"
        f"MATCH (b:Concept {{{keys['Concept']}: row.end}})\n"
        "MERGE (a)-[:$(row.type)]->(b)\n"
    )
    for spec in NODE_SPECS:
        parts.append(
            f"// name: {prune_statement_name(spec)}\n"
            f"CYPHER 25\n"
            f"MATCH (n:{spec.label})\n"
            f"WHERE n.{spec.key} IS NULL OR NOT n.{spec.key} IN $keys\n"
            f"DETACH DELETE n\n"
        )
    return "\n".join(parts)


def render_load_parts() -> dict[str, str]:
    text = render_load()
    relationships = text.index(f"// name: {rel_statement_name(REL_SPECS[0])}\n")
    prune = text.index(f"// name: {prune_statement_name(NODE_SPECS[0])}\n")
    parts = (
        text[:relationships],
        _LOAD_HEADER + "\n" + text[relationships:prune],
        _LOAD_HEADER + "\n" + text[prune:],
    )
    return {
        name: part.rstrip() + "\n"
        for name, part in zip(LOAD_PARTS, parts, strict=True)
    }


def write_rendered(root: Path = CYPHER_DIR) -> list[Path]:
    root.mkdir(parents=True, exist_ok=True)
    written = []
    for file, text in {SCHEMA_FILE: render_schema(), **render_load_parts()}.items():
        path = root / file
        path.write_text(text, encoding="utf-8")
        written.append(path)
    load_file.cache_clear()
    return written
