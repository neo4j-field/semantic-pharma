"""The reset-Aura live script, with the guard, settings and graph faked."""

import importlib.util
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType
from typing import Any, cast

import pytest

from pharma_semantic.neo4j import cli
from pharma_semantic.neo4j.config import Neo4jSettings
from pharma_semantic.neo4j.reset import WIPE_QUERY, ResetRefusedError
from pharma_semantic.neo4j.snapshot import Snapshot

_LIVE = Path(__file__).resolve().parents[2] / "scripts" / "live"
DB_ID = "made-up-aura-id"
URI = "neo4j+s://abc123.databases.neo4j.io"


class Fakes:
    def __init__(self, db_id: str) -> None:
        self.db_id = db_id
        self.writes: list[str] = []
        self.connects: list[Neo4jSettings] = []
        self.settings_loads: list[str] = []
        self.inputs: list[Any] = []

    def read(self, query: str, params: object = None) -> list[dict[str, str]]:
        return [{"id": self.db_id}]

    def write(self, query: str, params: object = None) -> None:
        self.writes.append(query)

    @contextmanager
    def connect(self, settings: Neo4jSettings) -> Iterator["Fakes"]:
        self.connects.append(settings)
        yield self


def _fake(
    mp: pytest.MonkeyPatch,
    tmp: Path,
    db_id: str = DB_ID,
    guard: Callable[[], None] | None = None,
) -> tuple[ModuleType, Fakes]:
    mp.syspath_prepend(str(_LIVE))
    spec = importlib.util.spec_from_file_location("reset_aura", _LIVE / "reset_aura.py")
    assert spec is not None and spec.loader is not None
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    fakes = Fakes(db_id)
    mp.setattr(script.guard, "require_ready", guard or (lambda: None))
    mp.setattr(script.guard, "B1_DONE", tmp / "b1-done")
    mp.setattr(script, "load_settings", fakes.settings_loads.append)
    mp.setattr(script, "connect", fakes.connect)
    mp.setattr(script, "build_plan", lambda inputs: inputs)
    mp.setattr(cli, "_inputs", fakes.inputs.append)
    mp.setattr(cli, "load", lambda graph, plan, size: 7)
    mp.setattr(cli, "export", lambda graph: Snapshot("// snap\n", "abc123hash"))
    mp.setattr(cli, "SNAPSHOT_OUT", tmp / "snapshot" / "layer.cypher")
    for prefix, uri in (("", URI), ("TWO_", URI.replace("abc", "dev"))):
        mp.setenv(f"{prefix}NEO4J_URI", uri)
        mp.setenv(f"{prefix}NEO4J_USERNAME", "u")
        mp.setenv(f"{prefix}NEO4J_PASSWORD", "p")
    mp.setenv("PHARMA_NEO4J_INSTANCE", "dev")
    return script, fakes


def _refuse() -> None:
    sys.exit("live script refused: test")


@pytest.mark.parametrize(
    ("guard", "id_text", "message"),
    [
        (_refuse, None, "live script refused"),
        (None, None, "does not exist"),
        (None, " \n", "empty"),
    ],
)
def test_refusals_exit_before_settings_or_a_connection(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    guard: Callable[[], None] | None,
    id_text: str | None,
    message: str,
) -> None:
    script, fakes = _fake(monkeypatch, tmp_path, guard=guard)
    if id_text is not None:
        (tmp_path / "aura-b2.id").write_text(id_text, encoding="utf-8")
    with pytest.raises(SystemExit, match=message) as exc:
        script.main()
    assert exc.value.code not in (0, None)
    connects = cast("list[object]", fakes.connects)
    assert fakes.settings_loads == connects == fakes.writes == []


def test_resets_scored_behind_the_recorded_id(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root, id_file = _LIVE.parents[1], tmp_path / "aura-b2.id"
    id_file.write_text(f"  {DB_ID}\n", encoding="utf-8")
    script, other = _fake(monkeypatch, tmp_path, db_id="another-id")
    with pytest.raises(SystemExit, match=r"gate refused the recorded id$") as refused:
        script.main()
    assert isinstance(refused.value.__context__, ResetRefusedError)
    shown = str(refused.value.code) + capsys.readouterr().out
    assert DB_ID not in shown
    assert "another-id" not in shown
    assert other.writes == []
    assert not cli.SNAPSHOT_OUT.exists()

    script, fakes = _fake(monkeypatch, tmp_path)
    script.main()
    paths = vars(fakes.inputs[0])
    assert paths == {
        "data": root / "data",
        "manifest": root / "data" / "manifest.json",
        "knowledge": root / "semantic" / "shared" / "knowledge",
    }
    assert all(p.is_absolute() for p in paths.values())
    assert [(s.instance, s.uri) for s in fakes.connects] == [("scored", URI)]
    assert fakes.writes == [WIPE_QUERY]
    assert fakes.settings_loads == ["reset_aura"]
    assert cli.SNAPSHOT_OUT.read_text(encoding="utf-8") == "// snap\n"
    out = capsys.readouterr().out
    assert DB_ID not in out
    assert "reset: instance scored, database id <recorded id>" in out.splitlines()
    assert out.splitlines()[-1] == f"done: snapshot abc123hash in {cli.SNAPSHOT_OUT}"
    assert len(out.splitlines()) == 7, out
