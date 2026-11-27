"""The B2 guard rules. guard_bash.py loads this module and fails closed.

The deny rules in .claude/settings.json are the hard block. They match only the
command text as written, so these rules also catch the same commands inside
`sh -c`, after `cd`, behind `git -C` or behind a wrapper such as `timeout`.
They also hold the rules a pattern cannot express:

- Git: no broad staging, no branch switch, stash or hard reset in the lead's
  worktree, and only two pushes. The lead pushes `b2` from its worktree, and a
  builder pushes its own `wp/<name>` branch from its own worktree. A lead
  commit on `b2` may hold only `docs/` and `eval/questions/` files. After the
  B2.a marker exists, no commit may change anything outside `docs/`.
- Main checkout: B1 runs there. When the working folder or `git -C` resolves
  there, only git reads run, and `uv sync` and `uv lock` are blocked.
- Never list: no command that names warehouse 1ad956697a680c71, pauses Aura,
  deletes a cloud resource, names a secret file, or names the Databricks,
  Codex or ucode home folders or the main checkout's runs-local/. Each path
  word is also resolved against the working folder, with each `cd` in the
  command chain tracked, so a relative path into runs-local/ or a .env* file is
  blocked too. So is a recursive search, such as `grep -r` or `find`, whose
  root holds runs-local/.
- Pinned files: no Bash write to a pinned setup file through `sed -i`, a sed
  `w` command, `sort -o`, `find -fprint`, `tee` or a redirect.
- Codex runs only through scripts/b2/codex-run.sh. A command whose command
  word is `ug` or `codex`, after env assignments and wrappers such as
  `timeout`, is blocked. Paths that hold the word, such as codex-run.sh, pass.
- Python runs only the fixed scripts under scripts/b2/ and scripts/live/ of
  the lead's worktree, a builder worktree or the author view. No `python -c`,
  `-m`, stdin or other files, because dontAsk lets some of those through.
- Live scripts run only after the B1 done marker exists, from the lead's
  worktree, on `b2`, with no local change under `scripts/live/`.
- The sealed question folder: the lead may use all of it. The question author
  and the key checker may use only their own subfolder. Every other subagent
  is blocked. The two authors also run no git.
- The two authors are confined: every path word in their commands, resolved
  against the working folder, must sit under the author view, their own sealed
  subfolder or the author venv, the same allow list the file tools use. A
  listing or recursive search with no path, such as `ls` or `grep -r x`, names
  the working folder. A command that will not parse is blocked.
- Agent identity: a call with no agent_id and no agent_type is the lead's. A
  call that has either must carry one of the four project agent types, or it
  is blocked. That blocks built-ins such as general-purpose and Explore. The
  session id is never used, because a subagent carries its parent's.

These rules stop honest mistakes. They read command text, so a command hidden
in a variable or an alias can get past them. They guard against accidents, not
intent. The live boundary is that no credentials are in reach of a session.

block() exits 2, and stderr is the reason Claude sees. Returning means no
decision, so the normal permission rules apply. Standard library only and
Python 3.9 safe, because /usr/bin/python3 runs it on every tool call.
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import NoReturn

BASE = Path.home() / "projects" / "neo4j-field"
MAIN_TREE = BASE / "semantic-pharma"
LEAD_TREE = BASE / "semantic-pharma-b2"
WP = BASE / "semantic-pharma-b2-wp"
SCRATCH = BASE / "semantic-pharma-b2-scratch"
SEALED_NAME = "semantic-pharma-b2-sealed"
SEALED = BASE / SEALED_NAME
AUTHOR_VIEW = WP / "author-view"
AUTHOR_VENV = WP / "author-venv"
RUNS_LOCAL = MAIN_TREE / "runs-local"
B1_DONE = SCRATCH / "b1-done"
B2A_STARTED = SCRATCH / "b2a-started"

LEAD_BRANCH = "b2"
BUILDER_PREFIX = "wp/"
PUSH_REMOTE = "origin"
PUSH_FLAGS = {"-q", "--quiet", "-n", "--dry-run", "-u", "--set-upstream"}
LEAD_COMMIT_DIRS = ("docs", "eval/questions")
LATE_COMMIT_DIRS = ("docs",)
AUTHORS = {"question-author", "key-checker"}
AGENT_TYPES = AUTHORS | {"builder", "reviewer"}
NO_FILE = Path("/dev/null")
# Commands that read the working folder when no path is named.
LISTERS = {"ls", "find", "tree", "du", "rg", "grep", "egrep", "fgrep"}
GREPS = {"grep", "egrep", "fgrep", "rg"}
GREP_OPTS_WITH_VALUE = {"-A", "-B", "-C", "-m", "-d", "-D", "-g", "--glob", "-t"}
GREP_PATTERN_OPTS = {"-e", "--regexp"}
GREP_FILE_OPTS = {"-f", "--file"}
GLOB_CHARS = set("*?[")
NEVER_TEXT = (
    "1ad956697a680c71",
    "PHARMA_SECRETS_DIR",
    ".config/semantic-pharma",
    "semantic-pharma/runs-local",
)
HOME_DIRS = re.compile(r"/\.(databricks|codex|ucode)(?![\w-])")
SECRET_NAME = re.compile(r"(^|/)(\.env[\w.-]*|\.databrickscfg)$")
PINNED = re.compile(
    r"(^|/)(\.claude/|\.github/|CLAUDE\.md$|docs/b2/approval\.md$"
    r"|scripts/live/guard\.py$"
    r"|scripts/b2/(fast_checks|duck|worktree|wait_b1|watcher|launch)\.py$"
    r"|scripts/b2/codex-(run|readcheck)\.sh$)"
)
CODEX_WORDS = {"ug", "codex"}
CLOUD_TOOLS = {"az", "databricks", "fab", "aura", "aura-cli", "neo4j-admin"}
CLOUD_DELETE_WORDS = {"delete", "destroy", "purge", "pause", "remove", "rm"}
LIVE_DIR = "scripts/live/"
FIXED_PYTHON = (("scripts", "b2"), ("scripts", "live"))
GIT_OPTS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree"}
GIT_READS = {
    "status",
    "diff",
    "log",
    "show",
    "rev-parse",
    "ls-files",
    "merge-base",
    "cat-file",
    "blame",
    "grep",
    "describe",
    "merge-tree",
}
COMMIT_OPTS_WITH_VALUE = {"-m", "--message", "-F", "--file", "-C", "-c", "--author"}
BRANCH_CHANGE_FLAGS = {"-D", "-f", "--force", "-M", "-m", "--move", "-C", "-c"}
BROAD_ADD = {"-A", "--all", ".", "-u", "--update", ":/", "*"}
BROAD_ADD_FLAGS = re.compile(r"-[a-zA-Z]*[Au][a-zA-Z]*")
REMOTE_READ_ONLY = {"-v", "--verbose", "show", "get-url"}
OPERATOR_CHARS = "();<>|&\n"
SHELLS = {"sh", "bash", "zsh", "dash", "ksh"}
SHELL_C_FLAG = re.compile(r"-[A-Za-z]*c[A-Za-z]*")
WRAPPER_OPTS_WITH_VALUE: dict[str, set[str]] = {
    "env": {"-u", "--unset", "-C", "--chdir"},
    "command": set(),
    "builtin": set(),
    "nohup": set(),
    "time": set(),
    "exec": {"-a"},
    "xargs": {"-I", "-n", "-L", "-P", "-s", "-d", "-E", "-a"},
    "timeout": {"-s", "--signal", "-k", "--kill-after"},
    "nice": {"-n", "--adjustment"},
    "stdbuf": {"-i", "-o", "-e"},
}
WRAPPERS_WITH_ARG = {"timeout"}
SHELL_KEYWORDS = {"if", "then", "elif", "else", "do", "while", "until", "!", "{"}
HEREDOC_START = re.compile(r"(?<!<)<<(?!<)-?[ \t]*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")
SEALED_REF = re.compile(re.escape(SEALED_NAME) + r"/?([^/\s'\"]*)")
SED_WRITE = re.compile(r"(^|[;\s}/])w\s+(\S+)")
PATH_KEYS = ("file_path", "path", "notebook_path")


def block(reason: str) -> NoReturn:
    print(f"Blocked by .claude/hooks/guard_bash.py: {reason}", file=sys.stderr)
    sys.exit(2)


def git_out(path: Path, *args: str) -> str | None:
    """Stdout of a git command run at path, or None when it fails."""
    run = subprocess.run(
        ["git", "-C", str(path), *args],
        capture_output=True,
        text=True,
        check=False,
    )
    return run.stdout.strip() if run.returncode == 0 else None


def current_branch(path: Path) -> str | None:
    return git_out(path, "symbolic-ref", "--quiet", "--short", "HEAD") or None


def in_tree(path: Path, root: Path) -> bool:
    return path == root or root in path.parents


def resolve(cwd: Path, value: str) -> Path:
    return (cwd / Path(value).expanduser()).resolve()


def command_words(tokens: list[str]) -> list[str]:
    """Drop leading VAR=value words, shell keywords and wrappers such as timeout."""
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", tok) or tok in SHELL_KEYWORDS:
            i += 1
        elif tok in WRAPPER_OPTS_WITH_VALUE:
            i += 1
            while i < len(tokens) and tokens[i].startswith("-"):
                i += 2 if tokens[i] in WRAPPER_OPTS_WITH_VALUE[tok] else 1
            if tok in WRAPPERS_WITH_ARG:
                i += 1
        elif tok == "uv" and tokens[i + 1 : i + 2] == ["run"]:
            i += 2
            while i < len(tokens) and tokens[i].startswith("-"):
                i += 1
        else:
            break
    words = tokens[i:]
    if words:
        words = [Path(words[0]).name, *words[1:]]
    return words


def drop_heredoc_bodies(command: str) -> str:
    """Drop each heredoc body, unless a shell reads it, so its text is not run."""
    out: list[str] = []
    end = None
    for line in command.split("\n"):
        if end is not None:
            if line.strip() == end:
                end = None
            continue
        out.append(line)
        start = HEREDOC_START.search(line)
        if start and not set(re.findall(r"[\w.-]+", line[: start.start()])) & SHELLS:
            end = start.group(2)
    return "\n".join(out)


def tokens_of(command: str) -> list[str] | None:
    """Shell tokens with each operator as its own token, or None if unparsable."""
    command = drop_heredoc_bodies(command)
    command = re.sub(r"(?m)^[ \t]*#.*$", "", command).replace("\\\n", "")
    lex = shlex.shlex(
        command.replace("\n", "\n\n"), posix=True, punctuation_chars=OPERATOR_CHARS
    )
    lex.whitespace = " \t\r"
    lex.whitespace_split = True
    try:
        return list(lex)
    except ValueError:
        return None


def is_operator(tok: str) -> bool:
    return bool(tok) and all(c in OPERATOR_CHARS for c in tok)


def segments(command: str) -> list[list[str]]:
    """Split a shell command into simple commands, keeping quoted text whole.

    Operators end a segment. The body of `sh -c '...'` or `eval '...'` is split
    again. A command that will not parse is split on whitespace and operators.
    """
    tokens = tokens_of(command)
    if tokens is None:
        return [piece.split() for piece in re.split(r"[;&|()<>\n]+", command)]
    out: list[list[str]] = [[]]
    for i, tok in enumerate(tokens):
        nxt = tokens[i + 1] if i + 1 < len(tokens) else ""
        if is_operator(tok):
            out.append([])
            continue
        if tok.isdigit() and nxt[:1] in {">", "<"}:
            continue
        head = command_words(out[-1])
        body_next = bool(nxt) and (
            (not head and tok == "eval")
            or (bool(head) and head[0] in SHELLS and bool(SHELL_C_FLAG.fullmatch(tok)))
        )
        out[-1].append(tok)
        if body_next:
            out.extend(segments(nxt))
            out.append([])
    return [seg for seg in out if seg]


def redirect_targets(command: str) -> list[str]:
    """The word after each `>`, `>>` or `&>` operator."""
    tokens = tokens_of(command) or command.split()
    return [
        tokens[i + 1]
        for i, tok in enumerate(tokens[:-1])
        if is_operator(tok) and ">" in tok and not is_operator(tokens[i + 1])
    ]


def write_targets(words: list[str]) -> list[str]:
    """Files a tee, sed, sort or find command writes."""
    name, args = words[0], words[1:]
    if name == "tee":
        return [a for a in args if not a.startswith("-")]
    if name == "sed":
        named = [a for a in args if not a.startswith("-")]
        scripts = [m.group(2) for a in named for m in SED_WRITE.finditer(a)]
        in_place = any(a.startswith(("-i", "--in-place")) for a in args)
        return named + scripts if in_place else scripts
    if name == "sort":
        out = [args[i + 1] for i, a in enumerate(args[:-1]) if a == "-o"]
        return out + [a.split("=", 1)[1] for a in args if a.startswith("--output=")]
    if name == "find":
        return [args[i + 1] for i, a in enumerate(args[:-1]) if a.startswith("-fprint")]
    return []


def check_pinned(targets: list[str], cwd: Path) -> None:
    for target in targets:
        if PINNED.search(str(resolve(cwd, target))):
            block(f"{target} is a pinned setup file, and Bash may not write it")


def git_call(tokens: list[str], cwd: Path) -> tuple[str, list[str], Path] | None:
    """Split `git [opts] <sub> <args>` into the subcommand, its args and its dir."""
    if tokens[:1] != ["git"]:
        return None
    i = 1
    where = cwd
    while i < len(tokens) and tokens[i].startswith("-"):
        if tokens[i] == "-C" and i + 1 < len(tokens):
            where = resolve(cwd, tokens[i + 1])
        i += 2 if tokens[i] in GIT_OPTS_WITH_VALUE else 1
    if i >= len(tokens):
        return None
    return tokens[i], tokens[i + 1 :], where


def check_push(args: list[str], where: Path) -> None:
    """Allow `git push origin b2` from the lead tree and own wp/<name> elsewhere."""
    words = [a for a in args if not a.startswith("-")]
    if bad := [a for a in args if a.startswith("-") and a not in PUSH_FLAGS]:
        block(f"push takes no {', '.join(bad)}; force pushes and deletes are denied")
    if len(words) != 2 or words[0] != PUSH_REMOTE:
        block(f"name the remote and one branch: `git push {PUSH_REMOTE} <branch>`")
    branch = current_branch(where)
    if in_tree(where, LEAD_TREE):
        if words[1] != LEAD_BRANCH or branch != LEAD_BRANCH:
            block(f"the lead's worktree pushes only `{LEAD_BRANCH}`")
        return
    if not branch or not branch.startswith(BUILDER_PREFIX) or words[1] != branch:
        block(f"a worktree pushes only its own {BUILDER_PREFIX}<name> branch")


def commit_paths(args: list[str], where: Path) -> list[str]:
    """Files a `git commit` would record: the named paths, else the staged ones."""
    named: list[str] = []
    skip = False
    for tok in args:
        if skip:
            skip = False
        elif tok in COMMIT_OPTS_WITH_VALUE:
            skip = True
        elif not tok.startswith("-"):
            named.append(tok)
    if named:
        return named
    return (git_out(where, "diff", "--cached", "--name-only") or "").split()


def outside(paths: list[str], dirs: tuple[str, ...]) -> list[str]:
    norm = [os.path.normpath(p) for p in paths]
    return [p for p in norm if not any(p == d or p.startswith(f"{d}/") for d in dirs)]


def check_main_git(sub: str, args: list[str]) -> None:
    """In the main checkout only git reads run, because B1 runs there."""
    positional = [a for a in args if not a.startswith("-")]
    reads = sub in GIT_READS or (sub == "branch" and not positional)
    if not reads and not (sub == "worktree" and args[:1] == ["list"]):
        block("B1 runs in the main checkout, so only git reads run there")


def check_git(sub: str, args: list[str], where: Path) -> None:
    flags = set(args)
    if in_tree(where, MAIN_TREE):
        check_main_git(sub, args)
    if sub == "push":
        check_push(args, where)
    elif sub == "remote" and args and args[0] not in REMOTE_READ_ONLY:
        block("remotes are the operator's; `git remote -v` is fine")
    elif sub == "add" and any(
        a in BROAD_ADD or BROAD_ADD_FLAGS.fullmatch(a) for a in args
    ):
        block("stage by path, never git add -A, -u, ., :/ or *")
    elif sub == "tag" and flags & {"-d", "--delete"}:
        block("tag deletes are denied")
    elif sub == "tag" and flags & {"-f", "--force"} and B2A_STARTED.exists():
        block("the tag never moves once B2.a starts")
    elif sub == "branch" and flags & BRANCH_CHANGE_FLAGS:
        block("only `git branch -d` and new branches; no force, move or copy")
    elif sub == "commit":
        check_commit(args, where)
    if in_tree(where, LEAD_TREE):
        check_lead_tree(sub, flags)


def check_commit(args: list[str], where: Path) -> None:
    if {"-a", "--all"} & set(args) or any(re.fullmatch(r"-a\w+", a) for a in args):
        block("stage by path, never git commit -a")
    paths = commit_paths(args, where)
    if B2A_STARTED.exists() and (bad := outside(paths, LATE_COMMIT_DIRS)):
        block(f"after B2.a starts, commits hold only docs/, not {bad[0]}")
    if in_tree(where, LEAD_TREE) and (bad := outside(paths, LEAD_COMMIT_DIRS)):
        block(f"lead commits hold only docs/ and eval/questions/, not {bad[0]}")


def check_lead_tree(sub: str, flags: set[str]) -> None:
    """The lead's worktree stays on b2 and never loses work."""
    if sub == "switch" or (sub == "checkout" and flags & {"-b", "-B", "--orphan"}):
        block("the lead's worktree stays on b2; use a builder worktree")
    if sub == "stash":
        block("the stash is shared with every worktree; commit WIP on a branch")
    if sub in {"reset", "clean"} and flags & {"--hard", "-f", "-fd", "-fdx", "--force"}:
        block("this would discard work in the lead's worktree")


def tree_root(path: Path) -> Path | None:
    """The lead tree, or the builder worktree or author view, that holds path."""
    if in_tree(path, LEAD_TREE):
        return LEAD_TREE
    if in_tree(path, WP) and path != WP:
        return WP / path.relative_to(WP).parts[0]
    return None


def check_python(words: list[str], cwd: Path) -> None:
    """Python runs only the fixed scripts, never -c, -m, stdin or other files."""
    if not re.fullmatch(r"python(3(\.\d+)?)?", words[0]):
        return
    script = words[1] if len(words) > 1 else "-"
    path = resolve(cwd, script)
    root = None if script.startswith("-") else tree_root(path)
    if root is None or path.relative_to(root).parts[:2] not in FIXED_PYTHON:
        block("python runs only the fixed scripts in scripts/b2/ and scripts/live/")


def check_live(cwd: Path) -> None:
    """A live script runs only after B1, from a clean lead tree on b2."""
    if not B1_DONE.exists():
        block("live scripts wait for the B1 done marker")
    if not in_tree(cwd, LEAD_TREE):
        block("live scripts run only from the lead's worktree")
    if current_branch(cwd) != LEAD_BRANCH:
        block("live scripts run only on b2")
    if git_out(cwd, "status", "--porcelain", "--", LIVE_DIR) != "":
        block("scripts/live/ has a local change, so no live script runs")


def is_live(words: list[str]) -> bool:
    if words[:2] == ["pharma-bench", "run"]:
        return True
    if words[:1] in (["python"], ["python3"]) and len(words) > 1:
        words = words[1:]
    return bool(words) and LIVE_DIR in words[0]


def normal(cwd: Path, value: str) -> Path:
    """The absolute path a word names, with no symlink followed."""
    return Path(os.path.normpath(cwd / Path(value).expanduser()))


def path_like(word: str, cwd: Path, strong_only: bool = False) -> bool:
    """A word that names a path: a slash, ~, . or .., else a glob or a file."""
    if "/" in word or word.startswith("~") or word in {".", ".."}:
        return True
    if strong_only or not word:
        return False
    try:
        return bool(GLOB_CHARS & set(word)) or (cwd / word).exists()
    except (OSError, ValueError):
        return True


def operand_words(name: str, args: list[str], cwd: Path) -> list[str]:
    """The path words in a command's arguments.

    A flag's `=value` counts when it holds a slash or ~. A grep pattern counts
    only then too, so `.*` or `[a-z]` is not a path. find's operands end at its
    first expression word.
    """
    out: list[str] = []
    pattern_due = name in GREPS
    i = 0
    while i < len(args):
        word = args[i]
        value = args[i + 1] if i + 1 < len(args) else ""
        if word.startswith("-") and len(word) > 1 and word != "--":
            if name == "find":
                break
            if name in GREPS and word in GREP_PATTERN_OPTS | GREP_FILE_OPTS:
                pattern_due = False
                strong = word in GREP_PATTERN_OPTS
                out += [value] if path_like(value, cwd, strong) else []
                i += 2
                continue
            if name in GREPS and word in GREP_OPTS_WITH_VALUE:
                i += 2
                continue
            if "=" in word and path_like(word.split("=", 1)[1], cwd, True):
                out.append(word.split("=", 1)[1])
        elif word != "--" and path_like(word, cwd, pattern_due):
            out.append(word)
        if word != "--" and not word.startswith("-"):
            pattern_due = False
        i += 1
    return out


def recursive(name: str, args: list[str]) -> bool:
    if name in {"find", "tree", "du", "rg"}:
        return True
    flags = [a for a in args if a.startswith("-") and not a.startswith("--")]
    if name == "ls":
        return any("R" in a for a in flags)
    return name in GREPS and (
        "--recursive" in args or any(set(a) & {"r", "R"} for a in flags)
    )


def simple_paths(raw: list[str], cwd: Path) -> tuple[list[Path], Path, str | None]:
    """Paths one simple command names, its new working folder and any body.

    The body is the text of `sh -c '...'` or `eval ...`, which is walked again.
    """
    words = command_words(raw)
    if not words:
        values = [t.split("=", 1)[1] for t in raw if "=" in t]
        return [normal(cwd, v) for v in values if path_like(v, cwd, True)], cwd, None
    prefix, head = raw[: len(raw) - len(words)], raw[len(raw) - len(words)]
    name, args = words[0], words[1:]
    found = [t.split("=", 1)[1] for t in prefix if "=" in t]
    found = [v for v in found if path_like(v, cwd, True)]
    if "/" in head:
        found.append(head)
    if name == "cd":
        target = normal(cwd, args[0] if args else str(Path.home()))
        return [normal(cwd, w) for w in found] + [target], target, None
    if name == "eval":
        return [normal(cwd, w) for w in found], cwd, " ".join(args)
    flag = next((a for a in args if SHELL_C_FLAG.fullmatch(a)), None)
    if name in SHELLS and flag is not None:
        rest = args[args.index(flag) + 1 :]
        return [normal(cwd, w) for w in found], cwd, rest[0] if rest else ""
    named = operand_words(name, args, cwd)
    paths = [normal(cwd, w) for w in found + named]
    deep = recursive(name, args)
    if name in LISTERS and not named and (name not in GREPS or deep):
        paths.append(cwd)
    if deep and any(in_tree(RUNS_LOCAL, p) for p in paths):
        paths.append(RUNS_LOCAL)
    return paths, cwd, None


def command_paths(command: str, cwd: Path) -> list[Path] | None:
    """Every path a command names, with each `cd` in the chain tracked.

    Redirect targets count. A heredoc delimiter, a here-string and the fd after
    `>&` do not. None means the command will not parse.
    """
    tokens = tokens_of(command)
    if tokens is None:
        return None
    paths: list[Path] = []
    raw: list[str] = []

    def flush() -> bool:
        nonlocal cwd
        found, cwd, body = simple_paths(raw, cwd)
        paths.extend(found)
        raw.clear()
        if body is None:
            return True
        inner = command_paths(body, cwd)
        paths.extend(inner or [])
        return inner is not None

    i = 0
    while i < len(tokens):
        tok = tokens[i]
        nxt = tokens[i + 1] if i + 1 < len(tokens) else ""
        if not is_operator(tok):
            if not (tok.isdigit() and nxt[:1] in {">", "<"}):
                raw.append(tok)
            i += 1
            continue
        if (set(tok) & set(";|()\n") or tok in {"&", "&&"}) and not flush():
            return None
        if ">" in tok or "<" in tok:
            skip = tok.startswith("<<") or (
                tok.endswith("&") and (nxt.isdigit() or nxt == "-")
            )
            if nxt and not is_operator(nxt) and not skip:
                paths.append(normal(cwd, nxt))
            i += 1 if is_operator(nxt) else 2
            continue
        i += 1
    return paths if flush() else None


def secret_path(path: Path) -> bool:
    """A .env* or .databrickscfg name, or a dot glob that matches one."""
    name = path.name
    if name.startswith(".") and set(name) & GLOB_CHARS:
        return any(fnmatch.fnmatch(n, name) for n in (".env", ".databrickscfg"))
    return name.startswith(".env") or name == ".databrickscfg"


def confined(agent: str) -> str:
    return f"{agent} works only in {AUTHOR_VIEW}, {SEALED}/{agent}/ and {AUTHOR_VENV}"


def author_allowed(path: Path, agent: str) -> bool:
    """Under the author view, the agent's sealed folder or the author venv.

    The path must sit there both as written and with symlinks followed. Only
    the venv may link out, because its python links to uv's python.
    """
    roots = (AUTHOR_VIEW, SEALED / agent, AUTHOR_VENV)
    if path == NO_FILE:
        return True
    if not any(in_tree(path, r) for r in roots):
        return False
    real = path.resolve()
    return in_tree(path, AUTHOR_VENV) or any(in_tree(real, r) for r in roots)


def check_named_paths(command: str, cwd: Path, agent: str | None) -> None:
    """No path into runs-local/ or a .env* file; authors stay in their roots."""
    paths = command_paths(command, cwd)
    if paths is None:
        if agent in AUTHORS:
            block(f"{agent} commands must parse, so this one is blocked")
        return
    for path in paths:
        if any(in_tree(p, RUNS_LOCAL) for p in (path, path.resolve())):
            block("commands may not use the main checkout's runs-local/")
        if secret_path(path):
            block("commands may not name .env, .envrc or .databrickscfg files")
        if agent in AUTHORS and not author_allowed(path, agent):
            block(confined(agent))


def check_text(text: str, agent: str | None) -> None:
    """Rules on raw text: never-list names and the sealed folder."""
    for name in NEVER_TEXT:
        if name in text:
            block(f"commands may not name {name}")
    if HOME_DIRS.search(text):
        block("commands may not name ~/.databricks, ~/.codex or ~/.ucode")
    refs = SEALED_REF.findall(text)
    if refs and agent is not None:
        if agent not in AUTHORS:
            block("the sealed question folder is for the lead and the two authors")
        if any(ref != agent for ref in refs):
            block(f"{agent} may use only {SEALED}/{agent}/")


def check_segment(words: list[str], cwd: Path, agent: str | None) -> None:
    if words[0] in CODEX_WORDS:
        block("run Codex only through scripts/b2/codex-run.sh")
    if words[0] in CLOUD_TOOLS and set(words) & CLOUD_DELETE_WORDS:
        block("no resource delete or Aura pause; the never list holds")
    if in_tree(cwd, MAIN_TREE) and words[:2] in (["uv", "sync"], ["uv", "lock"]):
        block("B1 runs in the main checkout, and uv sync or uv lock would change it")
    if agent in AUTHORS and words[0] == "git":
        block(f"{agent} runs no git")
    check_pinned(write_targets(words), cwd)
    check_python(words, cwd)
    if is_live(words):
        check_live(cwd)
    if call := git_call(words, cwd):
        check_git(*call)


def check_bash(command: str, cwd: Path, agent: str | None) -> None:
    check_text(command, agent)
    check_pinned(redirect_targets(command), cwd)
    check_named_paths(command, cwd, agent)
    for raw in segments(command):
        if any(SECRET_NAME.search(tok) for tok in raw):
            block("commands may not name .env, .envrc or .databrickscfg files")
        words = command_words(raw)
        if not words:
            continue
        if words[0] == "cd" and len(words) > 1:
            cwd = resolve(cwd, words[1])
            continue
        check_segment(words, cwd, agent)


def check_paths(
    tool: str, tool_input: dict[str, object], cwd: Path, agent: str | None
) -> None:
    """File tools: the text rules on each path, and the author roots."""
    paths = [str(tool_input[k]) for k in PATH_KEYS if tool_input.get(k)]
    glob = [str(tool_input.get("pattern", ""))] if tool == "Glob" else []
    check_text(" ".join(paths + glob), agent)
    if agent not in AUTHORS:
        return
    for value in paths or [str(cwd)]:
        if not author_allowed(normal(cwd, value), agent):
            block(confined(agent))


def agent_of(data: dict[str, object]) -> str | None:
    """None for the lead, else the agent type, which must be a project type."""
    agent_id, agent = data.get("agent_id"), data.get("agent_type")
    if agent_id is None and agent is None:
        return None
    if not isinstance(agent, str) or agent not in AGENT_TYPES:
        block(f"agent type {agent!r} is not one of {', '.join(sorted(AGENT_TYPES))}")
    return agent


def main() -> None:
    data = json.load(sys.stdin)
    if not isinstance(data, dict):
        block("the hook input is not a JSON object")
    agent = agent_of(data)
    tool_input = data.get("tool_input") or {}
    cwd = Path(data.get("cwd") or ".")
    if data.get("tool_name") == "Bash":
        check_bash(str(tool_input.get("command", "")), cwd, agent)
    else:
        check_paths(str(data.get("tool_name")), tool_input, cwd, agent)
