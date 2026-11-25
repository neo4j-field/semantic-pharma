"""The ``make_ctx`` Azure seam: no infra test can reach Azure by accident."""

from __future__ import annotations

import pytest
from azure.core import PipelineClient
from azure.core.rest import HttpRequest

from pharma_load.azure_auth import AzureAuth

from ..azure_replay import ReplayTransport, StaticCredential, UnrecordedRequestError
from .conftest import ContextFactory

URL = "https://api.fabric.microsoft.com/v1/workspaces"


def test_default_make_ctx_azure_fails_on_any_request(make_ctx: ContextFactory) -> None:
    auth = make_ctx().azure()
    assert isinstance(auth.credential, StaticCredential)
    assert auth.transport is not None
    client: PipelineClient[HttpRequest, object] = PipelineClient(
        URL, transport=auth.transport
    )
    with pytest.raises(UnrecordedRequestError):
        client.send_request(HttpRequest("GET", URL))


def test_make_ctx_uses_the_azure_auth_a_test_passes(make_ctx: ContextFactory) -> None:
    auth = AzureAuth(StaticCredential(), ReplayTransport([]))
    ctx = make_ctx(azure=auth)
    assert ctx.azure() is auth
    assert ctx.azure() is auth
