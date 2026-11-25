"""One settings file for every semantic-pharma command: the root ``.env``.

- ``load_env()`` reads the file into ``os.environ``. A variable already set in
  the shell wins over the file. Every console script calls it once at start.
- ``update_env()`` writes values back into the same file. Tools call it after
  they create a resource, so the ids and credentials land in one place.
- ``PHARMA_ENV_FILE`` names another file. Tests use it to keep the real file
  out of a run.

The file is gitignored and mode 600. Copy ``.env.sample`` to ``.env`` to start.
"""

from __future__ import annotations

import os
import re
import shlex
import tempfile
from collections.abc import Mapping, MutableMapping
from pathlib import Path

from dotenv.parser import Original, parse_stream

REPO_DIR = Path(__file__).resolve().parents[2]
ENV_FILE_VAR = "PHARMA_ENV_FILE"
DEFAULT_ENV_FILE = REPO_DIR / ".env"
SAMPLE_ENV_FILE = REPO_DIR / ".env.sample"
FILE_MODE = 0o600

_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
# Inside double quotes, bash decodes these besides \\ and \", and python-dotenv
# does not, so a value holding one cannot be double-quoted for both.
_BASH_DOUBLE_QUOTE_SPECIALS = ("$", "`")


class EnvFileError(ValueError):
    """The settings file is missing or holds a line that is not NAME=value."""


def env_path(environ: Mapping[str, str] = os.environ) -> Path:
    """The settings file: ``$PHARMA_ENV_FILE``, or ``.env`` at the repo root."""
    named = environ.get(ENV_FILE_VAR)
    return Path(named).expanduser() if named else DEFAULT_ENV_FILE


def _line_number(original: Original) -> int:
    """The line a binding's own text starts on. python-dotenv marks the start
    of the blank lines before it."""
    text = original.string
    return original.line + text[: len(text) - len(text.lstrip())].count("\n")


def read_env_file(path: Path) -> dict[str, str]:
    """Parse ``NAME=value`` lines with python-dotenv's parser.

    Comments, quotes and an ``export`` prefix are handled, and the escapes
    ``\\``, ``\"`` and ``\t`` are decoded in double quotes. ``$VAR`` references
    are not expanded. An empty value is kept. A line that is not
    ``NAME=value``, and a value that spans lines, raise EnvFileError with the
    line number. The message never shows the line, which may hold a secret.
    """
    try:
        with path.open(encoding="utf-8") as stream:
            bindings = list(parse_stream(stream))
    except UnicodeDecodeError:
        raise EnvFileError(f"{path}: not valid UTF-8") from None
    values: dict[str, str] = {}
    for binding in bindings:
        if not binding.error and binding.key is None:
            continue  # A blank or comment line.
        where = f"{path}:{_line_number(binding.original)}"
        key, value = binding.key, binding.value
        if binding.error or key is None or value is None or not _NAME.fullmatch(key):
            raise EnvFileError(f"{where}: expected NAME=value")
        if "\n" in value or "\r" in value:
            raise EnvFileError(f"{where}: a value cannot hold a line break")
        values[key] = value
    return values


def load_env(
    environ: MutableMapping[str, str] = os.environ, path: Path | None = None
) -> Path | None:
    """Copy the settings file into ``environ``. The shell wins.

    Returns the file that was read, or None when the default file is absent.
    A file named by ``PHARMA_ENV_FILE`` must exist.
    """
    target = path or env_path(environ)
    if not target.is_file():
        if path is not None or environ.get(ENV_FILE_VAR):
            raise EnvFileError(f"{target} does not exist ({ENV_FILE_VAR})")
        return None
    for name, value in read_env_file(target).items():
        environ.setdefault(name, value)
    return target


def shell_overrides(
    environ: Mapping[str, str] = os.environ, path: Path | None = None
) -> list[str]:
    """Names set in the file whose value the shell replaces. Never the values."""
    target = path or env_path(environ)
    if not target.is_file():
        return []
    return sorted(
        name
        for name, value in read_env_file(target).items()
        if name in environ and environ[name] != value
    )


def _assignment(name: str, value: str) -> str:
    """One ``NAME=value`` line that bash ``source`` and read_env_file both read
    as ``value``."""
    # update_env splits the file with str.splitlines, which breaks on more
    # characters than \n and \r.
    if value.splitlines() not in ([], [value]):
        raise EnvFileError(f"{name}: a value cannot hold a line break")
    # zsh expands an unquoted = at the start of a value, or after a colon, as
    # a command path.
    zsh_expands = value.startswith("=") or ":=" in value
    if not value or (shlex.quote(value) == value and not zsh_expands):
        return f"{name}={value}"
    if "'" not in value and "\\" not in value:
        return f"{name}='{value}'"
    if any(char in value for char in _BASH_DOUBLE_QUOTE_SPECIALS):
        raise EnvFileError(
            f"{name}: a value cannot hold a quote or backslash together with $ "
            "or a backtick"
        )
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'{name}="{escaped}"'


def update_env(
    values: Mapping[str, str], path: Path | None = None, *, note: str = ""
) -> Path:
    """Set ``values`` in the settings file and keep everything else.

    A name already in the file is replaced where it stands, keeping a trailing
    comment on that line. A new name goes at the end under ``# note``. The file
    is written to a temporary file and renamed, and stays mode 600. A symlink
    is followed, so the file it points to is the one updated.
    """
    for name in values:
        if not _NAME.fullmatch(name):
            raise EnvFileError(f"{name!r} is not a valid variable name")
    target = (path or env_path()).resolve()
    lines = target.read_text(encoding="utf-8").splitlines() if target.is_file() else []
    pending = dict(values)
    out: list[str] = []
    for line in lines:
        match = re.match(r"\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)=(.*)$", line)
        if not match or match.group(1) not in values:
            out.append(line)
            continue
        name = match.group(1)
        # Keep a trailing comment when the old value has no quotes to misread.
        comment = re.search(r"\s+#.*$", match.group(2))
        quoted = re.search(r"['\"\\]", match.group(2))
        tail = comment.group(0) if comment and not quoted else ""
        out.append(_assignment(name, values[name]) + tail)
        pending.pop(name, None)
    if pending:
        if out and out[-1].strip():
            out.append("")
        if note:
            out.append(f"# {note}")
        out.extend(_assignment(name, value) for name, value in pending.items())
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write("\n".join(out) + "\n")
        Path(tmp).chmod(FILE_MODE)
        Path(tmp).replace(target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return target
