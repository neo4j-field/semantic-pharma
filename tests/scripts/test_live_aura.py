"""The reset-Aura live script, with the guard, settings and graph faked."""

import importlib.util
import json
import re
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType
from typing import Any, cast

import pyarrow.parquet as pq
import pytest

from pharma_data.master import Tables
from pharma_data.spec import TABLES
from pharma_data.writer import to_arrow, write_all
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
    mp.setattr(script.guard, "require_data", lambda: None)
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


def test_the_data_tie_runs_right_after_the_guard(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """r4-dbx-only rule 7 [seq M1]: a refused data tie stops the reset before the
    id file, the settings or a connection."""
    calls: list[str] = []

    def data() -> None:
        calls.append("data")
        sys.exit("live script refused: data/x.parquet does not match")

    script, fakes = _fake(monkeypatch, tmp_path, guard=lambda: calls.append("guard"))
    monkeypatch.setattr(script.guard, "require_data", data)
    (tmp_path / "aura-b2.id").write_text(DB_ID, encoding="utf-8")
    with pytest.raises(SystemExit, match=r"data/x\.parquet does not match"):
        script.main()
    assert calls == ["guard", "data"]
    assert fakes.settings_loads == fakes.writes == []
    assert cast("list[object]", fakes.connects) == []


HASH = re.compile(r"[0-9a-f]{64}")


@pytest.fixture
def tie(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> tuple[ModuleType, Path]:
    """The guard over a data folder of empty tables and one knowledge file, with
    its manifest and a pin of the manifest's hash."""
    monkeypatch.syspath_prepend(str(_LIVE))
    guard = importlib.import_module("guard")
    assert guard.DATA == guard.ROOT / "data"
    assert guard.PINNED == guard.ROOT / "contracts" / "tables.json"
    data = tmp_path / "data"
    tables: Tables = {s.key: {c: [] for c in s.column_names} for s in TABLES}
    manifest = write_all(tables, {"glossary": [{"term": "x"}]}, 0, data)
    pin = tmp_path / "tables.json"
    pin.write_text(
        json.dumps({"contract": "C1", "manifest_hash": manifest["manifest_hash"]})
    )
    monkeypatch.setattr(guard, "DATA", data)
    monkeypatch.setattr(guard, "PINNED", pin)
    return guard, data


def _refusal(guard: ModuleType) -> str:
    with pytest.raises(SystemExit) as stop:
        guard.require_data()
    message = str(stop.value.code)
    assert message.startswith("live script refused: ")
    assert not HASH.search(message), "a refusal never prints a hash"
    return message


def test_require_data_passes_data_its_manifest_and_the_pin_agree_on(
    tie: tuple[ModuleType, Path],
) -> None:
    assert tie[0].require_data() is None


def test_require_data_names_a_table_file_changed_under_its_manifest(
    tie: tuple[ModuleType, Path],
) -> None:
    """seq mutant 1: the manifest stays the same, one table file changes."""
    guard, data = tie
    spec = TABLES[0]
    pq.write_table(
        to_arrow(spec, {c: [None] for c in spec.column_names}), data / spec.path
    )
    assert spec.path in _refusal(guard)


def test_require_data_names_a_changed_knowledge_file(
    tie: tuple[ModuleType, Path],
) -> None:
    guard, data = tie
    (data / "knowledge" / "glossary.json").write_text("[]\n")
    assert "knowledge/glossary.json" in _refusal(guard)


def test_require_data_refuses_a_manifest_the_committed_pin_does_not_name(
    tie: tuple[ModuleType, Path],
) -> None:
    """seq mutant 2: data and manifest agree, but tables.json pins another hash."""
    guard, _ = tie
    guard.PINNED.write_text(json.dumps({"manifest_hash": "0" * 64}))
    assert "tables.json" in _refusal(guard)


def test_require_data_refuses_entry_hashes_that_do_not_combine(
    tie: tuple[ModuleType, Path],
) -> None:
    guard, data = tie
    manifest = json.loads((data / "manifest.json").read_text())
    manifest["manifest_hash"] = "1" * 64
    (data / "manifest.json").write_text(json.dumps(manifest))
    guard.PINNED.write_text(json.dumps({"manifest_hash": "1" * 64}))
    assert "manifest.json" in _refusal(guard)
