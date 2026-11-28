"""The input manifest: its file, the holdout hash, the manifest stop and G6."""

from __future__ import annotations

import copy
import hashlib
import json
import subprocess  # noqa: TID251 - the tests build a git repo
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from pharma_eval import bench
from pharma_eval.agent.config import ConfigError, HarnessConfig
from pharma_eval.agent.manifest import (
    Manifest,
    check_manifest,
    g6_mismatches,
    holdout_sha256,
    write_manifest,
)

from ._harness_fakes import _plan
from .scores_fixtures import _record

SPACE = "space-1"
HOLDOUT = {"H1.yaml": "q1", "keys/H1.yaml": "k1"}
SETUP: Any = {"model": "m", "effort": "high", "max_turns": 25, "max_tokens": 9}
MANIFEST = {
    "commit": "a" * 40,
    "run_setup": SETUP | {"llm_endpoint": "e"},
    "genie_space_id": SPACE,
    "holdout_dir": "/sealed/holdout",
    "holdout_sha256": "b" * 64,
}
HARNESS = HarnessConfig(**SETUP)


def _files(folder: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text, encoding="utf-8")
    return folder


def _git(repo: Path, *args: str) -> None:
    who = ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
    subprocess.run(["git", *who, *args], cwd=repo, check=True)  # noqa: S603, S607


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A committed repo with docs/ and an ignored folder, and a holdout beside it."""
    tree = {"src/a.py": "a", "docs/plan.md": "p", ".gitignore": "ignored/\n"}
    repo = _files(tmp_path / "repo", tree)
    _git(repo, "init", "-q")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "tip")
    _files(tmp_path / "holdout", HOLDOUT)
    return repo


@pytest.mark.parametrize(
    ("edit", "field"),
    [
        (lambda m: None, None),
        (lambda m: m.pop("commit"), "commit"),
        (lambda m: m.update(commit="abc"), "commit"),
        (lambda m: m.update(extra=1), "extra"),
        (lambda m: m["run_setup"].update(max_turns="many"), "run_setup.max_turns"),
        (lambda m: m["run_setup"].pop("llm_endpoint"), "run_setup.llm_endpoint"),
        (lambda m: m.update(holdout_sha256="b"), "holdout_sha256"),
        (lambda m: m.update(holdout_dir="sealed/holdout"), "holdout_dir"),
    ],
)
def test_manifest_file_is_validated(
    tmp_path: Path, edit: Callable[[dict[str, Any]], object], field: str | None
) -> None:
    data = copy.deepcopy(MANIFEST)
    edit(data)
    path = tmp_path / "m.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    if field is not None:
        with pytest.raises(ConfigError, match=field):
            check_manifest(path, HARNESS, SPACE, tmp_path, tmp_path)
        return
    assert json.loads(Manifest.model_validate(data).model_dump_json()) == MANIFEST


@pytest.mark.parametrize(
    ("change", "same"),
    [
        (lambda d: None, True),
        (lambda d: (d / "keys/H1.yaml").write_text("k2"), False),
        (lambda d: (d / "keys/H2.yaml").write_text(""), False),
        (lambda d: (d / "H1.yaml").unlink(), False),
        (lambda d: (d / "H1.yaml").rename(d / "H2.yaml"), False),
    ],
)
def test_holdout_hash_covers_each_path_and_its_bytes(
    tmp_path: Path, change: Callable[[Path], object], same: bool
) -> None:
    first = _files(tmp_path / "one", HOLDOUT)
    second = _files(tmp_path / "two", dict(reversed(HOLDOUT.items())))
    change(second)
    assert (holdout_sha256(first) == holdout_sha256(second)) is same


@pytest.mark.parametrize(
    ("files", "setup", "space", "stop"),
    [
        ({}, HARNESS, SPACE, None),
        ({"m.json": "{}"}, HARNESS, SPACE, "m.json commit"),
        ({}, replace(HARNESS, max_turns=30), SPACE, "run_setup.max_turns"),
        ({}, HARNESS, "space-2", "genie_space_id"),
        ({"holdout/keys/H1.yaml": "k2"}, HARNESS, SPACE, "holdout_sha256"),
        ({"repo/src/a.py": "b"}, HARNESS, SPACE, "src/a.py differs from commit"),
        ({"repo/src/new.py": ""}, HARNESS, SPACE, "src/new.py differs from commit"),
        ({"repo/docs/plan.md": "", "repo/docs/new.md": ""}, HARNESS, SPACE, None),
        ({"repo/ignored/x.py": ""}, HARNESS, SPACE, None),
    ],
)
def test_run_start_stops_on_the_first_manifest_difference(
    repo: Path,
    files: dict[str, str],
    setup: HarnessConfig,
    space: str,
    stop: str | None,
) -> None:
    """The check compares the tree with the manifest's commit, not HEAD."""
    path, holdout = repo.parent / "m.json", repo.parent / "holdout"
    write_manifest(path, HARNESS, SPACE, holdout, repo)
    _files(repo.parent, files)
    _git(repo, "commit", "-qam", "edit", "--allow-empty")
    if stop is None:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        assert check_manifest(path, setup, space, holdout, repo) == digest
        return
    with pytest.raises(ConfigError, match=stop) as exc:
        check_manifest(path, setup, space, holdout, repo)
    assert "\n" not in str(exc.value)


def test_manifest_command_writes_the_plans_manifest(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    path, holdout = repo.parent / "m.json", repo.parent / "holdout"
    plan = _plan(repo.parent, holdout_dir=str(holdout))
    monkeypatch.chdir(repo)
    monkeypatch.setenv("PHARMA_GENIE_SPACE_ID", SPACE)
    monkeypatch.setattr(bench, "load_harness_config", lambda path: HARNESS)
    args = bench.build_parser().parse_args(["manifest", "--plan", str(plan)])
    assert bench.cmd_manifest(args) == 0
    assert capsys.readouterr().out == f"{path}\n"
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert check_manifest(path, HARNESS, SPACE, holdout, repo) == digest


def test_manifest_is_written_only_for_a_clean_tree(repo: Path) -> None:
    path = repo.parent / "m.json"
    (repo / "src/a.py").write_text("b", encoding="utf-8")
    with pytest.raises(ConfigError, match=r"src/a\.py differs from commit"):
        write_manifest(path, HARNESS, SPACE, repo.parent / "holdout", repo)
    assert not path.exists()


@pytest.mark.parametrize(
    ("hashes", "ids"),
    [((), []), (("h", "h"), []), (("h", "x", "unknown"), ["r1", "r2"])],
)
def test_g6_names_the_runs_whose_manifest_hash_differs(
    hashes: tuple[str, ...], ids: list[str]
) -> None:
    records = [replace(_record(f"r{i}"), manifest_hash=h) for i, h in enumerate(hashes)]
    assert g6_mismatches("h", records) == ids
