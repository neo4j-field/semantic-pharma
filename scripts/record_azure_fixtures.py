"""Record the step L read fixtures from the live targets, scrubbed.

Plan: docs/plans/azure-fabric-calls.md, section 4 (Fixtures) and section 6,
step L items 1, 4, 6 and 7. Each read runs once through a recording transport.
Each response is saved in the tests/fixtures/azure JSON shape with
"source": "recorded". A list that pages is saved as <name>.json,
<name>_page2.json and so on.

Only GET and HEAD are sent. Both recording transports refuse any other method
before it reaches the network, so no write is sent or recorded.
add_password.json stays a docs fixture.

Before a file is written, the scrubber swaps real values for fixed fakes:
- the known ids (subscription, workspace, lakehouse, capacity, SQL endpoint,
  tenant, me, app, service principal and group) for the fake GUIDs the docs
  fixtures use, and every other GUID for a numbered fake;
- the resource group, capacity and access connector names, and in any ARM id
  (/resourceGroups/<group>/providers/<namespace>/<type>/<name>) each group or
  resource name no setting named, as OtherRG<N>, othercap<N> for a capacity or
  otherres<N> otherwise. That fake replaces the name only in ARM id segments
  and in string values equal to it, so a group named like a word does not
  rewrite that word in free text. Any other mention stays, and the check
  refuses the file. A child resource name further down the path is not
  caught and is left to the hand diff;
- every email address, guest UPNs (name_domain#EXT#@tenant) included, the
  names of each user object, and the organization's name and domains. A user or
  organization object keeps only listed keys, and its mail and
  userPrincipalName become one fake email;
- the displayName and description of any other object whose id is not one of
  the known ids, such as other workspaces, capacities, groups and service
  principals. Objects with known ids are the repo's own and keep their names.
  The displayName, and any string or list item of that object equal to it
  (appDisplayName, alternativeNames), is swapped on that object only, the same
  fake for the same name in every file, so a field such as "role": "Admin"
  survives a group named Admin. Free-text mentions of such a name elsewhere,
  and derived forms such as a group's mailNickname or uniqueName, are not
  caught and are left to the hand diff;
- secretText, hint and the SQL endpoint connectionString;
- bearer tokens and JWTs, in URLs, headers and bodies.
Only the headers the replay fixtures use are kept. Then a check reads each
file's text, as written and percent-decoded. A real GUID, a known real value, a
real email, a guest marker (#EXT#), an ARM group or resource name that is not a
fake, or a token raises ScrubError, and the group writes no file. The check
cannot see a name it never learned, so sem1's diff before copying stays the
last gate.

A read whose response is not 2xx raises RecorderError, so a retry, a claims
challenge or a 404 is never saved under a success name.

Groups, chosen with --only (repeatable, default all):
  arm, graph, fabric   step L item 1. The capacity may be suspended.
  lakehouses           item 4. The capacity must be active.
  dfs                  item 6
  onelake_table        item 7

Settings come from pharma_settings (PHARMA_ENV_FILE): AZURE_SUBSCRIPTION_ID,
AZURE_RESOURCE_GROUP, FABRIC_CAPACITY_NAME, AZURE_ACCESS_CONNECTOR_NAME (default
pharma-onelake-connector, as in pharma-infra databricks federation),
FABRIC_WORKSPACE_ID, FABRIC_LAKEHOUSE_ID, FABRIC_SMOKE_TABLE (default
MATERIAL_NDC_XREF), and principals.yaml for the app name.

Run: PHARMA_ENV_FILE=<env> uv run python scripts/record_azure_fixtures.py
         --only graph --out <dir> < /dev/null
Each call writes one line to stderr: a counter, the method, the host and the
status. The Entra reads also print their REST labels, which hold real ids, so
never copy this log into the repo.
"""

from __future__ import annotations

import argparse
import itertools
import json
import re
import sys
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import TracebackType
from typing import Any, Literal, Protocol
from urllib.parse import quote, unquote, urlsplit

import httpx
from azure.core import PipelineClient
from azure.core.pipeline.policies import BearerTokenCredentialPolicy
from azure.core.pipeline.transport import HttpResponse as LegacyResponse
from azure.core.pipeline.transport import HttpTransport, RequestsTransport
from azure.core.rest import HttpRequest, HttpResponse
from azure.identity import DefaultAzureCredential
from azure.mgmt.databricks import AzureDatabricksManagementClient
from azure.mgmt.fabric import FabricMgmtClient
from pydantic import BaseModel, ConfigDict, JsonValue

from pharma_infra.core.context import Context
from pharma_infra.databricks.federation import DEFAULT_CONNECTOR
from pharma_infra.fabric.entra import Entra
from pharma_infra.fabric.principals import role_principals
from pharma_infra.fabric.smoke import SMOKE_TABLE
from pharma_load.azure_auth import AzureAuth, AzureTransport
from pharma_load.fabric_api import FabricClient
from pharma_load.fabric_items import FabricItems
from pharma_load.onelake import OneLake
from pharma_settings import REPO_DIR

DEFAULT_OUT = REPO_DIR.parent / "sem1-scratch" / "step-l-fixtures"
ONELAKE_TABLE = "https://onelake.table.fabric.microsoft.com"
# The OneLake table endpoint takes the same token audience as OneLake DFS.
STORAGE_SCOPE = "https://storage.azure.com/.default"

# The fakes the docs fixtures use.
ARM_SUBSCRIPTION = "00000000-0000-0000-0000-000000000001"
GRAPH_ME = "00000000-0000-0000-0000-0000000000a1"
GRAPH_APP_ID = "00000000-0000-0000-0000-0000000000b1"
GRAPH_APP_OBJECT = "00000000-0000-0000-0000-0000000000b2"
GRAPH_SP = "00000000-0000-0000-0000-0000000000c1"
GRAPH_GROUP = "00000000-0000-0000-0000-0000000000d1"
GRAPH_TENANT = "00000000-0000-0000-0000-0000000000e1"
FABRIC_WORKSPACE = "11111111-1111-4111-8111-111111111111"
FABRIC_CAPACITY = "22222222-2222-4222-8222-222222222222"
FABRIC_LAKEHOUSE = "33333333-3333-4333-8333-333333333333"
FABRIC_SQL_ENDPOINT = "44444444-4444-4444-8444-444444444444"
ONELAKE_WORKSPACE = "11111111-1111-1111-1111-111111111111"
ONELAKE_LAKEHOUSE = "22222222-2222-2222-2222-222222222222"
SQL_CONNECTION = "11111111.datawarehouse.fabric.microsoft.com"
_NUMBERED_PREFIX = "ffffffff-ffff-4fff-8fff-"
_NUMBERED = _NUMBERED_PREFIX + "{:012d}"

_READS = frozenset({"GET", "HEAD"})
_KEPT_HEADERS = frozenset({
    "content-type", "etag", "last-modified", "location", "retry-after",
    "azure-asyncoperation", "x-ms-continuation", "x-ms-error-code",
    "x-ms-operation-id", "x-ms-version", "x-ms-resource-type", "x-ms-blob-type",
    "x-ms-meta-hdi_isfolder", "x-ms-server-encrypted",
    "x-ms-request-server-encrypted",
})  # fmt: skip
_WIRE_HEADERS = frozenset({"content-length", "content-encoding", "transfer-encoding"})
_PERSON_KEYS = frozenset({
    "@odata.type", "@odata.context", "id", "accountEnabled", "displayName",
    "givenName", "surname", "mail", "userPrincipalName", "businessPhones",
    "type", "userDetails",
})  # fmt: skip
_PERSON_FAKES: dict[str, JsonValue] = {
    "givenName": "Test", "surname": "User", "businessPhones": [],
}  # fmt: skip
_ORG_KEYS = frozenset({"@odata.type", "id", "displayName", "verifiedDomains"})
_FIELD_FAKES = {
    "secretText": "fake-secret-text", "hint": "fak", "connectionString": SQL_CONNECTION,
}  # fmt: skip
_FAKE_EMAIL = "@example.com"
_GUEST = "#ext#"
_EMAIL_KEYS = ("mail", "userPrincipalName")
_FAKE_DESCRIPTION = "Fake description."

_GUID = re.compile(r"\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b", re.IGNORECASE)
_EMAIL = re.compile(r"[\w.%+'#-]+@(?:[\w-]+\.)+[a-z]{2,}", re.IGNORECASE)
# An ARM resource id. A GUID segment is left to the GUID scrub.
_ARM_ID = re.compile(
    r"/resourceGroups/(?P<group>[^/?#&\"'\s]+)"
    r"(?:/providers/[\w.]+/(?P<type>\w+)/(?P<name>[^/?#&\"'\s]+))?",
    re.IGNORECASE,
)
_TOKEN = re.compile(r"\bbearer\s+\S+|\beyJ[\w-]+\.[\w-]+(?:\.[\w-]*)?", re.IGNORECASE)


class ScrubError(RuntimeError):
    """A recording still holds a real value. The message never holds it."""


class WriteRefusedError(RuntimeError):
    """The recorder sends only GET and HEAD."""


class RecorderError(RuntimeError):
    """A read the recorder needs found nothing to record."""


@dataclass(frozen=True)
class Exchange:
    """One request and its response, as received."""

    method: str
    url: str
    status: int
    headers: Mapping[str, str]
    body: bytes


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class RecordedRequest(_Model):
    method: str
    url: str


class RecordedResponse(_Model):
    status: int
    headers: dict[str, str]
    body: JsonValue


class Recording(_Model):
    """The tests/fixtures/azure shape, which azure_replay.Fixture reads."""

    source: Literal["recorded"] = "recorded"
    doc: str | None = None
    request: RecordedRequest
    response: RecordedResponse


def _refuse_write(method: str) -> None:
    if method.upper() not in _READS:
        raise WriteRefusedError(f"{method} refused: the recorder sends reads only")


def _kept(headers: Mapping[str, str]) -> dict[str, str]:
    return {k: v for k, v in headers.items() if k.lower() in _KEPT_HEADERS}


def _line(count: int, method: str, url: str, status: int) -> str:
    return f"{count} {method} {urlsplit(url).hostname} {status}"


def _read(response: object) -> bytes:
    # azure-storage-file-datalake still sends through the legacy pipeline types.
    if isinstance(response, HttpResponse):
        return response.read()
    if isinstance(response, LegacyResponse):
        return response.body()
    raise TypeError(f"cannot record a {type(response).__name__}")


class _Recorder(Protocol):
    @property
    def exchanges(self) -> list[Exchange]: ...


class RecordingTransport(HttpTransport[HttpRequest, HttpResponse]):
    """An azure-core transport that sends reads through ``inner`` and keeps them."""

    def __init__(self, inner: AzureTransport, log: Callable[[str], None]) -> None:
        self._inner = inner
        self._log = log
        self.exchanges: list[Exchange] = []

    def send(self, request: HttpRequest, **kwargs: Any) -> HttpResponse:  # noqa: ANN401
        _refuse_write(request.method)
        response = self._inner.send(request, **kwargs)
        status = response.status_code
        headers = _kept(response.headers)
        exchange = Exchange(
            request.method, request.url, status, headers, _read(response)
        )
        self.exchanges.append(exchange)
        self._log(_line(len(self.exchanges), request.method, request.url, status))
        return response

    def open(self) -> None:
        self._inner.open()

    def close(self) -> None:
        self._inner.close()

    def __enter__(self) -> RecordingTransport:
        self._inner.__enter__()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self._inner.__exit__(exc_type, exc, tb)


class RecordingGraphTransport(httpx.AsyncBaseTransport):
    """An httpx transport for msgraph-sdk that sends reads and keeps them.

    Each request gets a fresh inner transport, because ``Entra`` runs each call
    in its own event loop and a pooled connection cannot cross loops.
    """

    def __init__(
        self,
        make_inner: Callable[[], httpx.AsyncBaseTransport],
        log: Callable[[str], None],
    ) -> None:
        self._make_inner = make_inner
        self._log = log
        self.exchanges: list[Exchange] = []

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        _refuse_write(request.method)
        async with self._make_inner() as inner:
            response = await inner.handle_async_request(request)
            body = await response.aread()
            await response.aclose()
        url, status = str(request.url), response.status_code
        self.exchanges.append(
            Exchange(request.method, url, status, _kept(response.headers), body)
        )
        self._log(_line(len(self.exchanges), request.method, url, status))
        headers = [
            (k, v)
            for k, v in response.headers.items()
            if k.lower() not in _WIRE_HEADERS
        ]
        return httpx.Response(status, headers=headers, content=body, request=request)


def _is_person(obj: Mapping[str, JsonValue]) -> bool:
    return (
        obj.get("@odata.type") == "#microsoft.graph.user"
        or "userPrincipalName" in obj
        or obj.get("type") == "User"
    )


@dataclass(frozen=True)
class Counters:
    """State a run's scrubbers share, so a fake never means two values."""

    guids: Iterator[int] = field(default_factory=lambda: itertools.count(1))
    names: Iterator[int] = field(default_factory=lambda: itertools.count(1))
    # Real displayName, lowercased, to its "Other <type> N" fake.
    other_names: dict[str, str] = field(default_factory=dict)


class Scrubber:
    """Swaps real values for fixed fakes, the same fake for a value every time."""

    def __init__(
        self, aliases: Mapping[str, str], counters: Counters | None = None
    ) -> None:
        self._aliases: dict[str, str] = {}
        # Every fake, lowercased, so the ARM check can tell a fake name.
        self._fake_names: set[str] = set()
        # ARM group and resource names no setting named, lowercased, to fakes.
        # Swapped only in ARM ids and equal string values, but still checked.
        self._arm: dict[str, str] = {}
        self._fakes = {g.lower() for g in globals().values() if _is_guid(g)}
        self._compiled: re.Pattern[str] | None = None
        self._checked: re.Pattern[str] | None = None
        counters = counters or Counters()
        self._guids, self._names = counters.guids, counters.names
        self._other_names = counters.other_names
        for real, fake in aliases.items():
            self.alias(real, fake)

    def alias(self, real: str | None, fake: str) -> None:
        """Swap ``real`` for ``fake`` everywhere. An empty value is ignored."""
        if _is_guid(fake):
            self._fakes.add(fake.lower())
        self._fake_names.add(fake.lower())
        if not real or real.lower() == fake.lower():
            return
        self._aliases[real.lower()] = fake
        # A value with nothing to encode would overwrite the raw fake.
        if (quoted := quote(real, safe="")) != real:
            self._aliases[quoted.lower()] = quote(fake, safe="")
        self._compiled = self._checked = None

    def scrub_all(self, exchanges: Sequence[Exchange]) -> list[Recording]:
        """Two passes: the first learns every real value, the second uses them all."""
        for exchange in exchanges:
            self._scrub(exchange)
        return [self._scrub(exchange) for exchange in exchanges]

    def check(self, name: str, text: str) -> None:
        """Raise if ``text`` still holds a real value. The error never names it."""
        for view in (text, unquote(text)):
            if _TOKEN.search(view):
                raise ScrubError(f"{name}: a bearer token is left")
            if _GUEST in view.lower():
                raise ScrubError(f"{name}: a guest UPN is left")
            if any(g.lower() not in self._fakes for g in _GUID.findall(view)):
                raise ScrubError(f"{name}: a real GUID is left")
            if any(not e.lower().endswith(_FAKE_EMAIL) for e in _EMAIL.findall(view)):
                raise ScrubError(f"{name}: a real email is left")
            if any(self._unlearned(m) for m in _ARM_ID.finditer(view)):
                raise ScrubError(f"{name}: an ARM group or resource name is left")
            pattern = self._check_pattern()
            if pattern is not None and pattern.search(view):
                raise ScrubError(f"{name}: a known real value is left")

    def _scrub(self, exchange: Exchange) -> Recording:
        method, url = exchange.method, exchange.url
        try:
            body: JsonValue = json.loads(exchange.body) if exchange.body else None
        except ValueError as exc:
            host = urlsplit(url).hostname
            raise ScrubError(f"{method} {host}: the body is not JSON") from exc
        headers = {k: self._text(v) for k, v in _kept(exchange.headers).items()}
        return Recording(
            request=RecordedRequest(method=method, url=self._text(url)),
            response=RecordedResponse(
                status=exchange.status, headers=headers, body=self._value(body)
            ),
        )

    def _value(self, value: JsonValue) -> JsonValue:
        match value:
            case dict():
                return self._object(value)
            case list():
                return [self._value(item) for item in value]
            case str():
                return self._arm.get(value.lower()) or self._text(value)
            case _:
                return value

    def _object(self, obj: dict[str, JsonValue]) -> JsonValue:
        if _is_person(obj):
            obj = {k: v for k, v in obj.items() if k in _PERSON_KEYS}
            obj |= {k: v for k, v in _PERSON_FAKES.items() if k in obj}
            self._learn_name(obj.get("displayName"))
            obj |= self._person_emails(obj)
        elif "verifiedDomains" in obj:
            obj = {k: v for k, v in obj.items() if k in _ORG_KEYS}
            self._learn_org(obj)
        elif self._is_other(obj):
            obj = self._rename_other(obj)
        scrubbed: dict[str, JsonValue] = {}
        for key, value in obj.items():
            fake = _FIELD_FAKES.get(key)
            if fake is not None and isinstance(value, str):
                self.alias(value, fake)
                scrubbed[key] = fake
            else:
                scrubbed[self._text(key)] = self._value(value)
        return scrubbed

    def _person_emails(self, person: Mapping[str, JsonValue]) -> dict[str, JsonValue]:
        reals = [v for k in _EMAIL_KEYS if isinstance(v := person.get(k), str)]
        known = [self._aliases[r.lower()] for r in reals if r.lower() in self._aliases]
        fake = known[0] if known else f"user{next(self._names)}{_FAKE_EMAIL}"
        for real in reals:
            if not real.lower().endswith(_FAKE_EMAIL):
                self._learn_domain(real.rsplit("@", 1)[-1])
                self.alias(real, fake)
        return {k: fake for k in _EMAIL_KEYS if k in person}

    def _is_other(self, obj: Mapping[str, JsonValue]) -> bool:
        # An id that maps to a numbered fake is not one of the repo's own.
        ident = obj.get("id")
        return (
            isinstance(ident, str)
            and _is_guid(ident)
            and self._guid(ident).startswith(_NUMBERED_PREFIX)
        )

    def _rename_other(self, obj: dict[str, JsonValue]) -> dict[str, JsonValue]:
        # In place only: a global alias would also rewrite a field value such
        # as "role": "Admin" when a group is named Admin.
        if isinstance(description := obj.get("description"), str):
            self.alias(description, _FAKE_DESCRIPTION)
        name = obj.get("displayName")
        if not isinstance(name, str):
            return obj
        if name.lower() not in self._other_names:
            kind = obj.get("type") or str(obj.get("@odata.type", "")).split(".")[-1]
            label = kind[:1].upper() + kind[1:] if isinstance(kind, str) else ""
            fake = f"Other {label or 'Item'} {next(self._names)}"
            self._other_names[name.lower()] = fake
        real, fake = name.lower(), self._other_names[name.lower()]
        # Sibling fields such as appDisplayName or alternativeNames repeat it.
        renamed = {k: _swap_name(v, real, fake) for k, v in obj.items()}
        if any(_holds_name(v, real) for v in renamed.values()):
            raise ScrubError("an Other object still holds its real name")
        return renamed

    def _learn_name(self, name: JsonValue) -> None:
        if isinstance(name, str) and name.lower() not in self._aliases:
            self.alias(name, f"Test User {next(self._names)}")

    def _learn_org(self, org: Mapping[str, JsonValue]) -> None:
        # An organization's id is the tenant id.
        if isinstance(tenant := org.get("id"), str):
            self.alias(tenant, GRAPH_TENANT)
        if isinstance(name := org.get("displayName"), str):
            self.alias(name, "Example Org")
        domains = org.get("verifiedDomains")
        for domain in domains if isinstance(domains, list) else []:
            if isinstance(domain, dict) and isinstance(real := domain.get("name"), str):
                initial = real.endswith(".onmicrosoft.com")
                self.alias(
                    real, "example.onmicrosoft.com" if initial else "example.com"
                )

    def _text(self, text: str) -> str:
        text = _TOKEN.sub("fake-token", text)
        self._learn_arm(text)
        text = _ARM_ID.sub(self._swap_arm, text)
        pattern = self._pattern()
        if pattern is not None:
            text = pattern.sub(lambda m: self._aliases[m.group().lower()], text)
        text = _GUID.sub(lambda m: self._guid(m.group()), text)
        return _EMAIL.sub(lambda m: self._email(m.group()), text)

    def _learn_arm(self, text: str) -> None:
        # Learn a fake for each ARM id segment that no setting named.
        for match in _ARM_ID.finditer(text):
            unlearned = self._unlearned(match)
            if match["group"] in unlearned:
                self._learn_arm_name(match["group"], f"OtherRG{next(self._names)}")
            if match["name"] in unlearned:
                kind = (
                    "othercap" if match["type"].lower() == "capacities" else "otherres"
                )
                self._learn_arm_name(match["name"], f"{kind}{next(self._names)}")

    def _learn_arm_name(self, real: str, fake: str) -> None:
        self._fake_names.add(fake.lower())
        self._arm[real.lower()] = fake
        self._checked = None

    def _swap_arm(self, match: re.Match[str]) -> str:
        # The name comes after the group, so swapping it first keeps the
        # group's offsets.
        text, start = match.group(), match.start()
        for key in ("name", "group"):
            real = match[key]
            if real is not None and (fake := self._arm.get(real.lower())):
                begin, end = match.span(key)
                text = text[: begin - start] + fake + text[end - start :]
        return text

    def _unlearned(self, match: re.Match[str]) -> list[str]:
        segments = (match["group"], match["name"])
        return [
            s
            for s in segments
            if s is not None
            and not _is_guid(s)
            and s.lower() not in self._aliases
            and s.lower() not in self._arm
            and s.lower() not in self._fake_names
        ]

    def _guid(self, guid: str) -> str:
        if guid.lower() in self._fakes:
            return guid
        if guid.lower() not in self._aliases:
            self.alias(guid, _NUMBERED.format(next(self._guids)))
        return self._aliases[guid.lower()]

    def _email(self, email: str) -> str:
        if email.lower().endswith(_FAKE_EMAIL):
            return email
        if email.lower() not in self._aliases:
            self._learn_domain(email.rsplit("@", 1)[-1])
            self.alias(email, f"user{next(self._names)}{_FAKE_EMAIL}")
        return self._aliases[email.lower()]

    def _learn_domain(self, domain: str) -> None:
        if domain.lower() not in self._aliases:
            self.alias(domain, "example.com")

    def _pattern(self) -> re.Pattern[str] | None:
        """Every alias, for the swap."""
        if self._compiled is None:
            self._compiled = _words(self._aliases)
        return self._compiled

    def _check_pattern(self) -> re.Pattern[str] | None:
        """Every alias and every ARM-learned name, for the final check."""
        if self._checked is None:
            self._checked = _words([*self._aliases, *self._arm])
        return self._checked


def _words(keys: Iterable[str]) -> re.Pattern[str] | None:
    """A pattern for any of ``keys`` as a whole word, or None for no keys."""
    ordered = sorted(keys, key=len, reverse=True)
    if not ordered:
        return None
    either = "|".join(map(re.escape, ordered))
    return re.compile(rf"(?<![\w-])(?:{either})(?![\w-])", re.I)


def _swap_name(value: JsonValue, real: str, fake: str) -> JsonValue:
    """``fake`` for ``value``, or for each list item, that equals ``real``."""
    if isinstance(value, str):
        return fake if value.lower() == real else value
    if isinstance(value, list):
        return [fake if isinstance(i, str) and i.lower() == real else i for i in value]
    return value


def _holds_name(value: JsonValue, real: str) -> bool:
    items = value if isinstance(value, list) else [value]
    return any(isinstance(i, str) and i.lower() == real for i in items)


def _is_guid(value: object) -> bool:
    return isinstance(value, str) and _GUID.fullmatch(value) is not None


@dataclass(frozen=True)
class Recorded:
    """The exchanges one read made, saved as one file per exchange."""

    area: str
    name: str
    exchanges: Sequence[Exchange]

    def paths(self) -> list[Path]:
        pages = [f"{self.name}_page{n}" for n in range(2, len(self.exchanges) + 1)]
        return [Path(self.area) / f"{n}.json" for n in [self.name, *pages]]


class Reads:
    """Runs each read and keeps the exchanges it made."""

    def __init__(self, area: str, recorder: _Recorder) -> None:
        self._area = area
        self._recorder = recorder
        self.recorded: list[Recorded] = []

    def __call__[T](self, name: str, call: Callable[[], T]) -> T:
        start = len(self._recorder.exchanges)
        result = call()
        made = tuple(self._recorder.exchanges[start:])
        if not made:
            raise RecorderError(f"{self._area}/{name} sent no request")
        for exchange in made:
            if not 200 <= exchange.status < 300:
                raise RecorderError(
                    f"{self._area}/{name} got status {exchange.status}, not saved"
                )
        self.recorded.append(Recorded(self._area, name, made))
        return result


def write_all(
    out: Path, recorded: Sequence[Recorded], scrubber: Scrubber
) -> list[Path]:
    """Scrub and check every file, then write them all. One failure writes none."""
    paths = [path for r in recorded for path in r.paths()]
    fixtures = scrubber.scrub_all([e for r in recorded for e in r.exchanges])
    texts = [json.dumps(f.model_dump(mode="json"), indent=2) + "\n" for f in fixtures]
    for path, text in zip(paths, texts, strict=True):
        scrubber.check(str(path), text)
    for path, text in zip(paths, texts, strict=True):
        (out / path).parent.mkdir(parents=True, exist_ok=True)
        (out / path).write_text(text)
    return [out / path for path in paths]


@dataclass(frozen=True)
class Live:
    ctx: Context
    auth: AzureAuth
    azure: RecordingTransport
    graph: RecordingGraphTransport


def _found[T](value: T | None, what: str) -> T:
    if value is None:
        raise RecorderError(f"{what} was not found, so its reads cannot be recorded")
    return value


def _arm(live: Live, scrubber: Scrubber) -> list[Recorded]:
    env = live.ctx
    env.require_env("AZURE_ACCESS_CONNECTOR_NAME", "FABRIC_CAPACITY_NAME")
    sub, group = env.get("AZURE_SUBSCRIPTION_ID"), env.get("AZURE_RESOURCE_GROUP")
    credential, reads = live.auth.credential, Reads("arm", live.azure)
    fabric = FabricMgmtClient(credential, sub, transport=live.azure)
    dbx = AzureDatabricksManagementClient(credential, sub, transport=live.azure)
    capacity, connector = (
        env.get("FABRIC_CAPACITY_NAME"),
        env.get("AZURE_ACCESS_CONNECTOR_NAME"),
    )
    reads("capacity_get", lambda: fabric.fabric_capacities.get(group, capacity))
    reads("access_connector_get", lambda: dbx.access_connectors.get(group, connector))
    return reads.recorded


def _graph(live: Live, scrubber: Scrubber) -> list[Recorded]:
    entra, reads = Entra(live.ctx), Reads("graph", live.graph)
    app_name = role_principals(live.ctx.env)[0].name
    scrubber.alias(reads("me", entra.me), GRAPH_ME)
    scrubber.alias(reads("organization", entra.tenant_id), GRAPH_TENANT)
    app = _found(reads("applications_by_name", lambda: entra.find_app(app_name)), "app")
    scrubber.alias(app.app_id, GRAPH_APP_ID)
    scrubber.alias(app.object_id, GRAPH_APP_OBJECT)
    reads("app_owners", lambda: entra.app_owners(app.object_id))
    reads("application_passwords", lambda: entra.password_expiries(app.app_id))
    find_sp = lambda: entra.find_service_principal(app.app_id)  # noqa: E731
    scrubber.alias(
        _found(reads("service_principals_by_app", find_sp), "SP").id, GRAPH_SP
    )
    find_group = lambda: entra.find_group(live.ctx.resources.fabric_role_group)  # noqa: E731
    group = _found(reads("groups_by_name", find_group), "group")
    scrubber.alias(group.id, GRAPH_GROUP)
    reads("group_owners", lambda: entra.group_owners(group.id))
    return reads.recorded


def _fabric(live: Live, scrubber: Scrubber) -> list[Recorded]:
    items, reads = FabricItems(FabricClient(live.auth)), Reads("fabric", live.azure)
    ws = live.ctx.get("FABRIC_WORKSPACE_ID")
    reads("workspaces_list", items.list_workspaces)
    reads("workspace_get", lambda: items.get_workspace(ws))
    for capacity in reads("capacities_list", items.list_capacities):
        if capacity.display_name == live.ctx.get("FABRIC_CAPACITY_NAME"):
            scrubber.alias(capacity.id, FABRIC_CAPACITY)
    reads("roles_list", lambda: items.list_role_assignments(ws))
    return reads.recorded


def _lakehouses(live: Live, scrubber: Scrubber) -> list[Recorded]:
    items, reads = FabricItems(FabricClient(live.auth)), Reads("fabric", live.azure)
    ws, lh = live.ctx.get("FABRIC_WORKSPACE_ID"), live.ctx.get("FABRIC_LAKEHOUSE_ID")
    for lakehouse in reads("lakehouses_list", lambda: items.list_lakehouses(ws)):
        # A lakehouse with no SQL endpoint yet has no endpoint id to alias.
        endpoint = lakehouse.properties.sql_endpoint_properties
        if lakehouse.id == lh and endpoint is not None:
            scrubber.alias(endpoint.id, FABRIC_SQL_ENDPOINT)
    return reads.recorded


def _dfs(live: Live, scrubber: Scrubber) -> list[Recorded]:
    ws, lh = live.ctx.get("FABRIC_WORKSPACE_ID"), live.ctx.get("FABRIC_LAKEHOUSE_ID")
    lake, reads = OneLake(live.auth, ws, lh), Reads("dfs", live.azure)
    table = live.ctx.default_env("FABRIC_SMOKE_TABLE", SMOKE_TABLE)
    reads("list_tables", lambda: lake.list("Tables"))
    reads("list_tables_dbo", lambda: lake.list("Tables/dbo"))
    reads("head_found", lambda: lake.exists(f"Tables/dbo/{table}"))
    return reads.recorded


def _onelake_table(live: Live, scrubber: Scrubber) -> list[Recorded]:
    ws, lh = live.ctx.get("FABRIC_WORKSPACE_ID"), live.ctx.get("FABRIC_LAKEHOUSE_ID")
    table = live.ctx.default_env("FABRIC_SMOKE_TABLE", SMOKE_TABLE)
    url = (
        f"{ONELAKE_TABLE}/delta/{ws}/{lh}/api/2.1/unity-catalog/tables/{lh}.dbo.{table}"
    )
    policy = BearerTokenCredentialPolicy(live.auth.credential, STORAGE_SCOPE)
    client = PipelineClient[HttpRequest, HttpResponse](
        ONELAKE_TABLE, policies=[policy], transport=live.azure
    )
    reads = Reads("onelake_table", live.azure)
    reads("get_table", lambda: client.send_request(HttpRequest("GET", url)))
    return reads.recorded


GROUPS: dict[str, Callable[[Live, Scrubber], list[Recorded]]] = {
    "arm": _arm,
    "graph": _graph,
    "fabric": _fabric,
    "lakehouses": _lakehouses,
    "dfs": _dfs,
    "onelake_table": _onelake_table,
}
_ONELAKE_GROUPS = frozenset({"dfs", "onelake_table"})
_NEEDS = ("AZURE_SUBSCRIPTION_ID", "AZURE_RESOURCE_GROUP", "FABRIC_WORKSPACE_ID",
          "FABRIC_LAKEHOUSE_ID")  # fmt: skip


def _settings_aliases(ctx: Context, group: str) -> dict[str, str]:
    onelake = group in _ONELAKE_GROUPS
    return {
        ctx.get("AZURE_SUBSCRIPTION_ID"): ARM_SUBSCRIPTION,
        ctx.get("AZURE_RESOURCE_GROUP"): "TestRG",
        ctx.get("FABRIC_CAPACITY_NAME"): "pharmacap",
        ctx.get("AZURE_ACCESS_CONNECTOR_NAME"): "pharma-connector",
        ctx.get("AZURE_TENANT_ID"): GRAPH_TENANT,
        ctx.get("FABRIC_WORKSPACE_ID"): ONELAKE_WORKSPACE
        if onelake
        else FABRIC_WORKSPACE,
        ctx.get("FABRIC_LAKEHOUSE_ID"): ONELAKE_LAKEHOUSE
        if onelake
        else FABRIC_LAKEHOUSE,
    }


def apply_defaults(ctx: Context) -> None:
    """Fill a blank setting with the default pharma-infra uses for it."""
    ctx.default_env("AZURE_ACCESS_CONNECTOR_NAME", DEFAULT_CONNECTOR)


def _log(line: str) -> None:
    sys.stderr.write(line + "\n")
    sys.stderr.flush()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", action="append", choices=sorted(GROUPS))
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    ctx = Context.create(dry_run=False, assume_yes=False)
    ctx.require_env(*_NEEDS)
    apply_defaults(ctx)
    with RequestsTransport() as inner:
        azure = RecordingTransport(inner, _log)
        graph = RecordingGraphTransport(
            lambda: httpx.AsyncHTTPTransport(http2=True), _log
        )
        auth = AzureAuth(DefaultAzureCredential(), azure, graph_transport=graph)
        ctx.make_azure = lambda env: auth
        live, counters = Live(ctx, auth, azure, graph), Counters()
        for group in args.only or list(GROUPS):
            _log(f"group {group}: start")
            scrubber = Scrubber(_settings_aliases(ctx, group), counters)
            written = write_all(args.out, GROUPS[group](live, scrubber), scrubber)
            _log(f"group {group}: wrote {len(written)} files under {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
