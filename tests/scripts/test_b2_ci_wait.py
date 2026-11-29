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


def test_ci_wait_logs_in_b3_scratch_and_waits_on_b3() -> None:
    scratch = Path.home() / "projects" / "neo4j-field" / "semantic-pharma-b3-scratch"
    assert scratch / "ci_wait.log" == cw.LOG
    assert cw.LEAD_BRANCH == "b3"
    assert cw.BRANCH.fullmatch("b3")
    assert cw.BRANCH.fullmatch("op/b3-x")
    assert "holds\nthe b3 tip" in str(cw.__doc__)
    assert str(cw.__doc__).startswith("Wait for the B3 CI run")
    doc = " ".join(str(cw.__doc__).split())
    assert "builders merge b3 only when the lead asks" in doc
    assert "a clean merge of b3: two parents, the second on b3" in doc
    assert "the run of .github/workflows/b3.yml" in doc
    assert "b2" not in doc.replace("scripts/b2/", "")
    assert "counts toward DEADLINE_S" in doc
    for helper in (cw.find_run, cw.clean_lead_merge, cw.unasked_merges):
        assert "b3" in str(helper.__doc__).lower(), helper
        assert "b2" not in str(helper.__doc__).lower(), helper
    for name in ("b2", "wp/x", "op/x", "op/b2-x"):
        assert not cw.BRANCH.fullmatch(name), name


def test_ci_wait_usage_names_b3_and_op_b3(capsys: pytest.CaptureFixture[str]) -> None:
    assert cw.main(["wp/x", "a" * 40]) == cw.BAD_ARGS
    err = capsys.readouterr().err
    assert "<b3 | op/b3-<name>>" in err
    assert "wp/" not in err
    assert "[--dispatch]" in err
    assert "--dispatch is for b3 only" in err


def test_b3_takes_only_the_dispatch_option() -> None:
    assert cw.parse_args(["b3", SHA]) == (cw.Commit("b3", SHA), {})
    assert cw.parse_args(["b3", SHA, "--dispatch"]) == (cw.Commit("b3", SHA, True), {})
    for bad in (
        ["--worktree", "x"],
        ["--reviewed", SHA],
        ["--checked", SHA],
        ["--dispatch", "--dispatch"],
        ["--dispatch", "x"],
        ["--other"],
    ):
        assert cw.parse_args(["b3", SHA, *bad]) is None, bad
    # --dispatch is b3 only, and op/b3- keeps its options.
    assert cw.parse_args(["op/b3-x", SHA, "--dispatch"]) is None
    worktree = (cw.Commit("op/b3-x", SHA), {"--worktree": "x"})
    assert cw.parse_args(["op/b3-x", SHA, "--worktree", "x"]) == worktree


def _row(
    sha: str = SHA,
    status: str = "in_progress",
    conclusion: str = "",
    event: str = "push",
) -> dict[str, object]:
    row = {"databaseId": 7, "status": status, "conclusion": conclusion, "headSha": sha}
    return row | {"event": event}


def _view(status: str, conclusion: str, jobs: list[tuple[str, str]]) -> str:
    rows = [
        {"databaseId": 100 + i, "name": n, "status": "completed", "conclusion": c}
        for i, (n, c) in enumerate(jobs)
    ]
    return json.dumps({"status": status, "conclusion": conclusion, "jobs": rows})


class FakeGh:
    """Answers gh calls from queues of (exit code, output), one per call.

    A failed call's output is its stderr, or "boom\\nmore" when empty.
    """

    def __init__(
        self,
        lists: list[tuple[int, str]],
        views: list[tuple[int, str]],
        limits: list[tuple[int, str]] | None = None,
    ) -> None:
        self.lists: Iterator[tuple[int, str]] = iter(lists)
        self.views: Iterator[tuple[int, str]] = iter(views)
        self.limits: Iterator[tuple[int, str]] = iter(limits or [])
        self.calls: list[list[str]] = []

    def __call__(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        self.calls.append(args)
        if args[:2] == ["run", "list"]:
            code, out = next(self.lists)
        elif args == ["api", "rate_limit"]:
            code, out = next(self.limits)
        elif "--log-failed" in args:
            log = "".join(f"Tests 0\tTests\tline {n}\n" for n in range(20))
            code, out = 0, log
        else:
            code, out = next(self.views)
        if code:
            return subprocess.CompletedProcess(args, code, "", out or "boom\nmore")
        return subprocess.CompletedProcess(args, code, out, "")


def _wait(gh: FakeGh, step: float = 30) -> tuple[int, list[str], list[str]]:
    ticks = iter(range(0, 100_000, int(step)))
    logged: list[str] = []
    commit = cw.Commit("op/b3-x", SHA)
    clocks = cw.Clocks(lambda _: None, lambda: next(ticks))
    code, lines = cw.wait(gh, commit, logged.append, clocks)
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
    assert lines == [f"green: run 7, op/b3-x at {SHA}"]
    assert len(logged) == 3
    listed = gh.calls[0]
    assert listed[listed.index("--commit") + 1] == SHA
    assert listed[listed.index("--workflow") + 1] == "b3.yml"


def test_the_newest_run_for_the_commit_is_the_one_waited_on() -> None:
    # A stage-end dispatch on the b3 tip comes after the push run for that tip,
    # and gh lists the newest run first.
    dispatch = {**_row(), "databaseId": 8}
    push = _row(status="completed", conclusion="success")
    gh = FakeGh(
        lists=[(0, json.dumps([dispatch, push]))],
        views=[(0, _view("completed", "success", []))],
    )
    commit = cw.Commit("b3", SHA)
    code, lines = cw.wait(gh, commit, [].append, cw.Clocks(lambda _: None, float))
    assert code == cw.GREEN
    assert lines == [f"green: run 8, b3 at {SHA}"]
    assert ["run", "view", "8", "--json", "status,conclusion,jobs"] in gh.calls
    assert "--event" not in gh.calls[0]


def test_a_dispatch_wait_ignores_a_green_push_run_and_finds_the_dispatch() -> None:
    # The lead starts the stage-end run after the push run for the same tip went
    # green, so until the dispatch run is listed only the push run matches.
    push = _row(status="completed", conclusion="success")
    dispatch = {**_row(event="workflow_dispatch"), "databaseId": 8}
    gh = FakeGh(
        lists=[(0, json.dumps([push])), (0, json.dumps([dispatch, push]))],
        views=[(0, _view("completed", "success", []))],
    )
    commit = cw.Commit("b3", SHA, dispatch=True)
    code, lines = cw.wait(gh, commit, [].append, cw.Clocks(lambda _: None, float))
    assert code == cw.GREEN
    assert lines == [f"green: run 8, b3 at {SHA}"]
    listed = [c for c in gh.calls if c[:2] == ["run", "list"]]
    assert len(listed) == 2
    for call in listed:
        assert call[call.index("--event") + 1] == "workflow_dispatch"
    assert not [c for c in gh.calls if c[:3] == ["run", "view", "7"]]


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
    assert "no B3 run" in lines[0]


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


# Recorded gh stderr for a REST call over the limit, and the shape of
# `gh api rate_limit`, cut to the fields ci_wait reads plus one it ignores.
RATE_403 = (
    "HTTP 403: API rate limit exceeded for user ID 1234. If you reach out to"
    " GitHub Support for help, please include the request ID"
    " 0000:1111:2222:3333:44444444. (https://api.github.com/repos/o/r/actions/runs)"
)
RATE_429 = (
    "HTTP 429: You have exceeded a secondary rate limit. Please wait a few minutes"
)
NOW = 1_764_403_200  # 2025-11-29T08:00:00Z


def _limit(remaining: int, reset: int) -> str:
    core = {"limit": 5000, "used": 5000 - remaining, "remaining": remaining}
    body = {"resources": {"core": {**core, "reset": reset}}, "rate": core}
    return json.dumps(body)


def _wait_timed(gh: FakeGh) -> tuple[int, list[str], list[float]]:
    """wait() on a fake clock that only sleeps move, so the deadline is exact."""
    now = [0.0]
    slept: list[float] = []

    def sleep(seconds: float) -> None:
        slept.append(seconds)
        now[0] += seconds

    logged: list[str] = []
    commit = cw.Commit("op/b3-x", SHA)
    clocks = cw.Clocks(sleep, lambda: now[0], lambda: NOW + now[0])
    code, _ = cw.wait(gh, commit, logged.append, clocks)
    return code, logged, slept


@pytest.mark.parametrize(
    ("stderr", "reset", "chunks", "until"),
    [
        # 3700 s in 300 s chunks, so the log gains a line every 5 minutes.
        (RATE_403, NOW + 4000, [300] * 12 + [100], "09:01:40Z"),
        # A reset that is near or past still waits one poll.
        (RATE_429, NOW + 10, [60], "08:01:00Z"),
        (RATE_403, NOW - 100, [60], "08:01:00Z"),
    ],
)
def test_a_rate_limit_sleeps_until_the_reset_without_counting(
    stderr: str, reset: int, chunks: list[float], until: str
) -> None:
    assert cw.POLL_S == 60
    assert cw.SLEEP_CHUNK_S == 300
    gh = FakeGh(
        lists=[(1, stderr), (0, json.dumps([_row()]))],
        views=[(0, _view("completed", "success", []))],
        limits=[(0, _limit(0, reset))],
    )
    code, logged, slept = _wait_timed(gh)
    assert code == cw.GREEN
    assert slept == chunks
    assert logged[0] == f"rate limited, remaining 0, sleeping until {until}"
    still = f"rate limited, still sleeping until {until}"
    assert logged[1 : 1 + len(chunks)] == [still] * len(chunks)
    assert not any("gh failed" in line for line in logged)


def test_a_secondary_limit_waits_one_poll_not_the_core_reset() -> None:
    gh = FakeGh(
        lists=[(1, RATE_429), (0, json.dumps([_row()]))],
        views=[(0, _view("completed", "success", []))],
        limits=[(0, _limit(4000, NOW + 3000))],
    )
    code, logged, slept = _wait_timed(gh)
    assert code == cw.GREEN
    assert slept == [cw.POLL_S]
    want = f"secondary rate limit, core remaining 4000, sleeping {cw.POLL_S}s"
    assert logged[0] == want
    assert not any("gh failed" in line for line in logged)


def test_secondary_limits_count_toward_the_deadline() -> None:
    # One secondary limit per poll, past the deadline: it ends in 124, not a hang.
    polls = cw.DEADLINE_S // cw.POLL_S + 2
    gh = FakeGh(
        lists=[(1, RATE_429)] * polls,
        views=[],
        limits=[(0, _limit(4000, NOW + 3000))] * polls,
    )
    code, logged, slept = _wait_timed(gh)
    assert code == cw.TIMED_OUT
    assert cw.DEADLINE_S <= sum(slept) < cw.DEADLINE_S + cw.POLL_S
    assert set(slept) == {cw.POLL_S}
    assert not any("gh failed" in line for line in logged)


def test_stale_core_resets_stop_pausing_at_the_cap_and_end_in_124() -> None:
    # The reset is always in the past, so every core nap is the POLL_S floor.
    polls = (cw.PAUSE_CAP_S + cw.DEADLINE_S) // cw.POLL_S + 5
    gh = FakeGh(
        lists=[(1, RATE_403)] * polls,
        views=[],
        limits=[(0, _limit(0, NOW - 100))] * polls,
    )
    code, logged, slept = _wait_timed(gh)
    assert cw.PAUSE_CAP_S == cw.MAX_SLEEP_S + cw.DEADLINE_S
    assert code == cw.TIMED_OUT
    bound = cw.PAUSE_CAP_S + cw.DEADLINE_S
    assert bound <= sum(slept) <= bound + 2 * cw.POLL_S
    capped = f"rate-limit pause cap {cw.PAUSE_CAP_S}s reached, waiting {cw.POLL_S}s"
    assert capped in logged
    assert not any("gh failed" in line for line in logged)


def _list_calls(gh: FakeGh) -> int:
    return sum(1 for args in gh.calls if args[:2] == ["run", "list"])


@pytest.mark.parametrize(
    ("failed_view", "limits", "failure_lines"),
    [
        ((1, "HTTP 502: Bad Gateway (https://api.github.com/graphql)"), [], 1),
        ((1, RATE_403), [(0, _limit(0, NOW + 120))], 0),
    ],
)
def test_a_found_run_id_survives_a_failed_view(
    failed_view: tuple[int, str], limits: list[tuple[int, str]], failure_lines: int
) -> None:
    # The run is found and its view fails in the same pass; the next pass
    # views the same run again without listing runs a second time.
    gh = FakeGh(
        lists=[(0, json.dumps([_row()]))],
        views=[failed_view, (0, _view("completed", "success", []))],
        limits=limits,
    )
    code, logged, _ = _wait_timed(gh)
    assert code == cw.GREEN
    assert _list_calls(gh) == 1
    failed = [line for line in logged if line.startswith("gh failed, 1 in a row")]
    assert len(failed) == failure_lines
    assert not any("2 in a row" in line for line in logged)


def test_a_rate_limit_sleep_does_not_count_toward_the_deadline() -> None:
    long_naps = cw.DEADLINE_S // cw.MAX_SLEEP_S + 1
    gh = FakeGh(
        lists=[(1, RATE_403)] * long_naps + [(0, json.dumps([_row()]))],
        views=[
            (0, _view("in_progress", "", [])),
            (0, _view("completed", "success", [])),
        ],
        limits=[(0, _limit(0, NOW + 10 * cw.MAX_SLEEP_S))] * long_naps,
    )
    code, _, slept = _wait_timed(gh)
    assert code == cw.GREEN
    assert sum(slept) > cw.DEADLINE_S


def test_a_bad_rate_limit_body_falls_back_to_counting() -> None:
    gh = FakeGh(
        lists=[(1, RATE_403)] * cw.GH_FAILURES,
        views=[],
        limits=[(0, "{}"), (1, ""), (0, "not json")],
    )
    code, logged, slept = _wait_timed(gh)
    assert code == cw.GH_FAILED
    assert gh.calls.count(["api", "rate_limit"]) == cw.GH_FAILURES
    assert sum("gh failed" in line for line in logged) == cw.GH_FAILURES
    assert slept == [cw.POLL_S] * (cw.GH_FAILURES - 1)


def test_a_plain_gh_error_still_stops_after_three() -> None:
    plain = "HTTP 403: Resource not accessible by integration"
    gh = FakeGh(lists=[(1, plain)] * cw.GH_FAILURES, views=[])
    code, logged, _ = _wait_timed(gh)
    assert code == cw.GH_FAILED == 4
    assert cw.GH_FAILURES == 3
    assert ["api", "rate_limit"] not in gh.calls
    assert len(logged) == cw.GH_FAILURES


@pytest.mark.parametrize(
    "argv",
    [[], ["main", SHA], ["op/b3-x", "abc"], ["op/b3-X Y", SHA], ["b3", SHA, "extra"],
     ["b3", SHA, "--worktree", "/x"], ["op/b3-x", SHA, "--reviewed", "abc"],
     ["op/b3-x", SHA, "--worktree"], ["op/b3-x", SHA, "--other", "/x"],
     ["op/b3-x", SHA, "--worktree", "/x", "--worktree", "/y"],
     ["op/b3-x", SHA, "--checked", "abc"], ["op/b3-x", SHA, "--checked", SHA,
     "--reviewed", SHA]],
)  # fmt: skip
def test_main_refuses_a_bad_argument(
    argv: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert cw.main(argv) == cw.BAD_ARGS
    assert "usage" in capsys.readouterr().err


def test_gh_never_prompts_or_pages() -> None:
    assert cw.GH_ENV == {"GH_PROMPT_DISABLED": "1", "GH_PAGER": "cat", "NO_COLOR": "1"}


def _git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


def _commit(repo: Path, name: str, text: str) -> str:
    (repo / name).write_text(text)
    _git(repo, "add", name)
    _git(repo, "commit", "-q", "-m", name)
    return _git(repo, "rev-parse", "HEAD")


def _checked(repo: Path, tip: str, tree: str = "clean", last: str = "CLEAN") -> None:
    text = f"tip: {tip}\ntree: {tree}\npytest scope: x\ndiff: +1 -0\n\n{last}\n"
    (repo / ".fast-checks.txt").write_text(text)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """b3 with one commit, and op/b3-x one commit ahead with a clean fast check."""
    _git(tmp_path, "init", "-q", "-b", "b3")
    for key, value in (("user.email", "t@example.com"), ("user.name", "t"),
                       ("commit.gpgsign", "false")):  # fmt: skip
        _git(tmp_path, "config", key, value)
    (tmp_path / ".gitignore").write_text(".fast-checks.txt\n")
    _commit(tmp_path, "base.txt", "base\n")
    _git(tmp_path, "switch", "-q", "-c", "op/b3-x")
    _checked(tmp_path, _commit(tmp_path, "work.txt", "work\n"))
    return tmp_path


def _b2_moves(repo: Path, name: str = "more.txt", text: str = "more\n") -> None:
    _git(repo, "switch", "-q", "b3")
    _commit(repo, name, text)
    _git(repo, "switch", "-q", "op/b3-x")


def _check(repo: Path, reviewed: str | None = None) -> tuple[list[str], bool]:
    tip = _git(repo, "rev-parse", "op/b3-x")
    return cw.return_failures(repo, cw.Commit("op/b3-x", tip), reviewed), cw.holds_lead(
        repo, tip
    )


def test_a_clean_return_passes_and_holds_b2(repo: Path) -> None:
    assert _check(repo) == ([], True)


@pytest.mark.parametrize(
    ("tip", "tree", "last", "reason"),
    [
        ("b" * 40, "clean", "CLEAN", "does not start with tip: "),
        (None, "UNCOMMITTED CHANGES", "CLEAN", "does not say tree: clean"),
        (None, "clean", "NOT CLEAN: failed: mypy", "does not end with CLEAN"),
    ],
)
def test_a_fast_check_for_another_state_fails(
    repo: Path, tip: str | None, tree: str, last: str, reason: str
) -> None:
    _checked(repo, tip or _git(repo, "rev-parse", "HEAD"), tree, last)
    (failures, _) = _check(repo)
    assert any(reason in f for f in failures), failures


def test_a_missing_fast_check_and_a_moved_branch_fail(repo: Path) -> None:
    (repo / ".fast-checks.txt").unlink()
    old = _git(repo, "rev-parse", "HEAD")
    _commit(repo, "later.txt", "later\n")
    failures = cw.return_failures(repo, cw.Commit("op/b3-x", old), None)
    assert any("op/b3-x is at " in f for f in failures)
    assert any("no .fast-checks.txt" in f for f in failures)


def test_a_b2_merge_the_lead_did_not_ask_for_fails(repo: Path) -> None:
    _b2_moves(repo)
    _git(repo, "merge", "-q", "--no-edit", "b3")
    _checked(repo, _git(repo, "rev-parse", "HEAD"))
    (failures, holds) = _check(repo)
    assert holds
    assert any("did not ask for; merge b3 only when asked" in f for f in failures)
    # The helpers name the lead branch, not B2.
    assert not hasattr(cw, "holds_b2")
    assert not hasattr(cw, "clean_b2_merge")
    assert not cw.clean_lead_merge(repo, _git(repo, "rev-parse", "HEAD^1"))


def test_clean_b2_merges_after_the_reviewed_tip_pass(repo: Path) -> None:
    reviewed = _git(repo, "rev-parse", "HEAD")
    assert _check(repo)[1]
    _b2_moves(repo)
    assert not _check(repo)[1]
    for name in ("more2.txt", "more3.txt"):
        _git(repo, "merge", "-q", "--no-edit", "b3")
        _b2_moves(repo, name)
    _git(repo, "merge", "-q", "--no-edit", "b3")
    _checked(repo, _git(repo, "rev-parse", "HEAD"))
    assert _check(repo, reviewed) == ([], True)


def test_a_merge_with_an_edit_or_a_new_commit_after_review_fails(repo: Path) -> None:
    reviewed = _git(repo, "rev-parse", "HEAD")
    _b2_moves(repo)
    _git(repo, "merge", "-q", "--no-commit", "b3")
    (repo / "work.txt").write_text("changed in the merge\n")
    _git(repo, "add", "work.txt")
    _git(repo, "commit", "-q", "--no-edit")
    _checked(repo, _git(repo, "rev-parse", "HEAD"))
    (failures, _) = _check(repo, reviewed)
    assert any("is not a clean merge of b3" in f for f in failures), failures
    _commit(repo, "extra.txt", "x\n")
    _checked(repo, _git(repo, "rev-parse", "HEAD"))
    (failures, _) = _check(repo, reviewed)
    assert any("is not a clean merge of b3" in f for f in failures), failures


def test_a_merge_of_another_branch_fails(repo: Path) -> None:
    reviewed = _git(repo, "rev-parse", "HEAD")
    _git(repo, "switch", "-q", "-c", "side", "b3")
    _commit(repo, "side.txt", "side\n")
    _git(repo, "switch", "-q", "op/b3-x")
    _git(repo, "merge", "-q", "--no-edit", "side")
    _checked(repo, _git(repo, "rev-parse", "HEAD"))
    (failures, _) = _check(repo, reviewed)
    assert any("is not a clean merge of b3" in f for f in failures), failures


def test_a_reviewed_tip_off_the_branch_fails(repo: Path) -> None:
    (failures, _) = _check(repo, "c" * 40)
    assert any("does not reach the reviewed tip" in f for f in failures), failures


def test_main_stops_a_failed_return_before_any_gh_call(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def no_gh(args: list[str]) -> subprocess.CompletedProcess[str]:
        raise AssertionError("gh ran")

    monkeypatch.setattr(cw, "run_gh", no_gh)
    _checked(repo, "b" * 40)
    tip = _git(repo, "rev-parse", "HEAD")
    assert cw.main(["op/b3-x", tip, "--worktree", str(repo)]) == cw.RETURN_FAILED
    out = capsys.readouterr().out.splitlines()
    assert "ancestor: yes" in out
    assert out[-1].startswith("return check FAIL: ")


def test_an_unknown_sha_fails_without_a_traceback(repo: Path) -> None:
    failures = cw.return_failures(repo, cw.Commit("op/b3-x", "d" * 40), None)
    assert any("cannot list the merges" in f for f in failures), failures


def test_a_fix_after_a_rereviewed_merge_passes_with_checked(repo: Path) -> None:
    _b2_moves(repo, "b.txt", "b2 side\n")
    (repo / "b.txt").write_text("wp side\n")
    _git(repo, "add", "b.txt")
    _git(repo, "commit", "-q", "-m", "wp b")
    _git(repo, "merge", "-q", "-X", "ours", "--no-edit", "b3")
    merge = _git(repo, "rev-parse", "HEAD")
    _commit(repo, "fix.txt", "fix\n")
    tip = _git(repo, "rev-parse", "HEAD")
    _checked(repo, tip)
    commit = cw.Commit("op/b3-x", tip)
    assert any("did not ask for" in f for f in cw.return_failures(repo, commit, None))
    assert cw.return_failures(repo, commit, None, checked=merge) == []
    _b2_moves(repo, "c.txt", "c\n")
    _git(repo, "merge", "-q", "--no-edit", "b3")
    _checked(repo, _git(repo, "rev-parse", "HEAD"))
    later = cw.Commit("op/b3-x", _git(repo, "rev-parse", "HEAD"))
    assert _git(repo, "rev-list", "--merges", "-1", later.sha) == later.sha
    failures = cw.return_failures(repo, later, None, checked=tip)
    assert any("did not ask for" in f for f in failures), failures


@pytest.mark.parametrize("real", [True, False])
def test_a_checked_tip_off_the_branch_fails(repo: Path, real: bool) -> None:
    tip = _git(repo, "rev-parse", "HEAD")
    _b2_moves(repo)
    off = _git(repo, "rev-parse", "b3") if real else "c" * 40
    failures = cw.return_failures(repo, cw.Commit("op/b3-x", tip), None, checked=off)
    assert any("does not reach the checked tip" in f for f in failures), failures
