"""Shared helpers for the ``pharma-infra`` commands, ported from infra/common.sh.

Every command gets the same behavior from ``Context``:

- ``--dry-run`` prints each command instead of running it. Lookups that would
  call a cloud API are printed too and return a placeholder.
- ``--yes`` answers yes to every confirmation prompt. Without it, a command
  asks before anything that costs money, creates resources or deletes data.
- Settings come from the environment. If ``infra/.env`` exists, or the file
  named by ``PHARMA_ENV_FILE`` exists, it is read first and wins over the
  shell, as ``source`` did in common.sh.
- Smoke tests write a log under ``infra/smoke/logs/``.
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol, TextIO

REPO_DIR = Path(__file__).resolve().parents[2]
INFRA_DIR = REPO_DIR / "infra"
SMOKE_LOG_DIR = INFRA_DIR / "smoke" / "logs"


class InfraError(RuntimeError):
    """A command cannot continue. The CLI prints the message and exits 1."""


class InfraConfigError(InfraError):
    """A setting, a config file or an input is missing or malformed. Exits 2."""


@dataclass(frozen=True)
class Completed:
    returncode: int
    stdout: str = ""
    stderr: str = ""


class Shell(Protocol):
    """Runs one external command with no shell.

    With ``capture`` the output is returned. Without it, the merged output is
    streamed to ``sys.stdout`` so it reaches the terminal and the run log.
    """

    def __call__(
        self, args: Sequence[str], env: Mapping[str, str], *, capture: bool
    ) -> Completed: ...


def subprocess_shell(
    args: Sequence[str], env: Mapping[str, str], *, capture: bool
) -> Completed:
    try:
        if capture:
            done = subprocess.run(
                list(args), env=dict(env), capture_output=True, text=True, check=False
            )
            return Completed(done.returncode, done.stdout, done.stderr)
        with subprocess.Popen(
            list(args),
            env=dict(env),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        ) as proc:
            assert proc.stdout is not None
            for line in proc.stdout:
                sys.stdout.write(line)
            return Completed(proc.wait())
    except OSError as err:
        raise InfraError(f"cannot run {args[0]}: {err}") from err


def read_env_file(path: Path) -> dict[str, str]:
    """Parse ``NAME=value`` lines the way bash ``source`` reads infra/.env.

    Comments, quotes and an ``export`` prefix are handled. ``$VAR`` references
    are not expanded. An empty value is kept, so it overrides the shell.
    """
    values: dict[str, str] = {}
    for number, line in enumerate(path.read_text().splitlines(), start=1):
        try:
            tokens = shlex.split(line, comments=True)
        except ValueError as err:
            raise InfraConfigError(f"{path}:{number}: {err}") from err
        if tokens[:1] == ["export"]:
            tokens = tokens[1:]
        if not tokens:
            continue
        name, sep, value = tokens[0].partition("=")
        if not sep or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
            raise InfraConfigError(f"{path}:{number}: expected NAME=value")
        values[name] = value
    return values


class _Tee:
    """A text stream that writes to the terminal and to the run log."""

    def __init__(self, terminal: TextIO, log_file: TextIO) -> None:
        self._terminal = terminal
        self._log_file = log_file

    def write(self, text: str) -> int:
        self._terminal.write(text)
        self._log_file.write(text)
        return len(text)

    def flush(self) -> None:
        self._terminal.flush()
        self._log_file.flush()

    def isatty(self) -> bool:
        return self._terminal.isatty()


@dataclass
class Context:
    """Flags, settings and side-effect hooks shared by every command."""

    dry_run: bool = False
    assume_yes: bool = False
    env: dict[str, str] = field(default_factory=dict)
    shell: Shell = subprocess_shell
    ask: Callable[[str], str] = input
    interactive: Callable[[], bool] = sys.stdin.isatty
    sleep: Callable[[float], None] = time.sleep
    log_dir: Path = SMOKE_LOG_DIR

    @classmethod
    def create(
        cls,
        *,
        dry_run: bool,
        assume_yes: bool,
        environ: Mapping[str, str] = os.environ,
    ) -> Context:
        env = dict(environ)
        env_file = Path(environ.get("PHARMA_ENV_FILE") or INFRA_DIR / ".env")
        if env_file.is_file():
            env.update(read_env_file(env_file))
        ctx = cls(dry_run=dry_run, assume_yes=assume_yes, env=env)
        if dry_run:
            ctx.log(
                "[dry-run] Commands are printed, not run. Lookups return placeholders."
            )
        return ctx

    # Output

    def log(self, message: str) -> None:
        print(message, file=sys.stderr)

    def warn(self, message: str) -> None:
        self.log(f"WARN: {message}")

    def result(self, status: str, text: str) -> None:
        """One ``RESULT PASS|FAIL|INFO: text`` line for the smoke log."""
        print(f"RESULT {status}: {text}")

    # Settings

    def get(self, name: str) -> str:
        return self.env.get(name, "")

    def require_env(self, *names: str) -> None:
        """Stop when a setting is missing. A dry run uses ``<NAME>`` instead."""
        missing = []
        for name in names:
            if self.get(name):
                continue
            if self.dry_run:
                self.env[name] = f"<{name}>"
                self.warn(
                    f"{name} is not set. Using placeholder <{name}> for the dry run."
                )
            else:
                missing.append(name)
        if missing:
            raise InfraConfigError(
                f"Set these variables (see infra/env.example): {' '.join(missing)}"
            )

    def default_env(self, name: str, value: str) -> str:
        """Set ``name`` to ``value`` when it is unset or empty, and return it."""
        if not self.get(name):
            self.env[name] = value
        return self.env[name]

    def require_cmd(self, *commands: str) -> None:
        for command in commands:
            if shutil.which(command, path=self.env.get("PATH")):
                continue
            if self.dry_run:
                self.warn(f"{command} is not installed. The real run needs it.")
            else:
                raise InfraError(
                    f"{command} is not installed. See Prerequisites in infra/README.md."
                )

    # Commands

    def run(self, args: Sequence[str], *, check: bool = True) -> int:
        """Run a command that may change state. A dry run only prints it."""
        self.log(f"+ {shlex.join(args)}")
        if self.dry_run:
            return 0
        returncode = self.shell(args, self.env, capture=False).returncode
        if check and returncode != 0:
            raise InfraError(f"{args[0]} failed with exit code {returncode}")
        return returncode

    def execute(self, args: Sequence[str]) -> Completed:
        """Run a read command and return its output without checking it."""
        self.log(f"+ {shlex.join(args)}")
        if self.dry_run:
            return Completed(0)
        return self.shell(args, self.env, capture=True)

    def capture(self, placeholder: str, args: Sequence[str]) -> str:
        """Run a read command and return stdout. A dry run returns the placeholder."""
        self.log(f"+ {shlex.join(args)}")
        if self.dry_run:
            return placeholder
        done = self.shell(args, self.env, capture=True)
        if done.stderr:
            sys.stderr.write(done.stderr)
        if done.returncode != 0:
            raise InfraError(f"{args[0]} failed with exit code {done.returncode}")
        return done.stdout

    def probe(self, args: Sequence[str]) -> bool:
        """Run a read-only existence check. A dry run reports missing."""
        self.log(f"+ {shlex.join(args)} # existence check")
        if self.dry_run:
            return False
        return self.shell(args, self.env, capture=True).returncode == 0

    def confirm(self, message: str) -> None:
        """Ask before anything that creates cost or deletes data."""
        if self.dry_run:
            self.log(f"[dry-run] Would ask: {message}")
            return
        if self.assume_yes:
            self.log(f"Confirmed by --yes: {message}")
            return
        if not self.interactive():
            raise InfraError(
                "Confirmation needed and stdin is not a terminal. "
                f"Re-run with --yes. ({message})"
            )
        if self.ask(f"{message} Type yes to continue: ").strip() != "yes":
            raise InfraError("Stopped by user.")

    @contextmanager
    def session_log(self, name: str) -> Iterator[Path | None]:
        """Copy stdout and stderr to ``<log_dir>/<name>_<UTC time>.log``.

        A dry run does not write a log.
        """
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        path = self.log_dir / f"{name}_{stamp}.log"
        if self.dry_run:
            self.log(f"[dry-run] Would write log {path}")
            yield None
            return
        self.log_dir.mkdir(parents=True, exist_ok=True)
        stdout, stderr = sys.stdout, sys.stderr
        with path.open("a") as log_file:
            sys.stdout = _Tee(stdout, log_file)  # type: ignore[assignment]
            sys.stderr = _Tee(stderr, log_file)  # type: ignore[assignment]
            try:
                self.log(f"Log: {path}")
                self.log(f"Started: {stamp}")
                self.log(f"Git commit: {_git_commit()}")
                yield path
            finally:
                sys.stdout, sys.stderr = stdout, stderr


def _git_commit() -> str:
    try:
        done = subprocess.run(
            ["git", "-C", str(REPO_DIR), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return "unknown"
    return done.stdout.strip() or "unknown"
