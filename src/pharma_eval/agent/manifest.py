"""The input manifest: the commit, run setup, Genie space and holdout a run uses.
The manifest hash is the SHA-256 of the file's bytes."""

from __future__ import annotations

import hashlib
import subprocess  # noqa: TID251 - the tree check reads git's own output
from collections.abc import Iterable
from pathlib import Path
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, ValidationError

from pharma_eval.agent.config import ConfigError, HarnessConfig
from pharma_eval.records import RunRecord

FROZEN = ConfigDict(extra="forbid", frozen=True)
OUTSIDE_DOCS = ("--", ":/", ":(top,exclude)docs")


def _absolute(path: Path) -> Path:
    if not path.is_absolute():
        raise ValueError("must be an absolute path")
    return path


class RunSetup(BaseModel):
    model_config = FROZEN

    model: str
    effort: str
    max_turns: int
    max_tokens: int
    llm_endpoint: str


class Manifest(BaseModel):
    model_config = FROZEN

    commit: str = Field(pattern="^[0-9a-f]{40}$")
    run_setup: RunSetup
    genie_space_id: str
    holdout_dir: Annotated[Path, AfterValidator(_absolute)]
    holdout_sha256: str = Field(pattern="^[0-9a-f]{64}$")


def run_setup(harness: HarnessConfig) -> RunSetup:
    return RunSetup(
        model=harness.model,
        effort=harness.effort,
        max_turns=harness.max_turns,
        max_tokens=harness.max_tokens,
        llm_endpoint=harness.llm.endpoint,
    )


def holdout_sha256(folder: Path) -> str:
    """One hash over each file's path under folder and its bytes, in path order."""
    if not folder.is_dir():
        raise ConfigError(f"manifest stop: holdout {folder} is not a folder")
    digest = hashlib.sha256()
    files = sorted((p.relative_to(folder).as_posix(), p) for p in folder.rglob("*"))
    for name, data in ((n, p.read_bytes()) for n, p in files if p.is_file()):
        digest.update(f"{name}\0{len(data)}\0".encode() + data)
    return digest.hexdigest()


def first_error(exc: ValidationError) -> str:
    error = exc.errors()[0]
    return f"{'.'.join(map(str, error['loc']))}: {error['msg']}"


def _git(root: Path, *args: str) -> list[str]:
    git = ["git", *args]
    run = subprocess.run(git, cwd=root, capture_output=True, text=True, check=False)  # noqa: S603
    if run.returncode:
        raise ConfigError(f"manifest stop: git {args[0]}: {run.stderr.strip()}")
    return run.stdout.splitlines()


def _refuse_tree_changes(root: Path, commit: str) -> None:
    """Stop on the first file outside docs/ that differs from commit or is
    untracked and not ignored."""
    names = _git(root, "diff", "--name-only", commit, *OUTSIDE_DOCS)
    names += _git(root, "ls-files", "--others", "--exclude-standard", *OUTSIDE_DOCS)
    if names:
        raise ConfigError(f"manifest stop: {names[0]} differs from commit {commit}")


def check_manifest(
    path: Path, harness: HarnessConfig, genie_space_id: str, root: Path
) -> str:
    """The manifest hash, once the run setup, the holdout and the tree match."""
    try:
        data = path.read_bytes()
        manifest = Manifest.model_validate_json(data)
    except OSError as exc:
        raise ConfigError(f"manifest stop: cannot read {path}: {exc}") from exc
    except ValidationError as exc:
        raise ConfigError(f"manifest stop: {path} {first_error(exc)}") from exc
    recorded = {f"run_setup.{k}": v for k, v in manifest.run_setup} | dict(manifest)
    current = {f"run_setup.{k}": v for k, v in run_setup(harness)} | {
        "genie_space_id": genie_space_id,
        "holdout_sha256": holdout_sha256(manifest.holdout_dir),
    }
    if changed := [k for k, v in current.items() if recorded[k] != v]:
        raise ConfigError(f"manifest stop: {changed[0]} differs from {path}")
    _refuse_tree_changes(root, manifest.commit)
    return hashlib.sha256(data).hexdigest()


def write_manifest(
    path: Path, harness: HarnessConfig, genie_space_id: str, holdout: Path, root: Path
) -> Manifest:
    """Write the manifest for HEAD. Refuses when the tree outside docs/ changed."""
    [commit] = _git(root, "rev-parse", "HEAD")
    _refuse_tree_changes(root, commit)
    manifest = Manifest(
        commit=commit,
        run_setup=run_setup(harness),
        genie_space_id=genie_space_id,
        holdout_dir=holdout.resolve(),
        holdout_sha256=holdout_sha256(holdout),
    )
    path.write_text(manifest.model_dump_json(indent=1) + "\n", encoding="utf-8")
    return manifest


def g6_mismatches(manifest_hash: str, records: Iterable[RunRecord]) -> list[str]:
    """The run ids whose record holds another manifest hash."""
    return [r.run_id for r in records if r.manifest_hash != manifest_hash]
