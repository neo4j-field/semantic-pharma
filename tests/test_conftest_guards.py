"""The root conftest guard: a real ``DefaultAzureCredential`` gives no token."""

from __future__ import annotations

import asyncio

import azure.identity
import azure.identity.aio
import pytest

from .conftest import RealCredentialError

FABRIC = "https://api.fabric.microsoft.com/.default"


@pytest.mark.parametrize("name", ["get_token", "get_token_info"])
def test_sync_default_credential_refuses_at_once(name: str) -> None:
    credential = azure.identity.DefaultAzureCredential()
    with pytest.raises(RealCredentialError, match="real DefaultAzureCredential"):
        getattr(credential, name)(FABRIC)


@pytest.mark.parametrize("name", ["get_token", "get_token_info"])
def test_aio_default_credential_refuses_at_once(name: str) -> None:
    async def ask() -> None:
        async with azure.identity.aio.DefaultAzureCredential() as credential:
            await getattr(credential, name)(FABRIC)

    with pytest.raises(RealCredentialError, match="real DefaultAzureCredential"):
        asyncio.run(ask())
