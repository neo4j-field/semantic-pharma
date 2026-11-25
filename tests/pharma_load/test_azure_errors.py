"""``azure_reason``: one line of error text for an Azure SDK error.

Rules:

- An ``HttpResponseError`` whose body parsed into ``.error`` reads
  ``<status> <code>: <message>``.
- An ``HttpResponseError`` with no parsed ``.error``, and any other
  ``AzureError``, reads as the SDK's own ``message``.
"""

from __future__ import annotations

from azure.core import PipelineClient
from azure.core.exceptions import AzureError, HttpResponseError
from azure.core.rest import HttpRequest, HttpResponse
from pydantic import JsonValue

from pharma_load.azure_errors import azure_reason

from ..azure_replay import Fixture, ReplayTransport

URL = "https://management.azure.com/subscriptions/x"


def _response(status: int, body: JsonValue) -> HttpResponse:
    """A real azure-core response, replayed from one inline fixture."""
    fixture = Fixture.model_validate(
        {
            "source": "recorded",
            "request": {"method": "GET", "url": URL},
            "response": {"status": status, "body": body},
        }
    )
    client: PipelineClient[HttpRequest, HttpResponse] = PipelineClient(
        URL, transport=ReplayTransport([fixture])
    )
    with client:
        response = client.send_request(HttpRequest("GET", URL))
        response.read()
    return response


def test_a_parsed_arm_error_reads_status_code_and_message() -> None:
    body: JsonValue = {
        "error": {"code": "AuthorizationFailed", "message": "No access."}
    }
    exc = HttpResponseError(response=_response(403, body))
    assert exc.error is not None
    assert azure_reason(exc) == "403 AuthorizationFailed: No access."


def test_an_unparsed_http_error_reads_the_sdk_message() -> None:
    exc = HttpResponseError(message="Bad gateway", response=_response(502, "oops"))
    assert exc.error is None
    assert azure_reason(exc) == "Bad gateway"


def test_another_azure_error_reads_the_sdk_message() -> None:
    assert azure_reason(AzureError("Connection reset")) == "Connection reset"
