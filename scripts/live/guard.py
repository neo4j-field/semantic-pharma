"""Preconditions every B3 live script checks before it loads credentials.

The guard hook checks the same rules from the command text. This module checks
them again in code, because a hook sees only what a command line says:

- the B1 done marker exists,
- the script runs from the lead's worktree, on b3,
- nothing under scripts/live/ has a local change.

A live script calls require_ready() first and loads credentials only after it
returns. A failed check exits 1 with the reason.

require_data() ties data/ to its manifest and the committed pin. It recomputes
each table and knowledge file hash with the writer's own hashing, checks the
hashes combine to the manifest's manifest_hash, and checks that hash is the one
contracts/tables.json pins. A refusal names the first differing file and never
prints a hash.
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path
from typing import NoReturn

import pyarrow as pa
import pyarrow.parquet as pq
from pydantic import BaseModel, ValidationError

from pharma_data.spec import TABLES
from pharma_data.writer import MANIFEST_NAME, manifest_hash, table_hash
from pharma_semantic.shared.manifest import Manifest, load_manifest

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
PINNED = ROOT / "contracts" / "tables.json"
B1_DONE = ROOT.parent / f"{ROOT.name}-scratch" / "b1-done"
LEAD_NAME = "semantic-pharma-b3"
BRANCH = "b3"


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=ROOT,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    ).stdout.strip()


def failures() -> list[str]:
    found = []
    if not B1_DONE.exists():
        found.append("the B1 done marker does not exist")
    if ROOT.name != LEAD_NAME:
        found.append(f"the script is not in the lead's worktree {LEAD_NAME}")
    if git("rev-parse", "--abbrev-ref", "HEAD") != BRANCH:
        found.append(f"the worktree is not on {BRANCH}")
    if git("status", "--porcelain", "--", "scripts/live"):
        found.append("scripts/live/ has a local change")
    return found


def require_ready() -> None:
    found = failures()
    if found:
        sys.exit("live script refused: " + "; ".join(found))


class _Pin(BaseModel):
    manifest_hash: str


def _refuse(failure: str) -> NoReturn:
    sys.exit(f"live script refused: {failure}")


def _file_hashes(manifest: Manifest, source: Path) -> list[str]:
    """Each table and knowledge file's hash, recomputed the way the writer does.
    Refuses at the first file that differs from its manifest entry."""
    specs = {spec.path: spec for spec in TABLES}
    if differ := sorted(set(specs) ^ {entry.path for entry in manifest.tables}):
        _refuse(f"{differ[0]} is not both a table spec and an entry in {source}")
    files = [(e.path, e.content_hash, specs.get(e.path)) for e in manifest.tables]
    files += [(k.path, k.content_hash, None) for k in manifest.knowledge]
    hashes = []
    for rel, expected, spec in files:
        path = DATA / rel
        try:
            got = (
                table_hash(spec, pq.read_table(path))
                if spec
                else hashlib.sha256(path.read_bytes()).hexdigest()
            )
        except (OSError, ValueError, KeyError, pa.ArrowException):
            _refuse(f"{path} cannot be hashed")
        if got != expected:
            _refuse(f"{path} does not match {source}")
        hashes.append(got)
    return hashes


def require_data() -> None:
    """Refuse unless data/, its manifest and the committed pin agree."""
    source = DATA / MANIFEST_NAME
    try:
        manifest = load_manifest(source)
    except (OSError, ValueError):
        _refuse(f"{source} cannot be read")
    if manifest_hash(_file_hashes(manifest, source)) != manifest.manifest_hash:
        _refuse(f"{source}: the file hashes do not combine to its manifest_hash")
    try:
        pin = _Pin.model_validate_json(PINNED.read_bytes())
    except (OSError, ValidationError):
        _refuse(f"{PINNED} cannot be read")
    if pin.manifest_hash != manifest.manifest_hash:
        _refuse(f"{PINNED} pins another manifest_hash than {source}")
