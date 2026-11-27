"""Wait for the B2 CI run on one pushed commit and print its result.

    uv run python scripts/b2/ci_wait.py <branch> <sha> < /dev/null

branch is b2 or wp/<name>, and sha is the full hash of the pushed commit. It
finds the run of .github/workflows/b2.yml for that exact commit, polls it every
POLL_S seconds and writes one line per poll to ci_wait.log in scratch. A green
run prints one line. A red run prints the failed jobs and the last TAIL_LINES
lines of each one's failed steps. A cancelled run is red too: a newer push to
the same branch cancels it, so wait for the newer commit instead.

Exit 0 is green, 1 is red, 2 is a bad argument, 3 is no run for the commit
within FIND_S seconds, 4 is GH_FAILURES gh failures in a row, and 124 is no
result within DEADLINE_S seconds, like `timeout`. gh runs with no prompt and no
pager, under a timeout.
"""

from __future__ import annotations

import datetime as dt
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

LOG = Path.home() / "projects/neo4j-field/semantic-pharma-b2-scratch/ci_wait.log"
WORKFLOW = "b2.yml"
POLL_S = 30
FIND_S = 180
DEADLINE_S = 2700
GH_TIMEOUT_S = 60
GH_FAILURES = 3
TAIL_LINES = 15
MAX_JOBS = 3
GREEN, RED, BAD_ARGS, NO_RUN, GH_FAILED, TIMED_OUT = 0, 1, 2, 3, 4, 124
OK_CONCLUSIONS = ("success", "skipped")
BRANCH = re.compile(r"b2|wp/[a-z0-9][a-z0-9-]*")
SHA = re.compile(r"[0-9a-f]{40}")
GH_ENV = {"GH_PROMPT_DISABLED": "1", "GH_PAGER": "cat", "NO_COLOR": "1"}


@dataclass(frozen=True)
class Commit:
    """The pushed branch and the full hash of its tip."""

    branch: str
    sha: str


class Run(BaseModel):
    """A row of `gh run list --json`."""

    model_config = ConfigDict(frozen=True)
    id: int = Field(alias="databaseId")
    status: str
    conclusion: str
    head_sha: str = Field(alias="headSha")


class Job(BaseModel):
    """A job in `gh run view --json jobs`."""

    model_config = ConfigDict(frozen=True)
    id: int = Field(alias="databaseId")
    name: str
    status: str
    conclusion: str


class RunView(BaseModel):
    """`gh run view --json status,conclusion,jobs`."""

    model_config = ConfigDict(frozen=True)
    status: str
    conclusion: str
    jobs: list[Job]


RUNS = TypeAdapter(list[Run])
Gh = Callable[[list[str]], subprocess.CompletedProcess[str]]


class GhError(Exception):
    """gh exited nonzero. The message holds the start of its stderr."""


def run_gh(args: list[str]) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            ["gh", *args],
            capture_output=True,
            text=True,
            check=False,
            stdin=subprocess.DEVNULL,
            timeout=GH_TIMEOUT_S,
            env={**os.environ, **GH_ENV},
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, TIMED_OUT, "", "gh timed out")


def gh_out(gh: Gh, args: list[str]) -> str:
    done = gh(args)
    if done.returncode != 0:
        first = (done.stderr.strip().splitlines() or ["no stderr"])[0]
        raise GhError(f"gh {args[0]} {args[1]} exited {done.returncode}: {first[:200]}")
    return done.stdout


def find_run(gh: Gh, commit: Commit) -> Run | None:
    """The newest B2 run for exactly this commit, or None."""
    fields = "databaseId,status,conclusion,headSha"
    args = ["run", "list", "--workflow", WORKFLOW, "--branch", commit.branch,
            "--commit", commit.sha, "--limit", "5", "--json", fields]  # fmt: skip
    out = gh_out(gh, args)
    runs = [r for r in RUNS.validate_json(out) if r.head_sha == commit.sha]
    return runs[0] if runs else None


def view_run(gh: Gh, run_id: int) -> RunView:
    out = gh_out(gh, ["run", "view", str(run_id), "--json", "status,conclusion,jobs"])
    return RunView.model_validate_json(out)


def red_report(gh: Gh, run_id: int, view: RunView) -> list[str]:
    """The failed jobs, then the end of each one's failed-step log."""
    failed = [j for j in view.jobs if j.conclusion not in OK_CONCLUSIONS]
    names = ", ".join(f"{j.name} ({j.conclusion})" for j in failed) or "none listed"
    lines = [f"red: run {run_id} is {view.conclusion}; failed jobs: {names}"]
    for job in failed[:MAX_JOBS]:
        done = gh(["run", "view", "--job", str(job.id), "--log-failed"])
        if done.returncode != 0:
            lines.append(f"--- {job.name}: no log, gh exited {done.returncode}")
            continue
        # Each log line is job, step and text, split by tabs.
        text = [ln.rsplit("\t", 1)[-1] for ln in done.stdout.splitlines()]
        lines += [f"--- {job.name}", *text[-TAIL_LINES:]]
    return lines


def wait(
    gh: Gh,
    commit: Commit,
    log: Callable[[str], None],
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> tuple[int, list[str]]:
    """Poll until the run ends or a limit passes. (exit code, lines to print)."""
    started = clock()
    run_id: int | None = None
    failures = 0
    while True:
        elapsed = clock() - started
        try:
            if run_id is None and (found := find_run(gh, commit)) is not None:
                run_id = found.id
            if run_id is None:
                log(f"no run yet after {elapsed:.0f}s")
                if elapsed >= FIND_S:
                    return NO_RUN, [
                        f"no B2 run for {commit.branch} at {commit.sha} in {FIND_S}s"
                    ]
            else:
                view = view_run(gh, run_id)
                log(f"run {run_id} {view.status} {view.conclusion or '-'}")
                if view.status == "completed":
                    if view.conclusion == "success":
                        return GREEN, [
                            f"green: run {run_id}, {commit.branch} at {commit.sha}"
                        ]
                    return RED, red_report(gh, run_id, view)
            failures = 0
        except (GhError, ValidationError) as err:
            failures += 1
            log(f"gh failed, {failures} in a row: {str(err)[:200]}")
            if failures >= GH_FAILURES:
                return GH_FAILED, [f"gh failed {failures} times in a row: {err}"]
        if elapsed >= DEADLINE_S:
            return TIMED_OUT, [
                f"no result for {commit.branch} at {commit.sha} in {DEADLINE_S}s"
            ]
        sleep(POLL_S)


def file_log(commit: Commit) -> Callable[[str], None]:
    def log(text: str) -> None:
        stamp = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with LOG.open("a", encoding="utf-8") as out:
            out.write(f"{stamp} {commit.branch} {commit.sha[:12]} {text}\n")

    return log


def main(argv: list[str]) -> int:
    if len(argv) != 2 or not BRANCH.fullmatch(argv[0]) or not SHA.fullmatch(argv[1]):
        print("usage: ci_wait.py <b2 | wp/<name>> <40-hex sha>", file=sys.stderr)
        return BAD_ARGS
    commit = Commit(*argv)
    code, lines = wait(run_gh, commit, file_log(commit))
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
