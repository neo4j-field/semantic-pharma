"""Behavior of scripts/b2/ci_wait.py, which waits for the B2 CI run."""

import importlib.util
import json
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "b2" / "ci_wait.py"
SHA = "a" * 40


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("b2_ci_wait", _SCRIPT)
    if spec is None or spec.loader is None:
        raise ImportError(_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


cw = _load()


def _row(
    sha: str = SHA, status: str = "in_progress", conclusion: str = ""
) -> dict[str, object]:
    return {"databaseId": 7, "status": status, "conclusion": conclusion, "headSha": sha}


def _view(status: str, conclusion: str, jobs: list[tuple[str, str]]) -> str:
    rows = [
        {"databaseId": 100 + i, "name": n, "status": "completed", "conclusion": c}
        for i, (n, c) in enumerate(jobs)
    ]
    return json.dumps({"status": status, "conclusion": conclusion, "jobs": rows})


class FakeGh:
    """Answers gh calls from queues of (exit code, stdout), one per call."""

    def __init__(
        self, lists: list[tuple[int, str]], views: list[tuple[int, str]]
    ) -> None:
        self.lists: Iterator[tuple[int, str]] = iter(lists)
        self.views: Iterator[tuple[int, str]] = iter(views)
        self.calls: list[list[str]] = []

    def __call__(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        self.calls.append(args)
        if args[:2] == ["run", "list"]:
            code, out = next(self.lists)
        elif "--log-failed" in args:
            log = "".join(f"Tests 0\tTests\tline {n}\n" for n in range(20))
            code, out = 0, log
        else:
            code, out = next(self.views)
        return subprocess.CompletedProcess(
            args, code, out, "boom\nmore" if code else ""
        )


def _wait(gh: FakeGh, step: float = 30) -> tuple[int, list[str], list[str]]:
    ticks = iter(range(0, 100_000, int(step)))
    logged: list[str] = []
    code, lines = cw.wait(
        gh, cw.Commit("wp/x", SHA), logged.append, lambda _: None, lambda: next(ticks)
    )
    return code, lines, logged


def test_green_after_the_run_appears_and_ends() -> None:
    gh = FakeGh(
        lists=[(0, "[]"), (0, json.dumps([_row()]))],
        views=[
            (0, _view("in_progress", "", [])),
            (0, _view("completed", "success", [("Checks", "success")])),
        ],
    )
    code, lines, logged = _wait(gh)
    assert code == cw.GREEN
    assert lines == [f"green: run 7, wp/x at {SHA}"]
    assert len(logged) == 3
    listed = gh.calls[0]
    assert listed[listed.index("--commit") + 1] == SHA
    assert listed[listed.index("--workflow") + 1] == "b2.yml"


def test_red_names_failed_jobs_and_tails_their_logs() -> None:
    jobs = [("Checks", "success"), ("Tests 0", "failure"), ("Tests 4", "skipped")]
    gh = FakeGh(
        lists=[(0, json.dumps([_row()]))],
        views=[(0, _view("completed", "failure", jobs))],
    )
    code, lines, _ = _wait(gh)
    assert code == cw.RED
    assert lines[0] == "red: run 7 is failure; failed jobs: Tests 0 (failure)"
    assert lines[1] == "--- Tests 0"
    assert lines[2:] == [f"line {n}" for n in range(20 - cw.TAIL_LINES, 20)]
    assert ["run", "view", "--job", "101", "--log-failed"] in gh.calls


def test_a_run_for_another_commit_does_not_count() -> None:
    other = json.dumps([_row(sha="b" * 40)])
    gh = FakeGh(lists=[(0, other)] * 20, views=[])
    code, lines, _ = _wait(gh)
    assert code == cw.NO_RUN
    assert "no B2 run" in lines[0]


def test_gh_failures_in_a_row_stop_but_one_does_not() -> None:
    gh = FakeGh(
        lists=[(1, ""), (0, json.dumps([_row()]))],
        views=[(0, "not json"), (0, _view("completed", "success", []))],
    )
    assert _wait(gh)[0] == cw.GREEN
    gh = FakeGh(lists=[(1, "")] * cw.GH_FAILURES, views=[])
    code, lines, logged = _wait(gh)
    assert code == cw.GH_FAILED
    assert "boom" in lines[0]
    assert len(logged) == cw.GH_FAILURES


def test_deadline_ends_a_run_that_never_completes() -> None:
    gh = FakeGh(
        lists=[(0, json.dumps([_row()]))],
        views=[(0, _view("in_progress", "", []))] * 1000,
    )
    code, lines, _ = _wait(gh, step=600)
    assert code == cw.TIMED_OUT
    assert str(cw.DEADLINE_S) in lines[0]


@pytest.mark.parametrize(
    "argv",
    [[], ["main", SHA], ["wp/x", "abc"], ["wp/X Y", SHA], ["b2", SHA, "extra"]],
)
def test_main_refuses_a_bad_argument(
    argv: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert cw.main(argv) == cw.BAD_ARGS
    assert "usage" in capsys.readouterr().err


def test_gh_never_prompts_or_pages() -> None:
    assert cw.GH_ENV == {"GH_PROMPT_DISABLED": "1", "GH_PAGER": "cat", "NO_COLOR": "1"}
