"""Error text for Azure SDK errors, shared by every Azure client wrapper."""

from __future__ import annotations

from azure.core.exceptions import AzureError, HttpResponseError


def azure_reason(exc: AzureError) -> str:
    """One line that says why an Azure SDK call failed.

    An ``HttpResponseError`` whose body parsed into ``exc.error`` reads
    ``<status> <code>: <message>``, such as
    ``403 AuthorizationFailed: The client does not have authorization ...``.
    Any other error reads as the SDK's own ``exc.message``.
    """
    if isinstance(exc, HttpResponseError) and exc.error is not None:
        return f"{exc.status_code} {exc.error.code}: {exc.error.message}"
    return exc.message
