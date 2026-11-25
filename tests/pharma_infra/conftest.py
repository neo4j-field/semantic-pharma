"""A fake shell, a fake SQL engine and a ``Context`` factory for the infra tests.

Every ``Context`` points ``PHARMA_ENV_FILE`` at ``tmp_path/.env``, so ``save_env``
never writes the real file. Like ``load_env``, the factory fills names the test
did not set from that file. ``workspace`` and ``account`` stand in for the
Databricks SDK clients.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from pharma_infra.core.context import Completed, Context
from pharma_load.azure_auth import AzureAuth
from pharma_load.dialects import Dialect, TsqlDialect
from pharma_load.engines import SqlEngine
from pharma_settings import ENV_FILE_VAR, load_env

from ..azure_replay import (
    ReplayTransport,
    StaticAsyncCredential,
    StaticCredential,
    unrecorded_graph_transport,
)

Responder = Callable[[list[str]], Completed]


@dataclass
class FakeShell:
    """Records every command. ``responses`` maps a command prefix to a result."""

    responses: dict[tuple[str, ...], Completed | Responder] = field(
        default_factory=dict
    )
    calls: list[list[str]] = field(default_factory=list)

    def __call__(
        self, args: Sequence[str], env: Mapping[str, str], *, capture: bool
    ) -> Completed:
        command = list(args)
        self.calls.append(command)
        best: tuple[str, ...] = ()
        for prefix in self.responses:
            if tuple(command[: len(prefix)]) == prefix and len(prefix) > len(best):
                best = prefix
        if not best:
            return Completed(0)
        response = self.responses[best]
        return response(command) if callable(response) else response

    def ran(self, *prefix: str) -> bool:
        return any(tuple(call[: len(prefix)]) == prefix for call in self.calls)


@dataclass
class Asker:
    answer: str = "yes"
    prompts: list[str] = field(default_factory=list)

    def __call__(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return self.answer


Answer = list[tuple[object, ...]] | Exception


@dataclass
class FakeEngine:
    """Answers each query from the first ``(needle, answer)`` pair it contains.

    An answer is the rows to return, or an exception to raise.
    """

    answers: list[tuple[str, Answer]] = field(default_factory=list)
    queries: list[str] = field(default_factory=list)

    @property
    def dialect(self) -> Dialect:
        return TsqlDialect()

    def query(self, sql: str) -> list[tuple[object, ...]]:
        self.queries.append(sql)
        for needle, answer in self.answers:
            if needle in sql:
                if isinstance(answer, Exception):
                    raise answer
                return answer
        raise AssertionError(f"FakeEngine has no answer for: {sql}")

    def execute(self, sql: str) -> None:
        self.query(sql)

    @contextmanager
    def connect(self, env: Mapping[str, str]) -> Iterator[SqlEngine]:
        """A ``Connect`` that hands out this engine."""
        yield self


ContextFactory = Callable[..., Context]
TOOLS = ("az", "fab")


@pytest.fixture
def make_engine() -> Callable[[list[tuple[str, Answer]]], FakeEngine]:
    return FakeEngine


@pytest.fixture
def shell() -> FakeShell:
    return FakeShell()


@pytest.fixture
def asker() -> Asker:
    return Asker()


@pytest.fixture
def make_ctx(tmp_path: Path, shell: FakeShell, asker: Asker) -> ContextFactory:
    """A ``Context`` whose PATH holds stub az and fab files, over tmp_path/.env."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for tool in TOOLS:
        stub = bin_dir / tool
        stub.write_text("#!/bin/sh\nexit 0\n")
        stub.chmod(0o755)

    def factory(
        env: dict[str, str] | None = None,
        *,
        dry_run: bool = False,
        assume_yes: bool = True,
        interactive: bool = True,
        workspace: object = None,
        account: object = None,
        azure: AzureAuth | None = None,
    ) -> Context:
        # With no fixtures, any Azure SDK request a test did not record fails.
        auth = azure or AzureAuth(
            StaticCredential(),
            ReplayTransport([]),
            graph_credential=StaticAsyncCredential(),
            graph_transport=unrecorded_graph_transport(),
        )
        values = {
            "PATH": str(bin_dir),
            ENV_FILE_VAR: str(tmp_path / ".env"),
            **(env or {}),
        }
        if Path(values[ENV_FILE_VAR]).is_file():
            load_env(values)
        return Context(
            dry_run=dry_run,
            assume_yes=assume_yes,
            env=values,
            shell=shell,
            ask=asker,
            interactive=lambda: interactive,
            sleep=lambda _: None,
            log_dir=tmp_path / "logs",
            make_workspace=lambda _: workspace,
            make_account=lambda _: account,
            make_azure=lambda _: auth,
        )

    return factory
