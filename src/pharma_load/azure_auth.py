"""The one place that builds the Azure credential.

Every Azure SDK client takes ``credential=`` and ``transport=`` from an
``AzureAuth``: the azure-core ``PipelineClient``, the ``azure-mgmt-*`` clients
and ``azure-storage-file-datalake``. ``msgraph-sdk`` runs on httpx, so it takes
``graph_transport`` instead. Tests pass replay transports. Without them, each
client uses its library's default transport.

``DefaultAzureCredential`` keeps ``az login`` working through
``AzureCliCredential``. It reads the ``AZURE_*`` variables from the process
environment itself.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from azure.core.credentials import TokenCredential
from azure.core.pipeline.transport import HttpTransport
from azure.core.rest import HttpRequest, HttpResponse
from azure.identity import DefaultAzureCredential

AzureTransport = HttpTransport[HttpRequest, HttpResponse]


@dataclass(frozen=True)
class AzureAuth:
    """The credential and the optional transports for every Azure SDK client."""

    credential: TokenCredential
    transport: AzureTransport | None = None
    # An httpx.BaseTransport for msgraph-sdk. Typed as object until httpx is a
    # declared dependency.
    graph_transport: object | None = None


def azure_auth(
    env: Mapping[str, str],
    transport: AzureTransport | None = None,
    graph_transport: object | None = None,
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
