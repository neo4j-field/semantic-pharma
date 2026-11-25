"""The first paid fact-grader response, pinned (fab1 C2 and C3).

tests/fixtures/fact_grade_response.json holds one recorded gateway response:

    {"source": "recorded", "date": "YYYY-MM-DD", "endpoint": <request model>,
     "status": 200, "headers": <response headers, redact_headers applied>,
     "body": <the raw text/event-stream body>}

The test serves it through an httpx2 MockTransport to the real client, so the
row's response_model comes from the recorded response itself. It skips until the
first approved paid call writes the file. Nothing here records a call.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import httpx2
import pytest

from pharma_eval.agent.llm import AnthropicMessagesClient, Gateway, redact_headers
from pharma_eval.scoring.grader import VALID_SCORES

RECORDING = Path(__file__).parents[1] / "fixtures" / "fact_grade_response.json"
SKIP_REASON = "needs the first approved paid call (fab1 C2)"


def _start_model(body: str) -> str:
    """The model id in the stream's message_start event."""
    for line in body.splitlines():
        if line.startswith("data: "):
            event = json.loads(line.removeprefix("data: "))
            if event["type"] == "message_start":
                return str(event["message"]["model"])
    raise AssertionError("the recorded stream has no message_start event")


def test_the_recorded_response_gives_its_own_model_id() -> None:
    if not RECORDING.exists():
        pytest.skip(SKIP_REASON)
    data: dict[str, Any] = json.loads(RECORDING.read_text(encoding="utf-8"))
    assert data["source"] == "recorded"
    date.fromisoformat(data["date"])
    assert data["headers"] == redact_headers(data["headers"]), "a secret header"

    def replay(_request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            data["status"], headers=data["headers"], content=data["body"].encode()
        )

    gateway = Gateway(host="gateway.invalid", profile="recorded")
    sdk = gateway.sdk_client(
        httpx2.Auth(), max_retries=0, transport=httpx2.MockTransport(replay)
    )
    client = AnthropicMessagesClient(
        model=data["endpoint"], max_tokens=1024, effort="high", client=sdk
    )
    response = client.create(
        system="recorded", messages=[{"role": "user", "content": "recorded"}]
    )
    assert response.model
    assert response.model == _start_model(data["body"])
    text = "".join(b.get("text", "") for b in response.content)
    assert json.loads(text)["score"] in VALID_SCORES
