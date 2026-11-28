"""The input manifest: the commit, run setup, Genie space and holdout a run uses.

A run stops with one line on the first difference, including any file outside docs/
that differs from the commit or is untracked and not ignored. The manifest hash is
the SHA-256 of the file's bytes."""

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
OUTSIDE_DOCS = (":/", ":(top,exclude)docs")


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
    files = {p.relative_to(folder).as_posix(): p for p in folder.rglob("*")}
    for name in sorted(n for n, p in files.items() if p.is_file()):
        data = files[name].read_bytes()
        digest.update(f"{name}\0{len(data)}\0".encode())
        digest.update(data)
    return digest.hexdigest()


def first_error(exc: ValidationError) -> str:
    """The first failed field and its message, on one line."""
    error = exc.errors()[0]
    return f"{'.'.join(map(str, error['loc']))}: {error['msg']}"


def load_manifest(path: Path) -> tuple[Manifest, str]:
    """The manifest in path and the SHA-256 of its bytes."""
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise ConfigError(f"manifest stop: cannot read {path}: {exc}") from exc
    try:
        return Manifest.model_validate_json(data), hashlib.sha256(data).hexdigest()
    except ValidationError as exc:
        raise ConfigError(f"manifest stop: {path} {first_error(exc)}") from exc


def _git(root: Path, *args: str) -> list[str]:
    try:
        done = subprocess.run(  # noqa: S603
            ["git", *args],  # noqa: S607
            cwd=root,
            check=True,
            capture_output=True,
            text=True,
        )
    except subprocess.CalledProcessError as exc:
        raise ConfigError(f"manifest stop: {exc}") from exc
    return done.stdout.splitlines()


def tree_change(root: Path, commit: str) -> str | None:
    """The stop for the first file outside docs/ that differs from commit, or is
    untracked and not ignored."""
    changed = _git(root, "diff", "--name-only", commit, "--", *OUTSIDE_DOCS)
    others = ("--others", "--exclude-standard")
    names = changed + _git(root, "ls-files", *others, "--", *OUTSIDE_DOCS)
    return f"manifest stop: {names[0]} differs from commit {commit}" if names else None


def _fields(manifest: Manifest) -> dict[str, object]:
    data = manifest.model_dump()
    setup = data.pop("run_setup")
    return {**{f"run_setup.{k}": v for k, v in setup.items()}, **data}


def check_manifest(
    path: Path, harness: HarnessConfig, genie_space_id: str, root: Path
) -> str:
    """The manifest hash, once the run setup, the holdout and the tree match."""
    manifest, digest = load_manifest(path)
    current = manifest.model_copy(
        update={
            "run_setup": run_setup(harness),
            "genie_space_id": genie_space_id,
            "holdout_sha256": holdout_sha256(manifest.holdout_dir),
        }
    )
    now = _fields(current)
    for name, value in _fields(manifest).items():
        if now[name] != value:
            raise ConfigError(f"manifest stop: {name} differs from {path}")
    if (reason := tree_change(root, manifest.commit)) is not None:
        raise ConfigError(reason)
    return digest


def write_manifest(
    path: Path,
    harness: HarnessConfig,
    genie_space_id: str,
    holdout_dir: Path,
    root: Path,
) -> Manifest:
    """Write the manifest for HEAD. Refuses when the tree outside docs/ changed."""
    [commit] = _git(root, "rev-parse", "HEAD")
    if (reason := tree_change(root, commit)) is not None:
        raise ConfigError(reason)
    holdout = holdout_dir.resolve()
    manifest = Manifest(
        commit=commit,
        run_setup=run_setup(harness),
        genie_space_id=genie_space_id,
        holdout_dir=holdout,
        holdout_sha256=holdout_sha256(holdout),
    )
    path.write_text(manifest.model_dump_json(indent=1) + "\n", encoding="utf-8")
    return manifest


def g6_mismatches(manifest_hash: str, records: Iterable[RunRecord]) -> list[str]:
    """The run ids whose record holds another manifest hash."""
    return [r.run_id for r in records if r.manifest_hash != manifest_hash]
