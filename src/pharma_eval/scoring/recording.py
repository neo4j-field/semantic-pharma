"""grade-facts --record-response: keeps the gateway response of one paid
fact-grader call, so tests/pharma_eval/test_recorded_fact_grade.py replays it
offline (fab1 C2)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import httpx2

from pharma_eval.agent.llm import redact_headers

# Only these response headers reach the committed file. Gateway request ids and
# workspace or org ids stay out.
RECORDED_HEADERS = frozenset({"content-type"})
# The transport hands the SDK the body already decoded, so these no longer hold.
_DECODED_HEADERS = frozenset(
    {"content-encoding", "content-length", "transfer-encoding"}
)


@dataclass(frozen=True)
class CapturedResponse:
    """One response as the transport read it, its body decoded."""

    status: int
    headers: tuple[tuple[str, str], ...]
    body: bytes


@dataclass
class CapturingTransport(httpx2.BaseTransport):
    """Sends through inner and keeps the last response, read whole. With SDK
    retries, the last response is the one the client parsed."""

    inner: httpx2.BaseTransport = field(default_factory=httpx2.HTTPTransport)
    last: CapturedResponse | None = None

    def handle_request(self, request: httpx2.Request) -> httpx2.Response:
        response = self.inner.handle_request(request)
        try:
            body = response.read()
        finally:
            response.close()
        headers = tuple(
            (name, value)
            for name, value in response.headers.multi_items()
            if name.lower() not in _DECODED_HEADERS
        )
        self.last = CapturedResponse(response.status_code, headers, body)
        return httpx2.Response(
            response.status_code,
            headers=list(headers),
            content=body,
            request=request,
            extensions=response.extensions,
        )

    def close(self) -> None:
        self.inner.close()


def write_recording(
    path: Path, endpoint: str, captured: CapturedResponse | None
) -> None:
    """Writes captured as the fixture the replay test reads: the RECORDED_HEADERS
    with redact_headers on top, and the raw text/event-stream body. A temp file
    and a rename, so a crash leaves no half file. Only a 200 is written."""
    if captured is None or captured.status != 200:
        status = None if captured is None else captured.status
        raise RuntimeError(f"no 200 response to record; the last status was {status}")
    headers = redact_headers(
        {
            name.lower(): value
            for name, value in captured.headers
            if name.lower() in RECORDED_HEADERS
        }
    )
    data = {
        "source": "recorded",
        "date": date.today().isoformat(),
        "endpoint": endpoint,
        "status": captured.status,
        "headers": headers,
        "body": captured.body.decode("utf-8"),
    }
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)
