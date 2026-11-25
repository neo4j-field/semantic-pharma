"""The committed rendered Cypher files equal a fresh render, byte for byte.

``test_cypher`` compares the parsed statements. This test also catches changes
to comments, order and whitespace.
"""

from __future__ import annotations

import pytest

from pharma_semantic.neo4j import cypher

RENDERED = {cypher.SCHEMA_FILE: cypher.render_schema(), **cypher.render_load_parts()}


@pytest.mark.parametrize("name", sorted(RENDERED))
def test_committed_file_matches_a_fresh_render(name: str) -> None:
    committed = (cypher.CYPHER_DIR / name).read_text(encoding="utf-8")
    assert committed == RENDERED[name], f"semantic/neo4j/{name} differs"
