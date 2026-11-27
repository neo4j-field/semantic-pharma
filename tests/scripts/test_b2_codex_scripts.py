"""Behavior of scripts/b2/codex-run.sh refusals and scripts/b2/codex-readcheck.sh.

Each test copies the script into a throwaway tree, because both find their
folders from the script's own path. No test reaches `ug auth-token` or Codex.
"""

import json
import os
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

_B2 = Path(__file__).resolve().parents[2] / "scripts" / "b2"
_UG = Path("/Users/ryanknight/.local/bin/ug")
_LEAD = "semantic-pharma-b2"


def _copy(base: Path, name: str) -> Path:
    target = base / _LEAD / "scripts" / "b2" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(_B2 / name, target)
    return target


def _run(script: Path, *args: str, home: Path | None = None) -> tuple[int, str]:
    env = {**os.environ, "HOME": str(home)} if home else None
    done = subprocess.run(
        ["/bin/bash", str(script), *args],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
        stdin=subprocess.DEVNULL,
        env=env,
    )
    return done.returncode, done.stdout + done.stderr


@pytest.fixture
def base(tmp_path: Path) -> Path:
    root = tmp_path.resolve()
    sealed = root / f"{_LEAD}-sealed"
    for folder in ("briefs", "codex", "key-checker"):
        (sealed / folder).mkdir(parents=True)
    (sealed / "briefs" / "k1.md").write_text("toy brief\n")
    (sealed / "briefs" / "k2.md").write_text("toy brief\n")
    (root / "stray.md").write_text("toy brief\n")
    venv = root / f"{_LEAD}-wp" / "author-venv" / "bin" / "python"
    venv.parent.mkdir(parents=True)
    venv.write_text("#!/bin/sh\nexit 0\n")
    venv.chmod(0o755)
    check = root / f"{_LEAD}-wp" / "author-view" / "scripts" / "b2"
    check.mkdir(parents=True)
    (check / "check_questions.py").write_text("print('ok')\n")
    return root


def _brief(base: Path, name: str = "k1.md") -> str:
    return str(base / f"{_LEAD}-sealed" / "briefs" / name)


# (arguments built from the base folder, what the refusal says)
INPUT_REFUSALS: list[tuple[Callable[[Path], list[str]], str]] = [
    (lambda b: ["review", _brief(b)], "task must be"),
    (lambda b: ["key", str(b / "missing.md")], "brief file is missing"),
    (lambda b: ["key", str(b / "stray.md")], "the brief must be in"),
    (lambda b: ["key", _brief(b), str(b)], "the folder must be under"),
]


@pytest.mark.parametrize(("args", "reason"), INPUT_REFUSALS)
def test_codex_run_refuses_bad_input(
    base: Path, args: Callable[[Path], list[str]], reason: str
) -> None:
    code, out = _run(_copy(base, "codex-run.sh"), *args(base))
    assert code == 2
    assert reason in out


def _rows(base: Path, *rows: tuple[str, int, str]) -> None:
    lines = [f"s\t{task}\t{rc}\t{_brief(base, b)}\tlog\n" for task, rc, b in rows]
    (base / f"{_LEAD}-sealed" / "codex-budget.tsv").write_text("".join(lines))


# (budget rows, task, brief, what the refusal says)
BUDGET_REFUSALS = [
    ([("key", 0, "k1.md")], "key", "k1.md", "already succeeded"),
    ([("key", 1, "k1.md"), ("key", 124, "k1.md")], "key", "k1.md", "2 attempts"),
    ([("author", 1, "k1.md")], "author", "k2.md", "author budget of 1 runs"),
    ([("key", 0, "k1.md"), ("key", 6, "k2.md")], "key", "k3.md", "key budget of 2"),
]


@pytest.mark.skipif(
    not _UG.exists(), reason="needs the pinned ug for the version check"
)
@pytest.mark.parametrize(("rows", "task", "brief", "reason"), BUDGET_REFUSALS)
def test_codex_run_budget(
    base: Path, rows: list[tuple[str, int, str]], task: str, brief: str, reason: str
) -> None:
    _rows(base, *rows)
    (base / f"{_LEAD}-sealed" / "briefs" / "k3.md").write_text("toy brief\n")
    code, out = _run(_copy(base, "codex-run.sh"), task, _brief(base, brief))
    assert code == 3
    assert reason in out


def _event(command: str) -> str:
    item = {"type": "command_execution", "command": command, "text": "QUESTION TEXT"}
    return json.dumps({"type": "item.completed", "item": item}) + "\n"


@pytest.mark.skipif(shutil.which("jq") is None, reason="no jq")
def test_readcheck(base: Path) -> None:
    script = _copy(base, "codex-readcheck.sh")
    sealed = base / f"{_LEAD}-sealed"
    view = base / f"{_LEAD}-wp" / "author-view"
    logs = sealed / "codex-logs"
    logs.mkdir()
    (logs / "author-1.jsonl").write_text(
        "ug banner\n" + _event(f"cat {view}/docs/b2/business-spec.md")
    )
    assert _run(script, home=base) == (0, "CLEAN: 1 files checked\n")

    (logs / "author-2.jsonl").write_text(_event(f"cat {sealed}/question-author/q.md"))
    transcript = base / "checker.jsonl"
    use = {"type": "tool_use", "input": {"command": f"cat {sealed}/codex/q1.md"}}
    transcript.write_text(json.dumps({"message": {"content": [use]}}) + "\n")
    (sealed / "codex" / "duck-1.log").write_text(f"{view}/q.sql\n{base}/other.sql\n")
    code, out = _run(script, str(transcript), home=base)
    assert code == 1
    assert f"{sealed}/question-author/q.md" in out
    assert "names question-author" in out
    assert f"{transcript}: {sealed}/codex/q1.md" in out
    assert f"duck-1.log: {base}/other.sql" in out
    assert f"{view}/q.sql" not in out
    assert "QUESTION TEXT" not in out
    assert out.endswith("FLAGGED: 4 reads in 4 files\n")
