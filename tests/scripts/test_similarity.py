"""Behavior of scripts/b2/similarity.py, the pool's text similarity check."""

import importlib.util
import json
import subprocess  # noqa: TID251 - the fixture repo needs git
import sys
from pathlib import Path
from types import ModuleType

import pytest
import yaml

_ROOT = Path(__file__).resolve().parents[2]
B2_TEXT = "Which plant shipped most late orders to northern stores during fiscal 2025?"
B2_OTHER = "Name the top payer for patient count."
REWORDED ="Which plant shipped most delayed orders to northern stores in fiscal 2025?"
RUN = "Region totals: which plant shipped most late orders, ranked by quarter and family?"
OTHER = "How many nurses joined each clinic since March?"
DEV = "What share of revenue came from generic brands?"
DECISION = "Which customers lose supply if vendor V-9 slips?"
DEV_LINE = "KQ01 nearest b2:EQ01 ratio 0.000 shingles 0"


def _load(name: str, rel: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, _ROOT / rel)
    if spec is None or spec.loader is None:
        raise ImportError(rel)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


similarity = _load("b2_similarity", "scripts/b2/similarity.py")
rules = _load("guard_rules", ".claude/hooks/guard_rules.py")


def _git(repo: Path, *args: str) -> None:
    who = ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
    subprocess.run(["git", *who, *args], cwd=repo, check=True)  # noqa: S603, S607


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A repo whose b2 branch holds EQ01 and EQ02, checked out on a b3 branch
    without them, with one decision in the working tree."""
    root = tmp_path / "repo"
    schemas = root / "docs/b2/questions/schemas"
    schemas.mkdir(parents=True)
    (schemas / "EQ01.yaml").write_text(yaml.safe_dump({"question": B2_TEXT, "x": 1}))
    (schemas / "EQ02.yaml").write_text(yaml.safe_dump({"question": B2_OTHER}))
    _git(root, "init", "-q", "-b", "b2")
    _git(root, "add", "docs")
    _git(root, "commit", "-qm", "b2")
    _git(root, "switch", "-qc", "b3")
    _git(root, "rm", "-rq", "docs")
    _git(root, "commit", "-qm", "b3")
    decisions = root / "semantic/shared/knowledge/reference/prior_decisions.json"
    decisions.parent.mkdir(parents=True)
    entry = {"id": "DEC-1", "question": DECISION, "answer": "Vendor V-9 ships it."}
    decisions.write_text(json.dumps([entry | {"sql": []}]))
    monkeypatch.setattr(similarity, "ROOT", root)
    return root


def _folder(tmp_path: Path, files: dict[str, dict[str, object]]) -> Path:
    folder = tmp_path / "questions"
    folder.mkdir()
    (folder / "notes.yaml").write_text("question: [")
    for qid, data in files.items():
        (folder / f"{qid}.yaml").write_text(yaml.safe_dump(data | {"sql": "x"}))
    return folder


def _near(qid: str, other: str, ratio: str, shingles: int) -> str:
    return f"{qid} nearest {other} ratio {ratio} shingles {shingles}"


ROWS = {
    "exact copy": (
        {"PQ01": B2_TEXT},
        [_near("PQ01", "b2:EQ01", "1.000", 7)],
        ["flag PQ01 b2:EQ01 ratio 1.000 shingles 7"],
    ),
    "light rewording": (
        {"PQ01": REWORDED},
        [_near("PQ01", "b2:EQ01", "0.833", 0)],
        ["flag PQ01 b2:EQ01 ratio 0.833 shingles 0"],
    ),
    "unrelated": ({"PQ01": OTHER}, [_near("PQ01", "KQ01", "0.000", 0)], []),
    "shared 6-word run": (
        {"PQ01": RUN},
        [_near("PQ01", "b2:EQ01", "0.480", 1)],
        ["flag PQ01 b2:EQ01 ratio 0.480 shingles 1"],
    ),
    "decision copy": (
        {"PQ01": DECISION},
        [_near("PQ01", "b2:EQ01", "0.095", 0)],
        ["flag PQ01 prior_decisions:DEC-1 shingles 4 whole 1"],
    ),
    "dev copy": (
        {"PQ01": DEV},
        [_near("PQ01", "KQ01", "1.000", 3)],
        ["flag PQ01 KQ01 ratio 1.000 shingles 3"],
    ),
    "pool repeat": (
        {"PQ01": OTHER, "PQ02": OTHER},
        [_near("PQ01", "PQ02", "1.000", 3), _near("PQ02", "PQ01", "1.000", 3)],
        ["flag PQ01 PQ02 ratio 1.000 shingles 3"],
    ),
    "dropped pool file": (
        {"PQ01": None, "PQ02": OTHER},
        [_near("PQ02", "KQ01", "0.000", 0)],
        [],
    ),
}


@pytest.mark.usefixtures("repo")
@pytest.mark.parametrize("row", ROWS.values(), ids=ROWS.keys())
def test_signals_and_flags(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    row: tuple[dict[str, str | None], list[str], list[str]],
) -> None:
    pool, lines, flags = row
    files: dict[str, dict[str, object]] = {"KQ01": {"question": DEV}}
    for qid, text in pool.items():
        dropped = {"question": B2_TEXT, "dropped": True}
        files[qid] = dropped if text is None else {"question": text}
    folder = _folder(tmp_path, files)

    got = similarity.main(["--questions", str(folder)])

    out = capsys.readouterr().out
    assert (got, out) == (int(bool(flags)), "\n".join([DEV_LINE, *lines, *flags]) + "\n")


def test_the_ratio_line_is_pinned() -> None:
    assert similarity.RATIO_LINE == 0.6


@pytest.mark.usefixtures("repo")
@pytest.mark.parametrize("case", ["missing folder", "no PQ or KQ file", "bad file"])
def test_cannot_run_names_only_the_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], case: str
) -> None:
    folder = tmp_path / "questions"
    bad = folder
    if case != "missing folder":
        folder = _folder(tmp_path, {})
    if case == "bad file":
        bad = folder / "PQ01.yaml"
        bad.write_text(f"question: {B2_TEXT}\ndropped: [")

    got = similarity.main(["--questions", str(folder)])

    captured = capsys.readouterr()
    assert (got, captured.out, captured.err) == (2, "", f"cannot run: {bad}\n")


def test_b2_questions_come_from_the_ref(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = _folder(tmp_path, {"KQ01": {"question": DEV}})
    assert not (repo / "docs").exists()
    assert similarity.main(["--questions", str(folder)]) == 0
    assert capsys.readouterr().out == DEV_LINE + "\n"

    _git(repo, "branch", "-qD", "b2")

    got = similarity.main(["--questions", str(folder)])

    captured = capsys.readouterr()
    assert (got, captured.out, captured.err) == (2, "", "cannot run: b2\n")


def test_the_guard_lets_the_lead_run_it(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rules, "current_branch", lambda _: "b3")
    folder = rules.SEALED / "question-author" / "questions"
    command = (
        f"timeout 300 uv run python scripts/b2/similarity.py --questions {folder}"
        " < /dev/null"
    )

    rules.check_bash(command, rules.LEAD_TREE, None)
