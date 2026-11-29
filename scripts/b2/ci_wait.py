"""Wait for the B3 CI run on one pushed commit and print its result.

    uv run python scripts/b2/ci_wait.py b3 <sha> [--dispatch] < /dev/null
    uv run python scripts/b2/ci_wait.py op/b3-<name> <sha> [--worktree <path>]
        [--reviewed <sha> | --checked <sha>] < /dev/null

branch is b3 or op/b3-<name>, and sha is the full hash of the pushed commit.
--dispatch is for b3 only: it waits only on a workflow_dispatch run, the
stage-end full run the lead starts with gh workflow run, so a green push run
for the same sha never counts.

On an op/b3- branch it first checks the return, in the worktree --worktree names,
or else the one it runs in. It prints `ancestor: yes` when the commit holds
the b3 tip and `ancestor: no` when not, then fails the return unless all hold:
the branch points at sha; .fast-checks.txt starts with `tip: <sha>` and
`tree: clean` and ends with CLEAN; and the branch holds no merge the lead did
not ask for. With no option, any merge commit not on b3 fails, because
builders merge b3 only when the lead asks. --checked C names a tip that already
passed, so only merges made after C fail. With --reviewed R, every commit from
sha back to R must be a clean merge of b3: two parents, the second on b3, and
the tree git merge-tree makes from the parents. A failed return exits
RETURN_FAILED before any gh call.

It then finds the run of .github/workflows/b3.yml for that exact commit, polls it every
POLL_S seconds and writes one line per poll to ci_wait.log in scratch. A green
run prints one line. A red run prints the failed jobs and the last TAIL_LINES
lines of each one's failed steps. A cancelled run is red too: a newer push to
the same branch cancels it, so wait for the newer commit instead.

A gh call that fails with HTTP 403 or 429 and names a rate limit is not a gh
failure. ci_wait asks `gh api rate_limit`, which does not count against the
limit, logs the reset time and sleeps until RESET_PAD_S after it, at least
POLL_S and at most MAX_SLEEP_S at a time. It sleeps in chunks of at most
SLEEP_CHUNK_S and logs a line per chunk. That sleep does not count toward FIND_S
or DEADLINE_S, until the core sleeps add up to PAUSE_CAP_S. After that a core
limit waits one POLL_S poll on the clock, so a reset time that stays in the past
still ends in exit 124. When the core limit still has calls left, the limit is a
secondary one, so it waits one POLL_S poll instead, and that wait counts toward
DEADLINE_S. When that check fails too, the call counts as a gh failure.

Exit 0 is green, 1 is red, 2 is a bad argument, 3 is no run for the commit
within FIND_S seconds, 4 is GH_FAILURES gh failures in a row, 5 is a failed
return check, and 124 is no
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

LOG = Path.home() / "projects/neo4j-field/semantic-pharma-b3-scratch/ci_wait.log"
WORKFLOW = "b3.yml"
POLL_S = 60
FIND_S = 180
DEADLINE_S = 2700
GH_TIMEOUT_S = 60
GH_FAILURES = 3
RESET_PAD_S = 5
MAX_SLEEP_S = 3700
PAUSE_CAP_S = MAX_SLEEP_S + DEADLINE_S
SLEEP_CHUNK_S = 300
TAIL_LINES = 15
MAX_JOBS = 3
GREEN, RED, BAD_ARGS, NO_RUN, GH_FAILED, RETURN_FAILED = 0, 1, 2, 3, 4, 5
TIMED_OUT = 124
LEAD_BRANCH = "b3"
CHECK_FILE = ".fast-checks.txt"
GIT_TIMEOUT_S = 60
MAX_MERGES = 20
OPTIONS = ("--worktree", "--reviewed", "--checked")
SHA_OPTIONS = ("--reviewed", "--checked")
DISPATCH = "--dispatch"
DISPATCH_EVENT = "workflow_dispatch"
OK_CONCLUSIONS = ("success", "skipped")
BRANCH = re.compile(r"b3|op/b3-[a-z0-9][a-z0-9-]*")
SHA = re.compile(r"[0-9a-f]{40}")
GH_ENV = {"GH_PROMPT_DISABLED": "1", "GH_PAGER": "cat", "NO_COLOR": "1"}


@dataclass(frozen=True)
class Commit:
    """The pushed branch, the full hash of its tip, and if only dispatch runs count."""

    branch: str
    sha: str
    dispatch: bool = False


class Run(BaseModel):
    """A row of `gh run list --json`."""

    model_config = ConfigDict(frozen=True)
    id: int = Field(alias="databaseId")
    status: str
    conclusion: str
    head_sha: str = Field(alias="headSha")
    event: str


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


@dataclass(frozen=True)
class Clocks:
    """How wait() sleeps and tells time. Tests pass fakes."""

    sleep: Callable[[float], None] = time.sleep
    monotonic: Callable[[], float] = time.monotonic
    wall: Callable[[], float] = time.time


CLOCKS = Clocks()


class RateCore(BaseModel):
    """The core REST limit in `gh api rate_limit`."""

    model_config = ConfigDict(frozen=True)
    remaining: int
    reset: int


class RateResources(BaseModel):
    model_config = ConfigDict(frozen=True)
    core: RateCore


class RateLimit(BaseModel):
    """`gh api rate_limit`, cut to the core limit."""

    model_config = ConfigDict(frozen=True)
    resources: RateResources


RUNS = TypeAdapter(list[Run])
Gh = Callable[[list[str]], subprocess.CompletedProcess[str]]


class GhError(Exception):
    """gh exited nonzero. The message holds the start of its stderr."""


class RateLimitError(GhError):
    """gh exited nonzero with HTTP 403 or 429 and a rate limit in its stderr."""


def rate_limited(stderr: str) -> bool:
    text = stderr.lower()
    return "rate limit" in text and ("http 403" in text or "http 429" in text)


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
        error = RateLimitError if rate_limited(done.stderr) else GhError
        raise error(f"gh {args[0]} {args[1]} exited {done.returncode}: {first[:200]}")
    return done.stdout


def find_run(gh: Gh, commit: Commit) -> Run | None:
    """The newest B3 run for exactly this commit, or None.

    With commit.dispatch, only a workflow_dispatch run counts.
    """
    fields = "databaseId,status,conclusion,headSha,event"
    args = ["run", "list", "--workflow", WORKFLOW, "--branch", commit.branch,
            "--commit", commit.sha, "--limit", "5", "--json", fields]  # fmt: skip
    if commit.dispatch:
        args += ["--event", DISPATCH_EVENT]
    out = gh_out(gh, args)
    runs = [r for r in RUNS.validate_json(out) if r.head_sha == commit.sha]
    if commit.dispatch:
        runs = [r for r in runs if r.event == DISPATCH_EVENT]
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


@dataclass(frozen=True)
class Nap:
    """How long to sleep through a rate limit, the wall time it ends, and
    whether it is a secondary limit, whose wait counts toward the deadline."""

    seconds: float
    until: str
    secondary: bool


def rate_limit_nap(
    gh: Gh, log: Callable[[str], None], wall: Callable[[], float]
) -> Nap | None:
    """The sleep through a rate limit, or None when gh cannot say."""
    try:
        core = RateLimit.model_validate_json(
            gh_out(gh, ["api", "rate_limit"])
        ).resources.core
    except (GhError, ValidationError) as err:
        log(f"rate limit check failed: {str(err)[:200]}")
        return None
    now = wall()
    # Calls left on the core limit mean a secondary limit, which lifts sooner.
    secondary = core.remaining > 0
    to_reset = core.reset + RESET_PAD_S - now
    seconds = POLL_S if secondary else min(max(to_reset, POLL_S), MAX_SLEEP_S)
    until = dt.datetime.fromtimestamp(now + seconds, dt.UTC).strftime("%H:%M:%SZ")
    if secondary:
        log(
            f"secondary rate limit, core remaining {core.remaining}, sleeping {POLL_S}s"
        )
    else:
        log(f"rate limited, remaining {core.remaining}, sleeping until {until}")
    return Nap(seconds, until, secondary)


def limit_nap(
    gh: Gh, log: Callable[[str], None], clocks: Clocks, err: Exception
) -> Nap | None:
    """The sleep through err, or None when err is not a rate limit or gh
    cannot say when it resets."""
    if not isinstance(err, RateLimitError):
        return None
    return rate_limit_nap(gh, log, clocks.wall)


def pausing_nap(
    nap: Nap | None, paused: float, log: Callable[[str], None]
) -> Nap | None:
    """nap when it is a core nap that pauses the deadline, else None. Core naps
    stop pausing once they add up to PAUSE_CAP_S."""
    if nap is None or nap.secondary:
        return None
    if paused >= PAUSE_CAP_S:
        log(f"rate-limit pause cap {PAUSE_CAP_S}s reached, waiting {POLL_S}s")
        return None
    return nap


def sleep_through_limit(nap: Nap, log: Callable[[str], None], clocks: Clocks) -> float:
    """Seconds slept through a core rate limit. It logs a line per chunk, so a
    long sleep still writes to the log every SLEEP_CHUNK_S."""
    before = clocks.monotonic()
    left = nap.seconds
    while left > 0:
        chunk = min(left, SLEEP_CHUNK_S)
        log(f"rate limited, still sleeping until {nap.until}")
        clocks.sleep(chunk)
        left -= chunk
    return clocks.monotonic() - before


def run_result(
    gh: Gh, run_id: int, commit: Commit, log: Callable[[str], None]
) -> tuple[int, list[str]] | None:
    """(exit code, lines to print) once the run ends, else None."""
    view = view_run(gh, run_id)
    log(f"run {run_id} {view.status} {view.conclusion or '-'}")
    if view.status != "completed":
        return None
    if view.conclusion == "success":
        return GREEN, [f"green: run {run_id}, {commit.branch} at {commit.sha}"]
    return RED, red_report(gh, run_id, view)


def find_run_id(gh: Gh, commit: Commit) -> int | None:
    """The id of the newest B3 run for this commit, or None."""
    found = find_run(gh, commit)
    return None if found is None else found.id


def poll(
    gh: Gh,
    commit: Commit,
    run_id: int | None,
    elapsed: float,
    log: Callable[[str], None],
) -> tuple[int, list[str]] | None:
    """One poll of a found run, or of the wait for one: the result, else None."""
    if run_id is not None:
        return run_result(gh, run_id, commit, log)
    log(f"no run yet after {elapsed:.0f}s")
    if elapsed >= FIND_S:
        return NO_RUN, [f"no B3 run for {commit.branch} at {commit.sha} in {FIND_S}s"]
    return None


def wait(
    gh: Gh, commit: Commit, log: Callable[[str], None], clocks: Clocks = CLOCKS
) -> tuple[int, list[str]]:
    """Poll until the run ends or a limit passes. (exit code, lines to print)."""
    started = clocks.monotonic()
    paused = 0.0
    run_id: int | None = None
    failures = 0
    while True:
        elapsed = clocks.monotonic() - started - paused
        try:
            # The id is kept before the view call, so a failed view keeps it.
            if run_id is None:
                run_id = find_run_id(gh, commit)
            if (result := poll(gh, commit, run_id, elapsed, log)) is not None:
                return result
            failures = 0
        except (GhError, ValidationError) as err:
            nap = limit_nap(gh, log, clocks, err)
            if (core := pausing_nap(nap, paused, log)) is not None:
                paused += sleep_through_limit(core, log, clocks)
                continue
            # A secondary or capped limit waits out the poll sleep below, on the clock.
            if nap is None:
                failures += 1
                log(f"gh failed, {failures} in a row: {str(err)[:200]}")
                if failures >= GH_FAILURES:
                    return GH_FAILED, [f"gh failed {failures} times in a row: {err}"]
        if elapsed >= DEADLINE_S:
            return TIMED_OUT, [
                f"no result for {commit.branch} at {commit.sha} in {DEADLINE_S}s"
            ]
        clocks.sleep(POLL_S)


def git(where: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=where,
        capture_output=True,
        text=True,
        check=False,
        stdin=subprocess.DEVNULL,
        timeout=GIT_TIMEOUT_S,
    )


def git_ok(where: Path, *args: str) -> bool:
    return git(where, *args).returncode == 0


def git_line(where: Path, *args: str) -> str:
    """The first stdout line, or "" when git fails."""
    done = git(where, *args)
    return (done.stdout.splitlines() or [""])[0] if done.returncode == 0 else ""


def holds_lead(where: Path, sha: str) -> bool:
    return git_ok(where, "merge-base", "--is-ancestor", LEAD_BRANCH, sha)


def check_file_failures(where: Path, sha: str) -> list[str]:
    try:
        lines = (where / CHECK_FILE).read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return [f"no {CHECK_FILE} in {where}"]
    checks = (
        (lines[:1] == [f"tip: {sha}"], f"does not start with tip: {sha}"),
        (lines[1:2] == ["tree: clean"], "does not say tree: clean"),
        (lines[-1:] == ["CLEAN"], "does not end with CLEAN"),
    )
    return [f"{CHECK_FILE} {problem}" for ok, problem in checks if not ok]


def clean_lead_merge(where: Path, m: str) -> bool:
    """Two parents, the second on b3, and the tree merge-tree makes."""
    if not git_ok(where, "rev-parse", "--verify", "-q", f"{m}^2"):
        return False
    if git_ok(where, "rev-parse", "--verify", "-q", f"{m}^3"):
        return False
    if not git_ok(where, "merge-base", "--is-ancestor", f"{m}^2", LEAD_BRANCH):
        return False
    tree = git_line(where, "merge-tree", "--write-tree", f"{m}^1", f"{m}^2")
    return bool(tree) and tree == git_line(where, "rev-parse", f"{m}^{{tree}}")


def unasked_merges(where: Path, commit: Commit, checked: str | None) -> list[str]:
    """Merges not on b3, and not reachable from the checked tip when one is named."""
    known = [LEAD_BRANCH]
    if checked is not None:
        if not git_ok(where, "merge-base", "--is-ancestor", checked, commit.sha):
            return [f"{commit.branch} does not reach the checked tip {checked[:12]}"]
        known.append(checked)
    done = git(where, "rev-list", "--merges", commit.sha, "--not", *known)
    if done.returncode != 0:
        return [f"cannot list the merges in {commit.sha[:12]}"]
    return [
        f"{m[:12]} is a merge the lead did not ask for; merge b3 only when asked"
        for m in done.stdout.split()
    ]


def merge_failures(
    where: Path, commit: Commit, reviewed: str | None, checked: str | None
) -> list[str]:
    if reviewed is None:
        return unasked_merges(where, commit, checked)
    if not git_ok(where, "merge-base", "--is-ancestor", reviewed, commit.sha):
        return [f"{commit.branch} does not reach the reviewed tip {reviewed[:12]}"]
    m = commit.sha
    for _ in range(MAX_MERGES):
        if m == reviewed:
            return []
        if not clean_lead_merge(where, m):
            return [f"{m[:12]} is not a clean merge of b3 after {reviewed[:12]}"]
        m = git_line(where, "rev-parse", f"{m}^1")
    return [f"more than {MAX_MERGES} commits after the reviewed tip {reviewed[:12]}"]


def return_failures(
    where: Path, commit: Commit, reviewed: str | None, checked: str | None = None
) -> list[str]:
    """Everything wrong with a builder's return. Empty means it may be reviewed."""
    actual = git_line(
        where, "rev-parse", "--verify", "-q", f"refs/heads/{commit.branch}"
    )
    failures = []
    if actual != commit.sha:
        failures.append(
            f"{commit.branch} is at {actual[:12] or 'nothing'}, not {commit.sha[:12]}"
        )
    return (
        failures
        + check_file_failures(where, commit.sha)
        + merge_failures(where, commit, reviewed, checked)
    )


def parse_args(argv: list[str]) -> tuple[Commit, dict[str, str]] | None:
    """(commit, options) for a good argument list, else None."""
    if len(argv) < 2 or not BRANCH.fullmatch(argv[0]) or not SHA.fullmatch(argv[1]):
        return None
    rest = argv[2:]
    if argv[0] == LEAD_BRANCH:
        # b3 takes only --dispatch.
        lead = Commit(LEAD_BRANCH, argv[1], dispatch=bool(rest))
        return (lead, {}) if rest in ([], [DISPATCH]) else None
    options = dict(zip(rest[::2], rest[1::2], strict=False))
    paired = not len(rest) % 2 and len(options) == len(rest) // 2
    if not paired or not set(options) <= set(OPTIONS):
        return None
    if any(o in options and not SHA.fullmatch(options[o]) for o in SHA_OPTIONS):
        return None
    if all(o in options for o in SHA_OPTIONS):
        return None
    return Commit(argv[0], argv[1]), options


def file_log(commit: Commit) -> Callable[[str], None]:
    def log(text: str) -> None:
        stamp = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with LOG.open("a", encoding="utf-8") as out:
            out.write(f"{stamp} {commit.branch} {commit.sha[:12]} {text}\n")

    return log


def main(argv: list[str]) -> int:
    parsed = parse_args(argv)
    if parsed is None:
        usage = (
            "<b3 | op/b3-<name>> <40-hex sha> [--dispatch] [--worktree <path>]"
            " [--reviewed <sha> | --checked <sha>]"
        )
        print(f"usage: ci_wait.py {usage}", file=sys.stderr)
        only = "--dispatch is for b3 only; the other options are for op/b3- only"
        print(only, file=sys.stderr)
        return BAD_ARGS
    commit, options = parsed
    if commit.branch != LEAD_BRANCH:
        here = Path(git_line(Path.cwd(), "rev-parse", "--show-toplevel") or ".")
        where = Path(options.get("--worktree", here))
        print(f"ancestor: {'yes' if holds_lead(where, commit.sha) else 'no'}")
        reviewed, checked = options.get("--reviewed"), options.get("--checked")
        if failures := return_failures(where, commit, reviewed, checked):
            print(f"return check FAIL: {'; '.join(failures)}")
            return RETURN_FAILED
        print("return check: ok")
    code, lines = wait(run_gh, commit, file_log(commit))
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
