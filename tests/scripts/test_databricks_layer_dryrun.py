"""Behavior of scripts/runs/databricks-layer-dryrun.sh, offline, with a stub uv.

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
PREP = "databricks-layer-dryrun.sh"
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
printf '%s|%s|%s|%s|%s\\n' "$line" "${PHARMA_ENV_FILE-unset}" \\
  "${SSL_CERT_FILE-unset}" \\
  "${DATABRICKS_CONFIG_PROFILE-unset}" "${NEO4J_URI-unset}" >> "$UV_CALLS"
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
    """One finished script run: its exit code, output, log lines and uv calls.

    ``data_before`` is the MAIN_DATA listing from just before the run.
    """

    code: int
    out: str
    err: str
    log: list[str]
    calls: list[str]
    data_before: list[tuple[str, str]]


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


def _listing(folder: Path) -> list[tuple[str, str]]:
    """Every path under folder in sorted order, with a sha256 for each file."""
    return sorted(
        (
            str(p.relative_to(folder)),
            "link" if p.is_symlink() else _sha(p) if p.is_file() else "dir",
        )
        for p in folder.rglob("*")
    )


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
        before = _listing(tree.main_data)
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
            before,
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


def _untouched(ran: Ran, tree: Tree) -> None:
    """Every MAIN_DATA path and file is as before, and the run tree has no link."""
    assert ran.data_before
    assert _listing(tree.main_data) == ran.data_before
    assert not (tree.root / "data").exists() and not (tree.root / "data").is_symlink()
    assert not (tree.main_data / "semantic" / ".databricks.new").exists()


def _expected_log(tree: Tree, *, validate: bool = False, nsqld: int = 0) -> list[str]:
    r = tree.redeploy
    plan = _sha(tree.compile_src / "deploy_plan.json")
    sql = _sql_pin(tree.compile_src)
    yes = "yes" if validate else "no"
    return [
        f"prep: tree {tree.root}, HEAD {tree.sha}, tag {START_TAG}, "
        "approved sha match, clean, no data entry",
        f"manifest sha256 {_sha(tree.main_data / 'manifest.json')}, "
        f"manifest_hash {MANIFEST_HASH}",
        "uv sync locked offline",
        f"compile ok, compile.out sha256 {_sha(r / 'compile.out')}",
        f"compile snapshot {DSNAP}, genie {GREF}, match",
        f"pins: 2 sql files sha256 {sql}, deploy plan sha256 {plan}",
        f"delta report delta.txt sha256 {_sha(r / 'delta.txt')}, current {OSNAP}, "
        f"{nsqld} sql step lines differ, validate {yes}",
        "configured space id set",
        f"dry run ok, dry-run.out sha256 {_sha(r / 'dry-run.out')}",
        f"prep done, pins.txt sha256 {_sha(r / 'pins.txt')}, "
        "read delta.txt and the dry run before live",
    ]


def _expected_pins(tree: Tree, *, nsqld: int = 0) -> list[str]:
    r = tree.redeploy
    return [
        f"run_sha {tree.sha}",
        f"manifest_sha256 {_sha(tree.main_data / 'manifest.json')}",
        f"committed_snapshot {DSNAP}",
        f"committed_genie {GREF}",
        f"compile_snapshot {DSNAP}",
        f"compile_genie {GREF}",
        "sql_files 2",
        f"sql_sha256 {_sql_pin(tree.compile_src)}",
        f"plan_sha256 {_sha(tree.compile_src / 'deploy_plan.json')}",
        f"current_snapshot {OSNAP}",
        f"current_plan_sha256 {_sha(tree.current / 'deploy_plan.json')}",
        f"sql_step_lines_differ {nsqld}",
        f"delta_sha256 {_sha(r / 'delta.txt')}",
        f"dry_run_sha256 {_sha(r / 'dry-run.out')}",
        f"space_id_sha256 {SPACE_HASH}",
    ]


def _offline_only(ran: Ran, tree: Tree) -> None:
    """No call could reach Databricks, and MAIN_DATA and the run tree are as before."""
    assert _live(ran.calls) == []
    dbx = [c for c in ran.calls if c.startswith("run pharma-dbx ")]
    assert dbx
    for call in dbx:
        assert "--profile" not in call, call
        assert call.startswith("run pharma-dbx compile ") or "--dry-run" in call, call
    assert not any(
        c.startswith(
            (
                "run pharma-infra ",
                "run pharma-dbx genie-export ",
                "run pharma-dbx snapshot ",
            )
        )
        for c in ran.calls
    )
    _untouched(ran, tree)
    assert not (tree.redeploy / "deploy.out").exists()
    assert not (tree.redeploy / "live.started").exists()


def test_prep_runs_steps_1_to_5_and_writes_the_pins(run: Run, tree: Tree) -> None:
    ran = run(PREP)
    assert (ran.code, ran.err) == (0, ""), ran.log
    assert ran.log == _expected_log(tree)
    c = tree.redeploy / "compile"
    plan = f"--plan {c}/deploy_plan.json"
    assert [x for x in ran.calls if not x.startswith("run python ")] == [
        "sync --locked --offline",
        f"run pharma-dbx compile --manifest {tree.main_data}/manifest.json "
        f"--data {tree.main_data} --out {c}",
        *[f"run pharma-dbx deploy --dry-run {plan} {s}" for s in SECTIONS],
    ]
    assert (tree.redeploy / "pins.txt").read_text().splitlines() == _expected_pins(tree)
    assert not (tree.redeploy / "pins.tmp").exists()
    assert not (tree.redeploy / "space-id.sha256").exists()
    _offline_only(ran, tree)


@pytest.mark.parametrize("bash", BASHES)
def test_the_dry_run_parses(bash: str) -> None:
    done = subprocess_shell([bash, "-n", str(RUNS / PREP)], {}, capture=True)
    assert done.returncode == 0, (bash, done.stderr)


@pytest.mark.parametrize(
    ("change", "code", "message"),
    [
        ("approved sha", 2, "APPROVED_REDEPLOY_SHA is not RUN_SHA"),
        ("no tag", 2, f"no tag {START_TAG}"),
        ("dirty tree", 1, "the run tree is not clean at RUN_SHA"),
    ],
)
def test_prep_runs_the_gate_first(
    run: Run, tree: Tree, change: str, code: int, message: str
) -> None:
    settings: dict[str, str] = {}
    if change == "approved sha":
        settings["APPROVED_REDEPLOY_SHA"] = "0" * 40
    elif change == "no tag":
        _git(tree.root, "tag", "-d", START_TAG)
    else:
        (tree.root / "stray.txt").write_text("x\n")
    ran = run(PREP, **settings)
    assert (ran.code, ran.err, ran.log, ran.calls) == (
        code,
        REFUSED.format(PREP, message),
        [],
        [],
    )
    assert not tree.scratch.exists()


@pytest.mark.parametrize("plan", ["unchanged", "sql step changed"])
def test_prep_makes_no_live_call(run: Run, tree: Tree, plan: str) -> None:
    if plan == "sql step changed":
        old = {"steps": [{**BUILD_STEP, "sql": "create old"}, GENIE_STEP]}
        _write_json(tree.current / "deploy_plan.json", old)
    ran = run(PREP)
    assert ran.code == 0, ran.log
    _offline_only(ran, tree)


def test_prep_every_uv_run_gets_the_env_and_no_shell_neo4j(
    run: Run, tree: Tree
) -> None:
    ran = run(PREP)
    assert ran.code == 0, ran.log
    runs = [c for c in tree.calls.read_text().splitlines() if c.startswith("run ")]
    assert runs
    for call in runs:
        _, env_file, cert, profile, neo4j = call.split("|")
        assert (env_file, cert, profile, neo4j) == (
            str(tree.main_env),
            str(CERT),
            PROFILE,
            "unset",
        ), call


def test_prep_refuses_an_earlier_redeploy_folder(run: Run, tree: Tree) -> None:
    tree.redeploy.mkdir(parents=True)
    ran = run(PREP)
    assert (ran.code, ran.err, ran.log, ran.calls) == (
        1,
        REFUSED.format(PREP, f"{tree.redeploy} exists from an earlier redeploy"),
        [],
        [],
    )
    assert list(tree.redeploy.iterdir()) == []


# Stops in steps 1 to 5: no live call, MAIN_DATA untouched, no pins file.


def _offline_stop(ran: Ran, tree: Tree, message: str) -> None:
    _stopped(ran, message)
    assert _live(ran.calls) == []
    _untouched(ran, tree)
    assert not (tree.redeploy / "pins.txt").exists()


def test_prep_stops_on_a_manifest_mismatch(run: Run, tree: Tree) -> None:
    sha = _sha(tree.main_data / "manifest.json")
    ran = run(PREP, MANIFEST_SHA="a" * 64)
    _offline_stop(ran, tree, f"manifest sha256 {sha} is not MANIFEST_SHA")
    assert ran.calls == []


def test_prep_stops_on_a_manifest_hash_mismatch(run: Run, tree: Tree) -> None:
    _write_json(tree.main_data / "manifest.json", {"manifest_hash": "b" * 64})
    ran = run(PREP, MANIFEST_SHA=_sha(tree.main_data / "manifest.json"))
    _offline_stop(ran, tree, f"manifest_hash {'b' * 64} is not {MANIFEST_HASH}")
    assert ran.calls == []


@pytest.mark.parametrize(
    ("fail", "message"),
    [
        ("sync --locked --offline", "uv sync --locked --offline exit 3"),
        ("compile", "compile exit 3"),
        ("run python", "configured id hash"),
        ("deploy --dry-run", "dry run --only build exit 3"),
        ("--section genie", "dry run --section genie exit 3"),
    ],
)
def test_prep_stops_when_an_offline_tool_fails(
    run: Run, tree: Tree, fail: str, message: str
) -> None:
    _offline_stop(run(PREP, UV_FAIL=fail), tree, message)


def test_prep_stops_on_a_cert_bundle_hash(run: Run, tree: Tree) -> None:
    _offline_stop(run(PREP, PY_CERT=str(tree.main_env)), tree, "cert bundle hash")


@pytest.mark.parametrize("step", ["compile", "deploy --dry-run"])
def test_prep_stops_when_a_tool_changes_the_tree(
    run: Run, tree: Tree, step: str
) -> None:
    where = "compile" if step == "compile" else "dry run"
    _offline_stop(run(PREP, UV_DIRTY=step), tree, f"tree changed, {where}")


@pytest.mark.parametrize("part", ["layer_snapshot", "genie_space"])
def test_prep_stops_when_the_compile_differs_from_the_committed_snapshot(
    run: Run, tree: Tree, part: str
) -> None:
    snap, genie = (
        ("sha256:" + "c" * 64, GREF) if part == "layer_snapshot" else (DSNAP, "c" * 64)
    )
    _write_json(
        tree.compile_src / "snapshot.json",
        {"layer_snapshot": snap, "parts": {"genie_space": genie}},
    )
    message = (
        f"compile snapshot {snap} genie {genie}, "
        f"committed {DSNAP} genie {GREF}, no-match"
    )
    _offline_stop(run(PREP), tree, message)


def test_prep_stops_on_a_compile_with_no_sql_files(run: Run, tree: Tree) -> None:
    for f in (tree.compile_src / "sql").iterdir():
        f.unlink()
    _offline_stop(run(PREP), tree, "no sql files in the compile")


def test_prep_stops_on_a_bad_current_snapshot_shape(run: Run, tree: Tree) -> None:
    snap = tree.current / "snapshot.json"
    snap.write_text(snap.read_text().replace(OSNAP, OLD8))
    _offline_stop(run(PREP), tree, "current snapshot shape")
    assert json.loads(snap.read_text())["layer_snapshot"] == OLD8


# Read stops: a value the dry run reads is missing, so it logs a STOP line.


def _snapshot_without(part: str, snapshot: str, genie: str) -> dict[str, object]:
    """A snapshot.json value with the layer_snapshot or the Genie part left out."""
    if part == "layer_snapshot":
        return {"parts": {"genie_space": genie}}
    return {"layer_snapshot": snapshot, "parts": {}}


def test_prep_stops_on_a_manifest_with_no_manifest_hash(run: Run, tree: Tree) -> None:
    _write_json(tree.main_data / "manifest.json", {"manifest": "no hash"})
    ran = run(PREP, MANIFEST_SHA=_sha(tree.main_data / "manifest.json"))
    _offline_stop(ran, tree, "manifest_hash")
    assert ran.calls == []


@pytest.mark.parametrize(
    ("part", "message"),
    [("layer_snapshot", "arm D hash"), ("genie_space", "genie ref")],
)
def test_prep_stops_on_a_committed_snapshot_with_a_part_missing(
    run: Run, tree: Tree, part: str, message: str
) -> None:
    _write_json(
        tree.root / "semantic" / "databricks" / "snapshot.json",
        _snapshot_without(part, DSNAP, GREF),
    )
    _git(tree.root, "commit", "-q", "-am", f"committed snapshot without {part}")
    sha = _git(tree.root, "rev-parse", "HEAD")
    _git(tree.root, "tag", "-f", "-a", "-m", "start", START_TAG)
    _offline_stop(run(PREP, RUN_SHA=sha, APPROVED_REDEPLOY_SHA=sha), tree, message)


@pytest.mark.parametrize(
    ("part", "message"),
    [("layer_snapshot", "compile snapshot"), ("genie_space", "compile genie part")],
)
def test_prep_stops_on_a_compile_snapshot_with_a_part_missing(
    run: Run, tree: Tree, part: str, message: str
) -> None:
    _write_json(
        tree.compile_src / "snapshot.json", _snapshot_without(part, DSNAP, GREF)
    )
    _offline_stop(run(PREP), tree, message)


def test_prep_stops_on_a_compile_with_no_sql_folder(run: Run, tree: Tree) -> None:
    shutil.rmtree(tree.compile_src / "sql")
    _offline_stop(run(PREP), tree, "sql file count")


def test_prep_stops_on_a_compile_with_no_deploy_plan(run: Run, tree: Tree) -> None:
    (tree.compile_src / "deploy_plan.json").unlink()
    _offline_stop(run(PREP), tree, "plan hash")


def test_prep_stops_on_a_current_snapshot_with_no_layer_snapshot(
    run: Run, tree: Tree
) -> None:
    _write_json(
        tree.current / "snapshot.json",
        _snapshot_without("layer_snapshot", OSNAP, "f" * 64),
    )
    _offline_stop(run(PREP), tree, "current snapshot")


@pytest.mark.parametrize(
    ("plan", "message"), [("current", "old steps"), ("compile", "new steps")]
)
def test_prep_stops_on_a_plan_with_no_steps_array(
    run: Run, tree: Tree, plan: str, message: str
) -> None:
    folder = tree.current if plan == "current" else tree.compile_src
    _write_json(folder / "deploy_plan.json", {"plan": "no steps"})
    _offline_stop(run(PREP), tree, message)


def test_prep_stops_before_the_dry_run_on_an_unset_space_id(
    run: Run, tree: Tree
) -> None:
    ran = run(PREP, SPACE_HASH="unset")
    _offline_stop(
        ran, tree, "PHARMA_GENIE_SPACE_ID not set, deploy would create a new space"
    )
    assert not any(c.startswith("run pharma-dbx deploy ") for c in ran.calls)


# The delta report and the validate dry run.


def _delta(tree: Tree) -> list[str]:
    return (tree.redeploy / "delta.txt").read_text().splitlines()


def test_prep_delta_report_on_an_unchanged_plan(run: Run, tree: Tree) -> None:
    ran = run(PREP)
    assert ran.code == 0, ran.log
    plan = _sha(tree.compile_src / "deploy_plan.json")
    assert _delta(tree) == [
        f"current snapshot {OSNAP}, plan sha256 {plan}",
        f"compile snapshot {DSNAP}, plan sha256 {plan}",
        "removed or changed steps by section:",
        "added or changed steps by section:",
        "files:",
        "removed ./old_only.txt",
        "changed ./snapshot.json",
        "added ./sql/02_b.sql",
    ]
    assert not any(c.startswith("run pharma-dbx validate ") for c in ran.calls)


def test_prep_validates_as_a_dry_run_when_a_sql_step_changes(
    run: Run, tree: Tree
) -> None:
    old = {"steps": [{**BUILD_STEP, "sql": "create old"}, GENIE_STEP]}
    _write_json(tree.current / "deploy_plan.json", old)
    ran = run(PREP)
    assert ran.code == 0, ran.log
    assert ran.log == _expected_log(tree, validate=True, nsqld=2)
    delta = _delta(tree)
    i = delta.index("removed or changed steps by section:")
    assert [delta[i + 1].split(), delta[i + 3].split()] == [["1", "build", "sql"]] * 2
    assert "changed ./deploy_plan.json" in delta
    c = tree.redeploy / "compile"
    validates = [x for x in ran.calls if x.startswith("run pharma-dbx validate ")]
    assert validates == [
        f"run pharma-dbx validate --dry-run --plan {c}/deploy_plan.json"
    ]
    pins = (tree.redeploy / "pins.txt").read_text().splitlines()
    assert pins == _expected_pins(tree, nsqld=2)


def test_prep_does_not_validate_on_a_non_sql_change(run: Run, tree: Tree) -> None:
    old = {"steps": [BUILD_STEP, {**GENIE_STEP, "phase": "other"}]}
    _write_json(tree.current / "deploy_plan.json", old)
    ran = run(PREP)
    assert ran.code == 0, ran.log
    assert "0 sql step lines differ, validate no" in ran.log[6]
    assert not any(c.startswith("run pharma-dbx validate ") for c in ran.calls)


def test_prep_stops_when_the_validate_dry_run_fails(run: Run, tree: Tree) -> None:
    old = {"steps": [{**BUILD_STEP, "sql": "create old"}, GENIE_STEP]}
    _write_json(tree.current / "deploy_plan.json", old)
    ran = run(PREP, UV_FAIL="validate --dry-run")
    _offline_stop(ran, tree, "validate dry run exit 3")
    assert not any(c.startswith("run pharma-dbx deploy ") for c in ran.calls)
