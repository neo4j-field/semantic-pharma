"""Typed sync calls to Microsoft Graph for the Fabric principals (plan section 2.3).

Each public method runs one ``asyncio.run`` that builds a fresh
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
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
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
from msgraph.generated.applications_with_app_id.applications_with_app_id_request_builder import (  # noqa: E501
    ApplicationsWithAppIdRequestBuilder,
)
from msgraph.generated.directory_objects.item.check_member_groups.check_member_groups_post_request_body import (  # noqa: E501
    CheckMemberGroupsPostRequestBody,
)
from msgraph.generated.groups.groups_request_builder import GroupsRequestBuilder
from msgraph.generated.models.directory_object_collection_response import (
    DirectoryObjectCollectionResponse,
)
from msgraph.generated.models.o_data_errors.o_data_error import ODataError
from msgraph.generated.service_principals.service_principals_request_builder import (
    ServicePrincipalsRequestBuilder,
)
from msgraph.graph_request_adapter import GraphRequestAdapter, options
from msgraph.graph_service_client import GraphServiceClient
from msgraph_core import GraphClientFactory  # type: ignore[import-untyped]

from pharma_infra.core.context import Context, InfraError
from pharma_load.azure_errors import azure_reason

type Action[T] = Callable[[GraphServiceClient], Awaitable[T]]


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


class _Page[V](Protocol):
    @property
    def odata_next_link(self) -> str | None: ...
    @property
    def value(self) -> Sequence[V] | None: ...


class _Owners(Protocol):
    def get(self) -> Awaitable[DirectoryObjectCollectionResponse | None]: ...
    def with_url(self, raw_url: str) -> _Owners: ...


def _need[T](value: T | None, what: str) -> T:
    if value is None:
        raise InfraError(f"Graph returned no {what}")
    return value


def _eq(name: str, value: str) -> str:
    """An OData ``eq`` filter, with ``'`` escaped as ``''``."""
    escaped = value.replace("'", "''")
    return f"{name} eq '{escaped}'"


async def _all[T](
    first: Awaitable[_Page[T] | None], more: Callable[[str], Awaitable[_Page[T] | None]]
) -> list[T]:
    """Every item of a collection, following ``@odata.nextLink`` to the end."""
    page = _need(await first, "collection")
    items = list(page.value or [])
    while page.odata_next_link:
        page = _need(await more(page.odata_next_link), "collection page")
        items += page.value or []
    return items


async def _or_none[T](call: Awaitable[T | None], what: str) -> T | None:
    try:
        found = await call
    except ODataError as exc:
        if exc.response_status_code == HTTPStatus.NOT_FOUND:
            return None
        raise
    return _need(found, what)


def _one[T](label: str, found: list[T]) -> T | None:
    if len(found) > 1:
        raise InfraError(f"{label} returned {len(found)} matches; expected at most one")
    return found[0] if found else None


def _reason(exc: Exception) -> str:
    if isinstance(exc, AzureError):
        return azure_reason(exc)
    if isinstance(exc, ODataError) and exc.error is not None:
        status = exc.response_status_code
        return f"HTTP {status} {exc.error.code}: {exc.error.message}"
    if isinstance(exc, APIError):
        return f"HTTP {exc.response_status_code}: {exc.message}"
    return f"{type(exc).__name__}: {exc}"


class Entra:
    """One method per Graph call in plan section 2.3."""

    def __init__(self, ctx: Context) -> None:
        self._ctx = ctx

    def _run[T](self, label: str, action: Action[T]) -> T:
        try:
            return asyncio.run(self._call(action))
        except (APIError, httpx.HTTPError, AzureError) as exc:
            raise InfraError(f"{label} failed: {_reason(exc)}") from exc

    async def _call[T](self, action: Action[T]) -> T:
        auth = self._ctx.azure()
        # With no transport, msgraph-core builds its default Graph client.
        http = (
            None
            if auth.graph_transport is None
            else httpx.AsyncClient(transport=auth.graph_transport)
        )
        async with GraphClientFactory.create_with_default_middleware(
            client=http, options=options
        ) as graph_http:
            if auth.graph_credential is not None:
                return await action(_client(auth.graph_credential, graph_http))
            async with DefaultAzureCredential() as credential:
                return await action(_client(credential, graph_http))

    def _read[T](self, label: str, action: Action[T], placeholder: T) -> T:
        return self._ctx.read(label, lambda: self._run(label, action), placeholder)

    # Reads

    def me(self) -> str:
        async def action(c: GraphServiceClient) -> str:
            return _need(_need(await c.me.get(), "user").id, "user id")

        return self._read("GET /me", action, "<my-object-id>")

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
            found = await _all(builder.get(), lambda url: builder.with_url(url).get())
            return frozenset(_need(o.id, "owner id") for o in found)

        return self._read(label, action, frozenset())

    def find_app(self, name: str) -> App | None:
        label = f"GET /applications?$filter={_eq('displayName', name)}"
        query = ApplicationsRequestBuilder.ApplicationsRequestBuilderGetQueryParameters

        async def action(c: GraphServiceClient) -> list[App]:
            config = RequestConfiguration(
                query_parameters=query(filter=_eq("displayName", name))
            )
            found = await _all(
                c.applications.get(config),
                lambda url: c.applications.with_url(url).get(),
            )
            return [App(_need(a.app_id, "appId"), _need(a.id, "id")) for a in found]

        return _one(label, self._read(label, action, list[App]()))

    def find_group(self, name: str) -> Group | None:
        label = f"GET /groups?$filter={_eq('displayName', name)}"
        query = GroupsRequestBuilder.GroupsRequestBuilderGetQueryParameters

        async def action(c: GraphServiceClient) -> list[Group]:
            config = RequestConfiguration(
                query_parameters=query(filter=_eq("displayName", name))
            )
            found = await _all(
                c.groups.get(config), lambda url: c.groups.with_url(url).get()
            )
            return [Group(_need(g.id, "id")) for g in found]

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
            found = await _all(sps.get(config), lambda url: sps.with_url(url).get())
            return [ServicePrincipal(_need(s.id, "id")) for s in found]

        return _one(label, self._read(label, action, list[ServicePrincipal]()))

    def tenant_id(self) -> str:
        async def action(c: GraphServiceClient) -> str:
            orgs = await _all(
                c.organization.get(), lambda url: c.organization.with_url(url).get()
            )
            if len(orgs) != 1:
                raise InfraError(
                    f"GET /organization returned {len(orgs)} tenants; expected one"
                )
            return _need(orgs[0].id, "tenant id")

        return self._read("GET /organization", action, "<tenant-id>")

    def is_member(self, sp_id: str, group_id: str) -> bool:
        async def action(c: GraphServiceClient) -> bool:
            body = CheckMemberGroupsPostRequestBody(group_ids=[group_id])
            check = c.directory_objects.by_directory_object_id(
                sp_id
            ).check_member_groups
            found = _need(await check.post(body), "checkMemberGroups result")
            return group_id in (found.value or [])

        return self._read(
            f"POST /directoryObjects/{sp_id}/checkMemberGroups", action, False
        )

    def password_expiries(self, app_id: str) -> tuple[datetime, ...] | None:
        """The end dates of the app's secrets, or None when the app is missing."""
        by_app_id = ApplicationsWithAppIdRequestBuilder
        query = by_app_id.ApplicationsWithAppIdRequestBuilderGetQueryParameters

        async def action(c: GraphServiceClient) -> tuple[datetime, ...] | None:
            config = RequestConfiguration(
                query_parameters=query(select=["passwordCredentials"])
            )
            app = await _or_none(
                c.applications_with_app_id(app_id).get(config), "application"
            )
            if app is None:
                return None
            return tuple(
                _need(p.end_date_time, "endDateTime")
                for p in app.password_credentials or []
            )

        label = f"GET /applications(appId='{app_id}')?$select=passwordCredentials"
        return self._read(label, action, None)


def _client(
    credential: AsyncTokenCredential, http: httpx.AsyncClient
) -> GraphServiceClient:
    auth = AzureIdentityAuthenticationProvider(credential)
    return GraphServiceClient(request_adapter=GraphRequestAdapter(auth, client=http))
