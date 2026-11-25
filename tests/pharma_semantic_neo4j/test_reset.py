"""``pharma-neo reset``: the identity gate, then wipe, build and snapshot, on fakes."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from neo4j.exceptions import ServiceUnavailable

from pharma_semantic.neo4j import cli
from pharma_semantic.neo4j.build import BATCH_SIZE, BuildInputs, load
from pharma_semantic.neo4j.cli import main, run_reset
from pharma_semantic.neo4j.config import Neo4jSettings, SettingsError
from pharma_semantic.neo4j.model import LoadPlan
from pharma_semantic.neo4j.reset import DB_ID_QUERY, WIPE_QUERY, ResetRefusedError
from pharma_semantic.neo4j.snapshot import export
from pharma_settings.neo4j_instance import INSTANCE_VAR, Neo4jInstance

from .conftest import FakeGraph

DB_ID = "5f1c7a90-aura-db"
HIDDEN = "hunter2-hidden"
URI = "neo4j+s://user:urlpass@abc123.databases.neo4j.io"
Step = tuple[str, str]


class ResetGraph:
    """A FakeGraph that also answers the id read and the wipe, and keeps every
    read and write in order as (kind, statement name)."""

    def __init__(
        self,
        id_rows: list[dict[str, Any]] | None = None,
        read_error: Exception | None = None,
    ) -> None:
        self.id_rows = [{"id": DB_ID}] if id_rows is None else id_rows
        self.read_error = read_error
        self.inner = FakeGraph()
        self.steps: list[Step] = []

    def read(
        self, query: str, params: Mapping[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        if query == DB_ID_QUERY:
            self.steps.append(("read", "db_id"))
            if self.read_error is not None:
                raise self.read_error
            return self.id_rows
        rows = self.inner.read(query, params)
        self.steps.append(("read", self.inner.calls[-1][0]))
        return rows

    def write(self, query: str, params: Mapping[str, Any] | None = None) -> None:
        if query == WIPE_QUERY:
            self.steps.append(("write", "wipe"))
            return
        self.inner.write(query, params)
        self.steps.append(("write", self.inner.calls[-1][0]))

    @property
    def writes(self) -> list[str]:
        return [name for kind, name in self.steps if kind == "write"]


class FakeConnect:
    """A connect function that hands out one graph and counts its calls."""

    def __init__(self, graph: ResetGraph) -> None:
        self.graph = graph
        self.calls: list[Neo4jSettings] = []

    @contextmanager
    def __call__(self, settings: Neo4jSettings) -> Iterator[ResetGraph]:
        self.calls.append(settings)
        yield self.graph


def _settings(
    instance: Neo4jInstance | None = Neo4jInstance.DEV, uri: str = URI
) -> Neo4jSettings:
    return Neo4jSettings(uri=uri, username="u", password=HIDDEN, instance=instance)


def _expected_steps(plan: LoadPlan) -> list[Step]:
    build, snap = ResetGraph(), ResetGraph()
    load(build, plan, BATCH_SIZE)
    export(snap)
    assert build.steps and all(kind == "write" for kind, _ in build.steps)
    assert snap.steps and all(kind == "read" for kind, _ in snap.steps)
    return [("read", "db_id"), ("write", "wipe"), *build.steps, *snap.steps]


def _refused(graph: ResetGraph, settings: Neo4jSettings, plan: LoadPlan) -> FakeConnect:
    connect = FakeConnect(graph)
    with pytest.raises(ResetRefusedError):
        run_reset(
            settings,
            plan,
            DB_ID,
            batch_size=BATCH_SIZE,
            connect_fn=connect,
        )
    assert graph.writes == []
    return connect


@pytest.mark.parametrize("instance", list(Neo4jInstance))
def test_reset_reads_the_id_then_wipes_builds_and_snapshots(
    instance: Neo4jInstance, plan: LoadPlan, capsys: pytest.CaptureFixture[str]
) -> None:
    graph = ResetGraph()
    connect = FakeConnect(graph)
    snapshot = run_reset(
        _settings(instance),
        plan,
        DB_ID,
        batch_size=BATCH_SIZE,
        connect_fn=connect,
    )
    assert graph.steps == _expected_steps(plan)
    assert len(connect.calls) == 1
    assert snapshot == export(ResetGraph())
    printed = capsys.readouterr().out
    assert printed.splitlines()[0] == (
        f"reset: instance {instance.value}, database id {DB_ID}"
    )
    assert HIDDEN not in printed
    assert "urlpass" not in printed


@pytest.mark.parametrize(
    "rows",
    [
        [{"id": "another-db"}],
        [{"id": DB_ID + "0"}],
        [{"id": DB_ID[:-1]}],
        [{"id": f" {DB_ID}"}],
        [{"id": DB_ID.upper()}],
        [{"id": None}],
        [{}],
        [],
        [{"id": DB_ID}, {"id": DB_ID}],
    ],
)
def test_an_id_that_is_not_exactly_the_expected_one_writes_nothing(
    rows: list[dict[str, Any]], plan: LoadPlan
) -> None:
    graph = ResetGraph(id_rows=rows)
    connect = _refused(graph, _settings(), plan)
    assert graph.steps == [("read", "db_id")]
    assert len(connect.calls) == 1


def test_a_failed_id_read_writes_nothing(plan: LoadPlan) -> None:
    graph = ResetGraph(read_error=ServiceUnavailable("gone"))
    with pytest.raises(ServiceUnavailable):
        run_reset(
            _settings(),
            plan,
            DB_ID,
            batch_size=BATCH_SIZE,
            connect_fn=FakeConnect(graph),
        )
    assert graph.steps == [("read", "db_id")]


@pytest.mark.parametrize(
    "uri",
    [
        "bolt://localhost:7687",
        "neo4j://LOCALHOST",
        "bolt://127.0.0.1:47687",
        "bolt://127.0.0.2:7687",
        "neo4j://[::1]:7687",
        "neo4j://u:p@localhost:7687",
        "localhost:7687",
    ],
)
def test_a_local_uri_is_refused_before_connecting(uri: str, plan: LoadPlan) -> None:
    graph = ResetGraph()
    assert _refused(graph, _settings(uri=uri), plan).calls == []
    assert graph.steps == []


def test_an_unset_selector_is_refused_before_connecting(plan: LoadPlan) -> None:
    graph = ResetGraph()
    assert _refused(graph, _settings(instance=None), plan).calls == []
    assert graph.steps == []


ENV = {
    "NEO4J_URI": "neo4j+s://one.example.io",
    "NEO4J_USERNAME": "one-user",
    "NEO4J_PASSWORD": "one-" + HIDDEN,
    "TWO_NEO4J_URI": "neo4j+s://two.example.io",
    "TWO_NEO4J_USERNAME": "two-user",
    "TWO_NEO4J_PASSWORD": "two-" + HIDDEN,
}


@dataclass(frozen=True)
class CliEnv:
    connect: FakeConnect
    made: list[Neo4jSettings]
    plan: LoadPlan


@pytest.fixture
def cli_env(
    monkeypatch: pytest.MonkeyPatch, inputs: BuildInputs, plan: LoadPlan
) -> CliEnv:
    """main with fake inputs, a fake connect and a list of settings reads."""
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(cli, "_inputs", lambda args: inputs)
    connect = FakeConnect(ResetGraph())
    monkeypatch.setattr(cli, "connect", connect)
    made: list[Neo4jSettings] = []
    original = Neo4jSettings.from_env

    def counted(env: Mapping[str, str] | None = None) -> Neo4jSettings:
        made.append(original() if env is None else original(env))
        return made[-1]

    monkeypatch.setattr(Neo4jSettings, "from_env", staticmethod(counted))
    return CliEnv(connect, made, plan)


@pytest.mark.parametrize(
    "case", [("scored", "one.example.io"), ("dev", "two.example.io")]
)
def test_the_command_uses_one_settings_value_and_one_connection(
    case: tuple[str, str],
    cli_env: CliEnv,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    selector, host = case
    connect, made = cli_env.connect, cli_env.made
    monkeypatch.setenv(INSTANCE_VAR, selector)
    out = tmp_path / "snap" / "layer.cypher"
    assert main(["reset", "--expect-db-id", DB_ID, "--out", str(out)]) == 0
    assert len(made) == 1
    assert connect.calls == made
    assert host in made[0].uri
    assert connect.graph.steps == _expected_steps(cli_env.plan)
    snapshot = export(ResetGraph())
    assert out.read_text(encoding="utf-8") == snapshot.text
    printed = capsys.readouterr()
    lines = printed.out.splitlines()
    assert lines[0] == f"reset: instance {selector}, database id {DB_ID}"
    assert lines[-1] == f"{snapshot.sha256}  {out}"
    assert HIDDEN not in printed.out + printed.err
    assert host not in printed.out + printed.err


def test_the_command_refuses_an_unset_selector(
    cli_env: CliEnv,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    connect = cli_env.connect
    monkeypatch.delenv(INSTANCE_VAR, raising=False)
    assert main(["reset", "--expect-db-id", DB_ID, "--out", str(tmp_path / "x")]) == 2
    assert INSTANCE_VAR in capsys.readouterr().err
    assert connect.calls == []


def test_the_command_requires_the_expected_id(
    cli_env: CliEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    connect = cli_env.connect
    monkeypatch.setenv(INSTANCE_VAR, "dev")
    with pytest.raises(SystemExit) as caught:
        main(["reset"])
    assert caught.value.code == 2
    assert connect.calls == []


def test_a_refusal_is_a_settings_error() -> None:
    assert issubclass(ResetRefusedError, SettingsError)


SCORED_OUT = Path("semantic/neo4j/snapshot/layer.cypher")
# The real repo's snapshot directory, from this file's place in the tree and not
# from cli or cypher.
REPO_SNAPSHOT_DIR = Path(__file__).resolve().parents[2] / SCORED_OUT.parent


@pytest.fixture
def repo_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """tmp_path as a stand-in repo root: the cwd, with cli.SNAPSHOT_OUT under it."""
    monkeypatch.setattr(cli, "SNAPSHOT_OUT", tmp_path / SCORED_OUT)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _outside(snapshot_dir: Path) -> str:
    return f"outside {snapshot_dir.as_posix()}/"


def test_the_snapshot_default_is_anchored_to_the_repo_root() -> None:
    expected = REPO_SNAPSHOT_DIR / "layer.cypher"
    assert cli.SNAPSHOT_OUT.is_absolute()
    assert expected == cli.SNAPSHOT_OUT
    assert (expected.parent.parent / "schema.cypher").is_file()


def test_a_dev_reset_from_another_cwd_into_the_repo_snapshot_dir_is_refused(
    cli_env: CliEnv,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # The relative default resolved against the cwd let an absolute --out into
    # the real snapshot directory pass. The stub stops any write if it does.
    calls: list[Neo4jSettings] = []

    def refuse(settings: Neo4jSettings) -> None:
        calls.append(settings)
        raise AssertionError("reset connected")

    monkeypatch.setattr(cli, "connect", refuse)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv(INSTANCE_VAR, "dev")
    out = REPO_SNAPSHOT_DIR / "dev.cypher"
    assert not out.exists()
    assert main(["reset", "--expect-db-id", DB_ID, "--out", str(out)]) == 2
    assert _outside(REPO_SNAPSHOT_DIR) in capsys.readouterr().err
    assert calls == []
    assert not out.exists()


def test_a_dev_reset_without_out_is_refused(
    cli_env: CliEnv,
    repo_root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv(INSTANCE_VAR, "dev")
    assert main(["reset", "--expect-db-id", DB_ID]) == 2
    assert _outside(repo_root / SCORED_OUT.parent) in capsys.readouterr().err
    assert cli_env.connect.calls == []
    assert not (repo_root / "semantic").exists()


@pytest.mark.parametrize(
    "out",
    [
        "semantic/neo4j/snapshot/layer.cypher",
        "./semantic/neo4j/snapshot/layer.cypher",
        "semantic/neo4j/x/../snapshot/layer.cypher",
        "semantic/neo4j/snapshot/dev.cypher",
        "{tmp}/semantic/neo4j/snapshot/layer.cypher",
    ],
)
def test_a_dev_reset_into_the_scored_snapshot_directory_is_refused(
    out: str,
    cli_env: CliEnv,
    repo_root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Relative outs are relative to the cwd, the stand-in repo root.
    monkeypatch.setenv(INSTANCE_VAR, "dev")
    argv = ["reset", "--expect-db-id", DB_ID, "--out", out.format(tmp=repo_root)]
    assert main(argv) == 2
    assert _outside(repo_root / SCORED_OUT.parent) in capsys.readouterr().err
    assert cli_env.connect.calls == []
    assert not (repo_root / "semantic").exists()


def test_a_dev_reset_writes_an_out_outside_the_scored_directory(
    cli_env: CliEnv, repo_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(INSTANCE_VAR, "dev")
    out = repo_root / "dev" / "layer.cypher"
    assert main(["reset", "--expect-db-id", DB_ID, "--out", str(out)]) == 0
    assert out.read_text(encoding="utf-8") == export(ResetGraph()).text
    assert len(cli_env.connect.calls) == 1
    assert not (repo_root / "semantic").exists()


def test_a_scored_reset_without_out_writes_the_snapshot_default(
    cli_env: CliEnv,
    repo_root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv(INSTANCE_VAR, "scored")
    assert main(["reset", "--expect-db-id", DB_ID]) == 0
    snapshot = export(ResetGraph())
    assert (repo_root / SCORED_OUT).read_text(encoding="utf-8") == snapshot.text
    assert capsys.readouterr().out.splitlines()[-1] == (
        f"{snapshot.sha256}  {repo_root / SCORED_OUT}"
    )
    assert len(cli_env.connect.calls) == 1


def test_a_snapshot_without_out_writes_the_patched_default(
    cli_env: CliEnv,
    repo_root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # main builds the parser, so the --out default is read after the patch.
    monkeypatch.delenv(INSTANCE_VAR, raising=False)
    assert main(["snapshot"]) == 0
    snapshot = export(ResetGraph())
    assert (repo_root / SCORED_OUT).read_text(encoding="utf-8") == snapshot.text
    assert capsys.readouterr().out.splitlines()[-1] == (
        f"{snapshot.sha256}  {repo_root / SCORED_OUT}"
    )
    assert len(cli_env.connect.calls) == 1


def test_an_unset_selector_is_refused_before_the_out_check(
    cli_env: CliEnv,
    repo_root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.delenv(INSTANCE_VAR, raising=False)
    assert main(["reset", "--expect-db-id", DB_ID]) == 2
    err = capsys.readouterr().err
    assert INSTANCE_VAR in err
    assert "outside" not in err
    assert cli_env.connect.calls == []
    assert not (repo_root / "semantic").exists()
