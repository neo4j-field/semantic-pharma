"""Behavior of scripts/runs/databricks-layer-gate.sh, offline, with a stub uv.

The scripts run in a throwaway git repo holding a copy of scripts/runs and a
committed semantic/databricks/snapshot.json, with a fake MAIN_DATA beside it.
The stub uv logs every call and plays compile, dry run, deploy, grants,
genie-export and snapshot, so no test makes a live call. Each run has stdin
from /dev/null and a timeout, under the macOS /bin/bash 3.2 and a newer bash.
The helpers are copied, not shared, so each test file stands alone.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path

import pytest

from pharma_infra.core.context import subprocess_shell

RUNS = Path(__file__).resolve().parents[2] / "scripts" / "runs"
GATE = "databricks-layer-gate.sh"
# A test caller in the run tree: it sources the gate, runs rd_check and prints
# what rd_check set. The dry run and deploy tests check that each half runs
# the gate first, so these tests do not depend on either half.
CALLER = "gate-caller.sh"
CALLER_SH = """#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/databricks-layer-gate.sh"
rd_check
echo "gate ok $R $L $C $O $PINS $T $START_TAG"
"""
# A second caller: it runs rd_check and rd_env, then one uv run through E.
ENV_CALLER = "gate-env-caller.sh"
ENV_CALLER_SH = """#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/databricks-layer-gate.sh"
rd_check
rd_env
"${E[@]}" uv run probe < /dev/null
"""
SCRIPTS = [CALLER]
TIMEOUT = "/opt/homebrew/bin/timeout"
BASHES = [b for b in ("/bin/bash", "/opt/homebrew/bin/bash") if Path(b).exists()]
GIT_ENV = {
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.invalid",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.invalid",
}
START_TAG = "b1-start-2026-11-26"
MANIFEST_HASH = "f9650b5adcc4da9a63370820957fe2004717757728872e69ad968fe9317698f1"
_certifi = find_spec("certifi")
assert _certifi is not None and _certifi.origin is not None
# The run venv's certifi bundle, which benchmark-checks.sh's CERT_SHA pins.
CERT = Path(_certifi.origin).parent / "cacert.pem"
DSNAP = "sha256:" + "d" * 64
GREF = "e" * 64
OLD8 = "4a8003c3"
OSNAP = f"sha256:{OLD8}" + "0" * 56
SPACE_HASH = "5" * 64
PROFILE = "pharma-owner"
SQL_FILES = {"01_a.sql": "create a;\n", "02_b.sql": "create b;\n"}
BUILD_STEP = {"section": "build", "kind": "sql", "phase": "build", "sql": "create a"}
GENIE_STEP = {"section": "genie", "phase": "knowledge"}
PLAN = {"steps": [BUILD_STEP, GENIE_STEP]}
SECTIONS = ("--only build", "--only metadata", "--section domains", "--section genie")
REFUSED = "{}: {}. Nothing was logged.\n"

# A stub uv. It logs each call, with newlines folded, and the env values the
# script must set. A call holding UV_FAIL exits 3, and one holding UV_DIRTY
# leaves a stray file in the run tree. compile copies COMPILE_SRC to --out,
# the configured id call prints SPACE_HASH, genie-export writes --out and
# snapshot prints LIVE_PART as the Genie part. A live deploy prints DEPLOY_SAYS.
UV_STUB = """#!/bin/bash
set -euo pipefail
line="$(printf '%s' "$*" | tr '\\n' ' ')"
printf '%s|%s|%s|%s|%s|%s|%s\\n' "$line" "${PHARMA_ENV_FILE-unset}" \\
  "${SSL_CERT_FILE-unset}" \\
  "${DATABRICKS_CONFIG_PROFILE-unset}" "${NEO4J_URI-unset}" \\
  "${UV_OFFLINE-unset}" "${UV_LOCKED-unset}" >> "$UV_CALLS"
if [ -n "${UV_FAIL:-}" ] && [[ $line == *"$UV_FAIL"* ]]; then exit 3; fi
if [ -n "${UV_DIRTY:-}" ] && [[ $line == *"$UV_DIRTY"* ]]; then touch stray.txt; fi
out=""; prev=""
for a in "$@"; do if [ "$prev" = "--out" ]; then out="$a"; fi; prev="$a"; done
case "$line" in
  "run pharma-dbx compile "*) cp -R "$COMPILE_SRC" "$out"; echo compiled ;;
  "run python -I -c "*) echo "$SPACE_HASH" ;;
  "run pharma-dbx genie-export "*) echo '{"serialized_space": "{}"}' > "$out" ;;
  "run pharma-dbx snapshot "*)
    printf '{"layer_snapshot": "sha256:x", "parts": {"genie_space": "%s"}}\\n' \\
      "$LIVE_PART" ;;
  "run pharma-dbx deploy "*|"run pharma-dbx validate "*)
    echo "ran $line"
    if [[ $line != *--dry-run* ]] && [ -n "${DEPLOY_SAYS:-}" ]; then
      echo "$DEPLOY_SAYS"
    fi ;;
  *) echo "ran $line" ;;
esac
"""
# A stub run venv python: it prints PY_CERT as the certifi path.
PY_STUB = """#!/bin/bash
echo "$PY_CERT"
"""


@dataclass(frozen=True)
class Ran:
    """One finished script run: its exit code, output, log lines and uv calls."""

    code: int
    out: str
    err: str
    log: list[str]
    calls: list[str]


@dataclass(frozen=True)
class Tree:
    """A tagged run tree, with MAIN_DATA, scratch and the stub compile beside it."""

    root: Path
    main_data: Path
    scratch: Path
    main_env: Path
    compile_src: Path
    sha: str
    calls: Path

    @property
    def redeploy(self) -> Path:
        return self.scratch / "redeploy"

    @property
    def current(self) -> Path:
        return self.main_data / "semantic" / "databricks"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _stub(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)


def _git(repo: Path, *args: str) -> str:
    env = {"PATH": "/usr/bin:/bin", **GIT_ENV}
    done = subprocess_shell(["/usr/bin/git", "-C", str(repo), *args], env, capture=True)
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n")


def _compile(
    out: Path, *, snapshot: str, genie: str, plan: object, sql: Mapping[str, str]
) -> None:
    """Write a compile folder: snapshot.json, deploy_plan.json and sql/*.sql."""
    _write_json(
        out / "snapshot.json",
        {"layer_snapshot": snapshot, "parts": {"genie_space": genie}},
    )
    _write_json(out / "deploy_plan.json", plan)
    (out / "sql").mkdir(parents=True, exist_ok=True)
    for name, text in sql.items():
        (out / "sql" / name).write_text(text)


def _sql_pin(folder: Path) -> str:
    """The SQL pin: sha256 over sql/*.sql in C-locale name order."""
    files = sorted((folder / "sql").glob("*.sql"), key=lambda p: p.name.encode())
    return hashlib.sha256(b"".join(p.read_bytes() for p in files)).hexdigest()


@pytest.fixture
def tree(tmp_path: Path) -> Tree:
    base = tmp_path.resolve()
    root = base / "run"
    shutil.copytree(RUNS, root / "scripts" / "runs")
    _stub(root / "scripts" / "runs" / CALLER, CALLER_SH)
    _stub(root / "scripts" / "runs" / ENV_CALLER, ENV_CALLER_SH)
    _write_json(
        root / "semantic" / "databricks" / "snapshot.json",
        {"layer_snapshot": DSNAP, "parts": {"genie_space": GREF}},
    )
    (root / ".gitignore").write_text(".venv/\n/data/\n")
    _git(root, "init", "-q", "-b", "main")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "base")
    sha = _git(root, "rev-parse", "HEAD")
    _git(root, "tag", "-a", "-m", "start", START_TAG)
    _stub(root / ".venv" / "bin" / "python", PY_STUB)
    _stub(base / "bin" / "uv", UV_STUB)
    main_data = base / "main-data"
    _write_json(main_data / "manifest.json", {"manifest_hash": MANIFEST_HASH})
    current = main_data / "semantic" / "databricks"
    _compile(
        current,
        snapshot=OSNAP,
        genie="f" * 64,
        plan=PLAN,
        sql={"01_a.sql": "create a;\n"},
    )
    (current / "old_only.txt").write_text("only in the current compile\n")
    compile_src = base / "compile-src"
    _compile(compile_src, snapshot=DSNAP, genie=GREF, plan=PLAN, sql=SQL_FILES)
    main_env = base / "main.env"
    main_env.write_text("# not a real .env\n")
    return Tree(
        root, main_data, base / "scratch", main_env, compile_src, sha, base / "uv.calls"
    )


Run = Callable[..., Ran]


@pytest.fixture(params=BASHES)
def run(request: pytest.FixtureRequest, tree: Tree) -> Run:
    """Run one of the tree's redeploy scripts with the usual settings.

    ``settings`` adds or replaces settings, and ``drop`` removes some.
    ``CWD`` picks another folder to run in. The log holds every line in
    log.txt, and calls holds every uv call since the calls file was made.
    """
    bash: str = request.param

    def go(script: str, *, drop: Sequence[str] = (), **settings: str) -> Ran:
        cwd = Path(settings.pop("CWD", str(tree.root)))
        env = {
            "SCRATCH": str(tree.scratch),
            "RUN_SHA": tree.sha,
            "APPROVED_REDEPLOY_SHA": tree.sha,
            "MAIN_ENV": str(tree.main_env),
            "MAIN_DATA": str(tree.main_data),
            "MANIFEST_SHA": _sha(tree.main_data / "manifest.json"),
            "DBX_PROFILE": PROFILE,
            "PATH": f"{tree.root.parent / 'bin'}:/usr/bin:/bin",
            "UV_CALLS": str(tree.calls),
            "PY_CERT": str(CERT),
            "COMPILE_SRC": str(tree.compile_src),
            "SPACE_HASH": SPACE_HASH,
            "LIVE_PART": GREF,
            "NEO4J_URI": "bolt://shell",
            **GIT_ENV,
            **settings,
        }
        for key in drop:
            del env[key]
        path = tree.root / "scripts" / "runs" / script
        wrap = 'cd "$0" && exec "$@" < /dev/null'
        command = [TIMEOUT, "60", bash, "-c", wrap, str(cwd), bash, str(path)]
        done = subprocess_shell(command, env, capture=True)
        log = tree.redeploy / "log.txt"
        lines = log.read_text().splitlines() if log.exists() else []
        calls = tree.calls.read_text().splitlines() if tree.calls.exists() else []
        # Drop the timestamp, so a test compares only the text after it.
        return Ran(
            done.returncode,
            done.stdout,
            done.stderr,
            [ln.split(" ", 1)[1] for ln in lines],
            [c.split("|", 1)[0] for c in calls],
        )

    return go


def _live(calls: Sequence[str]) -> list[str]:
    """The calls that would reach Databricks: deploy, validate, grants, export."""
    return [
        c
        for c in calls
        if c.startswith(("run pharma-infra ", "run pharma-dbx genie-export "))
        or (
            c.startswith(("run pharma-dbx deploy ", "run pharma-dbx validate "))
            and "--dry-run" not in c
        )
    ]


def _stopped(ran: Ran, message: str) -> None:
    assert (ran.code, ran.log[-1]) == (1, f"STOP {message}"), ran.log


def _untouched(tree: Tree) -> None:
    """MAIN_DATA still holds the current compile, and the run tree has no link."""
    assert (
        json.loads((tree.current / "snapshot.json").read_text())["layer_snapshot"]
        == OSNAP
    )
    assert not (tree.root / "data").exists() and not (tree.root / "data").is_symlink()
    assert not (tree.main_data / "semantic" / ".databricks.new").exists()


def _gated(ran: Ran, tree: Tree, script: str, message: str) -> None:
    """A start gate failure: exit 2, one stderr line, nothing logged or made."""
    assert (ran.code, ran.err, ran.log, ran.calls) == (
        2,
        REFUSED.format(script, message),
        [],
        [],
    )
    assert not tree.scratch.exists()


def _refused(ran: Ran, tree: Tree, script: str, message: str) -> None:
    """A check before the first log line: exit 1, one stderr line, nothing ran."""
    assert (ran.code, ran.err, ran.log, ran.calls) == (
        1,
        REFUSED.format(script, message),
        [],
        [],
    )
    assert not tree.scratch.exists()


@pytest.mark.parametrize("bash", BASHES)
def test_the_gate_parses(bash: str) -> None:
    done = subprocess_shell([bash, "-n", str(RUNS / GATE)], {}, capture=True)
    assert done.returncode == 0, (bash, done.stderr)


@pytest.mark.parametrize("bash", BASHES)
def test_sourcing_the_gate_only_defines(bash: str, tmp_path: Path) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    body = (
        'cd "$0" && set -euo pipefail && source "$1" '
        "&& declare -F rd_check rd_step rd_stop rd_pins rd_pin_value > /dev/null "
        '&& echo "ok ${R-unset} ${L-unset} ${PINS-unset} ${#RD_SECTIONS[@]}"'
    )
    command = [TIMEOUT, "60", bash, "-c", body, str(empty), str(RUNS / GATE)]
    done = subprocess_shell(command, {"PATH": "/usr/bin:/bin"}, capture=True)
    assert (done.returncode, done.stdout, done.stderr) == (
        0,
        "ok unset unset unset 4\n",
        "",
    )
    assert list(empty.iterdir()) == []


def _passed(ran: Ran, tree: Tree) -> None:
    """rd_check passed: it set the paths, logged nothing and made nothing."""
    r = tree.redeploy
    o = tree.current
    out = (
        f"gate ok {r} {r}/log.txt {r}/compile {o} {r}/pins.txt {TIMEOUT} {START_TAG}\n"
    )
    assert (ran.code, ran.out, ran.err, ran.calls) == (0, out, "", [])
    assert not tree.scratch.exists()


@pytest.mark.parametrize("script", SCRIPTS)
def test_gate_passes_on_a_clean_tagged_tree(run: Run, tree: Tree, script: str) -> None:
    _passed(run(script), tree)


# The start gate: APPROVED_REDEPLOY_SHA, then the tag.


@pytest.mark.parametrize("script", SCRIPTS)
@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("", "APPROVED_REDEPLOY_SHA is not set"),
        ("abc1234", "APPROVED_REDEPLOY_SHA is not 40 lowercase hex"),
        ("upper", "APPROVED_REDEPLOY_SHA is not 40 lowercase hex"),
        ("padded", "APPROVED_REDEPLOY_SHA is not 40 lowercase hex"),
        ("other", "APPROVED_REDEPLOY_SHA is not RUN_SHA"),
    ],
)
def test_gate_refuses_an_approved_sha(
    run: Run, tree: Tree, script: str, value: str, message: str
) -> None:
    approved = {"upper": tree.sha.upper(), "padded": f"{tree.sha} ", "other": "0" * 40}
    ran = run(script, APPROVED_REDEPLOY_SHA=approved.get(value, value))
    _gated(ran, tree, script, message)


@pytest.mark.parametrize("script", SCRIPTS)
def test_gate_refuses_an_unset_approved_sha(run: Run, tree: Tree, script: str) -> None:
    ran = run(script, drop=["APPROVED_REDEPLOY_SHA"])
    _gated(ran, tree, script, "APPROVED_REDEPLOY_SHA is not set")


@pytest.mark.parametrize("script", SCRIPTS)
@pytest.mark.parametrize("change", ["no tag", "a branch only", "tag on another commit"])
def test_gate_refuses_without_the_tag_on_run_sha(
    run: Run, tree: Tree, script: str, change: str
) -> None:
    message = f"no tag {START_TAG}"
    if change == "tag on another commit":
        other = _git(tree.root, "commit-tree", "HEAD^{tree}", "-m", "other")
        _git(tree.root, "tag", "-f", "-a", "-m", "start", START_TAG, other)
        message = f"tag {START_TAG} is not RUN_SHA"
    else:
        _git(tree.root, "tag", "-d", START_TAG)
    if change == "a branch only":
        _git(tree.root, "branch", START_TAG)
    _gated(run(script), tree, script, message)


@pytest.mark.parametrize("script", SCRIPTS)
def test_gate_needs_lib_to_set_the_tag(run: Run, tree: Tree, script: str) -> None:
    lib = tree.root / "scripts" / "runs" / "benchmark-checks.sh"
    lib.write_text(lib.read_text().replace(f"START_TAG={START_TAG}\n", ""))
    _git(tree.root, "commit", "-q", "-am", "benchmark-checks.sh without START_TAG")
    sha = _git(tree.root, "rev-parse", "HEAD")
    _git(tree.root, "tag", "-f", "-a", "-m", "start", START_TAG)
    ran = run(script, RUN_SHA=sha, APPROVED_REDEPLOY_SHA=sha)
    _gated(ran, tree, script, "benchmark-checks.sh sets no START_TAG")


# benchmark-checks.sh runs only after the tree checks pass. This tail shows
# that benchmark-checks.sh ran: it writes a stderr line and makes SCRATCH.
LIB_RAN = '\necho LIB_RAN >&2\nmkdir -p "$SCRATCH" && touch "$SCRATCH/lib-ran"\n'


def _show_lib_ran(tree: Tree) -> None:
    lib = tree.root / "scripts" / "runs" / "benchmark-checks.sh"
    lib.write_text(lib.read_text() + LIB_RAN)


@pytest.mark.parametrize("script", SCRIPTS)
def test_gate_does_not_source_a_changed_lib_on_a_dirty_tree(
    run: Run, tree: Tree, script: str
) -> None:
    _show_lib_ran(tree)
    _refused(run(script), tree, script, "the run tree is not clean at RUN_SHA")


@pytest.mark.parametrize("script", SCRIPTS)
def test_gate_does_not_source_a_changed_lib_on_a_new_head(
    run: Run, tree: Tree, script: str
) -> None:
    _show_lib_ran(tree)
    _git(tree.root, "commit", "-q", "-am", "benchmark-checks.sh that shows it ran")
    _refused(run(script), tree, script, f"HEAD is not RUN_SHA {tree.sha}")


@pytest.mark.parametrize(
    "shell", [{}, {"UV_OFFLINE": "0", "UV_LOCKED": "0"}], ids=["unset", "shell 0"]
)
def test_gate_env_runs_uv_offline_and_locked(
    run: Run, tree: Tree, shell: dict[str, str]
) -> None:
    ran = run(ENV_CALLER, **shell)
    assert (ran.code, ran.err) == (0, ""), ran.err
    assert tree.calls.read_text().splitlines() == [
        f"run probe|{tree.main_env}|{CERT}|{PROFILE}|unset|1|1"
    ]


@pytest.mark.parametrize("script", SCRIPTS)
def test_gate_passes_on_a_lightweight_tag(run: Run, tree: Tree, script: str) -> None:
    _git(tree.root, "tag", "-f", START_TAG)
    _passed(run(script), tree)


@pytest.mark.parametrize("bash", BASHES)
@pytest.mark.parametrize(
    ("pins", "code", "out"),
    [
        ("a 1\nb 2\n", 0, "2\n"),
        ("a 1\n", 1, ""),
        ("a 1\nb 2\nb 3\n", 1, ""),
        ("a 1\nb\n", 1, ""),
        ("a 1\nb 2 3\n", 1, ""),
    ],
    ids=["one", "missing", "duplicate", "no value", "two values"],
)
def test_pin_value_needs_exactly_one_line_with_one_value(
    bash: str, tmp_path: Path, pins: str, code: int, out: str
) -> None:
    (tmp_path / "pins.txt").write_text(pins)
    body = 'set -euo pipefail && source "$1" && PINS="$0/pins.txt" && rd_pin_value b'
    gate = str(RUNS / GATE)
    command = [TIMEOUT, "60", bash, "-c", body, str(tmp_path), gate]
    done = subprocess_shell(command, {"PATH": "/usr/bin:/bin"}, capture=True)
    assert (done.returncode, done.stdout, done.stderr) == (code, out, "")


# Checks before the first log line: exit 1, nothing logged, no uv call.


@pytest.mark.parametrize("script", SCRIPTS)
@pytest.mark.parametrize(
    "missing",
    ["SCRATCH", "RUN_SHA", "MAIN_ENV", "MAIN_DATA", "MANIFEST_SHA", "DBX_PROFILE"],
)
def test_gate_needs_each_setting(
    run: Run, tree: Tree, script: str, missing: str
) -> None:
    _refused(run(script, drop=[missing]), tree, script, f"{missing} is not set")


@pytest.mark.parametrize("script", SCRIPTS)
def test_gate_refuses_a_bad_input_or_tree(run: Run, tree: Tree, script: str) -> None:
    other = "1" * 40
    cases = [
        ("RUN_SHA is not 40 lowercase hex", run(script, RUN_SHA=tree.sha.upper())),
        (
            f"HEAD is not RUN_SHA {other}",
            run(script, RUN_SHA=other, APPROVED_REDEPLOY_SHA=other),
        ),
        ("no MAIN_ENV file", run(script, MAIN_ENV=str(tree.root.parent / "no.env"))),
        ("MAIN_DATA is not an absolute path", run(script, MAIN_DATA="main-data")),
        ("no manifest in MAIN_DATA", run(script, MAIN_DATA=str(tree.root.parent))),
        ("MANIFEST_SHA is not 64 lowercase hex", run(script, MANIFEST_SHA="A" * 64)),
        (
            f"run scripts/runs/{script} from the run tree root",
            run(script, CWD=str(tree.root / "scripts")),
        ),
    ]
    for message, ran in cases:
        _refused(ran, tree, script, message)


@pytest.mark.parametrize("script", SCRIPTS)
def test_gate_refuses_a_missing_current_compile(
    run: Run, tree: Tree, script: str
) -> None:
    (tree.current / "deploy_plan.json").unlink()
    _refused(run(script), tree, script, "no current compile in MAIN_DATA")


@pytest.mark.parametrize("script", SCRIPTS)
def test_gate_refuses_a_dirty_tree(run: Run, tree: Tree, script: str) -> None:
    (tree.root / "stray.txt").write_text("x\n")
    _refused(run(script), tree, script, "the run tree is not clean at RUN_SHA")


@pytest.mark.parametrize("script", SCRIPTS)
@pytest.mark.parametrize("kind", ["folder", "link"])
def test_gate_refuses_a_data_entry(
    run: Run, tree: Tree, script: str, kind: str
) -> None:
    data = tree.root / "data"
    if kind == "folder":
        data.mkdir()
        (data / "x").write_text("ignored\n")
    else:
        data.symlink_to(tree.main_data)
    _refused(run(script), tree, script, "the run tree has a data entry")
