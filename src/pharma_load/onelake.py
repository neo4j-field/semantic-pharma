"""OneLake files and folders through azure-storage-file-datalake.

OneLake speaks the ADLS Gen2 and Blob APIs, so the SDK's own clients do every
call, with its defaults: the ``onelake`` account name taken from the URL, the
blob endpoint it derives for ``exists``, its API version, retries and upload
chunking. The workspace id is the file system, and every path is relative to
the Lakehouse folder, ``{lakehouse_id}/...``.

Only ``exists`` turns "not found" into False. A wrong workspace or Lakehouse
id can also answer 404, so callers verify the target first. Every other
azure-core error, including a 403 or 500 on a read, is raised as
``OneLakeError``. Dry runs are the caller's job, through ``ctx.read`` and
``ctx.change``.

A path must name something below the Lakehouse folder. An empty path, a
leading or trailing ``/``, or an empty, ``.`` or ``..`` segment raises before
any request, so a delete can never reach the Lakehouse root or another item.
An empty upload raises too, because the SDK sends nothing for it and the old
file would stay.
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

    def _path(self, call: str, path: str) -> str:
        if any(part in {"", ".", ".."} for part in path.split("/")):
            raise OneLakeError(f"OneLake {call} {path!r} failed: not a Lakehouse path")
        return f"{self._lakehouse_id}/{path}"

    def list(self, path: str) -> tuple[str, ...]:
        """The names directly under the folder ``path``, from every page."""
        full = self._path("list", path)
        with _wrapped("list", path):
            found = self._files.get_paths(path=full, recursive=False)
            return tuple(item.name.rsplit("/", 1)[-1] for item in found)

    def exists(self, path: str) -> bool:
        """True when the file or folder exists, False when it is not found."""
        full = self._path("exists", path)
        with _wrapped("exists", path):
            return self._files.get_directory_client(full).exists()

    def delete_directory(self, path: str) -> None:
        """Delete the folder ``path`` and everything under it."""
        full = self._path("delete_directory", path)
        with _wrapped("delete_directory", path):
            self._files.get_directory_client(full).delete_directory()

    def upload(self, path: str, data: bytes) -> None:
        """Create or replace the file ``path`` with ``data``."""
        full = self._path("upload", path)
        if not data:
            raise OneLakeError(f"OneLake upload {path} failed: no data")
        with _wrapped("upload", path):
            client = self._files.get_file_client(full)
            client.upload_data(data, overwrite=True)
