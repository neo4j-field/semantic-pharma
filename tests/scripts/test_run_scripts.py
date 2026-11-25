"""Behavior of the run scripts in scripts/runs/, offline, with stub commands.

Each script runs under a bare environment, with stdin from /dev/null and a
timeout, under both the macOS /bin/bash 3.2 and a newer bash when one exists.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest

from pharma_infra.core.context import subprocess_shell

RUNS = Path(__file__).resolve().parents[2] / "scripts" / "runs"
WATCH = RUNS / "watch.sh"
TIMEOUT = "/opt/homebrew/bin/timeout"
BASHES = [b for b in ("/bin/bash", "/opt/homebrew/bin/bash") if Path(b).exists()]


@dataclass(frozen=True)
class Ran:
    """One finished script run: its exit code, output and log lines."""

    code: int
    out: str
    err: str
    log: list[str]


def _run(bash: str, args: list[str], env: Mapping[str, str], log: Path) -> Ran:
    """Run ``args`` under ``bash`` with stdin from /dev/null and a 60 s timeout."""
    command = [TIMEOUT, "60", bash, "-c", 'exec "$0" "$@" < /dev/null', bash, *args]
    done = subprocess_shell(command, {"PATH": "/usr/bin:/bin", **env}, capture=True)
    lines = log.read_text().splitlines() if log.exists() else []
    # Drop the timestamp, so a test compares only the text after it.
    return Ran(
        done.returncode, done.stdout, done.stderr, [ln.split(" ", 1)[1] for ln in lines]
    )


def _line(run_id: str, *, cost: float = 1.0, **extra: object) -> str:
    record = {"run_id": run_id, "arm": "N", "question_id": "Q7", "cost_usd": cost}
    record |= {"infra_error": None, "stop_reason": "end_turn"} | extra
    return json.dumps(record)


Watch = Callable[..., Ran]


def _runs(ran: Ran) -> list[str]:
    """The RUN lines up to their cost field.

    A run seen while the child lives also logs spend and totals after it.
    """
    return [" ".join(ln.split()[:8]) for ln in ran.log if ln.startswith("watch RUN ")]


@pytest.fixture(params=BASHES)
def watch(request: pytest.FixtureRequest, tmp_path: Path) -> Watch:
    """Run watch.sh over a child that writes ``lines`` to runs.jsonl, then waits.

    The child exits with ``child_rc`` once its lines are written, or, with
    ``hold``, waits for a signal and exits 130 on SIGINT. With ``ignore_int``
    it ignores SIGINT, so only the SIGTERM after the grace period stops it.
    """
    bash: str = request.param

    def go(
        lines: Sequence[str] = (),
        *,
        child_rc: int = 0,
        hold: bool = False,
        ignore_int: bool = False,
        tail: str = "",
        **settings: str,
    ) -> Ran:
        runs = tmp_path / "runs.jsonl"
        trap = "trap '' INT" if ignore_int else "trap 'exit 130' INT"
        body = "".join(f"echo '{ln}' >> '{runs}'\n" for ln in lines)
        if tail:
            body += f"printf '%s' '{tail}' >> '{runs}'\n"
        # Short foreground sleeps, so a signal to the group reaches them too.
        wait = "for _ in $(seq 300); do sleep 0.1; done\n" if hold else ""
        child = tmp_path / "child.sh"
        child.write_text(f"{trap}\n{body}{wait}exit {child_rc}\n")
        log = tmp_path / "log.txt"
        env = {
            "RUNS_FILE": str(runs),
            "LOG_FILE": str(log),
            "CHILD_OUT": str(tmp_path / "run.out"),
            "POLL_S": "0.1",
            "GRACE_S": "1",
            "SPEND_CAP": "47",
            **settings,
        }
        return _run(bash, [str(WATCH), "--", bash, str(child)], env, log)

    return go


def test_every_run_script_parses() -> None:
    for script in sorted(RUNS.glob("*.sh")):
        for bash in BASHES:
            done = subprocess_shell([bash, "-n", str(script)], {}, capture=True)
            assert done.returncode == 0, (script.name, bash, done.stderr)


def test_watch_needs_a_command(tmp_path: Path) -> None:
    log = tmp_path / "log.txt"
    for bash in BASHES:
        ran = _run(bash, [str(WATCH)], {"LOG_FILE": str(log), "CHILD_OUT": "x"}, log)
        assert (ran.code, ran.err) == (64, "usage: watch.sh -- <command> [args...]\n")


@pytest.mark.parametrize("missing", ["RUNS_FILE", "LOG_FILE", "CHILD_OUT", "SPEND_CAP"])
def test_watch_needs_each_required_setting(missing: str, tmp_path: Path) -> None:
    out = tmp_path / "run.out"
    env = {
        "RUNS_FILE": str(tmp_path / "runs.jsonl"),
        "LOG_FILE": str(tmp_path / "log.txt"),
        "CHILD_OUT": str(out),
        "SPEND_CAP": "5",
    }
    del env[missing]
    needs = "watch.sh needs RUNS_FILE, LOG_FILE, CHILD_OUT and SPEND_CAP\n"
    for bash in BASHES:
        ran = _run(bash, [str(WATCH), "--", "/usr/bin/true"], env, tmp_path / "log.txt")
        assert (ran.code, ran.err) == (64, needs)
        assert not out.exists()
        assert ran.log == []


def test_watch_returns_the_child_exit_code(watch: Watch) -> None:
    ran = watch([_line("r1", cost=0.5)], child_rc=3)
    assert ran.code == 3
    assert _runs(ran) == ["watch RUN 1/9 r1 arm=N q=Q7 status=ok cost=0.5"]
    assert ran.log[-1] == "watch exit rc=3 finished=1 spend=0.5 signalled=0"


def test_watch_stops_the_child_at_max_runs(watch: Watch) -> None:
    ran = watch([_line("r1"), _line("r2"), _line("r3")], hold=True, MAX_RUNS="2")
    assert ran.code == 130
    assert any(ln.endswith(": finished 3 >= 2") for ln in ran.log)
    assert ran.log[-1] == "watch exit rc=130 finished=3 spend=3 signalled=1"


def test_watch_stops_the_child_at_exactly_the_spend_cap(watch: Watch) -> None:
    ran = watch([_line("r1", cost=2.0), _line("r2", cost=2.0)], hold=True,
                SPEND_CAP="4", HOURLY_USD="0")  # fmt: skip
    assert ran.code == 130
    assert any(ln.endswith(": total_usd 4.0000 >= cap 4") for ln in ran.log)


def test_watch_counts_extra_and_wall_time_spend(watch: Watch) -> None:
    hour_ago = str(int(time.time()) - 3600)
    ran = watch([], hold=True, SPEND_CAP="5", HOURLY_USD="4", EXTRA_USD="1",
                START_EPOCH=hour_ago)  # fmt: skip
    assert ran.code == 130
    signalled = [ln for ln in ran.log if "SIGINT sent" in ln]
    assert len(signalled) == 1
    assert signalled[0].split(": ")[1].startswith("total_usd 5.0")


def test_watch_finishes_a_run_after_max_attempts_of_infra_errors(
    watch: Watch,
) -> None:
    failed = [_line("r1", cost=0.1, infra_error="gateway 502")] * 3
    twice = [_line("r2", cost=0.1, infra_error="gateway 502")] * 2
    ran = watch([*failed, *twice], MAX_ATTEMPTS="3")
    assert _runs(ran) == ["watch RUN 1/9 r1 arm=N q=Q7 status=infra_failed cost=0.1"]


def test_watch_names_a_context_too_long_run(watch: Watch) -> None:
    ran = watch([_line("r1", stop_reason="context_too_long")])
    assert _runs(ran) == [
        "watch RUN 1/9 r1 arm=N q=Q7 status=context_too_long cost=1.0"
    ]


def test_watch_skips_a_partial_last_line(watch: Watch) -> None:
    ran = watch([_line("r1")], tail='{"run_id": "r2", "cost_us')
    assert ran.log[-1] == "watch exit rc=0 finished=1 spend=1.0 signalled=0"


def test_watch_sends_sigterm_when_the_child_ignores_sigint(watch: Watch) -> None:
    ran = watch([_line("r1")], hold=True, ignore_int=True, MAX_RUNS="1")
    assert ran.code == 143
    assert ("watch child still alive 1s after SIGINT; SIGTERM sent to group"
            in " ".join(ran.log))  # fmt: skip
