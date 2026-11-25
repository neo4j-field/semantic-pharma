"""Keep every test away from the real root ``.env`` and from real Azure tokens.

``pharma_settings.load_env`` reads ``$PHARMA_ENV_FILE`` first, so pointing it at
an empty file stops a console script's ``main`` from loading real settings or
secrets into ``os.environ`` during a test.

A test may still build a ``DefaultAzureCredential``, because code such as
``azure_auth`` only constructs one. Asking the sync or the aio class for a
token raises at once, so no test reaches ``az login``, a managed identity or
the network. Patching the class reaches every module that imported the name.
A test that patches the credential itself still wins, because its monkeypatch
runs after this one.
"""

from __future__ import annotations

from pathlib import Path

import azure.identity
import azure.identity.aio
import pytest

from pharma_settings import ENV_FILE_VAR

REAL_CREDENTIAL = (
    "a test asked a real DefaultAzureCredential for a token; inject a credential "
    "through AzureAuth or patch DefaultAzureCredential"
)


class RealCredentialError(AssertionError):
    """A test asked a real ``DefaultAzureCredential`` for a token."""


def _refuse(*args: object, **kwargs: object) -> None:
    raise RealCredentialError(REAL_CREDENTIAL)


async def _refuse_async(*args: object, **kwargs: object) -> None:
    raise RealCredentialError(REAL_CREDENTIAL)


@pytest.fixture(autouse=True)
def _empty_env_file(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = Path(tmp_path_factory.getbasetemp()) / "empty.env"
    path.touch()
    monkeypatch.setenv(ENV_FILE_VAR, str(path))


@pytest.fixture(autouse=True)
def _no_real_azure_token(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("get_token", "get_token_info"):
        monkeypatch.setattr(azure.identity.DefaultAzureCredential, name, _refuse)
        monkeypatch.setattr(
            azure.identity.aio.DefaultAzureCredential, name, _refuse_async
        )
