from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from pharma_eval.agent.fakes import FAKE_USAGE, text_response
from pharma_eval.agent.llm import LLMError, LLMRequestError, LLMResponse
from pharma_eval.scoring.answer_schema import AnswerSchema, KeyValue
from pharma_eval.scoring.extract import (
    EXTRACTOR_TAGS,
    Extraction,
    ExtractionError,
    Extractor,
    Scrubber,
)
from pharma_settings.resources import ResourceNames

ANSWER = "Plant Zeta shipped 4,217 units.\nThe   top lots were Q-ALPHA then Q-BETA."
SCRUBBER = Scrubber(tools=("genie_ask",), terms=())


@dataclass
class _LLM:
    """Plays each step in order: a reply text, or an error to raise."""

    steps: list[str | Exception]
    requests: list[dict[str, Any]] = field(default_factory=list)

    def create(self, **request: object) -> LLMResponse:
        self.requests.append(request)
        step = self.steps[len(self.requests) - 1]
        if isinstance(step, Exception):
            raise step
        return text_response(step)


def _fact(
    name: str, kind: str, key: KeyValue, prompt: str = "Which?", **more: object
) -> dict[str, object]:
    fact = {"name": name, "type": kind, "tolerance": "exact", "key": key}
    return fact | {"weight": "main", "key_source": "sql", "prompt": prompt} | more


def _extract(llm: _LLM, *facts: dict[str, object], answer: str = ANSWER) -> Extraction:
    data = {"answer_schema": facts, "forbidden_tables": []}
    schema = AnswerSchema.model_validate(data)
    return Extractor(llm, SCRUBBER).extract(answer, schema)


def _reply(*items: tuple[bool, object, str]) -> str:
    """The reply JSON, one (given, value, quote) item per position."""
    keys = ("given", "value", "quote")
    return json.dumps(
        {f"f{i}": dict(zip(keys, it, strict=True)) for i, it in enumerate(items, 1)}
    )


@pytest.mark.parametrize(
    ("env", "recorded", "text", "scrubbed"),
    [
        (
            None,
            None,
            "I used genie_ask and the Neo4j knowledge layer via run_sql.",
            "I used [tool] and the [source] via run_sql.",
        ),
        (
            "renamed_layer",
            None,
            "I read renamed_layer.metrics.share.",
            "I read [source].metrics.share.",
        ),
        (
            "local_layer",
            "archived_layer",
            "I read archived_layer.metrics.share and pharma_semantic.tools.",
            "I read [source].metrics.share and [source].tools.",
        ),
    ],
    ids=["scrub.yaml", "renamed only in env", "recorded with the answer"],
)
def test_scrubber_hides_arm_identity(  # noqa: PLR0913, PLR0917
    root: Path,
    monkeypatch: pytest.MonkeyPatch,
    env: str | None,
    recorded: str | None,
    text: str,
    scrubbed: str,
) -> None:
    if env is None:
        monkeypatch.delenv("PHARMA_DBX_SEMANTIC_CATALOG", raising=False)
    else:
        monkeypatch.setenv("PHARMA_DBX_SEMANTIC_CATALOG", env)
    scrubber = Scrubber.load(root / "eval/grader/scrub.yaml")
    if recorded is not None:
        scrubber = scrubber.for_resources(ResourceNames(semantic_catalog=recorded))
    assert scrubber.scrub(text) == scrubbed


BLIND = [
    [
        _fact(
            "units_shipped",
            "value",
            4217,
            "How many units shipped?",
            tolerance={"rel": 0.137},
            sql="queries/zz_marker.sql",
        )
    ],
    [
        _fact(
            "lot_set",
            "set",
            ["LOT-ZZ1", "LOT-ZZ2"],
            "Which lots were held?",
            weight="supporting",
            key_source="spec",
        ),
        _fact("top_lots", "ranked_list", ["LOT-ZZ3"], "Which lots lead, in order?"),
        _fact(
            "is_late",
            "boolean",
            True,
            "Was the order late?",
            key_source="policy",
            policy_cite="POLICY-ZZ-9",
        ),
    ],
]


@pytest.mark.parametrize("facts", BLIND)
def test_one_blind_call_gives_each_fact_by_position(
    facts: list[dict[str, Any]],
) -> None:
    llm = _LLM([_reply(*[(False, None, "")] * len(facts))])
    _extract(llm, *facts, answer="Sent by genie_ask: no figures.")
    [request] = llm.requests
    assert request["tags"] == EXTRACTOR_TAGS == {"role": "extractor"}
    assert request["output_format"]["type"] == "json_schema"
    positions = {f"f{i}" for i in range(1, len(facts) + 1)}
    assert set(request["output_format"]["schema"]["properties"]) == positions
    sent = json.dumps(request, default=str)
    assert "[tool]" in sent and "genie_ask" not in sent
    for fact in facts:
        assert fact["prompt"] in sent
        key, tolerance = fact["key"], fact["tolerance"]
        hidden = [fact["name"], fact["weight"], fact["key_source"]]
        hidden += [str(k) for k in (key if isinstance(key, list) else [key])]
        if isinstance(tolerance, dict):
            hidden += [str(v) for v in tolerance.values()]
        hidden += [str(fact[f]) for f in ("sql", "policy_cite") if f in fact]
        for text in hidden:
            assert text == "True" or text not in sent, text


def test_a_typed_reply_maps_positions_back_to_names() -> None:
    reply = _reply((True, 4217, "4,217 units"), (True, "Plant Zeta", "Plant Zeta"))
    units, plant = _fact("units", "value", 4217), _fact("plant", "value", "Plant Zeta")
    extraction = _extract(_LLM([reply]), units, plant)
    values = {"units": 4217, "plant": "Plant Zeta"}
    assert extraction == Extraction(values, failed=(), calls=1, usage=FAKE_USAGE)


@pytest.mark.parametrize(
    ("kind", "key", "default"),
    [
        ("value", 4217, None),
        ("ranked_list", ["Q-ALPHA"], None),
        ("boolean", True, False),
        ("set", ["Q-ALPHA"], []),
    ],
)
def test_a_fact_not_given_takes_its_type_default(
    kind: str, key: KeyValue, default: KeyValue | None
) -> None:
    llm = _LLM([_reply((False, key, "Q-ALPHA"))])
    extraction = _extract(llm, _fact("x", kind, key))
    assert (extraction.values, extraction.failed, extraction.calls) == (
        {"x": default},
        (),
        1,
    )


@pytest.mark.parametrize(
    ("kind", "value", "quote", "holds"),
    [
        ("value", "Plant Zeta", "Plant Zeta shipped", True),
        ("value", "Plant Zeta", "Plant Zeta sent", False),
        ("value", "Plant Zeta", "plant zeta shipped", False),
        ("ranked_list", ["Q-ALPHA", "Q-BETA"], "units. The top lots", True),
        ("value", "Plant Zeta", "", False),
        ("boolean", False, "", True),
        ("set", [], "", True),
        ("ranked_list", [], "", False),
    ],
)
def test_each_given_value_needs_its_quote_word_for_word(
    kind: str, value: KeyValue, quote: str, holds: bool
) -> None:
    reply = _reply((True, value, quote))
    llm = _LLM([reply, reply])
    extraction = _extract(llm, _fact("x", kind, value))
    assert extraction.values == {"x": value if holds else None}
    assert extraction.failed == (() if holds else ("x",))
    assert len(llm.requests) == extraction.calls == (1 if holds else 2)


GOOD = _reply((True, 4217, "4,217"))
OUTAGE = LLMError("APIConnectionError: connection reset")


@pytest.mark.parametrize(
    ("steps", "error", "calls"),
    [
        ([OUTAGE, GOOD], None, 2),
        ([OUTAGE, OUTAGE, GOOD], None, 3),
        ([OUTAGE, OUTAGE, OUTAGE, GOOD], ExtractionError, 3),
        ([LLMRequestError("PermissionDeniedError: 403"), GOOD], LLMRequestError, 1),
    ],
)
def test_an_infra_error_is_retried_twice_then_left_unscored(
    steps: list[str | Exception], error: type[Exception] | None, calls: int
) -> None:
    llm = _LLM(steps)
    units = _fact("units", "value", 4217)
    if error is None:
        extraction = _extract(llm, units)
        assert (extraction.values, extraction.calls) == ({"units": 4217}, calls)
        assert extraction.usage == FAKE_USAGE
    else:
        with pytest.raises(error, match=r"unscored|403"):
            _extract(llm, units)
    assert len(llm.requests) == calls


BOTH = _reply((True, 4217, "4,217"), (True, "Plant Zeta", "Plant Zeta"))
OFF = _reply((True, 4217, "4,217"), (True, "Plant Zeta", "Plant Eta"))
UNFIT = json.dumps({"f1": {"given": "yes", "value": 4217, "quote": "4,217"}})
BOTH_VALUES = {"units": 4217, "plant": "Plant Zeta"}


@pytest.mark.parametrize(
    ("steps", "values", "failed", "calls"),
    [
        ([OFF, BOTH], BOTH_VALUES, (), 2),
        ([OFF, OFF], {"units": 4217, "plant": None}, ("plant",), 2),
        (["not json", BOTH], BOTH_VALUES, (), 2),
        (["not json", UNFIT], {"units": None, "plant": None}, ("units", "plant"), 2),
        ([OFF, OUTAGE, BOTH], BOTH_VALUES, (), 3),
    ],
)
def test_a_bad_quote_or_reply_runs_the_extraction_once_more(
    steps: list[str | Exception],
    values: dict[str, KeyValue | None],
    failed: tuple[str, ...],
    calls: int,
) -> None:
    units, plant = _fact("units", "value", 4217), _fact("plant", "value", "Plant Zeta")
    llm = _LLM(steps)
    extraction = _extract(llm, units, plant)
    assert (extraction.values, extraction.failed) == (values, failed)
    assert len(llm.requests) == extraction.calls == calls
    replies = sum(not isinstance(s, Exception) for s in steps)
    assert extraction.usage.input_tokens == replies * FAKE_USAGE.input_tokens
