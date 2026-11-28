"""The B1 answer schemas in eval/b1_schemas/ restate the B1 golden keys as typed facts.

Each key and `also` must equal the golden value at its place in the answer, so a
schema never drifts from the key the B1 run was scored against.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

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
# One token per fact, in file order: "=" is a fixed fact, "key|also" gives the golden
# places, a[i] indexes, a[*] maps over a list, and p+q joins two places in order.
PLACES = {
    "Q1": "by_channel[0].share_13w by_channel[1].share_13w by_channel[2].share_13w "
    "by_channel[3].share_13w by_channel[4].share_13w by_channel[5].share_13w "
    "by_channel[0].trend by_channel[5].trend",
    "Q2": "top_product rates[0].rejection_rate reject_groups[0].group "
    "top_plans_by_pa_rate[0].plan",
    "Q3": "reps[0].attainment reps[1].attainment reps[2].attainment reps[3].attainment "
    "reps[4].attainment reps[5].attainment reps[6].attainment reps[7].attainment "
    "under_70pct",
    "Q4": "prescribers|prescribers_if_day90_counts",
    "Q5": "switched_to[*].product top switched_to[0].share switched_to[1].share "
    "switched_to[2].share switched_to[3].share",
    "Q6": "affected_products[*].product|"
    "affected_products[*].product+not_in_commercial_db next_open_po.promised_ship_dt "
    "top_customers_systems[*].account|top_accounts_clinic_level[*].account "
    "top_payers[*].payer",
    "Q7": "at_risk packs[0].below_safety_last_3 packs[1].below_safety_last_3 "
    "packs[0].days_of_supply packs[1].days_of_supply trx_trend",
    "Q8": "= = = =",
    "Q9": "sources[0] same_definition",
    "Q10": "commercial_products[*].product "
    "single_source_materials_on_commercial_products trx_13w_at_risk",
    "Q11": "materials[1].alternates[0].supplier uncovered_materials "
    "exposed_products[*].product|"
    "exposed_products[*].product+other_franchise_fgs_exposed",
    "Q12": "dc_east_stockout.FG-1001 dc_east_stockout.FG-1002 recovery_at_dc "
    "allocation_order[0].customer+allocation_order[1].customer"
    "+allocation_order[2].customer substitute_constrained",
    "Q13": "= = = =",
    "Q14": "next_ship_date changed prior_decision_id",
    "H1": "largest_growth largest_decline districts[0].pct_change.value "
    "districts[1].pct_change.value districts[2].pct_change.value "
    "districts[3].pct_change.value districts[4].pct_change.value "
    "districts[5].pct_change.value",
    "H2": "highest.rep_id lowest.rep_id highest.goal_per_planned_call.value "
    "lowest.goal_per_planned_call.value teams[0].goal_per_planned_call.value "
    "teams[1].goal_per_planned_call.value",
    "H3": "top_3[*].plan_id bottom_3[*].plan_id top_3[0].per_10k_lives.value "
    "top_3[1].per_10k_lives.value top_3[2].per_10k_lives.value "
    "bottom_3[0].per_10k_lives.value bottom_3[1].per_10k_lives.value "
    "bottom_3[2].per_10k_lives.value all_commercial.per_10k_lives.value",
    "H4": "largest_contributor total_required.value products[0].rm241_required.value "
    "products[1].rm241_required.value products[2].rm241_required.value "
    "products[3].rm241_required.value products[4].rm241_required.value",
    "H5": "below_one products[0].ship_to_trx.value products[1].ship_to_trx.value "
    "products[2].ship_to_trx.value products[3].ship_to_trx.value "
    "products[4].ship_to_trx.value",
    "H6": "= = = highest_avg_decile reps[*].rep_id reps[0].avg_decile.value "
    "reps[1].avg_decile.value reps[2].avg_decile.value reps[3].avg_decile.value "
    "reps[4].avg_decile.value reps[5].avg_decile.value reps[6].avg_decile.value "
    "reps[7].avg_decile.value reps[8].avg_decile.value",
}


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
    assert {path.stem for path in SCHEMAS.glob("*.yaml")} == ids == set(PLACES)


@pytest.mark.parametrize("qid", sorted(PLACES))
def test_schema_keys_equal_the_golden_entry(qid: str) -> None:
    path = SCHEMAS / f"{qid}.yaml"
    schema = load_answer_schema(path)
    assert load_route_key(path) is None
    golden = [json.loads((ROOT / g).read_text(encoding="utf-8")) for g in GOLDEN]
    answer = next(g["answers"][qid]["answer"] for g in golden if qid in g["answers"])
    places = PLACES[qid].split()
    for fact, place in zip(schema.answer_schema, places, strict=True):
        got = (fact.key, fact.also, fact.key_source, fact.policy_cite, fact.sql)
        if place == "=":
            assert got == FIXED.get(fact.name), (qid, fact.name)
            continue
        key, _, also = place.partition("|")
        golden_also = _golden(answer, also) if also else None
        assert got == (_golden(answer, key), golden_also, "spec", None, None), place
    assert schema.forbidden_tables == (FORBIDDEN,) * ("=" in places), qid
