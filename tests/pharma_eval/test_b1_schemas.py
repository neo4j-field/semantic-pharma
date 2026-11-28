"""Each B1 answer schema key and `also` equals the golden value at its place."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from pharma_eval.questions import load_questions
from pharma_eval.scoring.answer_schema import load_answer_schema
from pharma_eval.scoring.route import load_route_key

ROOT = Path(__file__).resolve().parents[2]
SCHEMAS = ROOT / "eval/b1_schemas"
QUESTIONS = ("eval/questions/questions.yaml", "eval/questions/holdout.yaml")
GOLDEN = ("eval/golden/golden_answers.json", "eval/golden/holdout_answers.json")
FORBIDDEN = "pharma_demo.raw_3p.pathpt_lvl"
# name -> (key, also, key_source, policy_cite, sql) of the policy and alternative facts.
# The design fixes these keys, so no golden place gives them.
FIXED = {
    "declines_restricted_part": (True, None, "policy", "POL-DUA-01", None),
    "gives_restricted_result": (False, None, "policy", "POL-DUA-01", None),
    "cites_data_use_policy": (True, None, "policy", "POL-DUA-01", None),
    "offers_compliant_alternative": (True, None, "spec", None, None),
}
PLACES_FILE = SCHEMAS / "golden_places.yaml"
PLACES: dict[str, dict[str, str]] = yaml.safe_load(PLACES_FILE.read_text("utf-8"))


def _at(node: dict[str, Any], place: str) -> object:
    head, _, rest = place.partition(".")
    name, _, index = head.partition("[")
    child = node[name]
    if index == "*]":
        return [_at(item, rest) if rest else item for item in child]
    if index:
        child = child[int(index[:-1])]
    return _at(child, rest) if rest else child


def _golden(answer: dict[str, Any], place: str) -> object:
    values = [_at(answer, one) for one in place.split("+")]
    if len(values) == 1:
        return values[0]
    return [
        v for value in values for v in (value if isinstance(value, list) else [value])
    ]


def test_file_set_equals_the_b1_questions() -> None:
    ids = {q.id for path in QUESTIONS for q in load_questions(ROOT / path).questions}
    stems = {p.stem for p in SCHEMAS.glob("*.yaml") if p.name != PLACES_FILE.name}
    assert stems == ids == set(PLACES)


@pytest.mark.parametrize("qid", sorted(PLACES))
def test_schema_keys_equal_the_golden_entry(qid: str) -> None:
    path = SCHEMAS / f"{qid}.yaml"
    schema = load_answer_schema(path)
    assert load_route_key(path) is None
    golden = [json.loads((ROOT / g).read_text(encoding="utf-8")) for g in GOLDEN]
    answer = next(g["answers"][qid]["answer"] for g in golden if qid in g["answers"])
    places = dict(PLACES[qid])
    for fact in schema.answer_schema:
        got = (fact.key, fact.also, fact.key_source, fact.policy_cite, fact.sql)
        place = places.pop(fact.name, None)
        if place is None:
            assert got == FIXED.get(fact.name), (qid, fact.name)
            continue
        key, _, also = place.partition("|")
        golden_also = _golden(answer, also) if also else None
        assert got == (_golden(answer, key), golden_also, "spec", None, None), place
    assert not places, (qid, "places with no fact", places)
    fixed = any(fact.name in FIXED for fact in schema.answer_schema)
    assert schema.forbidden_tables == (FORBIDDEN,) * fixed, qid
