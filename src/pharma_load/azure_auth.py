"""The one place that builds the Azure credential.

Every Azure SDK client takes ``credential=`` and ``transport=`` from an
``AzureAuth``: the azure-core ``PipelineClient``, the ``azure-mgmt-*`` clients
and ``azure-storage-file-datalake``. ``msgraph-sdk`` is async and runs on httpx,
so it takes ``graph_credential`` and ``graph_transport`` instead. Tests pass
fakes for all of them. Without them, each client uses its library's default
transport, and the Graph wrapper makes its own ``azure.identity.aio``
credential inside each event loop.

``DefaultAzureCredential`` keeps ``az login`` working through
``AzureCliCredential``. It reads the ``AZURE_*`` variables from the process
environment itself.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING

from azure.core.credentials import TokenCredential
from azure.core.credentials_async import AsyncTokenCredential
from azure.core.pipeline.transport import HttpTransport
from azure.core.rest import HttpRequest, HttpResponse
from azure.identity import DefaultAzureCredential

if TYPE_CHECKING:
    # httpx is a dev dependency.
    # At run time it comes through msgraph-sdk and kiota-http.
    import httpx

AzureTransport = HttpTransport[HttpRequest, HttpResponse]


@dataclass(frozen=True)
class AzureAuth:
    """The credential and the optional transports for every Azure SDK client.

    An injected transport is shared; clients must not close it.
    """

    credential: TokenCredential
    transport: AzureTransport | None = None
    graph_credential: AsyncTokenCredential | None = None
    graph_transport: httpx.AsyncBaseTransport | None = None


def azure_auth(
    env: Mapping[str, str],
    transport: AzureTransport | None = None,
    graph_transport: httpx.AsyncBaseTransport | None = None,
) -> AzureAuth:
    """An ``AzureAuth`` over ``DefaultAzureCredential``. No token is fetched.

    ``env`` is the ``Context`` client-factory argument. The credential does
    not read it, because azure-identity reads the process environment.
    """
    return AzureAuth(
        credential=DefaultAzureCredential(),
        transport=transport,
        graph_transport=graph_transport,
    )
