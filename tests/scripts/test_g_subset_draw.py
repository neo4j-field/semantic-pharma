"""Behavior of scripts/b2/g_subset_draw.py, on made-up fixture files only."""

import hashlib
import importlib.util
import random
import sys
from pathlib import Path
from types import ModuleType

import pytest
import yaml

_B2 = Path(__file__).resolve().parents[2] / "scripts" / "b2"
SEED = 20261206
GROUPS = ("raw-schema", "Graph", "Databricks")
# Files the pool leaves out. Each sits in a group that has exactly 10 pool files.
LEFT_OUT: dict[str, dict[str, object]] = {
    "ZQ90": {"set": "dev", "skill_group": "Graph"},
    "ZQ91": {"set": "eval", "skill_group": "Graph", "dropped": True},
    "ZQ92": {"set": "dev"},
}


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "b2_g_subset_draw", _B2 / "g_subset_draw.py"
    )
    if spec is None or spec.loader is None:
        raise ImportError(_B2)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


g_subset_draw = _load()


def _pool(sizes: dict[str, int]) -> dict[str, dict[str, object]]:
    """Eval files ZQ01 onward, sizes[group] of them per group."""
    groups = [g for g in GROUPS for _ in range(sizes[g])]
    return {
        f"ZQ{n:02}": {"set": "eval", "skill_group": g}
        for n, g in enumerate(groups, start=1)
    }


def _write(run: Path, files: dict[str, dict[str, object]]) -> list[str]:
    """Write the fixture files and return their made-up question texts."""
    (run / "schemas").mkdir()
    texts = []
    for qid, fields in files.items():
        text = f"Made-up text of {qid} about figs?"
        data = {"id": qid, "question": text, "sql": f"select {qid}"} | fields
        (run / "schemas" / f"{qid}.yaml").write_text(yaml.safe_dump(data))
        texts.append(text)
    return texts


def _run(
    run: Path, capsys: pytest.CaptureFixture[str], texts: list[str], code: int
) -> list[str]:
    """Run the script twice, check the exit code and no leak, return the lines."""
    outs = []
    for _ in range(2):
        assert g_subset_draw.main([str(run), str(SEED)]) == code
        out = capsys.readouterr()
        assert not [t for t in texts if t in out.out + out.err]
        assert "select" not in out.out + out.err
        outs.append(out.out.splitlines())
    assert outs[0] == outs[1], "the same folder and seed gave different output"
    return outs[0]


def test_draws_10_ids_per_group_by_the_seeded_shuffle(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    files = _pool({"raw-schema": 14, "Graph": 10, "Databricks": 12}) | LEFT_OUT
    lines = _run(tmp_path, capsys, _write(tmp_path, files), 0)
    ids, last = lines[:-1], lines[-1]
    expected = []
    for group in GROUPS:
        order = sorted(
            q for q, f in files.items() if f == {"set": "eval", "skill_group": group}
        )
        random.Random(f"{SEED}:{group}").shuffle(order)  # noqa: S311
        expected += order[:10]
    assert ids == sorted(expected)
    assert len(ids) == 30
    assert not set(ids) & set(LEFT_OUT)
    digest = hashlib.sha256("\n".join(ids).encode()).hexdigest()
    assert last == f"sha256 {digest}"


@pytest.mark.parametrize(
    ("files", "line"),
    [
        pytest.param(
            _pool({"raw-schema": 10, "Graph": 9, "Databricks": 10}) | LEFT_OUT,
            "group Graph has 9 questions, the draw needs 10",
            id="9-in-a-group",
        ),
        pytest.param(
            _pool({"raw-schema": 10, "Graph": 10, "Databricks": 10})
            | {"ZQ31": {"set": "eval"}},
            "schemas/ZQ31.yaml: does not load",
            id="no-skill-group",
        ),
        pytest.param(
            _pool({"raw-schema": 10, "Graph": 10, "Databricks": 10})
            | {"ZQ31": {"set": "eval", "skill_group": "Other"}},
            "schemas/ZQ31.yaml: does not load",
            id="unknown-skill-group",
        ),
        pytest.param(
            _pool({"raw-schema": 10, "Graph": 10, "Databricks": 10})
            | {"ZQ31": {"skill_group": "Graph"}},
            "schemas/ZQ31.yaml: does not load",
            id="no-set",
        ),
    ],
)
def test_exits_1_with_one_line(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    files: dict[str, dict[str, object]],
    line: str,
) -> None:
    lines = _run(tmp_path, capsys, _write(tmp_path, files), 1)
    assert lines == [line]


def test_exits_1_on_a_file_that_is_not_yaml(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    texts = _write(tmp_path, _pool({"raw-schema": 10, "Graph": 10, "Databricks": 10}))
    (tmp_path / "schemas" / "ZQ31.yaml").write_text("question: [Made-up figs?\n")
    lines = _run(tmp_path, capsys, [*texts, "Made-up figs?"], 1)
    assert lines == ["schemas/ZQ31.yaml: does not load"]
