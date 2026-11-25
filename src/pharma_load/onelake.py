"""OneLake files and folders through azure-storage-file-datalake.

OneLake speaks the ADLS Gen2 and Blob APIs, so the SDK's own clients do every
call, with its defaults: the ``onelake`` account name taken from the URL, the
blob endpoint it derives for ``exists``, its API version, retries and upload
chunking. The workspace id is the file system, and every path is relative to
the Lakehouse folder, ``{lakehouse_id}/...``.

Only ``exists`` turns "not found" into False. Every other azure-core error,
including a 403 or 500 on a read, is raised as ``OneLakeError``. Dry runs are
the caller's job, through ``ctx.read`` and ``ctx.change``.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from enum import Enum

from azure.core.exceptions import AzureError, HttpResponseError
from azure.storage.filedatalake import DataLakeServiceClient

from pharma_load.azure_auth import AzureAuth
from pharma_load.report import LoadError

ONELAKE_DFS = "https://onelake.dfs.fabric.microsoft.com"


class OneLakeError(LoadError):
    """A OneLake call failed. The message names the call, the path and status."""


@contextmanager
def _wrapped(call: str, path: str) -> Iterator[None]:
    try:
        yield
    except AzureError as error:
        reason = (error.message or type(error).__name__).splitlines()[0]
        if isinstance(error, HttpResponseError) and error.status_code is not None:
            # The storage SDK adds error_code: a StorageErrorCode or the header text.
            code = getattr(error, "error_code", None)
            code = code.value if isinstance(code, Enum) else code
            reason = f"HTTP {error.status_code} {code or 'no error code'}: {reason}"
        raise OneLakeError(f"OneLake {call} {path} failed: {reason}") from error


class OneLake:
    """The files and folders of one Lakehouse."""

    def __init__(self, auth: AzureAuth, workspace_id: str, lakehouse_id: str) -> None:
        service = DataLakeServiceClient(
            ONELAKE_DFS, credential=auth.credential, transport=auth.transport
        )
        self._files = service.get_file_system_client(workspace_id)
        self._lakehouse_id = lakehouse_id

    def _path(self, path: str) -> str:
        return f"{self._lakehouse_id}/{path}"

    def list(self, path: str) -> tuple[str, ...]:
        """The names directly under the folder ``path``, from every page."""
        with _wrapped("list", path):
            found = self._files.get_paths(path=self._path(path), recursive=False)
            return tuple(item.name.rsplit("/", 1)[-1] for item in found)

    def exists(self, path: str) -> bool:
        """True when the file or folder exists, False when it is not found."""
        with _wrapped("exists", path):
            return self._files.get_directory_client(self._path(path)).exists()

    def delete_directory(self, path: str) -> None:
        """Delete the folder ``path`` and everything under it."""
        with _wrapped("delete_directory", path):
            self._files.get_directory_client(self._path(path)).delete_directory()

    def upload(self, path: str, data: bytes) -> None:
        """Create or replace the file ``path`` with ``data``."""
        with _wrapped("upload", path):
            client = self._files.get_file_client(self._path(path))
            client.upload_data(data, overwrite=True)
