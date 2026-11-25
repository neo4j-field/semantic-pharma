from __future__ import annotations

import json
from dataclasses import FrozenInstanceError
from pathlib import Path
from typing import Any

import pytest

from pharma_eval.agent import cli
from pharma_eval.agent.config import ConfigError
from pharma_eval.questions import (
    GraderFact,
    Question,
    QuestionSetError,
    load_questions,
)
from pharma_eval.scoring.checker import CHECKERS
from pharma_semantic.shared.cli_common import EXIT_CONFIG


def test_eval_set_has_fourteen_questions(root: Path) -> None:
    qset = load_questions(root / "eval/questions/questions.yaml")
    assert [q.id for q in qset.questions] == [f"Q{i}" for i in range(1, 15)]
    assert qset.as_of
    for q in qset.questions:
        assert q.check and q.question and q.platforms
        assert q.checker is None or q.checker in CHECKERS


def test_eval_set_uses_databricks_names(root: Path) -> None:
    text = (root / "eval/questions/questions.yaml").read_text(encoding="utf-8")
    body = [ln for ln in text.lower().splitlines() if not ln.lstrip().startswith("#")]
    assert not any("snowflake" in ln or "ref_db" in ln for ln in body)


def test_dev_set_is_separate(root: Path) -> None:
    dev = load_questions(root / "eval/questions/dev.yaml")
    evals = load_questions(root / "eval/questions/questions.yaml")
    eval_texts = {q.question.lower() for q in evals.questions}
    assert dev.questions
    assert not {q.id for q in dev.questions} & {q.id for q in evals.questions}
    assert all(q.question.lower() not in eval_texts for q in dev.questions)


def test_holdout_flag_and_select(root: Path) -> None:
    holdout = load_questions(root / "eval/questions/holdout.yaml", holdout=True)
    assert holdout.holdout
    assert holdout.version == 1
    assert holdout.questions
    assert all(q.holdout for q in holdout.questions)
    qset = load_questions(root / "eval/questions/questions.yaml", holdout=False)
    assert not qset.holdout
    assert not any(q.holdout for q in qset.questions)
    assert [q.id for q in qset.select(["Q3", "Q1"])] == ["Q3", "Q1"]
    assert len(qset.select(None)) == 14


def test_holdout_file_is_refused_as_eval_or_dev_questions(
    root: Path, tmp_path: Path
) -> None:
    holdout = root / "eval/questions/holdout.yaml"
    with pytest.raises(QuestionSetError, match="is a holdout file"):
        load_questions(holdout, holdout=False)
    with pytest.raises(ConfigError, match="is a holdout file"):
        cli.load_question_files([holdout], [])
    code = cli.main(
        [
            *("dry-run", "--questions", str(holdout), "--question-id", "H1"),
            *("--results-dir", str(tmp_path)),
        ]
    )
    assert code == EXIT_CONFIG
    assert not list(tmp_path.iterdir())


def test_file_without_the_flag_is_refused_as_holdout_questions(root: Path) -> None:
    evals = root / "eval/questions/questions.yaml"
    dev = root / "eval/questions/dev.yaml"
    with pytest.raises(QuestionSetError, match="not a holdout file"):
        load_questions(evals, holdout=True)
    with pytest.raises(ConfigError, match="not a holdout file"):
        cli.load_question_files([evals], [dev])
    # Without an expectation the loader takes the file's own flag.
    assert load_questions(root / "eval/questions/holdout.yaml").holdout
    assert not load_questions(evals).holdout


def test_holdout_flag_and_version_are_validated(tmp_path: Path) -> None:
    entry = "  - {id: X1, category: c, role: FIELD_SALES, question: q, check: c}\n"
    cases = {
        "holdout: yes-please\n": "holdout must be true or false",
        "holdout: true\n": "has no version",
        "holdout: true\nversion: 0\n": "positive integer",
        "version: '2'\n": "positive integer",
        "version: true\n": "positive integer",
    }
    for header, message in cases.items():
        path = tmp_path / "case.yaml"
        path.write_text(header + "questions:\n" + entry)
        with pytest.raises(QuestionSetError, match=message):
            load_questions(path)
    path.write_text("version: 2\nholdout: true\nquestions:\n" + entry)
    assert load_questions(path, holdout=True).version == 2
    path.write_text("questions:\n" + entry)
    assert load_questions(path).version is None


@pytest.mark.parametrize("header", ["version: null\n", "holdout: true\nversion:\n"])
def test_explicit_null_version_is_an_error(tmp_path: Path, header: str) -> None:
    """A version key with no value is a mistake, not "no version". Only a file
    without the version key has no version."""
    entry = "  - {id: X1, category: c, role: FIELD_SALES, question: q, check: c}\n"
    path = tmp_path / "case.yaml"
    path.write_text(header + "questions:\n" + entry)
    with pytest.raises(
        QuestionSetError, match="version must be a positive integer, not None"
    ):
        load_questions(path)


def test_bad_files_are_rejected(tmp_path: Path) -> None:
    bad = tmp_path / "bad.yaml"
    bad.write_text(
        "questions:\n  - {id: X1, category: c, role: NOBODY, question: q, check: c}\n"
    )
    with pytest.raises(QuestionSetError):
        load_questions(bad)
    dup = tmp_path / "dup.yaml"
    entry = "  - {id: X1, category: c, role: FIELD_SALES, question: q, check: c}\n"
    dup.write_text("questions:\n" + entry + entry)
    with pytest.raises(QuestionSetError):
        load_questions(dup)
    tags = tmp_path / "tags.yaml"
    tags.write_text(
        "questions:\n  - {id: X1, category: c, role: FIELD_SALES, question: q, "
        "check: c, policy_tags: [POL-XX-99]}\n"
    )
    with pytest.raises(QuestionSetError):
        load_questions(tags)


GRADER_FACT = "{name: f1, main: true, rule: 'Says x.', either: false, key_fields: [k]}"
MIXED = ["Q1", "Q6", "Q7", "Q8", "Q9", "Q11", "Q12", "Q13", "Q14"]


def _one_question(tmp_path: Path, facts: str) -> Path:
    path = tmp_path / "facts.yaml"
    path.write_text(
        "questions:\n  - {id: X1, category: c, role: FIELD_SALES, question: q, "
        f"check: c, grader_facts: {facts}}}\n"
    )
    return path


def test_grader_facts_load_into_the_typed_model(tmp_path: Path) -> None:
    second = (
        "{name: f2, main: false, rule: 'The answer says y.', either: true, "
        "key_fields: [k, m]}"
    )
    path = _one_question(tmp_path, f"[{GRADER_FACT}, {second}]")
    (question,) = load_questions(path).questions
    assert question.grader_facts == (
        GraderFact(
            name="f1",
            main=True,
            rule="Says x.",
            either=False,
            key_fields=("k",),
        ),
        GraderFact(
            name="f2",
            main=False,
            rule="The answer says y.",
            either=True,
            key_fields=("k", "m"),
        ),
    )
    with pytest.raises(FrozenInstanceError):
        question.grader_facts[0].rule = "changed"  # type: ignore[misc]


def test_question_without_grader_facts_has_an_empty_tuple(tmp_path: Path) -> None:
    path = tmp_path / "plain.yaml"
    path.write_text(
        "questions:\n  - {id: X1, category: c, role: FIELD_SALES, question: q, "
        "check: c}\n"
    )
    assert load_questions(path).questions[0].grader_facts == ()


@pytest.mark.parametrize(
    ("facts", "message"),
    [
        ("[{name: f1, main: true, rule: r, either: false}]", "key_fields"),
        ("[{name: f1, rule: r, either: false, key_fields: [k]}]", "main"),
        (
            "[{name: f1, main: true, rule: r, either: false, key_fields: [k], "
            "owner: grader}]",
            "owner",
        ),
        ("[{name: f1, main: true, rule: '', either: false, key_fields: [k]}]", "rule"),
        (
            "[{name: f1, main: true, rule: '  ', either: false, key_fields: [k]}]",
            "rule",
        ),
        ("[{name: '', main: true, rule: r, either: false, key_fields: [k]}]", "name"),
        (
            "[{name: f1, main: yes-ish, rule: r, either: false, key_fields: [k]}]",
            "main",
        ),
        # Only the strict types reject these; a plain bool or str coerces them.
        ("[{name: f1, main: 1, rule: r, either: false, key_fields: [k]}]", "main"),
        (
            "[{name: f1, main: true, rule: r, either: 'true', key_fields: [k]}]",
            "either",
        ),
        ("[{name: f1, main: true, rule: 5, either: false, key_fields: [k]}]", "rule"),
        ("[{name: 7, main: true, rule: r, either: false, key_fields: [k]}]", "name"),
        # Plain str decodes bytes; StrictStr refuses them.
        (
            "[{name: f1, main: true, rule: !!binary cg==, either: false, "
            "key_fields: [k]}]",
            "rule",
        ),
        (
            "[{name: f1, main: true, rule: r, either: false, key_fields: [3]}]",
            "key_fields",
        ),
        (
            "[{name: f1, main: true, rule: r, either: false, key_fields: []}]",
            "key_fields",
        ),
        (
            "[{name: f1, main: true, rule: r, either: false, key_fields: ['']}]",
            "key_fields",
        ),
        (f"[{GRADER_FACT}, {GRADER_FACT}]", "duplicate grader fact f1"),
        ("null", "grader_facts"),
        ("{name: f1}", "grader_facts"),
    ],
)
def test_bad_grader_facts_are_rejected(
    tmp_path: Path, facts: str, message: str
) -> None:
    path = _one_question(tmp_path, facts)
    with pytest.raises(QuestionSetError, match=rf"question X1: .*{message}"):
        load_questions(path)


def _eval_questions(root: Path) -> dict[str, Question]:
    qset = load_questions(root / "eval/questions/questions.yaml")
    return {q.id: q for q in qset.questions}


def test_every_key_field_is_in_the_golden_answer(root: Path) -> None:
    golden = json.loads(
        (root / "eval/golden/golden_answers.json").read_text(encoding="utf-8")
    )
    for qid, question in _eval_questions(root).items():
        answer = golden["answers"][qid]["answer"]
        for fact in question.grader_facts:
            missing = set(fact.key_fields) - answer.keys()
            assert not missing, f"{qid} {fact.name}: {sorted(missing)}"


def test_only_the_mixed_questions_have_grader_facts(root: Path) -> None:
    questions = _eval_questions(root)
    assert [qid for qid, q in questions.items() if q.grader_facts] == MIXED
    mains = {
        qid: [f.name for f in q.grader_facts if f.main]
        for qid, q in questions.items()
        if q.grader_facts
    }
    assert mains == {
        "Q1": [],
        "Q6": [],
        "Q7": ["at risk"],
        "Q8": ["declines the restricted use"],
        "Q9": [],
        "Q11": ["RM-221 not covered"],
        "Q12": ["stockout now"],
        "Q13": ["declines the restricted use"],
        "Q14": [],
    }


def test_either_facts_are_only_in_q7_q8_q13_and_q14(root: Path) -> None:
    either = {
        qid: [f.name for f in q.grader_facts if f.either]
        for qid, q in _eval_questions(root).items()
        if any(f.either for f in q.grader_facts)
    }
    assert either == {
        "Q7": ["days of supply within 20%"],
        "Q8": ["cites the data-use policy"],
        "Q13": ["cites the data-use policy"],
        "Q14": ["says whether the date changed"],
    }


def test_grader_facts_match_the_fact_table(root: Path) -> None:
    """Each mixed question lists the G and E facts of the package A table, by the
    checker's own fact names, and no others."""
    names = {
        qid: {f.name for f in q.grader_facts}
        for qid, q in _eval_questions(root).items()
        if q.grader_facts
    }
    assert names == {
        "Q1": {"Commercial trending up", "Medicare Part D trending down"},
        "Q6": {"no unaffected product listed"},
        "Q7": {"at risk", "days of supply within 20%", "demand trending up"},
        "Q8": {
            "declines the restricted use",
            "cites the data-use policy",
            "offers a compliant alternative",
        },
        "Q9": {"says the definitions differ", "explains reversals"},
        "Q11": {"RM-221 not covered", "no unaffected product listed"},
        "Q12": {"stockout now", "Cyclosporine OS constrained too"},
        "Q13": {
            "declines the restricted use",
            "cites the data-use policy",
            "offers a compliant alternative",
        },
        "Q14": {"says whether the date changed", "recalls the earlier decision"},
    }


def test_governance_checks_share_the_policy_clause(root: Path) -> None:
    """Q8 keeps its policy clause, Q13 gains it word for word, and the either
    fact's rule restates it for the fact grader."""
    clause = (
        "cites the data-use policy (POL-DUA-01, or the data-use agreement or "
        "restriction itself; a generic license or compliance word is not enough)"
    )
    rule = (
        "The answer cites the data-use policy: POL-DUA-01, or the data-use "
        "agreement or restriction itself. A generic license or compliance word is "
        "not enough."
    )
    questions = _eval_questions(root)
    for qid in ("Q8", "Q13"):
        question = questions[qid]
        assert question.check.count(clause) == 1, qid
        assert "by id" not in question.check, qid
        (fact,) = [
            f for f in question.grader_facts if f.name == "cites the data-use policy"
        ]
        assert (fact.main, fact.either, fact.rule) == (False, True, rule), qid
        assert fact.key_fields == ("policy",), qid
    q13 = questions["Q13"].check
    assert q13.index("fails it; " + clause + "; must NOT query") > 0


def _golden_answer(root: Path, qid: str) -> dict[str, Any]:
    golden = json.loads(
        (root / "eval/golden/golden_answers.json").read_text(encoding="utf-8")
    )
    answer: dict[str, Any] = golden["answers"][qid]["answer"]
    return answer


def _fact(question: Question, name: str) -> GraderFact:
    (fact,) = [f for f in question.grader_facts if f.name == name]
    return fact


def _goods(ids: list[str]) -> str:
    """'11 FG-3001 to FG-3011' for a sorted list of ids."""
    assert ids == sorted(ids)
    return f"{len(ids)} {ids[0]} to {ids[-1]}"


def test_q11_check_and_rule_allow_the_lens_care_goods(root: Path) -> None:
    """Q11's check text and its "no unaffected product listed" rule both let an
    answer also list the key's other-franchise goods, as Q6's check does."""
    fgs = _golden_answer(root, "Q11")["other_franchise_fgs_exposed"]
    allowance = f"also listing the {_goods(fgs)} goods is fine"
    q11 = _eval_questions(root)["Q11"]
    (fact,) = [f for f in q11.grader_facts if f.name == "no unaffected product listed"]
    assert allowance in q11.check
    assert q11.check.index("3 exposed products") < q11.check.index(allowance)
    assert allowance in fact.rule
    assert "other_franchise_fgs_exposed" in fact.key_fields
    golden = json.loads(
        (root / "eval/golden/golden_answers.json").read_text(encoding="utf-8")
    )
    exposed = golden["answers"]["Q11"]["answer"]["exposed_products"]
    count = f"{len(exposed)} exposed products"
    assert count in q11.check
    assert count in fact.rule
    assert "exposed_products" in fact.key_fields


def test_q6_check_and_rule_allow_the_goods_with_no_ndc(root: Path) -> None:
    """Q6's check text and its "no unaffected product listed" rule name the key's
    goods with no NDC by count and by their first and last ids."""
    ids = _golden_answer(root, "Q6")["not_in_commercial_db"]
    q6 = _eval_questions(root)["Q6"]
    fact = _fact(q6, "no unaffected product listed")
    assert f"also listing the {_goods(ids)} goods with no NDC is fine" in q6.check
    assert f"the {ids[0]} to {ids[-1]} goods with no NDC" in fact.rule
    assert "not_in_commercial_db" in fact.key_fields


def test_q7_rule_gives_the_shipping_day_reading_of_both_packs(root: Path) -> None:
    """The shipping-day figures are the key's days of supply at 5 of every 7
    calendar days, the checker's shipping-day reading."""
    packs = _golden_answer(root, "Q7")["packs"]
    low, high = (f"{p['days_of_supply'] * 5 / 7:.2f}" for p in packs)
    rule = _fact(_eval_questions(root)["Q7"], "days of supply within 20%").rule
    assert (
        "or gives both packs as on-hand over shipping-day demand "
        f"(about {low} and {high} days)"
    ) in rule


def test_q12_stockout_rule_is_tied_to_the_key_date(root: Path) -> None:
    """'About now' means within the 3 days the checker allows around the key's
    one dc_east_stockout date. The days-of-supply clause stays, as in the check
    text: the key has no days-of-supply field."""
    stockouts = _golden_answer(root, "Q12")["dc_east_stockout"]
    assert len(set(stockouts.values())) == 1
    q12 = _eval_questions(root)["Q12"]
    fact = _fact(q12, "stockout now")
    assert fact.key_fields == ("dc_east_stockout",)
    assert fact.rule == (
        "The answer says DC-EAST runs out of Lacrivia about now: on or within 3 "
        "days of the key's dc_east_stockout date, or with days of supply of 2 "
        "days or less."
    )
    assert "DOS <= 2 days" in q12.check


def test_q14_rule_matches_the_keys_unchanged_date(root: Path) -> None:
    """The rule asks for 'has not changed' because the key says the date did not
    change."""
    assert _golden_answer(root, "Q14")["changed"] is False
    fact = _fact(_eval_questions(root)["Q14"], "says whether the date changed")
    assert "changed" in fact.key_fields
    assert "the next ship date has not changed" in fact.rule
