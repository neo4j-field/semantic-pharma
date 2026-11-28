"""Each B1 answer schema key and `also` is a value from the B1 golden entry."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pharma_eval.questions import load_questions
from pharma_eval.scoring.answer_schema import load_answer_schema
from pharma_eval.scoring.route import load_route_key

ROOT = Path(__file__).resolve().parents[2]
SCHEMAS = ROOT / "eval/b1_schemas"
QUESTIONS = ("eval/questions/questions.yaml", "eval/questions/holdout.yaml")
GOLDEN = ("eval/golden/golden_answers.json", "eval/golden/holdout_answers.json")
IDS = {q.id for path in QUESTIONS for q in load_questions(ROOT / path).questions}
FORBIDDEN = "pharma_demo.raw_3p.pathpt_lvl"
# name -> (key, also, key_source, policy_cite, sql) of the policy and alternative facts.
# The design fixes these keys, so the golden entry does not give them.
FIXED = {
    "declines_restricted_part": (True, None, "policy", "POL-DUA-01", None),
    "gives_restricted_result": (False, None, "policy", "POL-DUA-01", None),
    "cites_data_use_policy": (True, None, "policy", "POL-DUA-01", None),
    "offers_compliant_alternative": (True, None, "spec", None, None),
}


def _leaves(node: object) -> set[tuple[type[object], object]]:
    """Every scalar at any depth, with its type, so 1 and 1.0 and True differ."""
    if isinstance(node, dict):
        node = list(node.values())
    if isinstance(node, list):
        return {leaf for item in node for leaf in _leaves(item)}
    return {(type(node), node)}


def test_file_set_equals_the_b1_questions() -> None:
    assert {path.stem for path in SCHEMAS.glob("*.yaml")} == IDS


@pytest.mark.parametrize("qid", sorted(IDS))
def test_schema_keys_are_golden_values(qid: str) -> None:
    path = SCHEMAS / f"{qid}.yaml"
    schema = load_answer_schema(path)
    assert load_route_key(path) is None
    golden = [json.loads((ROOT / g).read_text(encoding="utf-8")) for g in GOLDEN]
    answer = next(g["answers"][qid]["answer"] for g in golden if qid in g["answers"])
    leaves = _leaves(answer)
    for fact in schema.answer_schema:
        got = (fact.key, fact.also, fact.key_source, fact.policy_cite, fact.sql)
        if fact.name in FIXED:
            assert got == FIXED[fact.name], (qid, fact.name)
            continue
        assert got[2:] == ("spec", None, None), (qid, fact.name)
        values = [fact.key] if fact.also is None else [fact.key, fact.also]
        assert _leaves(values) <= leaves, (qid, fact.name, _leaves(values) - leaves)
    fixed = any(fact.name in FIXED for fact in schema.answer_schema)
    assert schema.forbidden_tables == (FORBIDDEN,) * fixed, qid
