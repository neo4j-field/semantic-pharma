"""Error text for Azure SDK errors, shared by every Azure client wrapper."""

from __future__ import annotations

from azure.core.exceptions import AzureError, HttpResponseError


def azure_reason(exc: AzureError) -> str:
    """One line that says why an Azure SDK call failed.

    An ``HttpResponseError`` whose body parsed into ``exc.error`` reads
    ``<status> <code>: <message>``, such as
    ``403 AuthorizationFailed: The client does not have authorization ...``.
    The status is left out below 400, because a failed operation poll
    returns 200 and the number would read as success. Any other error reads
    as the SDK's own ``exc.message``.
    """
    if isinstance(exc, HttpResponseError) and exc.error is not None:
        reason = f"{exc.error.code}: {exc.error.message}"
        failed = exc.status_code is not None and exc.status_code >= 400
        return f"{exc.status_code} {reason}" if failed else reason
    return exc.message
