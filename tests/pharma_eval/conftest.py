"""Shared fixtures. Every client here is a fake; no test touches a network."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from pharma_eval.agent.config import Principal
from pharma_eval.agent.registry import ToolContext
from pharma_eval.records import Role

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def root() -> Path:
    return ROOT


@pytest.fixture
def principal() -> Principal:
    return Principal(role=Role.FIELD_SALES, name="sp-test-field-sales")


@pytest.fixture
def ctx(principal: Principal) -> ToolContext:
    return ToolContext(
        run_id="t_W_Q1_r1",
        question_id="Q1",
        role=Role.FIELD_SALES,
        principal=principal,
        purpose=("market_share_analysis",),
    )


def _sse(model: str, reply: str) -> str:
    """A Messages API text/event-stream body: one text block holding reply."""
    usage = {
        "input_tokens": 1,
        "output_tokens": 1,
        "cache_read_input_tokens": 0,
        "cache_creation_input_tokens": 0,
    }
    message: dict[str, object] = {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": model,
        "content": [],
        "stop_reason": None,
        "stop_sequence": None,
        "usage": usage,
    }
    text = {"type": "text", "text": ""}
    delta = {"type": "text_delta", "text": reply}
    stop = {"stop_reason": "end_turn", "stop_sequence": None}
    events: list[dict[str, object]] = [
        {"type": "message_start", "message": message},
        {"type": "content_block_start", "index": 0, "content_block": text},
        {"type": "content_block_delta", "index": 0, "delta": delta},
        {"type": "content_block_stop", "index": 0},
        {"type": "message_delta", "delta": stop, "usage": {"output_tokens": 3}},
        {"type": "message_stop"},
    ]
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)


@pytest.fixture
def sse_body() -> Callable[[str, str], str]:
    """Builds the canned streamed response a recording test serves."""
    return _sse
