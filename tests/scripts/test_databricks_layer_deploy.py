"""Behavior of scripts/runs/databricks-layer-deploy.sh, offline, with stub commands.

Each test builds prep's outputs in the redeploy folder and writes pins.txt
with the gate's own rd_pins, so these tests do not depend on the dry run
script. The one exception runs the real dry run script first, to show that
its pins.txt is what this script checks. The stub uv and the stub venv
python log every call, so a test can
show that a stop made no call. Each run has stdin from /dev/null and a
timeout, under the macOS /bin/bash 3.2 and a newer bash. The helpers are
copied, not shared, so each test file stands alone.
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
LIVE = "databricks-layer-deploy.sh"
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
# The gate's RD_MANIFEST_HASH, which the dry run checks in MAIN_DATA's manifest.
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
PLAN = {"steps": [{"section": "build", "kind": "sql", "sql": "create a"}]}
SECTIONS = ("--only build", "--only metadata", "--section domains", "--section genie")
# Prep's step lists, one "sha<TAB>kind" line per step, as rd_nsqld reads them.
STEPS = "aaa\tsql\nbbb\tgenie\n"
CHANGED_SQL = "aa0\tsql\nbbb\tgenie\n"
# The outputs of a live attempt. Prep writes none of them.
LIVE_OUTPUTS = (
    "deploy.out",
    "deploy.err",
    "grants.out",
    "genie-export.out",
    "genie-live.json",
    "genie-check.out",
    "space-id.sha256",
)
REFUSED = f"{LIVE}: {{}}. Nothing was logged.\n"
PREP_LOG = ["prep: pins written"]

# A stub uv. It logs each call and the env values the script must set. A call
# holding UV_FAIL exits 3, and one holding UV_DIRTY leaves a stray file in the
# run tree, and one holding UV_EDIT writes EDIT_TEXT over EDIT_FILE. compile
# copies COMPILE_SRC to --out, the configured id call prints SPACE_HASH,
# genie-export writes --out, or with GENIE_SAY prints it on stdout and stderr
# and exits 1, genie-check prints a match, or with GENIE_DIFFERS a difference
# and exits 1, and a deploy prints DEPLOY_SAYS.
UV_STUB = """#!/bin/bash
set -euo pipefail
line="$(printf '%s' "$*" | tr '\\n' ' ')"
printf '%s|%s|%s|%s|%s\\n' "$line" "${PHARMA_ENV_FILE-unset}" \\
  "${SSL_CERT_FILE-unset}" \\
  "${DATABRICKS_CONFIG_PROFILE-unset}" "${NEO4J_URI-unset}" >> "$UV_CALLS"
if [ -n "${UV_FAIL:-}" ] && [[ $line == *"$UV_FAIL"* ]]; then exit 3; fi
if [ -n "${UV_DIRTY:-}" ] && [[ $line == *"$UV_DIRTY"* ]]; then touch stray.txt; fi
if [ -n "${UV_EDIT:-}" ] && [[ $line == *"$UV_EDIT"* ]]; then
  printf '%s\\n' "$EDIT_TEXT" > "$EDIT_FILE"
fi
out=""; prev=""
for a in "$@"; do if [ "$prev" = "--out" ]; then out="$a"; fi; prev="$a"; done
case "$line" in
  "run pharma-dbx compile "*) cp -R "$COMPILE_SRC" "$out"; echo compiled ;;
  "run python -I -c "*) echo "$SPACE_HASH" ;;
  "run pharma-dbx genie-export "*)
    if [ -n "${GENIE_SAY:-}" ]; then
      echo "$GENIE_SAY"; echo "$GENIE_SAY" >&2; exit 1
    fi
    echo '{"serialized_space": "{}"}' > "$out" ;;
  "run pharma-dbx genie-check "*)
    if [ -n "${GENIE_DIFFERS:-}" ]; then
      echo "genie content differs at 1 paths"; echo '$.config: value differs'; exit 1
    fi
    echo "genie content match" ;;
  "run pharma-dbx deploy "*) echo "ran $line"; echo "${DEPLOY_SAYS:-}" ;;
  "run pharma-infra databricks grants")
    echo "ERROR: Confirmation needed, stdin is not a terminal. Re-run with --yes." >&2
    exit 1 ;;
  *) echo "ran $line" ;;
esac
"""
# A stub run venv python: it logs the call and prints PY_CERT as the certifi path.
PY_STUB = """#!/bin/bash
echo "venv python $*|" >> "$UV_CALLS"
echo "$PY_CERT"
"""


@dataclass(frozen=True)
class Ran:
    """One finished run: exit code, output, log lines and uv or python calls."""

    code: int
    out: str
    err: str
    log: list[str]
    calls: list[str]


@dataclass(frozen=True)
class Tree:
    """A tagged run tree, with MAIN_DATA, scratch and prep's outputs beside it."""

    root: Path
    main_data: Path
    scratch: Path
    main_env: Path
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


def _compile(out: Path, *, snapshot: str, genie: str, sql: Mapping[str, str]) -> None:
    """Write a compile folder: snapshot.json, deploy_plan.json and sql/*.sql."""
    _write_json(
        out / "snapshot.json",
        {"layer_snapshot": snapshot, "parts": {"genie_space": genie}},
    )
    _write_json(out / "deploy_plan.json", PLAN)
    (out / "sql").mkdir(parents=True, exist_ok=True)
    for name, text in sql.items():
        (out / "sql" / name).write_text(text)


def _prep(
    tree: Tree, *, snapshot: str = DSNAP, genie: str = GREF, new_steps: str = STEPS
) -> None:
    """Write prep's outputs, then pins.txt with the gate's own rd_pins."""
    r = tree.redeploy
    _compile(r / "compile", snapshot=snapshot, genie=genie, sql=SQL_FILES)
    (r / "delta.txt").write_text("delta report\n")
    (r / "dry-run.out").write_text("dry run\n")
    (r / "steps-old.tsv").write_text(STEPS)
    (r / "steps-new.tsv").write_text(new_steps)
    (r / "log.txt").write_text(f"2026-11-25T00:00:00Z {PREP_LOG[0]}\n")
    body = (
        'cd "$0" && set -euo pipefail && source scripts/runs/databricks-layer-gate.sh '
        '&& R="$1" C="$1/compile" O="$2" MAIN_DATA="$3" CFG="$4" '
        '&& rd_pins > "$1/pins.txt"'
    )
    args = [str(tree.root), str(r), str(tree.current), str(tree.main_data), SPACE_HASH]
    command = [TIMEOUT, "60", "/bin/bash", "-c", body, *args]
    done = subprocess_shell(command, {"PATH": "/usr/bin:/bin"}, capture=True)
    assert done.returncode == 0, done.stderr


def _make_tree(tmp_path: Path) -> Tree:
    """A tagged run tree, MAIN_DATA and the stubs, with no redeploy folder yet."""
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
    _compile(current, snapshot=OSNAP, genie="f" * 64, sql={"01_a.sql": "old;\n"})
    (current / "old_only.txt").write_text("only in the current compile\n")
    main_env = base / "main.env"
    main_env.write_text("# not a real .env\n")
    return Tree(root, main_data, base / "scratch", main_env, sha, base / "uv.calls")


@pytest.fixture
def tree(tmp_path: Path) -> Tree:
    made = _make_tree(tmp_path)
    _prep(made)
    return made


def _go(tree: Tree, bash: str, script: str, settings: Mapping[str, str]) -> Ran:
    """Run one of the tree's scripts with the usual settings.

    ``settings`` adds or replaces settings. The log holds every line in
    log.txt, and calls holds every uv and venv python call.
    """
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
        "SPACE_HASH": SPACE_HASH,
        "NEO4J_URI": "bolt://shell",
        **GIT_ENV,
        **settings,
    }
    path = tree.root / "scripts" / "runs" / script
    wrap = 'cd "$0" && exec "$@" < /dev/null'
    command = [TIMEOUT, "60", bash, "-c", wrap, str(tree.root), bash, str(path)]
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


Run = Callable[..., Ran]


@pytest.fixture(params=BASHES)
def run(request: pytest.FixtureRequest, tree: Tree) -> Run:
    """Run the tree's deploy script, with settings added or replaced."""
    bash: str = request.param

    def go(**settings: str) -> Ran:
        return _go(tree, bash, LIVE, settings)

    return go


def _live(calls: Sequence[str]) -> list[str]:
    """The calls that would reach Databricks: validate, deploy, grants, export."""
    starts = (
        "run pharma-dbx validate ",
        "run pharma-dbx deploy ",
        "run pharma-infra ",
        "run pharma-dbx genie-export ",
    )
    return [c for c in calls if c.startswith(starts)]


def _untouched(tree: Tree) -> None:
    """No swap ran, no backup was made, and the run tree has no link."""
    snap = json.loads((tree.current / "snapshot.json").read_text())
    assert snap["layer_snapshot"] != DSNAP
    assert list(tree.redeploy.glob("before-*")) == []
    assert not (tree.root / "data").exists() and not (tree.root / "data").is_symlink()
    assert not (tree.main_data / "semantic" / ".databricks.new").exists()


def _refused(ran: Ran, tree: Tree, code: int, message: str) -> None:
    """Refused before any call: one stderr line, prep's log as it was."""
    assert (ran.code, ran.err, ran.log, ran.calls) == (
        code,
        REFUSED.format(message),
        PREP_LOG,
        [],
    )
    _untouched(tree)


def _stopped(ran: Ran, tree: Tree, message: str) -> None:
    assert (ran.code, ran.log[-1]) == (1, f"STOP {message}"), ran.log
    _untouched(tree)
    assert not (tree.redeploy / "space-id.sha256").exists()


def _no_live(ran: Ran, tree: Tree, message: str) -> None:
    """Stopped before the first live call, so no live output was written."""
    _stopped(ran, tree, message)
    assert _live(ran.calls) == []
    assert [f for f in LIVE_OUTPUTS if (tree.redeploy / f).exists()] == []


def _expected_log(tree: Tree, *, nsqld: int = 0) -> list[str]:
    r = tree.redeploy
    backup = r / f"before-{OLD8}"
    lines = [
        *PREP_LOG,
        f"live: tree {tree.root}, HEAD {tree.sha}, tag {START_TAG}, "
        "approved sha match, clean, no data entry, no live output in the folder",
        f"pins match prep, pins.txt sha256 {_sha(r / 'pins.txt')}, "
        f"{nsqld} sql step lines differ",
        "no data entry, grants will read the committed Genie space",
    ]
    if nsqld:
        lines.append("validate ok")
    lines += [f"deploy {s} ok" for s in SECTIONS]
    lines += [
        f"deploy ok, no created Genie line, deploy.out sha256 {_sha(r / 'deploy.out')}",
        f"grants ok, grants.out sha256 {_sha(r / 'grants.out')}",
        "live Genie content matches the compile, "
        f"genie-check.out sha256 {_sha(r / 'genie-check.out')}",
        f"backup {backup}, snapshot {OSNAP}, "
        f"plan sha256 {_sha(backup / 'deploy_plan.json')}",
        "data linked to MAIN_DATA, plan, sql and snapshot pins match",
    ]
    return lines


@pytest.mark.parametrize("bash", BASHES)
def test_the_deploy_script_parses(bash: str) -> None:
    done = subprocess_shell([bash, "-n", str(RUNS / LIVE)], {}, capture=True)
    assert done.returncode == 0, (bash, done.stderr)


def test_deploy_runs_steps_6_and_7_and_swaps_with_a_backup(
    run: Run, tree: Tree
) -> None:
    ran = run()
    assert (ran.code, ran.err) == (0, ""), ran.log
    assert ran.log == _expected_log(tree)
    c = tree.redeploy / "compile"
    plan = f"--plan {c}/deploy_plan.json --profile {PROFILE}"
    export = tree.redeploy / "genie-live.json"
    assert ran.calls[0] == "venv python -I -c import certifi; print(certifi.where())"
    assert ran.calls[1].startswith("run python -I -c ") and "load_env" in ran.calls[1]
    assert ran.calls[2:] == [
        *[f"run pharma-dbx deploy {plan} {s}" for s in SECTIONS],
        "run pharma-infra databricks grants --yes",
        f"run pharma-dbx genie-export --profile {PROFILE} --out {export}",
        f"run pharma-dbx genie-check --dir {c} --live {export}",
    ]
    assert (tree.redeploy / "genie-check.out").read_text() == "genie content match\n"
    backup = tree.redeploy / f"before-{OLD8}"
    assert json.loads((backup / "snapshot.json").read_text())["layer_snapshot"] == OSNAP
    assert (backup / "old_only.txt").is_file()
    assert sorted(p.name for p in (tree.current / "sql").iterdir()) == list(SQL_FILES)
    link = tree.root / "data"
    assert link.is_symlink() and str(link.readlink()) == str(tree.main_data)
    # The space id file holds only the id's sha256, never the id.
    assert (tree.redeploy / "space-id.sha256").read_text() == f"{SPACE_HASH}\n"
    assert not (tree.main_data / "semantic" / ".databricks.new").exists()


def test_every_uv_run_gets_the_env_and_no_shell_neo4j(run: Run, tree: Tree) -> None:
    assert run().code == 0
    runs = [c for c in tree.calls.read_text().splitlines() if c.startswith("run ")]
    assert len(runs) == 8
    for call in runs:
        assert call.split("|")[1:] == [str(tree.main_env), str(CERT), PROFILE, "unset"]


@pytest.mark.parametrize("bash", BASHES)
@pytest.mark.parametrize("changed", [None, "delta.txt"])
def test_deploy_checks_the_pins_the_real_dry_run_wrote(
    tmp_path: Path, bash: str, changed: str | None
) -> None:
    fresh = _make_tree(tmp_path)
    src = tmp_path / "compile-src"
    _compile(src, snapshot=DSNAP, genie=GREF, sql=SQL_FILES)
    prep = _go(fresh, bash, PREP, {"COMPILE_SRC": str(src)})
    assert (prep.code, prep.err) == (0, ""), prep.log
    assert prep.log[-1].startswith("prep done, pins.txt sha256 "), prep.log
    # Keep only the deploy script's calls.
    fresh.calls.unlink()
    if changed:
        (fresh.redeploy / changed).write_text("edited after prep\n")
    ran = _go(fresh, bash, LIVE, {})
    if changed:
        _no_live(ran, fresh, "pins on disk differ from prep's pins.txt")
        return
    assert (ran.code, ran.err) == (0, ""), ran.log
    assert ran.log[len(prep.log) :] == _expected_log(fresh)[len(PREP_LOG) :]


# Refusals before any uv or python call.


@pytest.mark.parametrize("missing", ["pins", "folder"])
def test_deploy_refuses_without_prep(run: Run, tree: Tree, missing: str) -> None:
    if missing == "pins":
        (tree.redeploy / "pins.txt").unlink()
    else:
        shutil.rmtree(tree.redeploy)
    ran = run()
    pins = tree.redeploy / "pins.txt"
    message = f"no {pins}, run databricks-layer-dryrun.sh first"
    assert (ran.code, ran.err, ran.calls) == (1, REFUSED.format(message), [])
    assert ran.log == ([] if missing == "folder" else PREP_LOG)


@pytest.mark.parametrize(
    ("change", "code", "message"),
    [
        ("approved sha", 2, "APPROVED_REDEPLOY_SHA is not RUN_SHA"),
        ("tag deleted", 2, f"no tag {START_TAG}"),
        ("tag moved", 2, f"tag {START_TAG} is not RUN_SHA"),
        ("dirty tree", 1, "the run tree is not clean at RUN_SHA"),
        ("data link", 1, "the run tree has a data entry"),
    ],
)
def test_deploy_reruns_the_gate_after_prep(
    run: Run, tree: Tree, change: str, code: int, message: str
) -> None:
    settings: dict[str, str] = {}
    if change == "approved sha":
        settings["APPROVED_REDEPLOY_SHA"] = "0" * 40
    elif change == "tag deleted":
        _git(tree.root, "tag", "-d", START_TAG)
    elif change == "tag moved":
        other = _git(tree.root, "commit-tree", "HEAD^{tree}", "-m", "other")
        _git(tree.root, "tag", "-f", "-a", "-m", "start", START_TAG, other)
    elif change == "dirty tree":
        (tree.root / "stray.txt").write_text("x\n")
    else:
        (tree.root / "data").symlink_to(tree.main_data)
    ran = run(**settings)
    (tree.root / "data").unlink(missing_ok=True)
    _refused(ran, tree, code, message)


def _leftover(r: Path, name: str, kind: str) -> None:
    if kind == "file":
        (r / name).write_text("from an earlier attempt\n")
    else:
        (r / name).symlink_to(r / "gone")


@pytest.mark.parametrize("kind", ["file", "dangling link"])
@pytest.mark.parametrize("name", LIVE_OUTPUTS)
def test_deploy_refuses_a_folder_with_live_output(
    run: Run, tree: Tree, name: str, kind: str
) -> None:
    _leftover(tree.redeploy, name, kind)
    message = (
        f"live output from an earlier attempt in {tree.redeploy}: {name}, "
        "retry with a new SCRATCH and a fresh dry run"
    )
    _refused(run(), tree, 1, message)


def test_a_stale_matching_export_never_stands_in_for_a_failed_export(
    run: Run, tree: Tree
) -> None:
    # The stale check output says match, and the new export would fail.
    r = tree.redeploy
    (r / "genie-live.json").write_text('{"serialized_space": "{}"}\n')
    (r / "genie-check.out").write_text("genie content match\n")
    names = "genie-live.json genie-check.out"
    message = (
        f"live output from an earlier attempt in {r}: {names}, "
        "retry with a new SCRATCH and a fresh dry run"
    )
    _refused(run(UV_FAIL="genie-export"), tree, 1, message)


# The pins check: anything changed since prep stops before the first live call.


def _change_scratch(r: Path, what: str) -> None:
    """Change one of prep's outputs or pins.txt in the redeploy folder."""
    match what:
        case "compile plan":
            _write_json(r / "compile" / "deploy_plan.json", {"steps": []})
        case "compile sql":
            (r / "compile" / "sql" / "03_c.sql").write_text("create c;\n")
        case "compile snapshot":
            _compile(r / "compile", snapshot=DSNAP, genie="c" * 64, sql={})
        case "delta report" | "dry run output":
            name = "delta.txt" if what == "delta report" else "dry-run.out"
            (r / name).write_text("edited\n")
        case "sql steps":
            (r / "steps-new.tsv").write_text(CHANGED_SQL)
        case "pins edited":
            pins = r / "pins.txt"
            pins.write_text(pins.read_text().replace("sql_files 2", "sql_files 3"))
        case "pins duplicated":
            with (r / "pins.txt").open("a") as handle:
                handle.write("sql_files 2\n")


def _change(tree: Tree, what: str) -> dict[str, str]:
    """Make one change after prep, and return any settings it needs."""
    match what:
        case "current snapshot":
            _compile(tree.current, snapshot="sha256:" + "7" * 64, genie="f", sql={})
        case "current plan":
            _write_json(tree.current / "deploy_plan.json", {"steps": [1]})
        case "manifest":
            _write_json(tree.main_data / "manifest.json", {"manifest_hash": "b"})
            return {"MANIFEST_SHA": _sha(tree.main_data / "manifest.json")}
        case "space id":
            return {"SPACE_HASH": "6" * 64}
        case "run sha":
            (tree.root / "note.txt").write_text("new commit\n")
            _git(tree.root, "add", "note.txt")
            _git(tree.root, "commit", "-q", "-m", "after prep")
            _git(tree.root, "tag", "-f", "-a", "-m", "start", START_TAG)
            sha = _git(tree.root, "rev-parse", "HEAD")
            return {"RUN_SHA": sha, "APPROVED_REDEPLOY_SHA": sha}
        case _:
            _change_scratch(tree.redeploy, what)
    return {}


@pytest.mark.parametrize(
    "what",
    [
        "compile plan",
        "compile sql",
        "compile snapshot",
        "delta report",
        "dry run output",
        "current snapshot",
        "current plan",
        "manifest",
        "space id",
        "sql steps",
        "pins edited",
        "pins duplicated",
        "run sha",
    ],
)
def test_deploy_stops_when_the_pins_differ_from_prep(
    run: Run, tree: Tree, what: str
) -> None:
    ran = run(**_change(tree, what))
    _no_live(ran, tree, "pins on disk differ from prep's pins.txt")
    assert len(ran.log) == len(PREP_LOG) + 2


@pytest.mark.parametrize("part", ["snapshot", "genie"])
def test_deploy_stops_when_the_compile_is_not_the_committed_layer(
    run: Run, tree: Tree, part: str
) -> None:
    # Prep pinned a compile whose layer or Genie part is not the committed one.
    if part == "snapshot":
        _prep(tree, snapshot="sha256:" + "c" * 64)
    else:
        _prep(tree, genie="c" * 64)
    _no_live(run(), tree, "compile pins are not the committed snapshot")


def test_deploy_stops_on_an_unset_space_id(run: Run, tree: Tree) -> None:
    ran = run(SPACE_HASH="unset")
    message = "PHARMA_GENIE_SPACE_ID not set, deploy would create a new space"
    _no_live(ran, tree, message)


def test_deploy_stops_on_a_cert_bundle_hash(run: Run, tree: Tree) -> None:
    ran = run(PY_CERT=str(tree.main_env))
    _no_live(ran, tree, "cert bundle hash")
    assert [c for c in ran.calls if c.startswith("run ")] == []


# Stops in step 6: no swap and no link.


@pytest.mark.parametrize(
    ("settings", "message"),
    [
        ({"UV_FAIL": "--only metadata"}, "deploy --only metadata exit 3"),
        (
            {"DEPLOY_SAYS": "Genie space created: x"},
            "deploy.out has a created Genie line, or grep exit 0",
        ),
        ({"UV_DIRTY": "--section genie"}, "tree changed, deploy"),
        ({"UV_FAIL": "pharma-infra databricks grants"}, "grants exit 3"),
        ({"UV_DIRTY": "pharma-infra databricks grants"}, "tree changed, grants"),
        ({"UV_FAIL": "genie-export"}, "genie export exit 3"),
        (
            {"UV_FAIL": "genie-check"},
            "live Genie content is not the compile's, genie-check exit 3",
        ),
        (
            {"GENIE_DIFFERS": "1"},
            "live Genie content is not the compile's, genie-check exit 1",
        ),
    ],
)
def test_a_step_6_stop_leaves_main_data_untouched(
    run: Run, tree: Tree, settings: dict[str, str], message: str
) -> None:
    _stopped(run(**settings), tree, message)


SAY = "genie-error host.example.invalid space 01ef-sentinel"


def test_deploy_keeps_genie_export_output_off_the_terminal(
    run: Run, tree: Tree
) -> None:
    """A failed export's text, which can hold the host or space id, stays in $R."""
    ran = run(GENIE_SAY=SAY)
    _stopped(ran, tree, "genie export exit 1")
    assert SAY not in ran.out + ran.err + "\n".join(ran.log)
    out = tree.redeploy / "genie-export.out"
    assert out.read_text() == f"{SAY}\n{SAY}\n"


def test_deploy_refuses_a_leftover_swap_folder(run: Run, tree: Tree) -> None:
    (tree.main_data / "semantic" / ".databricks.new").mkdir()
    ran = run()
    assert (ran.code, ran.log[-1]) == (
        1,
        "STOP MAIN_DATA has a .databricks.new from an earlier swap",
    )
    snap = json.loads((tree.current / "snapshot.json").read_text())
    assert snap["layer_snapshot"] == OSNAP
    assert not (tree.root / "data").is_symlink()


# The live validate, only when a sql step changed.


def test_deploy_validates_first_when_a_sql_step_changes(run: Run, tree: Tree) -> None:
    _prep(tree, new_steps=CHANGED_SQL)
    ran = run()
    assert ran.code == 0, ran.log
    assert ran.log == _expected_log(tree, nsqld=2)
    live = _live(ran.calls)
    c = tree.redeploy / "compile"
    assert live[0] == (
        f"run pharma-dbx validate --plan {c}/deploy_plan.json --profile {PROFILE}"
    )
    assert all(x.startswith("run pharma-dbx deploy ") for x in live[1:5])


def test_deploy_stops_when_validate_fails(run: Run, tree: Tree) -> None:
    _prep(tree, new_steps=CHANGED_SQL)
    ran = run(UV_FAIL="validate --plan")
    _stopped(ran, tree, "validate exit 3")
    assert len(_live(ran.calls)) == 1


# Step 7 checks the swapped compile, through the data link, against the pins.


@pytest.mark.parametrize(
    ("name", "text", "message"),
    [
        ("deploy_plan.json", '{"steps": []}', "linked plan sha256 is not the pin"),
        ("sql/01_a.sql", "changed;", "linked sql sha256 is not the pin"),
        ("snapshot.json", '{"layer_snapshot": "sha256:c"}', "linked snapshot"),
    ],
)
def test_deploy_stops_when_the_compile_changes_during_the_live_steps(
    run: Run, tree: Tree, name: str, text: str, message: str
) -> None:
    edit = tree.redeploy / "compile" / name
    ran = run(UV_EDIT="genie-export", EDIT_FILE=str(edit), EDIT_TEXT=text)
    assert (ran.code, ran.log[-1]) == (1, f"STOP {message}"), ran.log
    assert not (tree.redeploy / "space-id.sha256").exists()
