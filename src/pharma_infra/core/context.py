"""``Context``: the flags, settings and side effects every command shares.

Every command gets the same behavior from ``Context``:

- ``--dry-run`` prints each command instead of running it. Lookups that would
  call a cloud API are printed too and return a placeholder.
- ``--yes`` answers yes to every confirmation prompt. Without it, a command
  asks before anything that costs money, creates resources or deletes data.
- Settings come from the environment, after ``pharma_settings.load_env()``
  has copied the root ``.env`` into it. A value set in the shell wins.
  ``save_env`` writes new ids and credentials back to that file.
- Databricks calls go through ``ctx.workspace()`` and ``ctx.account()``, the
  SDK clients, wrapped in ``ctx.read`` or ``ctx.change`` so a dry run prints
  them instead of calling the API.
- Smoke tests write a log under ``infra/smoke/logs/``.
"""

from __future__ import annotations

import os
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
from typing import TYPE_CHECKING, Any, Protocol, TextIO, TypeVar

from pharma_settings import env_path, load_env, update_env
from pharma_settings.resources import ResourceNames

if TYPE_CHECKING:
    from databricks.sdk import AccountClient, WorkspaceClient

    from pharma_load.azure_auth import AzureAuth

REPO_DIR = Path(__file__).resolve().parents[3]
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


T = TypeVar("T")
ClientFactory = Callable[[Mapping[str, str]], Any]


def _workspace_client(env: Mapping[str, str]) -> WorkspaceClient:
    from pharma_infra.core.databricks import workspace_client

    return workspace_client(env)


def _account_client(env: Mapping[str, str]) -> AccountClient:
    from pharma_infra.core.databricks import account_client

    return account_client(env)


def _azure_auth(env: Mapping[str, str]) -> AzureAuth:
    from pharma_load.azure_auth import azure_auth

    return azure_auth(env)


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
    make_workspace: ClientFactory = _workspace_client
    make_account: ClientFactory = _account_client
    make_azure: ClientFactory = _azure_auth
    _clients: dict[str, Any] = field(default_factory=dict, init=False, repr=False)

    @classmethod
    def create(
        cls,
        *,
        dry_run: bool,
        assume_yes: bool,
        environ: Mapping[str, str] | None = None,
    ) -> Context:
        """A context over ``environ``, or over ``os.environ`` after ``load_env``."""
        if environ is None:
            load_env()
            environ = os.environ
        ctx = cls(dry_run=dry_run, assume_yes=assume_yes, env=dict(environ))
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
        """One ``RESULT PASS|FAIL|WARN|INFO: text`` line for the smoke log."""
        print(f"RESULT {status}: {text}")

    # Settings

    @property
    def resources(self) -> ResourceNames:
        return ResourceNames.from_env(self.env)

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
                f"Set these variables in {self.env_file} (see .env.sample): "
                + " ".join(missing)
            )

    def default_env(self, name: str, value: str) -> str:
        """Set ``name`` to ``value`` when it is unset or empty, and return it."""
        if not self.get(name):
            self.env[name] = value
        return self.env[name]

    @property
    def env_file(self) -> Path:
        """The settings file that ``save_env`` writes: the root ``.env``."""
        return env_path(self.env)

    def save_env(self, values: Mapping[str, str], note: str) -> None:
        """Write ``values`` to the settings file and to this context.

        Only the names are printed. A dry run writes nothing.
        """
        names = ", ".join(sorted(values))
        if self.dry_run:
            self.log(f"[dry-run] Would write {names} to {self.env_file} (mode 600)")
            return
        path = update_env(values, self.env_file, note=note)
        self.env.update(values)
        self.log(f"Wrote {names} to {path} (mode 600)")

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

    # Databricks SDK

    def workspace(self) -> WorkspaceClient:
        """The admin workspace client, made on first use."""
        if "workspace" not in self._clients:
            self._clients["workspace"] = self.make_workspace(self.env)
        return self._clients["workspace"]  # type: ignore[no-any-return]

    def account(self) -> AccountClient:
        """The account client for DATABRICKS_ACCOUNT_PROFILE, made on first use."""
        if "account" not in self._clients:
            self._clients["account"] = self.make_account(self.env)
        return self._clients["account"]  # type: ignore[no-any-return]

    def azure(self) -> AzureAuth:
        """The Azure credential and transport for SDK clients, made on first use."""
        if "azure" not in self._clients:
            self._clients["azure"] = self.make_azure(self.env)
        return self._clients["azure"]  # type: ignore[no-any-return]

    def read(self, label: str, call: Callable[[], T], placeholder: T) -> T:
        """Run an API read. A dry run prints ``label`` and returns the placeholder."""
        self.log(f"+ {label}")
        if self.dry_run:
            return placeholder
        return call()

    def change(self, label: str, call: Callable[[], T]) -> T | None:
        """Run an API call that changes state. A dry run only prints ``label``."""
        self.log(f"+ {label}")
        if self.dry_run:
            return None
        return call()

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
            sys.stdout = _Tee(stdout, log_file)
            sys.stderr = _Tee(stderr, log_file)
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
