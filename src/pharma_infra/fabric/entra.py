"""Typed sync calls to Microsoft Graph for the Fabric principals (plan section 2.3).

Each Graph request runs in its own ``asyncio.run`` that builds a fresh
``GraphServiceClient``, and a fresh ``DefaultAzureCredential`` unless the
context supplies a Graph credential. Nothing is shared between runs, so each
call owns its event loop. Reads go through ``ctx.read`` and writes through
``ctx.change``, so a dry run prints the REST call and sends nothing.

A lookup returns None only on a Graph 404 or an empty filter result. Every
other failure raises ``InfraError``. A secret from ``addPassword`` is returned
and never logged.
"""

from __future__ import annotations

import asyncio
import contextlib
import re
import uuid
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from http import HTTPStatus
from typing import Protocol

import httpx
from azure.core.credentials_async import AsyncTokenCredential
from azure.core.exceptions import AzureError
from azure.identity.aio import DefaultAzureCredential
from kiota_abstractions.api_error import APIError
from kiota_abstractions.base_request_configuration import RequestConfiguration
from kiota_authentication_azure.azure_identity_authentication_provider import (
    AzureIdentityAuthenticationProvider,
)
from msgraph.generated.applications.applications_request_builder import (
    ApplicationsRequestBuilder,
)
from msgraph.generated.applications.item.add_password.add_password_post_request_body import (  # noqa: E501
    AddPasswordPostRequestBody,
)
from msgraph.generated.applications_with_app_id.applications_with_app_id_request_builder import (  # noqa: E501
    ApplicationsWithAppIdRequestBuilder,
)
from msgraph.generated.directory_objects.item.check_member_groups.check_member_groups_post_request_body import (  # noqa: E501
    CheckMemberGroupsPostRequestBody,
)
from msgraph.generated.groups.groups_request_builder import GroupsRequestBuilder
from msgraph.generated.models.application import Application
from msgraph.generated.models.directory_object_collection_response import (
    DirectoryObjectCollectionResponse,
)
from msgraph.generated.models.group import Group as GraphGroup
from msgraph.generated.models.o_data_errors.o_data_error import ODataError
from msgraph.generated.models.password_credential import PasswordCredential
from msgraph.generated.models.reference_create import ReferenceCreate
from msgraph.generated.models.service_principal import (
    ServicePrincipal as GraphServicePrincipal,
)
from msgraph.generated.service_principals.service_principals_request_builder import (
    ServicePrincipalsRequestBuilder,
)
from msgraph.graph_request_adapter import GraphRequestAdapter, options
from msgraph.graph_service_client import GraphServiceClient
from msgraph_core import GraphClientFactory  # type: ignore[import-untyped]

from pharma_infra.core.context import Context, InfraError
from pharma_load.azure_errors import azure_reason

GRAPH = "https://graph.microsoft.com/v1.0"
type Action[T] = Callable[[GraphServiceClient], Awaitable[T]]

# The timeouts msgraph-core gives a client it builds itself.
_TIMEOUT = httpx.Timeout(100, connect=30)


@dataclass(frozen=True)
class App:
    app_id: str
    object_id: str


@dataclass(frozen=True)
class Group:
    id: str


@dataclass(frozen=True)
class ServicePrincipal:
    id: str


@dataclass(frozen=True)
class NewSecret:
    key_id: str
    end: datetime
    text: str = field(repr=False)


class _Page[V](Protocol):
    @property
    def odata_next_link(self) -> str | None: ...
    @property
    def value(self) -> Sequence[V] | None: ...


class _Owners(Protocol):
    def get(self) -> Awaitable[DirectoryObjectCollectionResponse | None]: ...
    def with_url(self, raw_url: str) -> _Owners: ...


def _need[T](label: str, value: T | None, what: str) -> T:
    if value is None:
        raise InfraError(f"{label} returned no {what}")
    return value


def _eq(name: str, value: str) -> str:
    """An OData ``eq`` filter, with ``'`` escaped as ``''``."""
    escaped = value.replace("'", "''")
    return f"{name} eq '{escaped}'"


async def _all[T](
    label: str,
    first: Awaitable[_Page[T] | None],
    more: Callable[[str], Awaitable[_Page[T] | None]],
) -> list[T]:
    """Every item of a collection, following ``@odata.nextLink`` to the end."""
    page = _need(label, await first, "collection")
    items = list(_need(label, page.value, "value"))
    while page.odata_next_link:
        page = _need(label, await more(page.odata_next_link), "collection page")
        items += _need(label, page.value, "value")
    return items


async def _or_none[T](label: str, call: Awaitable[T | None], what: str) -> T | None:
    try:
        found = await call
    except ODataError as exc:
        if exc.response_status_code == HTTPStatus.NOT_FOUND:
            return None
        raise
    return _need(label, found, what)


def _one[T](label: str, found: list[T]) -> T | None:
    if len(found) > 1:
        raise InfraError(f"{label} returned {len(found)} matches; expected at most one")
    return found[0] if found else None


def _reason(exc: Exception) -> str:
    """``<status> <code>: <message>``, the form ``azure_reason`` uses."""
    if isinstance(exc, AzureError):
        return azure_reason(exc)
    if isinstance(exc, APIError):
        status = exc.response_status_code
        error = exc.error if isinstance(exc, ODataError) else None
        if error is not None and error.code and error.message:
            return f"{status} {error.code}: {error.message}"
        return f"{status}: {exc.message or type(exc).__name__}"
    return f"{type(exc).__name__}: {exc}"


def _guid(label: str, value: str) -> str:
    """``value`` if it is a GUID in canonical form, so it is safe in a URL."""
    try:
        canonical = str(uuid.UUID(value))
    except ValueError:
        canonical = None
    if canonical != value.lower():
        raise InfraError(f"{label}: is not a GUID: {value!r}")
    return value


# What a dry-run caller passes for an object the dry run did not make.
DRY_RUN_PLACEHOLDER = re.compile(r"<[a-z0-9-]+>")


def _ref(object_id: str) -> ReferenceCreate:
    return ReferenceCreate(odata_id=f"{GRAPH}/directoryObjects/{object_id}")


class Entra:
    """One method per Graph call in plan section 2.3.

    Callers must not hold a running event loop: each call runs ``asyncio.run``.
    """

    def __init__(self, ctx: Context) -> None:
        self._ctx = ctx

    def _run[T](self, label: str, action: Action[T]) -> T:
        try:
            return asyncio.run(self._call(action))
        # ValueError covers a body that is not JSON and a date that is not ISO.
        except (APIError, httpx.HTTPError, AzureError, ValueError) as exc:
            raise InfraError(f"{label} failed: {_reason(exc)}") from exc

    async def _call[T](self, action: Action[T]) -> T:
        injected = self._ctx.azure().graph_transport
        if injected is not None:
            # The caller owns an injected transport, so it is never closed here.
            return await self._send(action, injected)
        # msgraph-core's AsyncGraphTransport has no aclose, so closing the
        # client never closes the transport inside it. This call owns its
        # transport and closes it. httpx reads the proxy variables only for a
        # transport it builds itself, so HTTPS_PROXY and the rest are not read.
        async with httpx.AsyncHTTPTransport(http2=True) as transport:
            return await self._send(action, transport)

    async def _send[T](
        self, action: Action[T], transport: httpx.AsyncBaseTransport
    ) -> T:
        # No base_url: httpx ends it with "/", so kiota's "{+baseurl}/me" would
        # send /v1.0//me. With none, GraphServiceClient uses its own
        # https://graph.microsoft.com/v1.0, and every request URL is absolute.
        http = httpx.AsyncClient(transport=transport, timeout=_TIMEOUT)
        async with GraphClientFactory.create_with_default_middleware(
            client=http, options=options
        ) as graph_http:
            credential = self._ctx.azure().graph_credential
            if credential is not None:
                return await action(_client(credential, graph_http))
            async with DefaultAzureCredential() as default:
                return await action(_client(default, graph_http))

    def _guid(self, label: str, value: str) -> str:
        """``value`` if it is a GUID, or a placeholder on a dry run.

        A dry run sends nothing, so a whole-string placeholder such as
        ``<app-id-field-sales>`` is safe there. A real run refuses it.
        """
        if self._ctx.dry_run and DRY_RUN_PLACEHOLDER.fullmatch(value):
            return value
        return _guid(label, value)

    def _read[T](self, label: str, action: Action[T], placeholder: T) -> T:
        return self._ctx.read(label, lambda: self._run(label, action), placeholder)

    def _change[T](self, label: str, action: Action[T]) -> T | None:
        return self._ctx.change(label, lambda: self._run(label, action))

    # Reads

    def me(self) -> str:
        label = "GET /me"

        async def action(c: GraphServiceClient) -> str:
            return _need(label, _need(label, await c.me.get(), "user").id, "user id")

        return self._read(label, action, "<my-object-id>")

    def app_owners(self, object_id: str) -> frozenset[str]:
        return self._owners(
            f"GET /applications/{object_id}/owners",
            lambda c: c.applications.by_application_id(object_id).owners,
        )

    def group_owners(self, group_id: str) -> frozenset[str]:
        return self._owners(
            f"GET /groups/{group_id}/owners",
            lambda c: c.groups.by_group_id(group_id).owners,
        )

    def _owners(
        self, label: str, owners: Callable[[GraphServiceClient], _Owners]
    ) -> frozenset[str]:
        async def action(c: GraphServiceClient) -> frozenset[str]:
            builder = owners(c)
            found = await _all(
                label, builder.get(), lambda url: builder.with_url(url).get()
            )
            return frozenset(_need(label, o.id, "owner id") for o in found)

        return self._read(label, action, frozenset())

    def find_app(self, name: str) -> App | None:
        label = f"GET /applications?$filter={_eq('displayName', name)}"
        query = ApplicationsRequestBuilder.ApplicationsRequestBuilderGetQueryParameters

        async def action(c: GraphServiceClient) -> list[App]:
            config = RequestConfiguration(
                query_parameters=query(filter=_eq("displayName", name))
            )
            found = await _all(
                label,
                c.applications.get(config),
                lambda url: c.applications.with_url(url).get(),
            )
            return [
                App(_need(label, a.app_id, "appId"), _need(label, a.id, "id"))
                for a in found
            ]

        return _one(label, self._read(label, action, list[App]()))

    def find_group(self, name: str) -> Group | None:
        label = f"GET /groups?$filter={_eq('displayName', name)}"
        query = GroupsRequestBuilder.GroupsRequestBuilderGetQueryParameters

        async def action(c: GraphServiceClient) -> list[Group]:
            config = RequestConfiguration(
                query_parameters=query(filter=_eq("displayName", name))
            )
            found = await _all(
                label, c.groups.get(config), lambda url: c.groups.with_url(url).get()
            )
            return [Group(_need(label, g.id, "id")) for g in found]

        return _one(label, self._read(label, action, list[Group]()))

    def find_service_principal(self, app_id: str) -> ServicePrincipal | None:
        label = f"GET /servicePrincipals?$filter={_eq('appId', app_id)}"
        sps_builder = ServicePrincipalsRequestBuilder
        query = sps_builder.ServicePrincipalsRequestBuilderGetQueryParameters

        async def action(c: GraphServiceClient) -> list[ServicePrincipal]:
            config = RequestConfiguration(
                query_parameters=query(filter=_eq("appId", app_id))
            )
            sps = c.service_principals
            found = await _all(
                label, sps.get(config), lambda url: sps.with_url(url).get()
            )
            return [ServicePrincipal(_need(label, s.id, "id")) for s in found]

        return _one(label, self._read(label, action, list[ServicePrincipal]()))

    def tenant_id(self) -> str:
        label = "GET /organization"

        async def action(c: GraphServiceClient) -> str:
            orgs = await _all(
                label,
                c.organization.get(),
                lambda url: c.organization.with_url(url).get(),
            )
            if len(orgs) != 1:
                raise InfraError(f"{label} returned {len(orgs)} tenants; expected one")
            return _need(label, orgs[0].id, "tenant id")

        return self._read(label, action, "<tenant-id>")

    def is_member(self, sp_id: str, group_id: str) -> bool:
        """Whether the principal is in the group, by checkMemberGroups.

        checkMemberGroups takes up to 20 groups per request and is not paged.
        Learn says groups the caller cannot evaluate may be left out, so False
        can be a false negative.
        """
        label = f"POST /directoryObjects/{sp_id}/checkMemberGroups"

        async def action(c: GraphServiceClient) -> bool:
            body = CheckMemberGroupsPostRequestBody(group_ids=[group_id])
            check = c.directory_objects.by_directory_object_id(
                sp_id
            ).check_member_groups
            found = _need(label, await check.post(body), "checkMemberGroups result")
            return group_id in _need(label, found.value, "value")

        return self._read(label, action, False)

    def password_expiries(self, app_id: str) -> tuple[datetime, ...] | None:
        """The end dates of the app's secrets, or None when the app is missing."""
        label = f"GET /applications(appId='{app_id}')?$select=passwordCredentials"
        by_app_id = ApplicationsWithAppIdRequestBuilder
        query = by_app_id.ApplicationsWithAppIdRequestBuilderGetQueryParameters

        async def action(c: GraphServiceClient) -> tuple[datetime, ...] | None:
            config = RequestConfiguration(
                query_parameters=query(select=["passwordCredentials"])
            )
            app = await _or_none(
                label, c.applications_with_app_id(app_id).get(config), "application"
            )
            if app is None:
                return None
            credentials = _need(label, app.password_credentials, "passwordCredentials")
            return tuple(
                _need(label, p.end_date_time, "endDateTime") for p in credentials
            )

        return self._read(label, action, None)

    # Writes. Each returns None only in a dry run.

    def create_group(self, name: str, description: str) -> Group | None:
        body = GraphGroup(
            display_name=name,
            description=description,
            mail_enabled=False,
            mail_nickname=name,
            security_enabled=True,
        )

        label = "POST /groups"

        async def action(c: GraphServiceClient) -> Group:
            group = _need(label, await c.groups.post(body), "group")
            return Group(_need(label, group.id, "group id"))

        return self._change(label, action)

    def add_group_owner(self, group_id: str, owner_id: str) -> None:
        label = f"POST /groups/{group_id}/owners/$ref"
        self._guid(label, group_id)
        self._guid(label, owner_id)

        async def action(c: GraphServiceClient) -> None:
            await c.groups.by_group_id(group_id).owners.ref.post(_ref(owner_id))

        self._change(label, action)

    def add_group_member(self, group_id: str, member_id: str) -> None:
        label = f"POST /groups/{group_id}/members/$ref"
        self._guid(label, group_id)
        self._guid(label, member_id)

        async def action(c: GraphServiceClient) -> None:
            await c.groups.by_group_id(group_id).members.ref.post(_ref(member_id))

        self._change(label, action)

    def create_app(self, name: str) -> App | None:
        body = Application(display_name=name, sign_in_audience="AzureADMyOrg")

        label = "POST /applications"

        async def action(c: GraphServiceClient) -> App:
            app = _need(label, await c.applications.post(body), "application")
            return App(_need(label, app.app_id, "appId"), _need(label, app.id, "id"))

        return self._change(label, action)

    def create_service_principal(self, app_id: str) -> ServicePrincipal | None:
        label = "POST /servicePrincipals"
        body = GraphServicePrincipal(app_id=self._guid(label, app_id))

        async def action(c: GraphServiceClient) -> ServicePrincipal:
            sp = _need(
                label, await c.service_principals.post(body), "service principal"
            )
            return ServicePrincipal(_need(label, sp.id, "id"))

        return self._change(label, action)

    def add_password(
        self, app_id: str, display_name: str, end: datetime
    ) -> NewSecret | None:
        """Add a client secret. The secret text is returned, never logged.

        The appId builder has no addPassword, so this reads the app's object
        id first. A missing app raises, because the write needs it.
        """
        by_app_id = ApplicationsWithAppIdRequestBuilder
        query = by_app_id.ApplicationsWithAppIdRequestBuilderGetQueryParameters

        found = f"GET /applications(appId='{app_id}')?$select=id"
        self._guid(found, app_id)

        async def lookup(c: GraphServiceClient) -> str:
            config = RequestConfiguration(query_parameters=query(select=["id"]))
            app = await c.applications_with_app_id(app_id).get(config)
            return _need(found, _need(found, app, "application").id, "application id")

        object_id = self._read(found, lookup, "<app-object-id>")
        body = AddPasswordPostRequestBody(
            password_credential=PasswordCredential(
                display_name=display_name, end_date_time=end
            )
        )

        label = f"POST /applications/{object_id}/addPassword"

        async def action(c: GraphServiceClient) -> NewSecret:
            add = c.applications.by_application_id(object_id).add_password
            made: PasswordCredential | None = None
            parsed = False
            # kiota's parse errors quote the bad value, which may be the
            # secret. The error is dropped here, and the raise below sits
            # outside this block, so it has no __context__ that reaches it.
            with contextlib.suppress(ValueError):
                made = await add.post(body)
                parsed = True
            if not parsed:
                raise InfraError(f"{label} returned a response that did not parse")
            made = _need(label, made, "password credential")
            key_id, end, text = made.key_id, made.end_date_time, made.secret_text
            del made  # its repr shows secret_text
            if not text:
                raise InfraError(f"{label} returned no secretText")
            return NewSecret(
                key_id=str(_need(label, key_id, "keyId")),
                end=_need(label, end, "endDateTime"),
                text=text,
            )

        return self._change(label, action)

    def delete_app(self, app_id: str) -> None:
        label = f"DELETE /applications(appId='{app_id}')"
        self._guid(label, app_id)

        async def action(c: GraphServiceClient) -> None:
            await c.applications_with_app_id(app_id).delete()

        self._change(label, action)

    def delete_group(self, group_id: str) -> None:
        label = f"DELETE /groups/{group_id}"
        self._guid(label, group_id)

        async def action(c: GraphServiceClient) -> None:
            await c.groups.by_group_id(group_id).delete()

        self._change(label, action)


def _client(
    credential: AsyncTokenCredential, http: httpx.AsyncClient
) -> GraphServiceClient:
    auth = AzureIdentityAuthenticationProvider(credential)
    return GraphServiceClient(request_adapter=GraphRequestAdapter(auth, client=http))
