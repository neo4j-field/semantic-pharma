"""Behavior of scripts/b2/leak_scan.py, the G5 leak scan."""

import importlib.util
import subprocess  # noqa: TID251 - the fixture tree needs git ls-files
import sys
from pathlib import Path
from types import ModuleType

import pytest
import yaml

_B2 = Path(__file__).resolve().parents[2] / "scripts" / "b2"
SHORT = "Which plant shipped late?"
LONG = "Which plant shipped the most late orders to the north region last year?"
HIT = "semantic/x.md\n"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("b2_leak_scan", _B2 / "leak_scan.py")
    if spec is None or spec.loader is None:
        raise ImportError(_B2)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


leak_scan = _load()


def _file(question: str, key: object, set_: str = "eval") -> dict[str, object]:
    fact = {"name": "f", "type": "value", "tolerance": "exact", "weight": "main"}
    fact |= {"key_source": "sql", "prompt": "p", "key": key, "sql": "sql/x.sql"}
    return {
        "set": set_,
        "question": question,
        "reading": "one reading",
        "answer_schema": [fact],
        "forbidden_tables": [],
    }


@pytest.mark.parametrize(
    ("scanned", "files", "public", "code", "out"),
    [
        pytest.param(
            f"see {SHORT}", {"EQ1": _file(SHORT, 1)}, "", 1, f"EQ1 {HIT}", id="exact"
        ),
        pytest.param(
            "Shipped THE most late orders to stores.",
            {"EQ2": _file(LONG, 1), "EQ1": _file(SHORT, 1)},
            "",
            1,
            f"EQ2 {HIT}",
            id="shingle",
        ),
        pytest.param(
            "hub: North East Hub",
            {"EQ3": _file(SHORT, ["North East Hub", "West"])},
            "",
            1,
            f"EQ3 {HIT}",
            id="multi-word key",
        ),
        pytest.param("98765", {"EQ4": _file(SHORT, 98765)}, "", 0, "", id="number"),
        pytest.param("Boston", {"EQ4": _file(SHORT, "Boston")}, "", 0, "", id="word"),
        pytest.param(LONG, {"EQ5": _file(LONG, 1)}, LONG, 0, "", id="public doc"),
        pytest.param(
            LONG,
            {"EQ5": _file(LONG, 1), "DQ1": _file(LONG, 1, "dev")},
            "",
            0,
            "",
            id="dev question",
        ),
        pytest.param(SHORT, None, "", 2, "", id="missing folder"),
        pytest.param(SHORT, {}, "", 2, "", id="no scored question"),
    ],
)
def test_leak_scan(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    scanned: str,
    files: dict[str, dict[str, object]] | None,
    public: str,
    code: int,
    out: str,
) -> None:
    repo = tmp_path / "repo"
    (repo / "semantic").mkdir(parents=True)
    (repo / "semantic" / "x.md").write_text(scanned)
    (repo / "outside.md").write_text(scanned)
    for args in (["init", "-q"], ["add", "semantic", "outside.md"]):
        subprocess.run(["git", *args], cwd=repo, check=True)  # noqa: S603, S607
    (tmp_path / "spec.md").write_text(public)
    folder = tmp_path / "schemas"
    if files is not None:
        folder.mkdir()
        for qid, data in files.items():
            (folder / f"{qid}.yaml").write_text(yaml.safe_dump(data))
    monkeypatch.setattr(leak_scan, "ROOT", repo)
    monkeypatch.setattr(leak_scan, "PUBLIC", (tmp_path / "spec.md",))

    got = leak_scan.main(["--schemas", str(folder)])

    captured = capsys.readouterr()
    assert (got, captured.out) == (code, out), captured.err
    assert captured.err == (f"cannot run: {folder}\n" if code == 2 else "")
