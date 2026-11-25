"""The first paid fact-grader response, pinned (fab1 C2 and C3).

tests/fixtures/fact_grade_response.json holds one recorded gateway response:

    {"source": "recorded", "date": "YYYY-MM-DD", "endpoint": <request model>,
     "status": 200, "headers": <RECORDED_HEADERS only, redact_headers applied>,
     "body": <the raw text/event-stream body>}

The test serves it through an httpx2 MockTransport to the real client, so the
row's response_model comes from the recorded response itself. It skips until the
first approved paid call writes the file. Nothing here records a call.
"""

from __future__ import annotations

import gzip
import json
import re
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import httpx2
import pytest

from pharma_eval.agent.llm import AnthropicMessagesClient, Gateway, redact_headers
from pharma_eval.scoring.grader import VALID_SCORES
from pharma_eval.scoring.recording import (
    RECORDED_HEADERS,
    CapturedResponse,
    CapturingTransport,
    write_recording,
)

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


def _check(path: Path) -> None:
    """Replays the recording at path through the real client, or skips with no
    file."""
    if not path.exists():
        pytest.skip(SKIP_REASON)
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    assert data["source"] == "recorded"
    date.fromisoformat(data["date"])
    assert data["headers"] == redact_headers(data["headers"]), "a secret header"
    assert set(data["headers"]) <= RECORDED_HEADERS, "a header off the allowlist"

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


def test_the_recorded_response_gives_its_own_model_id() -> None:
    _check(RECORDING)


def test_the_check_skips_with_no_file(tmp_path: Path) -> None:
    with pytest.raises(pytest.skip.Exception, match=re.escape(SKIP_REASON)):
        _check(tmp_path / "fact_grade_response.json")


def _written(path: Path, body: str) -> None:
    """Writes path as grade-facts --record-response does, from a gzip response."""

    def serve(_request: httpx2.Request) -> httpx2.Response:
        headers = {"content-type": "text/event-stream", "content-encoding": "gzip"}
        return httpx2.Response(
            200, headers=headers, content=gzip.compress(body.encode())
        )

    capture = CapturingTransport(httpx2.MockTransport(serve))
    capture.handle_request(httpx2.Request("POST", "https://gateway.invalid/x"))
    write_recording(path, "endpoint-a", capture.last)


def test_the_check_passes_on_a_file_grade_facts_writes(
    tmp_path: Path, sse_body: Callable[[str, str], str]
) -> None:
    reply = {"score": 0.5, "correct_facts": [], "missed_or_wrong": [], "rationale": ""}
    path = tmp_path / "fact_grade_response.json"
    _written(path, sse_body("claude-served", json.dumps(reply)))
    _check(path)


def test_the_check_refuses_a_header_off_the_allowlist(
    tmp_path: Path, sse_body: Callable[[str, str], str]
) -> None:
    reply = {"score": 0.5, "correct_facts": [], "missed_or_wrong": [], "rationale": ""}
    path = tmp_path / "fact_grade_response.json"
    _written(path, sse_body("claude-served", json.dumps(reply)))
    data = json.loads(path.read_text(encoding="utf-8"))
    data["headers"]["x-request-id"] = "req-1"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(AssertionError, match="a header off the allowlist"):
        _check(path)


@pytest.mark.parametrize("status", [429, 500])
def test_only_a_200_is_written(tmp_path: Path, status: int) -> None:
    path = tmp_path / "fact_grade_response.json"
    captured = CapturedResponse(status, (("content-type", "application/json"),), b"{}")
    with pytest.raises(RuntimeError, match=f"the last status was {status}"):
        write_recording(path, "endpoint-a", captured)
    assert not path.exists()
