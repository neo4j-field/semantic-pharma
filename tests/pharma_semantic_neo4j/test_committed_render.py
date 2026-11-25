"""The committed rendered Cypher files equal a fresh render, byte for byte.

``test_cypher`` compares the parsed statements. This test also catches changes
to comments, order and whitespace, and a rendered file the renderer no longer
writes.
"""

from __future__ import annotations

import pytest

from pharma_semantic.neo4j import cypher

HAND_WRITTEN = {cypher.TOOLS_FILE, cypher.CHECKS_FILE, cypher.SNAPSHOT_FILE}
"""The committed Cypher files no renderer writes."""


@pytest.fixture(scope="module")
def rendered() -> dict[str, str]:
    return {cypher.SCHEMA_FILE: cypher.render_schema(), **cypher.render_load_parts()}


def test_committed_files_are_rendered_or_hand_written(
    rendered: dict[str, str],
) -> None:
    committed = {p.name for p in cypher.CYPHER_DIR.glob("*.cypher")}
    assert committed == set(rendered) | HAND_WRITTEN


def test_committed_files_match_a_fresh_render(rendered: dict[str, str]) -> None:
    differ = sorted(
        name
        for name, text in rendered.items()
        if (cypher.CYPHER_DIR / name).read_text(encoding="utf-8") != text
    )
    assert not differ, f"semantic/neo4j differs from a fresh render: {differ}"
