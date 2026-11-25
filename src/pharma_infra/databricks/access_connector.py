"""The Azure Databricks access connector, over ``azure-mgmt-databricks``.

``read``, ``create`` and ``delete`` go through ``ctx.read`` or ``ctx.change``
with the ARM resource path as the REST label, so a dry run logs the label,
builds no client and sends nothing. A 404 read is a missing connector. Any
other Azure failure raises ``InfraError`` with the reason. Each call returns
a frozen ``Connector``, never an SDK model.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from azure.core.exceptions import AzureError, ResourceNotFoundError
from azure.core.polling import LROPoller
from azure.mgmt.databricks import AzureDatabricksManagementClient
from azure.mgmt.databricks.models import AccessConnector, ManagedServiceIdentity
from azure.mgmt.databricks.operations import AccessConnectorsOperations

from pharma_infra.core.context import Context, InfraError
from pharma_load.azure_errors import azure_reason

TAGS = {"project": "semantic-pharma"}


@dataclass(frozen=True)
class ConnectorTarget:
    """The access connector the settings name."""

    subscription: str
    group: str
    name: str

    @property
    def path(self) -> str:
        """The ARM resource path, used in the REST labels."""
        return (
            f"/subscriptions/{self.subscription}/resourceGroups/{self.group}"
            f"/providers/Microsoft.Databricks/accessConnectors/{self.name}"
        )


@dataclass(frozen=True)
class Connector:
    """The connector's resource id, identity principal id and location."""

    id: str
    principal_id: str
    location: str


PLACEHOLDER = Connector(
    "<access-connector-resource-id>", "<connector-principal-id>", "<location>"
)


@contextmanager
def _client(
    ctx: Context, target: ConnectorTarget
) -> Iterator[AccessConnectorsOperations]:
    """The connector operations over the context credential.

    A client that builds its own transport is closed on exit. A transport
    passed in through ``AzureAuth`` belongs to the caller and stays open.
    """
    auth = ctx.azure()
    if auth.transport is None:
        with AzureDatabricksManagementClient(
            auth.credential, target.subscription
        ) as client:
            yield client.access_connectors
        return
    yield AzureDatabricksManagementClient(
        auth.credential, target.subscription, transport=auth.transport
    ).access_connectors


def _connector(target: ConnectorTarget, found: AccessConnector) -> Connector:
    identity = found.identity
    if found.id is None or identity is None or identity.principal_id is None:
        raise InfraError(
            f"Access connector {target.name} reports no resource id or "
            "no identity principal id."
        )
    return Connector(found.id, identity.principal_id, found.location)


def read(
    ctx: Context, target: ConnectorTarget, placeholder: Connector | None
) -> Connector | None:
    """The connector, or None on a 404. A dry run returns ``placeholder``."""

    def call() -> Connector | None:
        try:
            with _client(ctx, target) as ops:
                found = ops.get(target.group, target.name)
        except ResourceNotFoundError:
            return None
        except AzureError as exc:
            raise InfraError(
                f"Cannot read access connector {target.name}: {azure_reason(exc)}"
            ) from exc
        return _connector(target, found)

    return ctx.read(f"GET {target.path}", call, placeholder)


def _change[T](
    ctx: Context,
    label: str,
    what: str,
    target: ConnectorTarget,
    start: Callable[[AccessConnectorsOperations], LROPoller[T]],
) -> T | None:
    """Start a long-running change and wait for its end. A dry run only logs."""

    def call() -> T:
        try:
            with _client(ctx, target) as ops:
                return start(ops).result()
        except AzureError as exc:
            raise InfraError(f"Cannot {what}: {azure_reason(exc)}") from exc

    return ctx.change(label, call)


def create(ctx: Context, target: ConnectorTarget, location: str) -> Connector | None:
    """Create the connector with a system-assigned identity. A dry run says None."""
    parameters = AccessConnector(
        location=location,
        identity=ManagedServiceIdentity(type="SystemAssigned"),
        tags=dict(TAGS),
    )
    created = _change(
        ctx,
        f"PUT {target.path}",
        f"create access connector {target.name}",
        target,
        lambda ops: ops.begin_create_or_update(target.group, target.name, parameters),
    )
    return None if created is None else _connector(target, created)


def delete(ctx: Context, target: ConnectorTarget) -> None:
    """Delete the connector and wait for the operation to end."""
    _change(
        ctx,
        f"DELETE {target.path}",
        f"delete access connector {target.name}",
        target,
        lambda ops: ops.begin_delete(target.group, target.name),
    )
