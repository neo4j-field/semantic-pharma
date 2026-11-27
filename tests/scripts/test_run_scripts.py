"""Behavior of the run scripts in scripts/runs/, offline, with stub commands.

Each script runs under a bare environment, with stdin from /dev/null and a
timeout, under both the macOS /bin/bash 3.2 and a newer bash when one exists.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path

import pytest

from pharma_infra.core.context import subprocess_shell

RUNS = Path(__file__).resolve().parents[2] / "scripts" / "runs"
WATCH = RUNS / "benchmark-spend-stop.sh"
TIMEOUT = "/opt/homebrew/bin/timeout"
BASHES = [b for b in ("/bin/bash", "/opt/homebrew/bin/bash") if Path(b).exists()]


@dataclass(frozen=True)
class Ran:
    """One finished script run: its exit code, output and log lines."""

    code: int
    out: str
    err: str
    log: list[str]


def _run(
    bash: str,
    args: list[str],
    env: Mapping[str, str],
    log: Path,
    *,
    cwd: Path = Path("/"),
) -> Ran:
    """Run ``args`` under ``bash`` in ``cwd``, stdin from /dev/null, 60 s timeout."""
    wrap = 'cd "$0" && exec "$@" < /dev/null'
    command = [TIMEOUT, "60", bash, "-c", wrap, str(cwd), bash, *args]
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
    """Run benchmark-spend-stop.sh over a child that writes ``lines`` to runs.jsonl.

    The child exits with ``child_rc`` once its lines are written, or, with
    ``hold``, waits for a signal and exits 130 on SIGINT. With ``ignore_int``
    it ignores SIGINT, so only the SIGTERM after the grace period stops it.
    With the setting TERM_PARENT=1 it sends SIGTERM to the watcher, as the block
    timeout does, after its lines and a short wait for the watcher's trap.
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
        body += '[ -z "${TERM_PARENT:-}" ] || { sleep 0.5; kill -TERM "$PPID"; }\n'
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
        assert (ran.code, ran.err) == (
            64,
            "usage: benchmark-spend-stop.sh -- <command> [args...]\n",
        )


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
    needs = (
        "benchmark-spend-stop.sh needs RUNS_FILE, LOG_FILE, CHILD_OUT and SPEND_CAP\n"
    )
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


def test_watch_passes_a_sigterm_on_to_the_child(watch: Watch) -> None:
    """The block timeout's SIGTERM reaches the watcher's trap, which SIGINTs."""
    ran = watch([_line("r1")], hold=True, TERM_PARENT="1")
    assert ran.code == 130
    trapped = "watch signal received by watcher; sending SIGINT to child group "
    assert any(ln.startswith(trapped) for ln in ran.log)
    assert ran.log[-1] == "watch exit rc=130 finished=1 spend=1.0 signalled=1"


@pytest.mark.parametrize(
    "bad",
    [_line("r2").replace('"r2"', "null"), _line("r2", cost_usd="0.5")],
    ids=["null-id", "string-cost"],
)
def test_watch_fails_closed_on_a_bad_record(watch: Watch, bad: str) -> None:
    """A read that fails SIGINTs the child, and the watcher waits for it.

    The held child exits 130 only on SIGINT, so the code shows it got one.
    """
    ran = watch([_line("r1"), bad], hold=True)
    assert ran.code == 130
    assert any(
        ln.startswith("watch read failed at summarize; SIGINT sent to group ")
        for ln in ran.log
    )
    assert not any("SIGTERM sent to group" in ln for ln in ran.log)
    assert ran.log[-2:] == [
        "watch read failed at final summarize",
        "watch exit rc=130 finished=unknown spend=unknown signalled=1",
    ]


def test_watch_fails_closed_on_a_spend_that_is_not_a_number(watch: Watch) -> None:
    """jq adds string costs without an error, so the watcher checks the total."""
    ran = watch([_line("r1", cost_usd="x")], hold=True, ignore_int=True)
    assert ran.code == 143
    assert any(
        ln.startswith("watch read failed at read; SIGINT sent to group ")
        for ln in ran.log
    )
    assert any("SIGTERM sent to group" in ln for ln in ran.log)
    assert ran.log[-1] == "watch exit rc=143 finished=1 spend=x signalled=1"


# A jq whose first call sends SIGTERM to the watcher and its subshell, as the
# block timeout does to the watcher's group, and dies by it mid read.
JQ_STUB = """#!/bin/bash
if [ ! -e "$JQ_MARK" ]; then
  : > "$JQ_MARK"
  p=$PPID; up=""
  while [ "$p" -gt 1 ]; do
    case "$(ps -o command= -p "$p")" in
      *timeout*) break ;;
      *benchmark-spend-stop.sh*) up="$up $p" ;;
      *) break ;;
    esac
    p="$(ps -o ppid= -p "$p" | tr -d ' ')"
  done
  kill -TERM $up
  kill -TERM $$
fi
exec /usr/bin/jq "$@"
"""


def test_watch_waits_for_the_child_after_a_signal_mid_read(
    watch: Watch, tmp_path: Path
) -> None:
    jq = tmp_path / "bin" / "jq"
    jq.parent.mkdir()
    jq.write_text(JQ_STUB)
    jq.chmod(0o755)
    ran = watch(
        [_line("r1")],
        hold=True,
        ignore_int=True,
        PATH=f"{jq.parent}:/usr/bin:/bin",
        JQ_MARK=str(tmp_path / "mark"),
    )
    assert (tmp_path / "mark").exists()
    assert ran.code == 143
    assert any(ln.startswith("watch read failed at summarize") for ln in ran.log)
    assert any("SIGTERM sent to group" in ln for ln in ran.log)
    assert ran.log[-1] == "watch exit rc=143 finished=1 spend=1.0 signalled=1"


# benchmark-phase.sh inputs and benchmark-checks.sh, run in a throwaway git repo
# holding a copy of scripts/runs and the four key and question files.

GIT_ENV = {
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.invalid",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.invalid",
}
INPUT_FILES = (
    "eval/golden/golden_answers.json",
    "eval/golden/holdout_answers.json",
    "eval/questions/questions.yaml",
    "eval/questions/holdout.yaml",
)
# The stub pharma-neo prints NHASH for every snapshot unless a knob changes it.
NHASH = "a" * 64
NREF = "sha256:" + NHASH
B1S_NREF = "sha256:1ee3af8f497081ed470b47901b3156dffe5ecd1d06467fab661db4c3815d5c9c"
MANIFEST = "c" * 64
NEW = "start a new batch after a ruling, never a second reset"
START_TAG = "b1-start-2026-11-26"
DSNAP = "sha256:" + "d" * 64
GREF = "sha256:" + "e" * 64
PROFILE = "fake-profile"
# Each phase's PLANNED, which the stub schedule prints per replicate.
PLANNED = {"P0": 9, "P1": 42, "MB1": 18, "B1": 60}
BLOCKS = {"P0": 1, "P1": 1, "MB1": 2, "B1": 3}
BATCH = {"P0": "SMOKE3", "P1": "PILOT", "MB1": "MB1", "B1": "B1"}
_certifi = find_spec("certifi")
assert _certifi is not None and _certifi.origin is not None
# The run venv's certifi bundle, which benchmark-checks.sh's CERT_SHA pins.
CERT = Path(_certifi.origin).parent / "cacert.pem"
CERT_SHA = "bb92c6ac31c92f4f553bffd6bf093db02c858c23e111b0b4df9bafa3fdbe00d1"
# A stub uv: it logs each call with the env values the phase must set, fails
# a call that holds UV_FAIL.
# genie-export writes its --out file unless GENIE_NOWRITE is set. With
# GENIE_SAY set, it prints GENIE_SAY on stdout and stderr and exits 1.
# genie-check exits 5 without its --live file, exits 1 with GENIE_DIFFERS
# set, and prints a match otherwise.
# pharma-neo reset and snapshot write their --out file and print the real
# formats, ending in "<hex>  <out>". The hex is NHASH, or NEO_BEFORE for block
# NEO_AT's before snapshot and NEO_AFTER for its after one. reset prints no
# identity line with NEO_NOID set, and exits NEO_RESET_RC after its output.
UV_STUB = """#!/bin/bash
set -euo pipefail
[ -z "${CAP_USD+x}" ] || echo "CAP_USD seen by $0" >> "$UV_CALLS"
printf '%s|%s|%s|%s|%s\\n' "$*" "${PHARMA_ENV_FILE-unset}" "${SSL_CERT_FILE-unset}" \\
  "${PHARMA_NEO4J_INSTANCE-unset}" "${NEO4J_URI-unset}" >> "$UV_CALLS"
if [ -n "${UV_FAIL:-}" ] && [[ $* == *"$UV_FAIL"* ]]; then exit 3; fi
out=""; live=""; reps=""; db=""; rdir=""; runid=""; max=""; before=no; prev=""
for a in "$@"; do
  [ "$a" != --before-report ] || before=yes
  case "$prev" in
    --results-dir) rdir="$a" ;;
    --run-id) runid="$a" ;;
    --max-calls) max="$a" ;;
    --out) out="$a" ;;
    --live) live="$a" ;;
    --replicates) reps="$a" ;;
    --expect-db-id) db="$a" ;;
  esac
  prev="$a"
done
nhash() {
  case "${out##*/}" in
    "b${NEO_AT:-0}-n-before.cypher") echo "${NEO_BEFORE:-$NHASH}" ;;
    "b${NEO_AT:-0}-n-after.cypher") echo "${NEO_AFTER:-$NHASH}" ;;
    *) echo "$NHASH" ;;
  esac
}
case "$*" in
  "run pharma-dbx genie-export "*)
    if [ -n "${GENIE_SAY:-}" ]; then
      echo "$GENIE_SAY"; echo "$GENIE_SAY" >&2; exit 1
    fi
    [ -n "${GENIE_NOWRITE:-}" ] || echo '{"space": 1}' > "$out" ;;
  "run pharma-dbx genie-check "*)
    [ -f "$live" ] || exit 5
    if [ -n "${GENIE_DIFFERS:-}" ]; then
      echo "genie content differs at 1 paths"; echo '$.config: value differs'; exit 1
    fi
    echo "genie content match" ;;
  "run pharma-neo reset "*)
    echo "// reset" > "$out"
    [ -n "${NEO_NOID:-}" ] || echo "reset: instance aura1, database id $db"
    echo "ran 12 statements"
    echo "$(nhash)  $out"
    exit "${NEO_RESET_RC:-0}" ;;
  "run pharma-neo snapshot "*) echo "// snapshot" > "$out"; echo "$(nhash)  $out" ;;
  "run pharma-score grade "*)
    g="$rdir/grades.jsonl"; [ -e "$g" ] || : > "$g"
    todo="$(jq -rs --slurpfile d "$g" '($d | map(.run_id)) as $done
      | group_by(.run_id) | map(last)
      | map(select(.infra_error == null and .stop_reason != "context_too_long"))
      | map(.run_id) | map(select(. as $i | $done | index($i) | not)) | .[]' \\
      "$rdir/runs.jsonl")"
    if [ -n "$runid" ]; then
      [ -z "${GRADE_NOROW:-}" ] || exit 0
      grep -qx -- "$runid" <<< "$todo" || exit 7
      ids="$runid"
    else
      n="$(printf '%s' "$todo" | grep -c . || true)"
      [ "$n" -le "$max" ] || exit 6
      ids="$(head -n "$((n - ${GRADE_LEAVE:-0}))" <<< "$todo")"
    fi
    for id in $ids; do printf '{"run_id": "%s", "score": 1}\\n' "$id" >> "$g"; done ;;
  "run pharma-score scores "*)
    [ -n "${SCORES_NOWRITE:-}" ] || echo "run_id,score" > "$rdir/scores.csv" ;;
  "run pharma-score holdout-audit "*)
    echo "holdout audit: 3 tests, 0 findings"
    if [ "$before" = yes ]; then
      { [ -f "$rdir/runs.jsonl" ] && [ -f "$rdir/scores.csv" ]; } || exit 2
      exit "${AUDIT_RC:-0}"
    fi
    [ -f "$rdir/report.md" ] || exit 2
    exit "${AUDIT_FINAL_RC:-0}" ;;
  "run pharma-score report "*)
    [ -n "${REPORT_NOWRITE:-}" ] || echo "# report" > "$rdir/report.md" ;;
esac
"""
# A stub run venv pharma-eval run: it logs its call like the stub uv, then
# appends SCHED_N records for --replicates K to <--results-root>/<batch>/runs.jsonl,
# with run ids <batch>_<arm>_Q<n>_r<K> and arms W, D and N in turn. Arm D and
# N records carry the --layer-snapshot values. For block EVAL_AT only (every
# block when unset), the first EVAL_LOST runs get only an infra attempt, the
# next EVAL_INFRA runs get an infra attempt first, the EVAL_CTL runs after the
# lost ones stop with context_too_long, and the stub exits EVAL_RC. Each record costs
# EVAL_COST. EVAL_MANIFEST, EVAL_MANIFEST_N (arm N only), EVAL_DLAYER and
# EVAL_NLAYER replace the JSON hash values. EVAL_NO_W makes the W slots arm D,
# EVAL_EXTRA adds one more W record, and EVAL_TRAP ignores the watcher's SIGINT.
EVAL_STUB = f"""#!/bin/bash
set -euo pipefail
[ -z "${{EVAL_TRAP:-}}" ] || trap '' INT
[ -z "${{CAP_USD+x}}" ] || echo "CAP_USD seen by $0" >> "$UV_CALLS"
printf 'pharma-eval %s|%s|%s|%s|%s\\n' "$*" "${{PHARMA_ENV_FILE-unset}}" \\
  "${{SSL_CERT_FILE-unset}}" "${{PHARMA_NEO4J_INSTANCE-unset}}" \\
  "${{NEO4J_URI-unset}}" >> "$UV_CALLS"
batch=""; reps=""; dl=null; nl=null; prev=""; root=eval/results
for a in "$@"; do
  case "$prev" in
    --batch) batch="$a" ;;
    --results-root) root="$a" ;;
    --replicates) reps="$a" ;;
    --layer-snapshot)
      case "$a" in D=*) dl="\\"${{a#D=}}\\"" ;; N=*) nl="\\"${{a#N=}}\\"" ;; esac ;;
  esac
  prev="$a"
done
infra=0; lost=0; rc=0; ctl=0
if [ -z "${{EVAL_AT:-}}" ] || [ "$EVAL_AT" = "$reps" ]; then
  infra="${{EVAL_INFRA:-0}}"; lost="${{EVAL_LOST:-0}}"; rc="${{EVAL_RC:-0}}"
  ctl="${{EVAL_CTL:-0}}"
fi
mkdir -p "$root/$batch"
f="$root/$batch/runs.jsonl"
rec='{{"run_id": "%s", "arm": "%s", "question_id": "%s", "cost_usd": %s, '
rec+='"infra_error": %s, "stop_reason": "%s", "layer_snapshot": %s, '
rec+='"manifest_hash": %s}}\\n'
cost="${{EVAL_COST:-0.25}}"; man="${{EVAL_MANIFEST:-\\"{MANIFEST}\\"}}"
i=1
while [ "$i" -le "$SCHED_N" ]; do
  case $((i % 3)) in
    1) slot=W; arm=W; l=null
      if [ -n "${{EVAL_NO_W:-}}" ]; then arm=D; l="$dl"; fi ;;
    2) slot=D; arm=D; l="${{EVAL_DLAYER:-$dl}}" ;;
    *) slot=N; arm=N; l="${{EVAL_NLAYER:-$nl}}" ;;
  esac
  m="$man"; [ "$arm" != N ] || m="${{EVAL_MANIFEST_N:-$man}}"
  sr=end_turn
  [ "$i" -le "$lost" ] || [ "$i" -gt "$((lost + ctl))" ] || sr=context_too_long
  q="Q$(((i + 2) / 3))"; id="${{batch}}_${{slot}}_${{q}}_r$reps"
  if [ "$i" -le "$((infra + lost))" ]; then
    printf "$rec" "$id" "$arm" "$q" "$cost" '"timeout"' end_turn "$l" "$m" >> "$f"
  fi
  if [ "$i" -gt "$lost" ]; then
    printf "$rec" "$id" "$arm" "$q" "$cost" null "$sr" "$l" "$m" >> "$f"
  fi
  i=$((i + 1))
done
[ -z "${{EVAL_EXTRA:-}}" ] \\
  || printf "$rec" "${{batch}}_W_Qx_extra" W Qx "$cost" null end_turn null "$man" \\
  >> "$f"
exit "$rc"
"""
# A stub run venv python: it prints PY_CERT as the certifi path.
PY_STUB = """#!/bin/bash
[ -z "${CAP_USD+x}" ] || echo "CAP_USD seen by $0" >> "$UV_CALLS"
echo "python $*" >> "$UV_CALLS"
[ -z "${PY_FAIL:-}" ] || exit 4
echo "$PY_CERT"
"""


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _snap(layer: str = DSNAP, genie: str = GREF) -> str:
    """A snapshot.json, as pharma-dbx snapshot prints it."""
    return json.dumps({"layer_snapshot": layer, "parts": {"genie_space": genie}})


def _stub(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)


def _git(repo: Path, *args: str) -> str:
    env = {"PATH": "/usr/bin:/bin", **GIT_ENV}
    done = subprocess_shell(["/usr/bin/git", "-C", str(repo), *args], env, capture=True)
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


@dataclass(frozen=True)
class Tree:
    """A committed checkout, like main, with MAIN_ENV and a uv call log outside it.

    scratch is the git-ignored runs-local/set-1 inside it. main_data is its
    git-ignored data folder, and plan_sha is that deploy plan's sha256.
    """

    root: Path
    scratch: Path
    main_env: Path
    sha: str
    calls: Path
    main_data: Path
    plan_sha: str


@pytest.fixture
def tree(tmp_path: Path) -> Tree:
    root = tmp_path.resolve() / "run"
    for name in INPUT_FILES:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(f"{name}\n")
    shutil.copytree(RUNS, root / "scripts" / "runs")
    (root / "docs" / "freeze").mkdir(parents=True)
    (root / "docs" / "freeze" / "README.md").write_text("freeze files\n")
    (root / ".gitignore").write_text(
        "eval/results/SMOKE*/\n.venv/\n/data/\n/runs-local/\n"
    )
    (root / "semantic/databricks").mkdir(parents=True)
    (root / "semantic/databricks/snapshot.json").write_text(_snap() + "\n")
    _git(root, "init", "-q", "-b", "main")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "base")
    scratch = root / "runs-local" / "set-1"
    scratch.mkdir(parents=True)
    main_env = root.parent / "main.env"
    main_env.write_text("# not a real .env\n")
    _stub(root / ".venv" / "bin" / "python", PY_STUB)
    _stub(root / ".venv" / "bin" / "pharma-eval", EVAL_STUB)
    _stub(root.parent / "bin" / "uv", UV_STUB)
    main_data = root / "data"
    compiled = main_data / "semantic/databricks"
    compiled.mkdir(parents=True)
    (compiled / "deploy_plan.json").write_text('{"plan": "fixture"}\n')
    (compiled / "snapshot.json").write_text(_snap() + "\n")
    sha = _git(root, "rev-parse", "HEAD")
    _git(root, "tag", "-a", "-m", "start", START_TAG)
    plan_sha = _sha(compiled / "deploy_plan.json")
    return Tree(
        root, scratch, main_env, sha, root.parent / "uv.calls", main_data, plan_sha
    )


def _results(tree: Tree, batch: str) -> Path:
    """The batch's results folder, under SCRATCH."""
    return tree.scratch / "results" / batch


def _freeze(tree: Tree, batch: str) -> Path:
    """The batch's freeze input file, under SCRATCH."""
    return tree.scratch / "freeze" / f"{batch}.inputs.sha256"


def _recommit(tree: Tree, message: str) -> str:
    """Commit the tracked changes, move the start tag there, and return HEAD."""
    _git(tree.root, "commit", "-q", "-am", message)
    _git(tree.root, "tag", "-f", "-a", "-m", "start", START_TAG)
    return _git(tree.root, "rev-parse", "HEAD")


Phase = Callable[..., Ran]


@pytest.fixture(params=BASHES)
def phase(request: pytest.FixtureRequest, tree: Tree) -> Phase:
    """Run the tree's benchmark-phase.sh for ``name`` with the usual settings.

    ``settings`` adds or replaces settings, and ``drop`` removes some.
    ``SCRIPT`` picks another benchmark-phase.sh, and ``CWD`` another folder to run in.
    ``LOG_AT`` reads the log from another path, for a SCRATCH the test cannot read.
    """
    bash: str = request.param

    def go(name: str, *, drop: Sequence[str] = (), **settings: str) -> Ran:
        script = settings.pop(
            "SCRIPT", str(tree.root / "scripts/runs/benchmark-phase.sh")
        )
        cwd = Path(settings.pop("CWD", str(tree.root)))
        log_at = settings.pop("LOG_AT", "")
        env = {
            "PHASE": name,
            "SCRATCH": str(tree.scratch),
            "MAIN_ENV": str(tree.main_env),
            "MAIN_DATA": str(tree.main_data),
            "DEPLOY_PLAN_SHA": tree.plan_sha,
            "DBX_PROFILE": PROFILE,
            "RUN_SHA": tree.sha,
            "GATEWAY_CHECK_USD": "0.02",
            "AURA1_DB_ID": "fake-db-id",
            "PATH": f"{tree.root.parent / 'bin'}:/usr/bin:/bin",
            "UV_CALLS": str(tree.calls),
            "PY_CERT": str(CERT),
            "SCHED_N": str(PLANNED.get(name, 1)),
            "NHASH": NHASH,
            "POLL_S": "0.05",
            "GRACE_S": "1",
            "NEO4J_URI": "bolt://shell",
            **GIT_ENV,
            **settings,
        }
        for key in drop:
            del env[key]
        log = Path(log_at or Path(env.get("SCRATCH", tree.scratch)) / name / "log.txt")
        return _run(bash, [script], env, log, cwd=cwd)

    return go


def _start(name: str, batch: str, sha: str, blocks: str, resume: str) -> str:
    reset = "no" if name == "P1" else "yes"
    return (
        f"{name} start, phase {name}, batch {batch}, RUN_SHA {sha}, "
        f"blocks {blocks}, resume {resume}, reset {reset}"
    )


def _clean(name: str, head: str, where: str, docs: int = 0) -> str:
    """The log line of a passed clean check."""
    return (
        f"{name} HEAD is {head}, {docs} docs-only commits after RUN_SHA, "
        f"and the tree is clean, {where}"
    )


def _refused(ran: Ran, message: str, log: Sequence[str] = ()) -> None:
    """A check before the start line: one stderr line, exit 1, nothing logged."""
    said = f"benchmark-phase.sh: {message}. Nothing was logged.\n"
    assert (ran.code, ran.err, ran.log) == (1, said, list(log))


def _stopped(ran: Ran, name: str, message: str) -> None:
    assert (ran.code, ran.log[-1]) == (1, f"{name} STOP {message}")


def _err(ran: Ran) -> str:
    """stderr without bash's job control race line from the watcher's set -m.

    bash on macOS can print "child setpgid (P to P): Operation not permitted"
    when its child joins the group the parent already set. The group is still
    right, so the watcher's SIGINT reaches the child.
    """
    return "".join(
        ln
        for ln in ran.err.splitlines(keepends=True)
        if not (
            "/benchmark-spend-stop.sh: child setpgid (" in ln
            and ln.endswith("): Operation not permitted\n")
        )
    )


def _passed(ran: Ran, name: str) -> None:
    """The phase passed every check, and logged its done line last."""
    assert (ran.code, _err(ran), ran.log[-1]) == (0, "", f"{name} done"), ran.log


def _go(phase: Phase, name: str, **settings: str) -> Ran:
    """Run ``name`` with the NREF that only P1 takes."""
    return phase(name, **({"NREF": NREF} if name == "P1" else {}), **settings)


def _hashes(tree: Tree) -> str:
    """The four input hashes in shasum's format, as block 1 records them."""
    return "".join(f"{_sha(tree.root / f)}  {f}\n" for f in INPUT_FILES)


def test_phase_p0_runs_the_checks_before_the_runs(phase: Phase, tree: Tree) -> None:
    ran = phase("P0")
    d = tree.scratch / "P0"
    assert (ran.code, _err(ran)) == (0, "")
    assert ran.log == [
        _start("P0", "SMOKE3", tree.sha, "1 to 1", "no"),
        "P0 cap_usd=6 source=default start_block=1",
        _clean("P0", tree.sha, "script start"),
        "P0 uv sync locked",
        f"P0 cert bundle {CERT}, sha256 {CERT_SHA}",
        f"P0 commit {tree.sha}",
        "P0 input hashes recorded",
        f"P0 arm D hash {DSNAP}",
        f"P0 data is MAIN_DATA, deploy plan sha256 {tree.plan_sha}, "
        "linked snapshot matches arm D hash",
        "P0 live Genie content matches the linked compile",
        "P0 gateway-check ok",
        "P0 block 1 of 1 starts",
        "P0 reset: instance aura1, database id fake-db-id",
        f"P0 block 1 arm N hash {NREF}, reference {NREF}, equals B1S reference: no",
        "P0 neo check ok, block 1",
        "P0 block 1 spend so far 0, watcher cap 6.0000",
        "P0 block 1 run exit 0",
        "P0 block 1 after hash matches",
        "P0 block 1 infra attempts 0 of 9 runs",
        "P0 block 1 finished 9 runs",
        "P0 block 1 runs to grade 9",
        "P0 block 1 graded 9 runs, none left",
        "P0 block 1 audit",
        "P0 block 1 scores",
        "P0 block 1 hashes match",
        "P0 block 1 spend 2.25, context_too_long runs 0",
        "P0 block 1 go rules pass",
        "P0 report",
        "P0 done",
    ]
    assert (d / "commit.txt").read_text() == f"{tree.sha}\n"
    assert (d / "inputs.sha256").read_text() == _hashes(tree)
    assert not (tree.scratch / "freeze").exists()
    assert not list((tree.root / "docs/freeze").glob("*.inputs.sha256"))
    # The results go under SCRATCH, never under eval/results.
    assert (_results(tree, "SMOKE3") / "report.md").is_file()
    assert not (tree.root / "eval/results").exists()
    assert (d / "b1-n-before.cypher").read_text() == "// reset\n"
    assert (d / "b1-n-after.cypher").read_text() == "// snapshot\n"
    # A single block writes no reference or done marker for a resume.
    assert not list(d.glob("nref.sha256")) + list(d.glob("block-*.done"))


@pytest.mark.parametrize(
    "missing",
    [
        "SCRATCH",
        "PHASE",
        "MAIN_ENV",
        "MAIN_DATA",
        "DEPLOY_PLAN_SHA",
        "DBX_PROFILE",
        "RUN_SHA",
        "GATEWAY_CHECK_USD",
    ],
)
def test_phase_needs_each_setting(phase: Phase, tree: Tree, missing: str) -> None:
    ran = phase("P0", drop=[missing])
    assert ran.code == 1
    assert missing in ran.err
    assert list(tree.scratch.iterdir()) == []


def test_phase_refuses_a_bad_place_or_a_fixed_setting(phase: Phase, tree: Tree) -> None:
    inside = tree.root / "s"
    root = "run scripts/runs/benchmark-phase.sh from the checkout root"
    tracked = "SCRATCH is inside the checkout and not git-ignored"
    cases = [
        ("unknown phase PILOT2", phase("PILOT2")),
        (tracked, phase("P0", SCRATCH=str(inside))),
        (tracked, phase("P0", SCRATCH=str(tree.root))),
        (tracked, phase("P0", SCRATCH=str(tree.root / "docs/runs-local"))),
        (root, phase("P0", SCRIPT=str(RUNS / "benchmark-phase.sh"))),
        (root, phase("P0", CWD=str(tree.root / "scripts"))),
        (
            "CERT is not an input, the script takes it from the run venv",
            phase("P0", CERT="/c/cacert.pem"),
        ),
        (
            "WATCHER is not an input, the script uses "
            "scripts/runs/benchmark-spend-stop.sh",
            phase(
                "P0", WATCHER=str(tree.root / "scripts/runs/benchmark-spend-stop.sh")
            ),
        ),
    ]
    for message, ran in cases:
        _refused(ran, message)
    assert list(tree.scratch.iterdir()) == []
    assert list(inside.iterdir()) == []
    assert list((tree.root / "docs/runs-local").iterdir()) == []


@pytest.mark.parametrize("where", ["outside", "ignored"])
def test_phase_takes_a_scratch_outside_or_git_ignored(
    phase: Phase, tree: Tree, where: str
) -> None:
    base = tree.root.parent if where == "outside" else tree.root / "eval/results"
    scratch = base / "SMOKE-scratch"
    _passed(phase("P0", SCRATCH=str(scratch)), "P0")
    assert (scratch / "results/SMOKE3/report.md").is_file()


def test_phase_refuses_a_watcher_it_cannot_run(phase: Phase, tree: Tree) -> None:
    watcher = tree.root / "scripts/runs/benchmark-spend-stop.sh"
    watcher.chmod(0o644)
    _git(tree.root, "commit", "-q", "-am", "watcher not executable")
    sha = _git(tree.root, "rev-parse", "HEAD")
    _refused(phase("P0", RUN_SHA=sha), f"no watcher at {watcher}")


@pytest.mark.parametrize(
    "change",
    [
        "benchmark-checks.sh",
        "benchmark-spend-stop.sh",
        "benchmark-phase.sh mode",
        "new file",
        "benchmark-checks.sh staged",
    ],
)
def test_phase_refuses_a_changed_script_before_it_sources_lib(
    phase: Phase, tree: Tree, change: str
) -> None:
    runs = tree.root / "scripts/runs"
    name = change.split(maxsplit=1)[0]
    if change == "benchmark-phase.sh mode":
        # The tests run benchmark-phase.sh through bash, so it still runs at mode 644.
        (runs / name).chmod(0o644)
    elif change == "new file":
        (runs / "extra.sh").write_text("echo extra\n")
    else:
        # A changed benchmark-checks.sh would log here, so a pass shows it never ran.
        with (runs / name).open("a") as script:
            script.write(f'echo changed >> "{tree.scratch}/ran"\n')
    if change.endswith("staged"):
        _git(tree.root, "add", "scripts/runs")
    _refused(phase("P0"), "scripts/runs is not clean at RUN_SHA")
    assert list(tree.scratch.iterdir()) == []


def _gated(ran: Ran, tree: Tree, message: str) -> None:
    """The start tag gate refused: one stderr line, exit 2, and no later step ran."""
    said = f"benchmark-phase.sh: {message}. Nothing was logged.\n"
    assert (ran.code, ran.err, ran.log) == (2, said, [])
    assert list(tree.scratch.iterdir()) == []
    assert not tree.calls.exists()


@pytest.mark.parametrize("change", ["no tag", "a branch only", "tag on another commit"])
def test_phase_start_tag_gate_refuses(phase: Phase, tree: Tree, change: str) -> None:
    sha = tree.sha
    message = f"no tag {START_TAG}"
    if change != "tag on another commit":
        _git(tree.root, "tag", "-d", START_TAG)
    if change == "a branch only":
        _git(tree.root, "branch", START_TAG)
    if change == "tag on another commit":
        (tree.root / "docs/freeze/README.md").write_text("later\n")
        _git(tree.root, "commit", "-q", "-am", "after the tag")
        sha = _git(tree.root, "rev-parse", "HEAD")
        message = f"tag {START_TAG} is not RUN_SHA"
    _gated(phase("P0", RUN_SHA=sha), tree, message)


def test_phase_start_tag_gate_needs_lib_to_set_the_tag(
    phase: Phase, tree: Tree
) -> None:
    lib = tree.root / "scripts/runs/benchmark-checks.sh"
    lib.write_text(lib.read_text().replace(f"START_TAG={START_TAG}\n", ""))
    _git(tree.root, "commit", "-q", "-am", "benchmark-checks.sh without START_TAG")
    sha = _git(tree.root, "rev-parse", "HEAD")
    _git(tree.root, "tag", "-f", "-a", "-m", "start", START_TAG)
    _gated(phase("P0", RUN_SHA=sha), tree, "benchmark-checks.sh sets no START_TAG")


@pytest.mark.parametrize("kind", ["annotated", "lightweight"])
def test_phase_start_tag_gate_passes_on_the_tag_commit(
    phase: Phase, tree: Tree, kind: str
) -> None:
    if kind == "lightweight":
        _git(tree.root, "tag", "-f", START_TAG)
    _passed(phase("P0"), "P0")


def test_phase_makes_a_missing_scratch_folder(phase: Phase, tree: Tree) -> None:
    scratch = tree.scratch / "new" / "deeper"
    ran = phase("P0", SCRATCH=str(scratch))
    _passed(ran, "P0")
    assert (scratch / "P0" / "log.txt").is_file()


@pytest.mark.parametrize(
    ("name", "settings", "message"),
    [
        ("P0", {"RUN_SHA": "abc1234"}, "RUN_SHA is not 40 lowercase hex"),
        ("P0", {"RUN_SHA": "A" * 40}, "RUN_SHA is not 40 lowercase hex"),
        ("P0", {"RUN_SHA": "0" * 40},
         f"HEAD is not RUN_SHA {'0' * 40} or a docs-only commit after it"),
        ("P0", {"GATEWAY_CHECK_USD": "1e9"},
         "GATEWAY_CHECK_USD is not a dollar amount"),
        ("P0", {"GATEWAY_CHECK_USD": "0.02 "},
         "GATEWAY_CHECK_USD is not a dollar amount"),
        ("P0", {"NREF": NREF}, "P0 takes no NREF"),
        ("B1", {"NREF": ""}, "B1 takes no NREF"),
        ("P1", {}, "P1 needs NREF"),
        ("P1", {"NREF": "sha256:" + "A" * 64},
         "P1 NREF is not sha256: and 64 lowercase hex"),
        ("P1", {"NREF": "a" * 64}, "P1 NREF is not sha256: and 64 lowercase hex"),
        ("P1", {"NREF": NREF[:-1]}, "P1 NREF is not sha256: and 64 lowercase hex"),
        ("P0", {"START_BLOCK": "1"}, "P0 takes no START_BLOCK"),
        ("P1", {"NREF": NREF, "START_BLOCK": "1"}, "P1 takes no START_BLOCK"),
        ("MB1", {"START_BLOCK": "0"}, "START_BLOCK is not 1 to 2"),
        ("MB1", {"START_BLOCK": "3"}, "START_BLOCK is not 1 to 2"),
        ("B1", {"START_BLOCK": "01"}, "START_BLOCK is not 1 to 3"),
        ("B1", {"START_BLOCK": "4"}, "START_BLOCK is not 1 to 3"),
        ("P0", {"AURA1_DB_ID": ""}, "AURA1_DB_ID is not set, and the reset needs it"),
        ("MB1", {"AURA1_DB_ID": ""}, "AURA1_DB_ID is not set, and the reset needs it"),
        ("B1", {"MAIN_ENV": "/nowhere/.env"}, "no MAIN_ENV file"),
    ],
)  # fmt: skip
def test_phase_refuses_a_bad_setting(
    phase: Phase, tree: Tree, name: str, settings: dict[str, str], message: str
) -> None:
    _refused(phase(name, **settings), message)
    assert not (tree.scratch / name).exists()


def test_phase_needs_the_aura_id_only_for_a_fresh_reset(
    phase: Phase, tree: Tree
) -> None:
    gone = "AURA1_DB_ID is not set, and the reset needs it"
    _refused(phase("B1", drop=["AURA1_DB_ID"]), gone)
    ran = phase("P1", NREF=NREF, drop=["AURA1_DB_ID"])
    _passed(ran, "P1")
    _resume(tree, NREF, [1])
    ran = phase("B1", START_BLOCK="2", drop=["AURA1_DB_ID"])
    _passed(ran, "B1")


def test_phase_rerun_after_a_refusal_is_a_fresh_start(phase: Phase, tree: Tree) -> None:
    _refused(phase("MB1", GATEWAY_CHECK_USD="O.02"),
             "GATEWAY_CHECK_USD is not a dollar amount")  # fmt: skip
    ran = phase("MB1")
    assert ran.code == 0, ran.err
    assert ran.log[0] == _start("MB1", "MB1", tree.sha, "1 to 2", "no")


@pytest.mark.parametrize(
    ("name", "path", "clean"),
    [
        ("P0", "docs/freeze/PILOT.md", True),
        ("P1", "docs/runs/notes.md", True),
        ("MB1", ".claude/settings.json", True),
        ("B1", "runs-local/set-0/MB1/log.txt", True),
        ("P0", "eval/results/SMOKE2/runs.jsonl", True),
        ("MB1", "eval/results/B1/runs.jsonl", False),
        ("B1", "eval/golden/extra.json", False),
        ("B1", ".claude/other.json", False),
        ("P1", "sub/docs/x.md", False),
    ],
)
def test_phase_ignores_only_docs_and_the_claude_settings(
    phase: Phase, tree: Tree, name: str, path: str, clean: bool
) -> None:
    (tree.root / path).parent.mkdir(parents=True, exist_ok=True)
    (tree.root / path).write_text("x\n")
    ran = phase(name, NREF=NREF) if name == "P1" else phase(name)
    if clean:
        _passed(ran, name)
    else:
        _stopped(ran, name, "tree is not clean, script start")


@pytest.mark.parametrize("path", [INPUT_FILES[0], "docs/freeze/README.md"])
def test_phase_logs_a_stop_on_a_changed_tracked_file(
    phase: Phase, tree: Tree, path: str
) -> None:
    (tree.root / path).write_text("changed\n")
    ran = phase("P0")
    assert ran.log[0] == _start("P0", "SMOKE3", tree.sha, "1 to 1", "no")
    if path.startswith("docs/"):
        _passed(ran, "P0")
    else:
        _stopped(ran, "P0", "tree is not clean, script start")


def _after_tag(tree: Tree, path: str) -> str:
    """Commit a change to ``path`` after the start tag and return the new HEAD."""
    (tree.root / path).parent.mkdir(parents=True, exist_ok=True)
    (tree.root / path).write_text("after the tag\n")
    _git(tree.root, "add", path)
    _git(tree.root, "commit", "-q", "-m", f"change {path}")
    return _git(tree.root, "rev-parse", "HEAD")


def test_phase_runs_on_docs_only_commits_after_run_sha(
    phase: Phase, tree: Tree
) -> None:
    _after_tag(tree, "docs/runs/run-log.md")
    head = _after_tag(tree, "docs/freeze/README.md")
    ran = phase("P0")
    _passed(ran, "P0")
    assert ran.log[2] == _clean("P0", head, "script start", docs=2)
    # commit.txt holds HEAD, so the docs-only commits are on record.
    assert (tree.scratch / "P0/commit.txt").read_text() == f"{head}\n"


@pytest.mark.parametrize("path", ["eval/golden/extra.json", "docs.txt", "x/docs/a.md"])
def test_phase_refuses_a_code_commit_after_run_sha(
    phase: Phase, tree: Tree, path: str
) -> None:
    _after_tag(tree, "docs/runs/run-log.md")
    _after_tag(tree, path)
    message = f"HEAD is not RUN_SHA {tree.sha} or a docs-only commit after it"
    _refused(phase("P0"), message)
    assert list(tree.scratch.iterdir()) == []


def test_phase_refuses_a_missing_key_file(phase: Phase, tree: Tree) -> None:
    (tree.root / INPUT_FILES[3]).unlink()
    _refused(phase("P0"), f"no file {INPUT_FILES[3]}")


@pytest.mark.parametrize(
    ("left", "message"),
    [
        ("MB1/log.txt", "log exists, a fresh start needs a new SCRATCH or START_BLOCK"),
        ("results/MB1/x", "batch dir {s}/results/MB1 exists"),
        ("MB1/nref.sha256", "{d}/nref.sha256 exists from an earlier start"),
        ("freeze/MB1.inputs.sha256",
         "{s}/freeze/MB1.inputs.sha256 exists from an earlier start"),
        ("MB1/freeze-in.sha256", "{d}/freeze-in.sha256 exists from an earlier start"),
        ("MB1/block-2.done", "{d}/block-2.done exists from an earlier start"),
        ("MB1/cap.txt", "{d}/cap.txt exists from an earlier start"),
    ],
)  # fmt: skip
def test_phase_fresh_start_refuses_anything_left(
    phase: Phase, tree: Tree, left: str, message: str
) -> None:
    path = tree.scratch / left
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("2026-11-25T00:00:00Z MB1 left\n")
    d = tree.scratch / "MB1"
    kept = ["MB1 left"] if left == "MB1/log.txt" else []
    _refused(phase("MB1"), message.format(d=d, s=tree.scratch), kept)


def _ids(name: str, k: int) -> list[str]:
    """Block ``k``'s run ids, in the order the stub run writes them."""
    slots = {1: "W", 2: "D", 0: "N"}
    return [
        f"{BATCH[name]}_{slots[i % 3]}_Q{(i + 2) // 3}_r{k}"
        for i in range(1, PLANNED[name] + 1)
    ]


def _first(name: str, k: int) -> str:
    """The first run id to grade in block ``k``: group_by sorts the ids as text."""
    return min(i for i in _ids(name, k) if "_D_" in i)


def _done_block(tree: Tree, k: int) -> None:
    """Leave B1 block ``k``'s finished runs and grades, as the stubs write them."""
    r = _results(tree, "B1")
    r.mkdir(parents=True, exist_ok=True)
    layers = {"W": None, "D": DSNAP, "N": NREF}
    with (r / "runs.jsonl").open("a") as runs, (r / "grades.jsonl").open("a") as grades:
        for run_id in _ids("B1", k):
            arm = run_id.split("_")[1]
            record = {
                "run_id": run_id, "arm": arm, "question_id": run_id.split("_")[2],
                "cost_usd": 0.25, "infra_error": None, "stop_reason": "end_turn",
                "layer_snapshot": layers[arm], "manifest_hash": MANIFEST,
            }  # fmt: skip
            runs.write(json.dumps(record) + "\n")
            grades.write(json.dumps({"run_id": run_id, "score": 1}) + "\n")


def _resume(tree: Tree, nref: str | None, done: Sequence[int]) -> None:
    """Leave what B1's done blocks leave: nref, freeze files, markers, runs, grades."""
    d = tree.scratch / "B1"
    d.mkdir()
    freeze = _freeze(tree, "B1")
    freeze.parent.mkdir(exist_ok=True)
    freeze.write_text(_hashes(tree))
    (d / "freeze-in.sha256").write_text(f"{_sha(freeze)}\n")
    if nref is not None:
        (d / "nref.sha256").write_text(f"{nref}\n")
    for k in done:
        (d / f"block-{k}.done").touch()
        _done_block(tree, k)


@pytest.mark.parametrize("start", ["1", "3"])
def test_phase_resume_reads_its_reference(phase: Phase, tree: Tree, start: str) -> None:
    _resume(tree, NREF, range(1, int(start)))
    ran = phase("B1", START_BLOCK=start)
    assert ran.code == 0, ran.err
    assert ran.log[0] == _start("B1", "B1", tree.sha, f"{start} to 3", "yes")
    _passed(ran, "B1")


@pytest.mark.parametrize(
    ("nref", "done", "message"),
    [
        (None, [1, 2], f"no {{d}}/nref.sha256, so no resume, {NEW}"),
        ("", [1, 2], f"no {{d}}/nref.sha256, so no resume, {NEW}"),
        ("a" * 64, [1, 2], f"nref file is not sha256: and 64 lowercase hex, {NEW}"),
        (NREF[:-1], [1, 2], f"nref file is not sha256: and 64 lowercase hex, {NEW}"),
        (NREF + " extra", [1, 2],
         f"nref file is not sha256: and 64 lowercase hex, {NEW}"),
        (NREF, [1], "no done marker for block 2"),
        (NREF, [1, 2, 3], "block 3 is already done"),
    ],
)  # fmt: skip
def test_phase_resume_refuses_without_its_evidence(
    phase: Phase, tree: Tree, nref: str | None, done: list[int], message: str
) -> None:
    _resume(tree, nref, done)
    if nref == "":
        (tree.scratch / "B1" / "nref.sha256").write_text("")
    d = tree.scratch / "B1"
    _refused(phase("B1", START_BLOCK="3"), message.format(d=d))


def test_phase_refuses_when_git_status_fails(phase: Phase, tree: Tree) -> None:
    (tree.root / ".git" / "index").write_bytes(b"not an index")
    ran = phase("P0")
    said = (
        "benchmark-phase.sh: git status failed on scripts/runs. Nothing was logged.\n"
    )
    # git prints its own error line first.
    assert (ran.code, ran.err.endswith(said), ran.log) == (1, True, [])
    assert list(tree.scratch.iterdir()) == []


@pytest.mark.parametrize("bash", BASHES)
@pytest.mark.parametrize("moved", ["", "docs", "code", "other line"])
def test_clean_checks_head_each_time(tree: Tree, bash: str, moved: str) -> None:
    """clean runs again later in a phase, so it checks HEAD itself."""
    log = tree.scratch / "log.txt"
    sha = "0" * 40 if moved == "other line" else tree.sha
    head = tree.sha
    if moved == "docs":
        head = _after_tag(tree, "docs/runs/run-log.md")
    elif moved == "code":
        head = _after_tag(tree, "eval/golden/extra.json")
    body = (
        "set -euo pipefail; source scripts/runs/benchmark-checks.sh; "
        f'PHASE=B1 LOG="{log}" RUN_SHA={sha}; clean t'
    )
    ran = _run(bash, ["-c", body], GIT_ENV, log, cwd=tree.root)
    if moved == "other line":
        _stopped(ran, "B1", f"HEAD is not {sha} or a docs-only commit after it, t")
    elif moved == "code":
        _stopped(ran, "B1", f"commits after {sha} change files outside docs/, t")
    else:
        docs = 1 if moved == "docs" else 0
        assert (ran.code, ran.log) == (0, [_clean("B1", head, "t", docs)])


SEL = {
    "MB1": "--ids Q1 Q8 Q11 Q14 H5 H6 --holdout-questions eval/questions/holdout.yaml",
    "B1": "--holdout-questions eval/questions/holdout.yaml",
}
RUN_ARGS = {
    "P0": "--batch SMOKE3 --arms W D N --ids Q1 Q7 Q8",
    "P1": "--batch PILOT --arms W D N",
    "MB1": f"--batch MB1 --arms W D N {SEL['MB1']}",
    "B1": f"--batch B1 --arms W D N {SEL['B1']}",
}
SEED = {"P0": 7, "P1": 1, "MB1": 7, "B1": 7}


def _block_calls(tree: Tree, name: str, k: int, run: str) -> list[str]:
    """The uv and pharma-eval calls of block ``k``, as the stubs log them."""
    d = tree.scratch / name
    before = f"pharma-neo snapshot --out {d}/b{k}-n-before.cypher|{run}"
    if k == 1 and name != "P1":
        # Only the reset gets the selector. pharma-eval refuses any set value.
        before = (
            f"pharma-neo reset --expect-db-id fake-db-id --out {d}/b1-n-before.cypher"
            f"|{tree.main_env}|{CERT}|scored|unset"
        )
    layers = f"--layer-snapshot D={DSNAP} --layer-snapshot N={NREF}"
    return [
        f"run {before}",
        # A fresh start checks the graph in block 1 only.
        *([f"run pharma-neo check|{run}"] if k == 1 else []),
        f"pharma-eval run {RUN_ARGS[name]} --replicates {k} --seed {SEED[name]} "
        f"{layers} --results-root {tree.scratch}/results|{run}",
        f"run pharma-neo snapshot --out {d}/b{k}-n-after.cypher|{run}",
    ]


@pytest.mark.parametrize("name", ["P0", "P1", "MB1", "B1"])
def test_phase_runs_each_tool_with_its_env(phase: Phase, tree: Tree, name: str) -> None:
    _passed(_go(phase, name), name)
    run = f"{tree.main_env}|{CERT}|unset|unset"
    live = tree.scratch / name / "genie-live.json"
    assert tree.calls.read_text().splitlines() == [
        "sync --locked|unset|unset|unset|bolt://shell",
        "python -I -c import certifi; print(certifi.where())",
        f"run pharma-dbx genie-export --profile {PROFILE} --out {live}|{run}",
        "run pharma-dbx genie-check --dir data/semantic/databricks "
        f"--live {live}|{run}",
        f"run pharma-eval gateway-check|{run}",
        *[
            c
            for k in range(1, BLOCKS[name] + 1)
            for c in [
                *_block_calls(tree, name, k, run),
                *_block_grade_calls(tree, name, k, run, PLANNED[name]),
            ]
        ],
        *_report_calls(tree, name, run),
    ]


@pytest.mark.parametrize(
    ("name", "fail", "message"),
    [
        ("P0", "sync --locked", "uv sync --locked exit 3"),
        ("P0", "genie-export", "genie export exit 3"),
        ("P1", "genie-check", "live Genie space is not RUN_SHA's, genie-check exit 3"),
        ("P0", "gateway-check", "gateway-check exit 3"),
    ],
)
def test_phase_stops_when_a_tool_fails(
    phase: Phase, name: str, fail: str, message: str
) -> None:
    _stopped(_go(phase, name, UV_FAIL=fail), name, message)


@pytest.mark.parametrize(
    ("settings", "message"),
    [
        ({"PY_FAIL": "1"}, "certifi path"),
        ({"PY_CERT": "/nowhere/cacert.pem"}, "no cert bundle at /nowhere/cacert.pem"),
        ({"PY_CERT": str(RUNS / "benchmark-checks.sh")}, "cert bundle hash"),
    ],
)
def test_phase_stops_on_a_bad_cert_bundle(
    phase: Phase, tree: Tree, settings: dict[str, str], message: str
) -> None:
    _stopped(phase("P0", **settings), "P0", message)
    # No uv run has the bad bundle.
    assert tree.calls.read_text().splitlines()[-1].startswith("python ")


def test_phase_mb1_writes_its_block_1_freeze_file(phase: Phase, tree: Tree) -> None:
    ran = phase("MB1")
    _passed(ran, "MB1")
    freeze = _freeze(tree, "MB1")
    assert freeze.read_text() == _hashes(tree)
    assert not list((tree.root / "docs/freeze").glob("*.inputs.sha256"))
    h = _sha(freeze)
    assert (tree.scratch / "MB1/freeze-in.sha256").read_text() == f"{h}\n"
    assert f"MB1 freeze input hashes written, freeze file sha256 {h}" in ran.log


@pytest.mark.parametrize("change", ["", "reference", "no freeze file", "freeze file"])
def test_phase_resume_checks_the_block_1_freeze_file(
    phase: Phase, tree: Tree, change: str
) -> None:
    _resume(tree, NREF, [1, 2])
    freeze = _freeze(tree, "B1")
    ref = tree.scratch / "B1/freeze-in.sha256"
    h = _sha(freeze)
    at = "resume at block 3"
    if change == "reference":
        ref.write_text("0" * 64 + "\n")
    elif change == "no freeze file":
        freeze.unlink()
    elif change == "freeze file":
        # A freeze file and reference that agree, but not with the key files.
        first = _sha(tree.root / INPUT_FILES[0])
        freeze.write_text(_hashes(tree).replace(first, "0" * 64))
        ref.write_text(f"{_sha(freeze)}\n")
    ran = phase("B1", START_BLOCK="3")
    messages = {
        "reference": f"freeze file hash {h} is not the block 1 reference, {at}",
        "no freeze file": f"no freeze input hashes, {at}",
        "freeze file": f"key or question file changed since block 1, {at}",
    }
    if change:
        _stopped(ran, "B1", messages[change])
    else:
        _passed(ran, "B1")
        assert f"B1 inputs match block 1, {at}, freeze file sha256 {h}" in ran.log
        assert not [ln for ln in ran.log if "freeze input hashes written" in ln]


@pytest.mark.parametrize(
    ("path", "clean"),
    [("data/extra.txt", True), ("data2", False), ("data.txt", False),
     ("sub/data", False), ("stray.txt", False)],
)  # fmt: skip
def test_phase_ignores_only_the_top_level_data_folder(
    phase: Phase, tree: Tree, path: str, clean: bool
) -> None:
    """The checkout's .gitignore names /data/, so only that folder is ignored."""
    where = tree.root / path
    where.parent.mkdir(parents=True, exist_ok=True)
    if path.endswith(".txt"):
        where.write_text("x\n")
    else:
        where.symlink_to(tree.main_data)
    ran = phase("P0")
    if clean:
        _passed(ran, "P0")
    else:
        _stopped(ran, "P0", "tree is not clean, script start")


def test_phase_refuses_a_scratch_it_cannot_enter(phase: Phase, tree: Tree) -> None:
    tree.scratch.chmod(0o600)
    try:
        ran = phase("P0", LOG_AT=str(tree.root.parent / "no-log.txt"))
    finally:
        tree.scratch.chmod(0o700)
    said = "benchmark-phase.sh: SCRATCH unreadable. Nothing was logged.\n"
    # bash prints its own cd error line first.
    assert (ran.code, ran.err.endswith(said), ran.log) == (1, True, [])
    assert list(tree.scratch.iterdir()) == []


def _lib(bash: str, script: str, env: Mapping[str, str], cwd: Path) -> Ran:
    """Source benchmark-checks.sh in ``bash``, run ``script``, log to cwd/log.txt."""
    body = f'set -euo pipefail; source "{RUNS / "benchmark-checks.sh"}"; {script}'
    log = cwd / "log.txt"
    return _run(bash, ["-c", body], {"LOG": str(log), **env}, log, cwd=cwd)


@pytest.mark.parametrize("bash", BASHES)
@pytest.mark.parametrize(
    ("change", "message"),
    [
        ("", ""),
        ("input", "key or question file changed since block 1, t"),
        ("reference", "freeze file hash {h} is not the block 1 reference, t"),
        ("no freeze file", "no freeze input hashes, t"),
        ("empty reference", "no freeze reference hash, t"),
    ],
)
def test_in_check_compares_with_block_1(
    tmp_path: Path, bash: str, change: str, message: str
) -> None:
    key = tmp_path / "key.json"
    key.write_text("key\n")
    freeze, ref = tmp_path / "in.sha256", tmp_path / "ref"
    freeze.write_text(f"{_sha(key)}  key.json\n")
    h = _sha(freeze)
    ref.write_text(f"{h}\n")
    if change == "input":
        key.write_text("other\n")
    elif change == "reference":
        ref.write_text("0" * 64 + "\n")
    elif change == "no freeze file":
        freeze.unlink()
    elif change == "empty reference":
        ref.write_text("")
    env = {"PHASE": "MB1", "FREEZE_IN": str(freeze), "FREEZE_REF": str(ref)}
    ran = _lib(bash, "in_check t", env, tmp_path)
    if change:
        _stopped(ran, "MB1", message.format(h=h))
    else:
        assert ran.code == 0, ran.err
        assert ran.log[-1] == f"MB1 inputs match block 1, t, freeze file sha256 {h}"


@pytest.mark.parametrize("bash", BASHES)
def test_env_prefix_drops_shell_neo4j_values(tmp_path: Path, bash: str) -> None:
    script = (
        "MAIN_ENV=/m/.env; DBX_PROFILE=run-profile; env_prefix /c/cacert.pem; "
        '"${E[@]}" /usr/bin/env'
    )
    shell = {
        "NEO4J_URI": "bolt://elsewhere",
        "NEO4J_USERNAME": "u",
        "NEO4J_PASSWORD": "p",
        "NEO4J_DATABASE": "d",
        "DATABRICKS_CONFIG_PROFILE": "shell-profile",
        "PHARMA_NEO4J_INSTANCE": "dev",
        "KEEP": "1",
    }
    ran = _lib(bash, script, shell, tmp_path)
    lines = set(ran.out.splitlines())
    assert ran.code == 0, ran.err
    assert {
        "PHARMA_ENV_FILE=/m/.env",
        "SSL_CERT_FILE=/c/cacert.pem",
        "KEEP=1",
    } <= lines
    assert not [ln for ln in lines if ln.startswith("NEO4J_")]
    # pharma-eval refuses any set selector, so E drops the shell's value. Only
    # the reset call adds PHARMA_NEO4J_INSTANCE=scored.
    assert not [ln for ln in lines if ln.startswith("PHARMA_NEO4J_INSTANCE=")]
    # Every uv run uses DBX_PROFILE, the redeploy's profile, so a stale .env or
    # shell profile never reaches the gateway or the grader.
    profiles = [ln for ln in lines if ln.startswith("DATABRICKS_CONFIG_PROFILE=")]
    assert profiles == ["DATABRICKS_CONFIG_PROFILE=run-profile"]


# Rev 22's data link, plan pin and live Genie check.


def _no_calls(ran: Ran, tree: Tree, message: str) -> None:
    """A link or pin check refused before benchmark-checks.sh.

    Nothing is logged and no tool ran.
    """
    _refused(ran, message)
    assert list(tree.scratch.iterdir()) == []
    assert not tree.calls.exists()


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ("relative", "MAIN_DATA is not an absolute path"),
        ("no data", "no data folder"),
        ("a link", "data is a link, phases run from the main checkout"),
        ("other path", "data is not MAIN_DATA"),
        ("trailing slash", "data is not MAIN_DATA"),
    ],
)
def test_phase_refuses_a_bad_data_folder(
    phase: Phase, tree: Tree, change: str, message: str
) -> None:
    data = tree.root / "data"
    settings: dict[str, str] = {}
    if change == "relative":
        settings["MAIN_DATA"] = "data"
    elif change in {"no data", "a link"}:
        other = tree.root.parent / "other-data"
        shutil.move(data, other)
        if change == "a link":
            data.symlink_to(other)
            settings["MAIN_DATA"] = str(other)
    elif change == "other path":
        settings["MAIN_DATA"] = str(tree.root.parent / "other-data")
    elif change == "trailing slash":
        settings["MAIN_DATA"] = f"{tree.main_data}/"
    _no_calls(phase("P0", **settings), tree, message)


def test_phase_stops_when_the_linked_plan_is_missing(phase: Phase, tree: Tree) -> None:
    # The plan pin stops on a missing plan, so no separate check runs first.
    (tree.main_data / "semantic/databricks/deploy_plan.json").unlink()
    _stopped(phase("P0"), "P0", "linked plan hash")
    assert "genie-export" not in tree.calls.read_text()


@pytest.mark.parametrize("bad", ["A" * 64, "0" * 63, "0" * 65, "sha256:" + "0" * 64])
def test_phase_refuses_a_bad_plan_pin(phase: Phase, tree: Tree, bad: str) -> None:
    message = "DEPLOY_PLAN_SHA is not 64 lowercase hex"
    _no_calls(phase("P0", DEPLOY_PLAN_SHA=bad), tree, message)


def _no_live_call(tree: Tree) -> None:
    """No Genie export and no paid call ran."""
    calls = tree.calls.read_text()
    assert ("genie-export" in calls, "gateway-check" in calls) == (False, False)


@pytest.mark.parametrize(
    ("snapshot", "message"),
    [
        ({"parts": {"genie_space": GREF}}, "arm D hash"),
        ({"layer_snapshot": "sha256:" + "D" * 64, "parts": {}}, "arm D hash shape"),
        ({"layer_snapshot": DSNAP[:-1], "parts": {}}, "arm D hash shape"),
    ],
)
def test_phase_stops_on_a_bad_committed_snapshot(
    phase: Phase, tree: Tree, snapshot: dict[str, object], message: str
) -> None:
    text = json.dumps(snapshot) + "\n"
    (tree.root / "semantic/databricks/snapshot.json").write_text(text)
    # The linked compile matches the committed one, so only the shape can stop.
    layer = str(snapshot.get("layer_snapshot", DSNAP))
    (tree.main_data / "semantic/databricks/snapshot.json").write_text(
        _snap(layer) + "\n"
    )
    sha = _recommit(tree, "another snapshot")
    _stopped(phase("P0", RUN_SHA=sha), "P0", message)
    _no_live_call(tree)


OTHER = "sha256:" + "f" * 64


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ("pin", "linked deploy plan sha256 {plan} is not DEPLOY_PLAN_SHA"),
        ("layer", f"linked snapshot {OTHER} is not arm D hash {DSNAP}"),
        ("no layer", "linked snapshot"),
    ],
)
def test_phase_stops_unless_the_link_is_the_pinned_compile(
    phase: Phase, tree: Tree, change: str, message: str
) -> None:
    linked = tree.main_data / "semantic/databricks/snapshot.json"
    settings: dict[str, str] = {}
    if change == "pin":
        settings["DEPLOY_PLAN_SHA"] = "0" * 64
    elif change == "layer":
        linked.write_text(_snap(OTHER) + "\n")
    else:
        linked.write_text('{"parts": {}}\n')
    ran = phase("P0", **settings)
    _stopped(ran, "P0", message.format(plan=tree.plan_sha))
    assert ran.log[-2] == f"P0 arm D hash {DSNAP}"
    _no_live_call(tree)


@pytest.mark.parametrize(
    ("settings", "message"),
    [
        (
            {"GENIE_NOWRITE": "1"},
            "live Genie space is not RUN_SHA's, genie-check exit 5",
        ),
        (
            {"GENIE_DIFFERS": "1"},
            "live Genie space is not RUN_SHA's, genie-check exit 1",
        ),
    ],
)
def test_phase_stops_unless_the_live_genie_space_is_run_shas(
    phase: Phase, tree: Tree, settings: dict[str, str], message: str
) -> None:
    _stopped(phase("P1", NREF=NREF, **settings), "P1", message)
    assert "gateway-check" not in tree.calls.read_text()


def test_phase_never_matches_a_stale_genie_export(phase: Phase, tree: Tree) -> None:
    """A failed export after an earlier good one still stops (sem1)."""
    d = tree.scratch / "P0"
    d.mkdir()
    (d / "genie-live.json").write_text('{"space": 1}\n')
    (d / "genie-check.out").write_text("genie content match\n")
    message = "live Genie space is not RUN_SHA's, genie-check exit 5"
    _stopped(phase("P0", GENIE_NOWRITE="1"), "P0", message)
    assert not (d / "genie-live.json").exists()
    assert "gateway-check" not in tree.calls.read_text()


SAY = "genie-error host.example.invalid space 01ef-sentinel"


def test_phase_keeps_genie_export_output_off_the_terminal(
    phase: Phase, tree: Tree
) -> None:
    """A failed export's text, which can hold the host or space id, stays in $D."""
    ran = phase("P0", GENIE_SAY=SAY)
    _stopped(ran, "P0", "genie export exit 1")
    assert SAY not in ran.out + ran.err + "\n".join(ran.log)
    out = tree.scratch / "P0" / "genie-export.out"
    assert out.read_text() == f"{SAY}\n{SAY}\n"


def test_phase_keeps_the_live_genie_files(phase: Phase, tree: Tree) -> None:
    _passed(phase("P0"), "P0")
    d = tree.scratch / "P0"
    assert (d / "genie-live.json").read_text() == '{"space": 1}\n'
    assert (d / "genie-check.out").read_text() == "genie content match\n"


@pytest.mark.parametrize(
    ("fail", "message"),
    [
        ("genie-export", "genie export exit 3"),
        ("genie-check", "live Genie space is not RUN_SHA's, genie-check exit 3"),
        ("gateway-check", "gateway-check exit 3"),
    ],
)
def test_phase_mb1_writes_no_freeze_file_when_a_setup_call_fails(
    phase: Phase, tree: Tree, fail: str, message: str
) -> None:
    # The freeze file is written after the setup calls, so a failed setup call
    # leaves nothing in SCRATCH that blocks a fresh start.
    _stopped(_go(phase, "MB1", UV_FAIL=fail), "MB1", message)
    assert not _freeze(tree, "MB1").exists()
    assert not (tree.scratch / "MB1/freeze-in.sha256").exists()


def test_phase_checks_the_graph_in_block_1_only(phase: Phase, tree: Tree) -> None:
    ran = phase("B1")
    _passed(ran, "B1")
    assert [ln for ln in ran.log if "neo check" in ln] == ["B1 neo check ok, block 1"]


# Rev 22's block loop: reset or snapshot, arm N hash, check, run, after hash
# and the infra and finished counts.

OTHER_HEX = "f" * 64


def _no_run(tree: Tree) -> None:
    """The phase stopped before any pharma-eval run."""
    assert "pharma-eval run " not in tree.calls.read_text()


def test_phase_logs_the_reset_output_when_the_reset_fails(
    phase: Phase, tree: Tree
) -> None:
    ran = phase("P0", NEO_RESET_RC="4")
    d = tree.scratch / "P0"
    _stopped(
        ran,
        "P0",
        "reset exit 4, instance 1 may be wiped or partial, tell sem1 and fab2",
    )
    # The reset's own lines have no timestamp, so read them from the file.
    raw = (d / "log.txt").read_text().splitlines()
    assert ran.log[-5] == "P0 block 1 of 1 starts"
    assert raw[-4:-1] == [
        "reset: instance aura1, database id fake-db-id",
        "ran 12 statements",
        f"{NHASH}  {d}/b1-n-before.cypher",
    ]
    _no_run(tree)


def test_phase_stops_without_a_reset_identity_line(phase: Phase, tree: Tree) -> None:
    _stopped(phase("MB1", NEO_NOID="1"), "MB1", "no reset identity line")
    _no_run(tree)


@pytest.mark.parametrize(
    ("name", "settings", "message"),
    [
        ("P0", {"NEO_AT": "1", "NEO_BEFORE": "A" * 64},
         "arm N hash is not 64 lowercase hex, block 1"),
        ("P1", {"NEO_AT": "1", "NEO_BEFORE": NHASH[:-1]},
         "arm N hash is not 64 lowercase hex, block 1"),
        ("P1", {"NEO_AT": "1", "NEO_BEFORE": OTHER_HEX},
         f"arm N hash sha256:{OTHER_HEX} is not {NREF}, block 1, {NEW}"),
        ("MB1", {"NEO_AT": "2", "NEO_BEFORE": OTHER_HEX},
         f"arm N hash sha256:{OTHER_HEX} is not {NREF}, block 2, {NEW}"),
        ("B1", {"NEO_AT": "3", "NEO_BEFORE": "x"},
         "arm N hash is not 64 lowercase hex, block 3"),
        ("P0", {"UV_FAIL": "pharma-neo check"}, "neo check exit 3, block 1"),
        ("MB1", {"UV_FAIL": "b2-n-before"}, "before snapshot exit 3, block 2"),
        ("P1", {"UV_FAIL": "b1-n-before"}, "before snapshot exit 3, block 1"),
    ],
)  # fmt: skip
def test_phase_stops_on_a_bad_arm_n_hash_before_the_run(
    phase: Phase, tree: Tree, name: str, settings: dict[str, str], message: str
) -> None:
    ran = _go(phase, name, **settings)
    _stopped(ran, name, message)
    k = int(message.split("block ")[1][0])
    assert f"{name} block {k - 1} finished {PLANNED[name]} runs" in ran.log or k == 1
    assert ran.log.count(f"{name} block {k} run exit 0") == 0


def test_phase_stops_on_a_resume_reference_that_differs(
    phase: Phase, tree: Tree
) -> None:
    _resume(tree, "sha256:" + OTHER_HEX, [1, 2])
    message = f"arm N hash {NREF} is not sha256:{OTHER_HEX}, block 3, {NEW}"
    _stopped(phase("B1", START_BLOCK="3"), "B1", message)
    _no_run(tree)


@pytest.mark.parametrize("name", ["P0", "P1", "MB1", "B1"])
def test_phase_keeps_the_arm_n_reference_only_for_a_resume(
    phase: Phase, tree: Tree, name: str
) -> None:
    _passed(_go(phase, name), name)
    nref = tree.scratch / name / "nref.sha256"
    if name in SEL:
        assert nref.read_text() == f"{NREF}\n"
    else:
        assert not nref.exists()


@pytest.mark.parametrize("name", ["MB1", "B1"])
def test_phase_writes_no_arm_n_reference_when_the_neo_check_fails(
    phase: Phase, tree: Tree, name: str
) -> None:
    # A reference written before a failed neo check would allow a resume at
    # block 1 on a graph that never passed the check.
    ran = _go(phase, name, UV_FAIL="pharma-neo check")
    _stopped(ran, name, "neo check exit 3, block 1")
    assert not (tree.scratch / name / "nref.sha256").exists()


@pytest.mark.parametrize("hex_", [NHASH, B1S_NREF.removeprefix("sha256:")])
def test_phase_says_whether_arm_n_is_the_b1s_reference(phase: Phase, hex_: str) -> None:
    ran = phase("MB1", NHASH=hex_)
    _passed(ran, "MB1")
    n = f"sha256:{hex_}"
    same = "yes" if n == B1S_NREF else "no"
    for k in (1, 2):
        line = (
            f"MB1 block {k} arm N hash {n}, reference {n}, equals B1S reference: {same}"
        )
        assert line in ran.log


@pytest.mark.parametrize("mb1", [None, "", NREF, "sha256:" + OTHER_HEX])
def test_phase_b1_compares_arm_n_with_the_mb1_reference(
    phase: Phase, tree: Tree, mb1: str | None
) -> None:
    if mb1 is not None:
        (tree.scratch / "MB1").mkdir()
        (tree.scratch / "MB1/nref.sha256").write_text(f"{mb1}\n" if mb1 else "")
    ran = phase("B1")
    _passed(ran, "B1")
    said = [ln for ln in ran.log if "equals MB1 reference" in ln]
    if mb1:
        same = "yes" if mb1 == NREF else "no"
        assert said == [
            f"B1 block {k} arm N hash equals MB1 reference: {same}"
            for k in range(1, BLOCKS["B1"] + 1)
        ]
    else:
        assert said == []


def test_phase_checks_each_later_block_start(phase: Phase, tree: Tree) -> None:
    ran = phase("MB1")
    _passed(ran, "MB1")
    i = ran.log.index("MB1 block 2 of 2 starts")
    h = _sha(_freeze(tree, "MB1"))
    # in_check logs shasum's four "<file>: OK" lines, without a timestamp.
    assert ran.log[i + 1 : i + 7] == [
        _clean("MB1", tree.sha, "block 2 start"),
        *["OK"] * len(INPUT_FILES),
        f"MB1 inputs match block 1, block 2 start, freeze file sha256 {h}",
    ]


def test_phase_resume_checks_each_block_after_the_first(
    phase: Phase, tree: Tree
) -> None:
    _resume(tree, NREF, [1])
    ran = phase("B1", START_BLOCK="2")
    _passed(ran, "B1")
    starts = [ln for ln in ran.log if "the tree is clean, block" in ln]
    assert starts == [_clean("B1", tree.sha, f"block {k} start") for k in (2, 3)]
    checks = [ln.split(", freeze")[0] for ln in ran.log if "inputs match" in ln]
    assert checks == [
        "B1 inputs match block 1, resume at block 2",
        "B1 inputs match block 1, block 2 before grade",
        "B1 inputs match block 1, block 2 before scores",
        "B1 inputs match block 1, block 3 start",
        "B1 inputs match block 1, block 3 before grade",
        "B1 inputs match block 1, block 3 before scores",
    ]
    # Only the runs of blocks 2 and 3 get a grade call, and none from block 1.
    assert "B1 block 2 runs to grade 60" in ran.log
    # A resume does not rerun the graph check. The snapshot hash must equal NREF.
    assert not [ln for ln in ran.log if "neo check" in ln]
    assert not [ln for ln in ran.log if "reset" in ln.split(",")[0]]


def test_phase_stops_on_a_changed_tree_at_a_later_block(
    phase: Phase, tree: Tree
) -> None:
    """A tracked file outside docs/ that changes during block 1 stops block 2."""
    stub = tree.root / ".venv/bin/pharma-eval"
    readme = tree.root / ".gitignore"
    stub.write_text(stub.read_text().replace(
        'exit "$rc"', f'echo changed >> "{readme}"\nexit "$rc"'
    ))  # fmt: skip
    _stopped(phase("MB1"), "MB1", "tree is not clean, block 2 start")


def test_phase_stops_on_a_key_file_changed_during_a_block(
    phase: Phase, tree: Tree
) -> None:
    """A key file that changes during block 1 stops before block 1's grade."""
    stub = tree.root / ".venv/bin/pharma-eval"
    stub.write_text(stub.read_text().replace(
        'exit "$rc"', f'echo changed >> "{tree.root / INPUT_FILES[0]}"\nexit "$rc"'
    ))  # fmt: skip
    message = "key or question file changed since block 1, block 1 before grade"
    _stopped(phase("MB1"), "MB1", message)
    assert "run pharma-score grade --results-dir" not in tree.calls.read_text()


def _watch_start(tree: Tree, name: str, k: int) -> str:
    line = (tree.scratch / name / f"b{k}-watch.log").read_text().splitlines()[0]
    return line.split(" ", 2)[2]


def test_phase_gives_the_watcher_each_block_cap(phase: Phase, tree: Tree) -> None:
    ran = phase("MB1")
    _passed(ran, "MB1")
    assert "MB1 block 1 spend so far 0, watcher cap 15.0000" in ran.log
    assert "MB1 block 2 spend so far 4.5, watcher cap 19.5000" in ran.log
    runs = f"{tree.scratch}/results/MB1/runs.jsonl"
    cmd = (
        "cmd=/usr/bin/env DYLD_LIBRARY_PATH=/opt/homebrew/opt/openssl@3/lib "
        f".venv/bin/pharma-eval run {RUN_ARGS['MB1']} --replicates {{k}} --seed 7 "
        f"--layer-snapshot D={DSNAP} --layer-snapshot N={NREF} "
        f"--results-root {tree.scratch}/results"
    )
    for k, cap in ((1, "15.0000"), (2, "19.5000")):
        assert _watch_start(tree, "MB1", k).split(" pid=")[0] == "start"
        assert _watch_start(tree, "MB1", k).split(" ", 2)[2] == (
            f"max_runs=999 cap={cap} hourly=3.36 extra=0.02 runs={runs} "
            + cmd.format(k=k)
        )


def test_phase_counts_spend_over_every_attempt(phase: Phase, tree: Tree) -> None:
    ran = phase("MB1", EVAL_AT="1", EVAL_INFRA="1")
    _passed(ran, "MB1")
    assert "MB1 block 2 spend so far 4.75, watcher cap 19.7500" in ran.log


@pytest.mark.parametrize("rc", ["3", "130"])
def test_phase_checks_the_after_hash_before_it_stops_on_a_run_exit(
    phase: Phase, tree: Tree, rc: str
) -> None:
    ran = phase("MB1", EVAL_AT="2", EVAL_RC=rc)
    assert ran.log[-3:] == [
        f"MB1 block 2 run exit {rc}",
        "MB1 block 2 after hash matches",
        f"MB1 STOP run exit {rc}, block 2",
    ]
    assert (tree.scratch / "MB1/b2-n-after.cypher").is_file()


@pytest.mark.parametrize(
    ("name", "settings", "message"),
    [
        ("P0", {"UV_FAIL": "b1-n-after"}, "after snapshot exit 3, block 1"),
        ("MB1", {"NEO_AT": "2", "NEO_AFTER": "A" * 64},
         "after hash is not 64 lowercase hex, block 2"),
        ("P1", {"NEO_AT": "1", "NEO_AFTER": OTHER_HEX},
         f"arm N after hash sha256:{OTHER_HEX} is not {NREF}, block 1"),
        ("B1", {"NEO_AT": "3", "NEO_AFTER": OTHER_HEX},
         f"arm N after hash sha256:{OTHER_HEX} is not {NREF}, block 3"),
    ],
)  # fmt: skip
def test_phase_stops_unless_the_after_hash_matches(
    phase: Phase, name: str, settings: dict[str, str], message: str
) -> None:
    ran = _go(phase, name, **settings)
    _stopped(ran, name, message)
    assert ran.log[-2].endswith(" run exit 0")


@pytest.mark.parametrize(
    ("name", "settings", "message"),
    [
        ("P0", {"EVAL_INFRA": "1"}, "infra attempts 1 exceed 10% of 9, block 1"),
        ("MB1", {"EVAL_AT": "2", "EVAL_INFRA": "2"},
         "infra attempts 2 exceed 10% of 18, block 2"),
        ("MB1", {"EVAL_AT": "1", "EVAL_LOST": "1"}, "block 1 finished 17 of 18 runs"),
        ("B1", {"EVAL_AT": "3", "EVAL_LOST": "6"}, "block 3 finished 54 of 60 runs"),
        ("B1", {"EVAL_AT": "2", "EVAL_LOST": "7"},
         "infra attempts 7 exceed 10% of 60, block 2"),
    ],
)  # fmt: skip
def test_phase_stops_on_too_many_infra_attempts_or_too_few_runs(
    phase: Phase, name: str, settings: dict[str, str], message: str
) -> None:
    _stopped(phase(name, **settings), name, message)


@pytest.mark.parametrize(("name", "infra"), [("MB1", "1"), ("B1", "6")])
def test_phase_allows_infra_attempts_up_to_10_percent(
    phase: Phase, name: str, infra: str
) -> None:
    ran = phase(name, EVAL_AT="1", EVAL_INFRA=infra)
    _passed(ran, name)
    n = PLANNED[name]
    assert f"{name} block 1 infra attempts {infra} of {n} runs" in ran.log
    assert f"{name} block 2 infra attempts 0 of {n} runs" in ran.log
    assert ran.log.count(f"{name} block 1 finished {n} runs") == 1


# The operator's CAP_USD (sem1's rulings): it replaces the per-block cap.

CAPS = {"P0": "6", "P1": "22", "MB1": "15", "B1": "30"}


@pytest.mark.parametrize("name", ["P0", "P1", "MB1", "B1"])
@pytest.mark.parametrize("unset", [True, False])
def test_phase_keeps_each_phase_cap_without_cap_usd(
    phase: Phase, tree: Tree, name: str, unset: bool
) -> None:
    ran = _go(phase, name, **({} if unset else {"CAP_USD": ""}))
    _passed(ran, name)
    cap = CAPS[name]
    assert ran.log[1] == f"{name} cap_usd={cap} source=default start_block=1"
    assert (tree.scratch / name / "cap.txt").read_text() == (
        f"cap_usd={cap} source=default start_block=1\n"
    )
    assert f"{name} block 1 spend so far 0, watcher cap {cap}.0000" in ran.log
    assert f" cap={cap}.0000 " in _watch_start(tree, name, 1)
    assert "CAP_USD seen" not in tree.calls.read_text()


@pytest.mark.parametrize(
    ("name", "value", "caps"),
    [
        ("B1", "50", ["50.0000", "65.0000", "80.0000"]),
        ("MB1", "12.5", ["12.5000", "17.0000"]),
        ("P0", "3", ["3.0000"]),
        ("P1", "100.25", ["100.2500"]),
        ("P0", "6", ["6.0000"]),
        ("MB1", "30.5", ["30.5000", "35.0000"]),
        ("B1", "30.55", ["30.5500", "45.5500", "60.5500"]),
    ],
)
def test_phase_uses_the_operator_cap_usd(
    phase: Phase, tree: Tree, name: str, value: str, caps: list[str]
) -> None:
    """A higher or lower cap reaches each block's watcher cap, and nothing else."""
    ran = _go(phase, name, CAP_USD=value)
    _passed(ran, name)
    assert ran.log[1] == f"{name} cap_usd={value} source=CAP_USD start_block=1"
    assert (tree.scratch / name / "cap.txt").read_text() == (
        f"cap_usd={value} source=CAP_USD start_block=1\n"
    )
    for k, cap in enumerate(caps, start=1):
        assert f" cap={cap} " in _watch_start(tree, name, k)
        said = [ln for ln in ran.log if ln.startswith(f"{name} block {k} spend so far")]
        assert said[0].endswith(f"watcher cap {cap}")
    assert "CAP_USD seen" not in tree.calls.read_text()


@pytest.mark.parametrize(
    "value",
    ["0", "0.0", "0.00", "00", "-5", "-1", "1e3", "12.345", "30.555", "abc", " 5",
     "5 ", "$5", ".5", "5.", "12.", "5x", "5usd", "1,000", "+5", "0x10"],
)  # fmt: skip
def test_phase_refuses_a_bad_cap_usd(phase: Phase, tree: Tree, value: str) -> None:
    message = "CAP_USD is not a positive dollar amount with at most 2 decimal places"
    _gated(phase("MB1", CAP_USD=value), tree, message)


def test_phase_checks_cap_usd_after_the_start_tag_gate(
    phase: Phase, tree: Tree
) -> None:
    _git(tree.root, "tag", "-d", START_TAG)
    _gated(phase("P0", CAP_USD="0"), tree, f"no tag {START_TAG}")


def test_phase_checks_cap_usd_before_the_other_inputs(phase: Phase, tree: Tree) -> None:
    """A bad CAP_USD refuses before inputs, so P1's missing NREF is not reported."""
    message = "CAP_USD is not a positive dollar amount with at most 2 decimal places"
    _gated(phase("P1", CAP_USD="abc"), tree, message)


def test_phase_resume_appends_a_changed_cap(phase: Phase, tree: Tree) -> None:
    _resume(tree, NREF, [1, 2])
    cap = tree.scratch / "B1/cap.txt"
    first = "cap_usd=30 source=default start_block=1\n"
    cap.write_text(first)
    ran = phase("B1", START_BLOCK="3", CAP_USD="40")
    _passed(ran, "B1")
    assert cap.read_text() == first + "cap_usd=40 source=CAP_USD start_block=3\n"
    assert ran.log[1] == "B1 cap_usd=40 source=CAP_USD start_block=3"
    # Blocks 1 and 2 left 120 runs at 0.25, so block 3's cap is 30 + 40.
    assert " cap=70.0000 " in _watch_start(tree, "B1", 3)


@pytest.mark.parametrize("name", ["P0", "MB1"])
def test_phase_fresh_start_refuses_a_left_cap_record(
    phase: Phase, tree: Tree, name: str
) -> None:
    """Plan rev 23: exit 1, one stderr line, no uv call, and the file is kept."""
    cap = tree.scratch / name / "cap.txt"
    cap.parent.mkdir(parents=True)
    cap.write_text("cap_usd=6 source=default start_block=1\n")
    _refused(_go(phase, name, CAP_USD="9"), f"{cap} exists from an earlier start")
    assert cap.read_text() == "cap_usd=6 source=default start_block=1\n"
    assert sorted(p.name for p in cap.parent.iterdir()) == ["cap.txt"]
    assert not tree.calls.exists()


# Rev 25's grading, scores, hash check, holdout audit, spend check and report.

GRADE_KEYS = (
    "--key eval/golden/golden_answers.json "
    "--holdout-key eval/golden/holdout_answers.json "
    "--questions eval/questions/questions.yaml --questions eval/questions/holdout.yaml"
)


def _grades(tree: Tree, name: str) -> list[str]:
    """The run ids in the batch's grades.jsonl, in file order."""
    rows = (_results(tree, BATCH[name]) / "grades.jsonl").read_text().splitlines()
    return [json.loads(row)["run_id"] for row in rows]


def _block_grade_calls(tree: Tree, name: str, k: int, run: str, n: int) -> list[str]:
    """Block ``k``'s grade, audit, scores and holdout-audit calls, ``n`` to grade."""
    r = f"--results-dir {_results(tree, BATCH[name])}"
    first = _first(name, k)
    calls = [
        f"run pharma-score grade {r} {GRADE_KEYS} --run-id {first} --max-calls 1|{run}"
    ]
    if n > 1:
        calls.append(
            f"run pharma-score grade {r} {GRADE_KEYS} --max-calls {n - 1}|{run}"
        )
    calls += [
        f"run pharma-score audit {r}|{run}",
        f"run pharma-score scores {r} {GRADE_KEYS}|{run}",
    ]
    if name in {"MB1", "B1"}:
        calls.append(
            f"run pharma-score holdout-audit {r} {GRADE_KEYS} --before-report|{run}"
        )
    return calls


def _report_calls(tree: Tree, name: str, run: str) -> list[str]:
    r = f"--results-dir {_results(tree, BATCH[name])}"
    calls = [f"run pharma-score report {r}|{run}"]
    if name in {"MB1", "B1"}:
        calls.append(f"run pharma-score holdout-audit {r} {GRADE_KEYS}|{run}")
    return calls


@pytest.mark.parametrize("name", ["P0", "P1", "MB1", "B1"])
def test_phase_grades_every_finished_run_once(
    phase: Phase, tree: Tree, name: str
) -> None:
    _passed(_go(phase, name), name)
    graded = _grades(tree, name)
    assert len(graded) == len(set(graded)) == PLANNED[name] * BLOCKS[name]
    for k in range(1, BLOCKS[name] + 1):
        block = graded[PLANNED[name] * (k - 1) : PLANNED[name] * k]
        # The first call grades one run, the rest call the others, all from block k.
        assert block[0] == _first(name, k)
        assert all(g.endswith(f"_r{k}") for g in block)


@pytest.mark.parametrize("name", ["MB1", "B1"])
def test_phase_logs_each_block_grade_and_check(
    phase: Phase, tree: Tree, name: str
) -> None:
    ran = phase(name)
    _passed(ran, name)
    n, spent = PLANNED[name], 0.0
    h = _sha(_freeze(tree, BATCH[name]))
    for k in range(1, BLOCKS[name] + 1):
        spent += n * 0.25
        i = ran.log.index(f"{name} block {k} finished {n} runs")
        check = f"{name} inputs match block 1, block {k} before"
        lines = [x for x in ran.log[i + 1 :] if x != "OK"]
        assert lines[:10] == [
            f"{name} block {k} runs to grade {n}",
            f"{check} grade, freeze file sha256 {h}",
            f"{name} block {k} graded {n} runs, none left",
            f"{name} block {k} audit",
            f"{check} scores, freeze file sha256 {h}",
            f"{name} block {k} scores",
            f"{name} block {k} hashes match",
            f"{name} block {k} holdout audit ok, output in b{k}-holdout_audit.txt",
            f"{name} block {k} spend {spent:g}, context_too_long runs 0",
            f"{name} block {k} go rules pass",
        ]
    assert ran.log[-3:] == [
        f"{name} report",
        f"{name} final holdout audit ok, output in final-holdout_audit.txt",
        f"{name} done",
    ]


@pytest.mark.parametrize("name", ["MB1", "B1"])
def test_phase_keeps_the_holdout_audit_output_out_of_the_log(
    phase: Phase, tree: Tree, name: str
) -> None:
    ran = phase(name)
    _passed(ran, name)
    d = tree.scratch / name
    said = "holdout audit: 3 tests, 0 findings\n"
    files = [f"b{k}-holdout_audit.txt" for k in range(1, BLOCKS[name] + 1)]
    for f in [*files, "final-holdout_audit.txt"]:
        assert (d / f).read_text() == said
    assert not any("findings" in line for line in ran.log)
    assert (_results(tree, BATCH[name]) / "report.md").read_text() == "# report\n"


@pytest.mark.parametrize("name", ["MB1", "B1"])
def test_phase_marks_each_passed_block_done(
    phase: Phase, tree: Tree, name: str
) -> None:
    _passed(phase(name), name)
    d = tree.scratch / name
    done = sorted(p.name for p in d.glob("block-*.done"))
    assert done == [f"block-{k}.done" for k in range(1, BLOCKS[name] + 1)]


def test_phase_marks_no_block_done_that_failed(phase: Phase, tree: Tree) -> None:
    ran = phase("MB1", EVAL_AT="2", EVAL_CTL="18")
    _stopped(ran, "MB1", "no run to grade, block 2")
    d = tree.scratch / "MB1"
    assert sorted(p.name for p in d.glob("block-*.done")) == ["block-1.done"]


@pytest.mark.parametrize(
    ("ctl", "n", "calls"),
    [
        ("2", 7, ["--max-calls 1", "--max-calls 6"]),
        ("8", 1, ["--max-calls 1"]),
    ],
)
def test_phase_grades_no_context_too_long_run(
    phase: Phase, tree: Tree, ctl: str, n: int, calls: list[str]
) -> None:
    ran = phase("P0", EVAL_CTL=ctl)
    _passed(ran, "P0")
    assert f"P0 block 1 runs to grade {n}" in ran.log
    assert f"P0 block 1 spend 2.25, context_too_long runs {ctl}" in ran.log
    lines = tree.calls.read_text().splitlines()
    grade = [c.split("|")[0] for c in lines if "pharma-score grade --results-dir" in c]
    assert [c[c.index("--max-calls") :] for c in grade] == calls
    assert len(_grades(tree, "P0")) == n


def _no_score_call(tree: Tree, *tools: str) -> None:
    calls = tree.calls.read_text()
    for tool in tools:
        assert f"pharma-score {tool} --results-dir" not in calls, tool


@pytest.mark.parametrize(
    ("settings", "message", "never"),
    [
        ({"EVAL_CTL": "9"}, "no run to grade, block 1", ("grade", "audit", "report")),
        ({"GRADE_NOROW": "1"}, "no row for SMOKE3_D_Q1_r1", ("audit", "report")),
        ({"GRADE_LEAVE": "1"}, "runs still need a grade, block 1", ("audit", "report")),
        (
            {"UV_FAIL": "--max-calls 1"},
            "grade first exit 3, block 1",
            ("audit", "report"),
        ),
        (
            {"UV_FAIL": "--max-calls 8"},
            "grade rest exit 3, block 1",
            ("audit", "report"),
        ),
        ({"UV_FAIL": "pharma-score audit"}, "audit exit 3", ("scores", "report")),
        ({"UV_FAIL": "scores --results-dir"}, "scores exit 3, block 1", ("report",)),
        ({"UV_FAIL": "pharma-score report"}, "report exit 3", ()),
    ],
)
def test_phase_stops_on_a_grade_or_score_failure(
    phase: Phase,
    tree: Tree,
    settings: dict[str, str],
    message: str,
    never: tuple[str, ...],
) -> None:
    _stopped(phase("P0", **settings), "P0", message)
    _no_score_call(tree, *never)


@pytest.mark.parametrize("name", ["MB1", "B1"])
@pytest.mark.parametrize(
    ("settings", "message"),
    [
        ({"AUDIT_RC": "1"}, "holdout audit exit 1, block 1"),
        ({"AUDIT_RC": "2"}, "holdout audit exit 2, block 1"),
        # rez's case: no scores.csv makes --before-report exit 2.
        ({"SCORES_NOWRITE": "1"}, "holdout audit exit 2, block 1"),
        ({"UV_FAIL": "--before-report"}, "holdout audit exit 3, block 1"),
        ({"AUDIT_FINAL_RC": "1"}, "holdout audit exit 1 after report"),
        ({"AUDIT_FINAL_RC": "2"}, "holdout audit exit 2 after report"),
        # No report.md makes the final call exit 2.
        ({"REPORT_NOWRITE": "1"}, "holdout audit exit 2 after report"),
    ],
)
def test_phase_stops_on_any_holdout_audit_failure(
    phase: Phase, tree: Tree, name: str, settings: dict[str, str], message: str
) -> None:
    ran = phase(name, **settings)
    _stopped(ran, name, message)
    if "block 1" in message:
        assert not list((tree.scratch / name).glob("block-*.done"))
        assert f"{name} block 1 go rules pass" not in ran.log


BAD_HASH = "run hashes do not match the references, block 1"


@pytest.mark.parametrize(
    "settings",
    [
        {"EVAL_MANIFEST": "null"},
        {"EVAL_MANIFEST": '"unknown"'},
        {"EVAL_MANIFEST": '"dry-run"'},
        {"EVAL_MANIFEST": json.dumps("C" * 64)},
        {"EVAL_MANIFEST": json.dumps("c" * 63)},
        {"EVAL_MANIFEST_N": json.dumps("b" * 64)},
        {"EVAL_DLAYER": json.dumps("sha256:" + "f" * 64)},
        {"EVAL_DLAYER": "null"},
        {"EVAL_NLAYER": json.dumps("sha256:" + "f" * 64)},
        {"EVAL_NO_W": "1"},
        {"EVAL_EXTRA": "1"},
    ],
)
def test_phase_stops_unless_every_run_has_the_frozen_hashes(
    phase: Phase, tree: Tree, settings: dict[str, str]
) -> None:
    ran = phase("P0", **settings)
    _stopped(ran, "P0", BAD_HASH)
    assert ran.log[-2] == "P0 block 1 scores"


@pytest.mark.parametrize(
    ("name", "cap", "message"),
    [
        ("P0", "2.25", "spend 2.25 reached the cap 2.2500, block 1"),
        ("P0", "1", "spend 2.25 reached the cap 1.0000, block 1"),
        ("MB1", "4.5", "spend 4.5 reached the cap 4.5000, block 1"),
        ("B1", "15", "spend 15 reached the cap 15.0000, block 1"),
    ],
)
def test_phase_stops_when_the_spend_reaches_the_cap(
    phase: Phase, tree: Tree, name: str, cap: str, message: str
) -> None:
    # The stub run ignores the watcher's signals, so only the phase's check stops.
    ran = phase(name, CAP_USD=cap, EVAL_TRAP="1")
    _stopped(ran, name, message)
    assert ran.log[-2].startswith(f"{name} block 1 ")
    assert not list((tree.scratch / name).glob("block-*.done"))
    _no_score_call(tree, "report")


@pytest.mark.parametrize(
    ("name", "cap", "spent"),
    [("P0", "2.26", "2.25"), ("MB1", "4.51", "9"), ("B1", "15.01", "45")],
)
def test_phase_passes_a_spend_just_under_each_block_cap(
    phase: Phase, tree: Tree, name: str, cap: str, spent: str
) -> None:
    """Each block's cap is the spend before it plus CAP, so later blocks pass too."""
    ran = phase(name, CAP_USD=cap, EVAL_TRAP="1")
    _passed(ran, name)
    k = BLOCKS[name]
    assert f"{name} block {k} spend {spent}, context_too_long runs 0" in ran.log


# phase-watch.sh and phase-preflight.sh: read-only helpers for the operator.
# They make no live call and never print AURA1_DB_ID or the reset line. Their
# process check matches any benchmark-phase.sh on this machine, so the tests
# put the stub pgrep in tests/scripts/stubs first on PATH. It matches only
# processes under this pytest run's temp folder, so a real phase or another
# pytest run never counts.

STAMP = "2026-11-26T00:00:00Z"
PGREP_ENV: dict[str, str] = {}


@pytest.fixture(autouse=True, scope="module")
def _use_stub_pgrep(stub_pgrep: dict[str, str]) -> None:
    PGREP_ENV.update(stub_pgrep)


def _helper(
    bash: str, script: str, env: Mapping[str, str], *, cwd: Path = RUNS.parents[1]
) -> Ran:
    """Run a helper from ``cwd``'s scripts/runs, with no log of its own."""
    path = cwd / "scripts" / "runs" / script
    return _run(bash, [str(path)], {**env, **PGREP_ENV}, cwd / "no-such-log", cwd=cwd)


def _phase_log(scratch: Path, name: str, *lines: str) -> None:
    """A phase log of ``lines``, each with a timestamp."""
    d = scratch / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "log.txt").write_text("".join(f"{STAMP} {name} {ln}\n" for ln in lines))


def _age(path: Path, seconds: int) -> None:
    """Set the file's change time ``seconds`` in the past."""
    then = time.time() - seconds
    os.utime(path, (then, then))


def _watch_with_a_phase(tmp_path: Path, bash: str, env: Mapping[str, str]) -> Ran:
    """Run phase-watch.sh while a fake benchmark-phase.sh process runs. A
    driver starts the fake in the background, runs the helper and stops the
    fake."""
    fake = tmp_path / "fake" / "scripts" / "runs" / "benchmark-phase.sh"
    fake.parent.mkdir(parents=True)
    fake.write_text("for _ in $(seq 300); do sleep 0.1; done\n")
    helper = RUNS / "phase-watch.sh"
    driver = tmp_path / "driver.sh"
    driver.write_text(
        f"/bin/bash {fake} < /dev/null > /dev/null 2>&1 & p=$!\n"
        f"rc=0; {bash} {helper} || rc=$?\n"
        'kill "$p"; wait "$p" || true; exit "$rc"\n'
    )
    env = {**env, **PGREP_ENV}
    return _run(bash, [str(driver)], env, tmp_path / "no-log", cwd=RUNS.parents[1])


@pytest.mark.parametrize("bash", BASHES)
@pytest.mark.parametrize("interval", [None, "1"])
def test_watch_helper_with_no_log_and_no_process_ends_with_a_warning(
    tmp_path: Path, bash: str, interval: str | None
) -> None:
    # A phase that exits before its start line logs nothing and leaves no
    # process, so a watch loop ends at once instead of waiting forever.
    env = {"PHASE": "MB1", "SCRATCH": str(tmp_path)}
    if interval:
        env["INTERVAL"] = interval
    ran = _helper(bash, "phase-watch.sh", env)
    assert ran.code == 1, ran.err
    lines = ran.out.splitlines()
    assert f"phase log: none yet at {tmp_path}/MB1/log.txt" in lines
    assert lines[-1] == "WARNING: no benchmark-phase.sh process and no phase log"
    assert sum(ln.startswith("== MB1") for ln in lines) == 1


@pytest.mark.parametrize("bash", BASHES)
def test_watch_helper_waits_for_the_log_of_a_running_phase(
    tmp_path: Path, bash: str
) -> None:
    ran = _watch_with_a_phase(
        tmp_path, bash, {"PHASE": "MB1", "SCRATCH": str(tmp_path)}
    )
    assert ran.code == 0, ran.err
    lines = ran.out.splitlines()
    assert lines[-2:] == [
        f"phase log: none yet at {tmp_path}/MB1/log.txt",
        "benchmark-phase.sh process: running",
    ]


@pytest.mark.parametrize("bash", BASHES)
@pytest.mark.parametrize(
    "env",
    [
        {"PHASE": "X1"},
        {"PHASE": "MB1", "INTERVAL": "0"},
        {"PHASE": "MB1", "INTERVAL": "a"},
    ],
)
def test_watch_helper_refuses_a_bad_input(
    tmp_path: Path, bash: str, env: dict[str, str]
) -> None:
    ran = _helper(bash, "phase-watch.sh", {"SCRATCH": str(tmp_path), **env})
    assert (ran.code, ran.out) == (2, "")


@pytest.mark.parametrize("bash", BASHES)
def test_watch_helper_shows_a_stop_line_and_hides_the_reset_line(
    tmp_path: Path, bash: str
) -> None:
    _phase_log(
        tmp_path,
        "MB1",
        "block 1 of 2 starts",
        "reset: instance aura1, database id fake-db-id",
    )
    ran = _helper(bash, "phase-watch.sh", {"PHASE": "MB1", "SCRATCH": str(tmp_path)})
    assert "fake-db-id" not in ran.out
    assert "ago: reset: (identity line not shown)" in ran.out
    _phase_log(tmp_path, "MB1", "block 1 of 2 starts", "STOP run exit 3, block 1")
    ran = _helper(bash, "phase-watch.sh", {"PHASE": "MB1", "SCRATCH": str(tmp_path)})
    assert ran.code == 1
    assert ran.out.splitlines()[-1] == "STOP line: STOP run exit 3, block 1"


@pytest.mark.parametrize("bash", BASHES)
def test_watch_helper_warns_when_no_phase_process_runs(
    tmp_path: Path, bash: str
) -> None:
    # With INTERVAL set, a missing process ends the loop after one status.
    _phase_log(tmp_path, "P0", "block 1 of 1 starts")
    env = {"PHASE": "P0", "SCRATCH": str(tmp_path), "INTERVAL": "1"}
    ran = _helper(bash, "phase-watch.sh", env)
    assert ran.code == 1
    assert "benchmark-phase.sh process: none" in ran.out
    assert ran.out.splitlines()[-1].startswith("WARNING: no benchmark-phase.sh process")
    assert ran.out.count("== P0") == 1


@pytest.mark.parametrize("bash", BASHES)
def test_watch_helper_reads_only_the_last_script_run(tmp_path: Path, bash: str) -> None:
    # A resume appends to the same log, so a STOP line of an earlier script run
    # does not stop the watch of a healthy resume.
    start = (
        "start, phase MB1, batch MB1, RUN_SHA x, blocks {} to 2, resume {}, reset {}"
    )
    _phase_log(
        tmp_path,
        "MB1",
        start.format(1, "no", "yes"),
        "block 1 of 2 starts",
        "block 2 of 2 starts",
        "STOP run exit 3, block 2",
        start.format(2, "yes", "no"),
        "inputs match block 1, resume at block 2, freeze file sha256 x",
    )
    ran = _watch_with_a_phase(
        tmp_path, bash, {"PHASE": "MB1", "SCRATCH": str(tmp_path)}
    )
    assert ran.code == 0, ran.out
    assert "STOP" not in ran.out
    assert "block: none started yet" in ran.out.splitlines()


@pytest.mark.parametrize("bash", BASHES)
def test_watch_helper_says_when_the_runs_file_is_busy(
    tmp_path: Path, bash: str
) -> None:
    # A line that pharma-eval is still writing does not end the watch.
    _phase_log(tmp_path, "MB1", "block 1 of 2 starts")
    runs = tmp_path / "results" / "MB1" / "runs.jsonl"
    runs.parent.mkdir(parents=True)
    runs.write_text('{"run_id": "a", "cost_usd": 0.2}\n{"run_id": "b", "co')
    ran = _helper(bash, "phase-watch.sh", {"PHASE": "MB1", "SCRATCH": str(tmp_path)})
    assert "runs file busy, a line is being written" in ran.out.splitlines()
    assert ran.out.splitlines()[-1].startswith("WARNING: no benchmark-phase.sh process")


@pytest.mark.parametrize("bash", BASHES)
@pytest.mark.parametrize(
    ("quiet", "fresh"),
    [(0, None), (590, None), (600, None), (600, "grades.jsonl"), (600, "b2-n-after")],
)
def test_watch_helper_flags_a_stall_after_ten_quiet_minutes(
    tmp_path: Path, bash: str, quiet: int, fresh: str | None
) -> None:
    # The newest file in the phase folder or the results folder counts, so
    # grading and snapshots are signs of life while both logs are quiet.
    _phase_log(tmp_path, "MB1", "block 2 of 2 starts")
    watcher = tmp_path / "MB1" / "b2-watch.log"
    watcher.write_text(f"{STAMP} watch alive pid=1 finished=3 spend=1 total=2\n")
    _age(tmp_path / "MB1" / "log.txt", 3600)
    _age(watcher, quiet)
    if fresh == "grades.jsonl":
        (tmp_path / "results" / "MB1").mkdir(parents=True)
        (tmp_path / "results" / "MB1" / fresh).write_text("{}\n")
    elif fresh:
        (tmp_path / "MB1" / f"{fresh}.cypher").write_text("x\n")
    ran = _watch_with_a_phase(
        tmp_path, bash, {"PHASE": "MB1", "SCRATCH": str(tmp_path)}
    )
    lines = ran.out.splitlines()
    assert "block 2 of 2" in lines
    assert "benchmark-phase.sh process: running" in lines
    assert any(
        ln.endswith("ago: watch alive pid=1 finished=3 spend=1 total=2") for ln in lines
    )
    stalled = lines[-1].startswith("STALL: no new log line or file for 10m")
    want = (1, True) if quiet >= 600 and not fresh else (0, False)
    assert (ran.code, stalled) == want


@pytest.mark.parametrize("name", ["P0", "MB1"])
def test_watch_helper_reports_a_finished_phase(
    phase: Phase, tree: Tree, name: str
) -> None:
    _passed(phase(name), name)
    n = PLANNED[name] * BLOCKS[name]
    for bash in BASHES:
        ran = _helper(
            bash,
            "phase-watch.sh",
            {"PHASE": name, "SCRATCH": str(tree.scratch)},
            cwd=tree.root,
        )
        assert ran.code == 0, ran.err
        lines = ran.out.splitlines()
        assert f"block {BLOCKS[name]} of {BLOCKS[name]}" in lines
        cost = f"{n * 0.25:g}"
        assert (
            f"runs finished {n} of {n} planned, infra attempts 0, run cost ${cost}"
            in lines
        )
        assert "fake-db-id" not in ran.out
        assert lines[-1] == "phase done. Run scripts/runs/phase-check.sh next."


def _preflight_env(tree: Tree, name: str, **extra: str) -> dict[str, str]:
    env = {
        "PHASE": name,
        "SCRATCH": str(tree.scratch),
        "RUN_SHA": tree.sha,
        "MAIN_DATA": str(tree.main_data),
        "MAIN_ENV": str(tree.main_env),
        "DEPLOY_PLAN_SHA": tree.plan_sha,
        "AURA1_DB_ID": "fake-db-id",
        "DBX_PROFILE": PROFILE,
        "GATEWAY_CHECK_USD": "0.0002",
        **GIT_ENV,
        **extra,
    }
    if name == "P1":
        env |= {"NREF": NREF}
    return env


def _preflight(tree: Tree, name: str, **extra: str) -> list[Ran]:
    env = _preflight_env(tree, name, **extra)
    runs = [_helper(b, "phase-preflight.sh", env, cwd=tree.root) for b in BASHES]
    for ran in runs:
        assert "fake-db-id" not in ran.out + ran.err
    return runs


def _fails(ran: Ran) -> list[str]:
    return [ln for ln in ran.out.splitlines() if ln.startswith("FAIL ")]


def _mb1_done(tree: Tree) -> None:
    _phase_log(tree.scratch, "MB1", "done")
    (tree.scratch / "MB1" / "nref.sha256").write_text(f"{NREF}\n")


@pytest.mark.parametrize("name", ["P0", "P1", "MB1", "B1"])
def test_preflight_passes_a_ready_fresh_start(tree: Tree, name: str) -> None:
    if name == "B1":
        _mb1_done(tree)
    for ran in _preflight(tree, name):
        assert (ran.code, _fails(ran)) == (0, []), ran.out
        assert ran.out.splitlines()[-1] == "READY: every item passes"
        assert f"PASS linked snapshot is arm D hash {DSNAP}" in ran.out


def test_preflight_fails_a_scratch_left_by_an_earlier_start(
    phase: Phase, tree: Tree
) -> None:
    _passed(phase("MB1"), "MB1")
    d, r = tree.scratch / "MB1", _results(tree, "MB1")
    for ran in _preflight(tree, "MB1"):
        assert ran.code == 1
        left = [f"{d}/log.txt", str(r), f"{d}/nref.sha256", str(_freeze(tree, "MB1"))]
        left += [f"{d}/freeze-in.sha256", f"{d}/cap.txt"]
        left += [f"{d}/block-{k}.done" for k in (1, 2)]
        said = f"FAIL fresh start, files from an earlier start: {' '.join(left)}"
        assert _fails(ran) == [said]
        assert ran.out.splitlines()[-1] == "NOT READY: 1 items fail"


def test_preflight_counts_docs_only_commits(tree: Tree) -> None:
    (tree.root / "docs" / "runs.md").write_text("notes\n")
    _git(tree.root, "add", "-A")
    _git(tree.root, "commit", "-q", "-m", "docs")
    for ran in _preflight(tree, "MB1"):
        assert ran.code == 0, ran.out
        assert (
            "PASS HEAD is RUN_SHA or docs-only after it, 1 docs-only commits" in ran.out
        )


def _first_fail(tree: Tree, failed: str, **extra: str) -> None:
    """MB1's preflight fails, and its first FAIL line starts with ``failed``."""
    for ran in _preflight(tree, "MB1", **extra):
        assert ran.code == 1
        fails = _fails(ran)
        assert fails[0].startswith(failed), fails
        assert ran.out.splitlines()[-1].startswith("NOT READY: ")


@pytest.mark.parametrize(
    ("key", "value", "failed"),
    [
        ("RUN_SHA", "0" * 40, "FAIL RUN_SHA is the commit of tag b1-start-2026-11-26"),
        ("MAIN_DATA", "/no/data", "FAIL data is a real folder and equals MAIN_DATA"),
        (
            "DEPLOY_PLAN_SHA",
            "0" * 64,
            "FAIL linked deploy plan sha256 is DEPLOY_PLAN_SHA",
        ),
        ("MAIN_ENV", "/no/main.env", "FAIL MAIN_ENV is a file"),
        ("AURA1_DB_ID", "", "FAIL AURA1_DB_ID is set for the reset"),
        ("SCRATCH", "eval", "FAIL SCRATCH is outside the checkout or git-ignored"),
        ("NREF", NREF, "FAIL NREF is unset for MB1"),
        ("DBX_PROFILE", "", "FAIL DBX_PROFILE is set"),
        ("GATEWAY_CHECK_USD", "1e9", "FAIL GATEWAY_CHECK_USD is a dollar amount"),
        ("GATEWAY_CHECK_USD", "", "FAIL GATEWAY_CHECK_USD is a dollar amount"),
        ("CAP_USD", "0.00", "FAIL CAP_USD is a positive dollar amount"),
        ("CAP_USD", "12.345", "FAIL CAP_USD is a positive dollar amount"),
        ("CAP_USD", "-5", "FAIL CAP_USD is a positive dollar amount"),
        ("CERT", "", "FAIL CERT is unset"),
        ("WATCHER", "/bin/true", "FAIL WATCHER is unset"),
    ],
)
def test_preflight_fails_a_bad_setting(
    tree: Tree, key: str, value: str, failed: str
) -> None:
    if key == "SCRATCH":
        value = str(tree.root / value)
    _first_fail(tree, failed, **{key: value})


@pytest.mark.parametrize(
    ("change", "failed"),
    [
        ("code commit", "FAIL HEAD is RUN_SHA or docs-only after it"),
        (
            "untracked file",
            "FAIL tree is clean outside docs/ and .claude/settings.json",
        ),
        ("no tag", "FAIL tag b1-start-2026-11-26 exists"),
        ("linked snapshot", "FAIL linked snapshot is the committed arm D hash"),
    ],
)
def test_preflight_fails_a_bad_tree(tree: Tree, change: str, failed: str) -> None:
    if change == "code commit":
        (tree.root / "eval" / "extra.txt").write_text("x\n")
        _git(tree.root, "add", "-A")
        _git(tree.root, "commit", "-q", "-m", "code")
    elif change == "untracked file":
        (tree.root / "stray.txt").write_text("x\n")
    elif change == "no tag":
        _git(tree.root, "tag", "-d", START_TAG)
    else:
        snap = tree.main_data / "semantic/databricks/snapshot.json"
        snap.write_text(_snap(layer="sha256:" + "0" * 64) + "\n")
    _first_fail(tree, failed)


@pytest.mark.parametrize(
    ("cap", "said"),
    [
        (None, "PASS CAP_USD is unset, the phase cap $15 per block applies"),
        ("", "PASS CAP_USD is unset, the phase cap $15 per block applies"),
        (
            "12.5",
            "PASS CAP_USD $12.5 per block is a positive dollar amount with at most"
            " 2 decimal places",
        ),
    ],
)
def test_preflight_passes_a_good_cap(tree: Tree, cap: str | None, said: str) -> None:
    extra = {} if cap is None else {"CAP_USD": cap}
    for ran in _preflight(tree, "MB1", **extra):
        assert (ran.code, _fails(ran)) == (0, []), ran.out
        assert said in ran.out.splitlines()


def test_preflight_fails_a_missing_key_file(tree: Tree) -> None:
    (tree.root / "eval" / "questions" / "holdout.yaml").unlink()
    for ran in _preflight(tree, "MB1"):
        assert ran.code == 1
        said = "FAIL the key and question files exist, missing: "
        assert said + "eval/questions/holdout.yaml" in _fails(ran)


def test_preflight_b1_needs_a_finished_mb1(tree: Tree) -> None:
    _phase_log(tree.scratch, "MB1", "STOP run exit 3, block 1")
    for ran in _preflight(tree, "B1"):
        assert _fails(ran) == [
            f"FAIL MB1 reference {tree.scratch}/MB1/nref.sha256 exists",
            "FAIL MB1 log ends in done",
        ]


@pytest.mark.parametrize("env", [{"PHASE": "X1"}, {"PHASE": "MB1", "START_BLOCK": "2"}])
def test_preflight_refuses_a_bad_input(tree: Tree, env: dict[str, str]) -> None:
    for bash in BASHES:
        e = {"SCRATCH": str(tree.scratch), **GIT_ENV, **env}
        ran = _helper(bash, "phase-preflight.sh", e, cwd=tree.root)
        assert (ran.code, ran.out) == (2, "")


# phase-check.sh: the runbook's end-of-phase list, run over a phase's SCRATCH.


def _check(tree: Tree, name: str, console: str | None = "exit 0") -> list[Ran]:
    """Run phase-check.sh under each bash, after writing the operator's console."""
    if console is not None:
        (tree.scratch / f"{name}.console").write_text(f"phase output\n{console}\n")
    env = {"PHASE": name, "SCRATCH": str(tree.scratch), **GIT_ENV}
    runs = [_helper(b, "phase-check.sh", env, cwd=tree.root) for b in BASHES]
    for ran in runs:
        assert "fake-db-id" not in ran.out + ran.err
        assert not any(ln.startswith("reset:") for ln in ran.out.splitlines())
    return runs


@pytest.mark.parametrize("name", ["P0", "P1", "MB1", "B1"])
def test_phase_check_passes_a_finished_phase(
    phase: Phase, tree: Tree, name: str
) -> None:
    if name == "B1":
        (tree.scratch / "MB1").mkdir()
        (tree.scratch / "MB1/nref.sha256").write_text(f"{NREF}\n")
    _passed(_go(phase, name), name)
    for ran in _check(tree, name):
        assert (ran.code, _fails(ran)) == (0, []), ran.out
        lines = ran.out.splitlines()
        assert lines[-1] == "ALL PASS: every item passes"
        assert f"commit: {tree.sha}" in lines
        assert "docs-only commits after RUN_SHA: 0" in lines
        assert f"script run 1: HEAD {tree.sha}, 0 docs-only commits" in lines
        assert "PASS script run 1: gateway-check ok" in lines
        for k in range(1, BLOCKS[name] + 1):
            assert f"PASS block {k} arm N hash {NREF}" in lines
            assert f"block {k}: infra attempts 0 of {PLANNED[name]} runs" in lines
        if BLOCKS[name] > 1:
            h = _sha(_freeze(tree, BATCH[name]))
            assert f"freeze file sha256: {h}" in lines
        if name == "B1":
            assert "block 3: arm N hash equals MB1 reference: yes" in lines


def test_phase_check_fails_a_stopped_phase(phase: Phase, tree: Tree) -> None:
    _stopped(
        phase("MB1", EVAL_AT="2", EVAL_CTL="18"), "MB1", "no run to grade, block 2"
    )
    for ran in _check(tree, "MB1", console="exit 1"):
        assert ran.code == 1
        fails = _fails(ran)
        assert fails[:2] == [
            f"FAIL console {tree.scratch}/MB1.console ends in exit 0",
            "FAIL STOP line: STOP no run to grade, block 2",
        ]
        assert "FAIL block 2 go rules pass" in fails
        assert "FAIL block 1 go rules pass" not in fails
        assert ran.out.splitlines()[-1] == f"CHECK FAILED: {len(fails)} items fail"


def test_phase_check_passes_a_resumed_phase(phase: Phase, tree: Tree) -> None:
    _stopped(
        phase("MB1", EVAL_AT="2", EVAL_CTL="18"), "MB1", "no run to grade, block 2"
    )
    _passed(phase("MB1", START_BLOCK="2"), "MB1")
    for ran in _check(tree, "MB1"):
        assert (ran.code, _fails(ran)) == (0, []), ran.out
        assert "NOTE 1 STOP lines in earlier script runs, before a resume" in ran.out
        for i in (1, 2):
            assert f"PASS script run {i}: clean at script start" in ran.out


@pytest.mark.parametrize("console", [None, "exit 1", "exit 0 later"])
def test_phase_check_needs_the_console_exit_line(
    phase: Phase, tree: Tree, console: str | None
) -> None:
    _passed(phase("P0"), "P0")
    for ran in _check(tree, "P0", console=console):
        assert ran.code == 1
        assert _fails(ran) == [f"FAIL console {tree.scratch}/P0.console ends in exit 0"]


@pytest.mark.parametrize("env", [{"PHASE": "X1"}, {"PHASE": "MB1"}])
def test_phase_check_refuses_a_bad_input(tree: Tree, env: dict[str, str]) -> None:
    # MB1 has no log in this SCRATCH.
    for bash in BASHES:
        e = {"SCRATCH": str(tree.scratch), **GIT_ENV, **env}
        ran = _helper(bash, "phase-check.sh", e, cwd=tree.root)
        assert (ran.code, ran.out) == (2, "")


def _log_lines(tree: Tree, name: str) -> list[str]:
    return (tree.scratch / name / "log.txt").read_text().splitlines()


def _write_log(tree: Tree, name: str, lines: list[str]) -> None:
    (tree.scratch / name / "log.txt").write_text("".join(f"{ln}\n" for ln in lines))


def test_phase_check_notes_a_b1_hash_that_differs_from_mb1(
    phase: Phase, tree: Tree
) -> None:
    (tree.scratch / "MB1").mkdir()
    (tree.scratch / "MB1/nref.sha256").write_text("sha256:" + "b" * 64 + "\n")
    _passed(phase("B1"), "B1")
    for ran in _check(tree, "B1"):
        assert (ran.code, _fails(ran)) == (0, []), ran.out
        for k in range(1, BLOCKS["B1"] + 1):
            assert (
                f"NOTE block {k} arm N hash differs from the MB1 reference,"
                " report it to the user"
            ) in ran.out.splitlines()


def test_phase_check_fails_a_b1_with_no_mb1_line(phase: Phase, tree: Tree) -> None:
    _passed(phase("B1"), "B1")
    for ran in _check(tree, "B1"):
        assert ran.code == 1
        want = [
            f"FAIL block {k} arm N hash equals MB1 reference line"
            for k in range(1, BLOCKS["B1"] + 1)
        ]
        assert _fails(ran) == want


def test_phase_check_passes_a_resume_with_no_block_start_check(
    phase: Phase, tree: Tree
) -> None:
    # The first run stops at block 2's clean check, before its inputs check.
    _stopped(
        phase("MB1", EVAL_AT="2", EVAL_CTL="18"), "MB1", "no run to grade, block 2"
    )
    lines = _log_lines(tree, "MB1")
    cut = lines.index(
        next(ln for ln in lines if ln.endswith(" MB1 block 2 of 2 starts"))
    )
    _write_log(tree, "MB1", [*lines[: cut + 1], f"{STAMP} MB1 STOP tree is not clean"])
    _passed(phase("MB1", START_BLOCK="2"), "MB1")
    assert not any(
        " MB1 inputs match block 1, block 2 start" in ln
        for ln in _log_lines(tree, "MB1")
    )
    for ran in _check(tree, "MB1"):
        assert (ran.code, _fails(ran)) == (0, []), ran.out
        assert "PASS block 2 inputs match block 1 at start or resume" in ran.out


def test_phase_check_notes_a_run_that_stopped_before_its_block(
    phase: Phase, tree: Tree
) -> None:
    _stopped(
        phase("MB1", EVAL_AT="2", EVAL_CTL="18"), "MB1", "no run to grade, block 2"
    )
    _stopped(
        phase("MB1", START_BLOCK="2", UV_FAIL="gateway-check"),
        "MB1",
        "gateway-check exit 3",
    )
    _passed(phase("MB1", START_BLOCK="2"), "MB1")
    for ran in _check(tree, "MB1"):
        assert (ran.code, _fails(ran)) == (0, []), ran.out
        lines = ran.out.splitlines()
        assert (
            "NOTE script run 2 stopped before a block start, so its start lines are"
            " not checked"
        ) in lines
        assert "PASS script run 3: gateway-check ok" in lines
        assert "NOTE 2 STOP lines in earlier script runs, before a resume" in lines


def test_phase_check_fails_a_block_run_without_its_start_lines(
    phase: Phase, tree: Tree
) -> None:
    _passed(phase("MB1"), "MB1")
    lines = _log_lines(tree, "MB1")
    _write_log(
        tree, "MB1", [ln for ln in lines if not ln.endswith(" MB1 gateway-check ok")]
    )
    for ran in _check(tree, "MB1"):
        assert ran.code == 1
        assert _fails(ran) == ["FAIL script run 1: gateway-check ok"]
