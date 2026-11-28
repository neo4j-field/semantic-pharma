"""Check a sealed question author folder: its layout, its files and its wording.

Usage: check_questions.py <folder>

It prints one line per failure as `<path relative to the folder>: <rule>` and
exits 1. With no failure it prints OK and exits 0. A line names the file, the
field and the rule only. It never holds question text, a key value or SQL,
because the lead's records go into git.

Layout: the folder holds reads.log, summary.yaml and one or more halves. Each
author half, author/ or gpt-fallback/, holds questions/<ID>.yaml, sql/ and
trap-notes.yaml. The keycheck/ half holds inbox/ and keys/<OTHER_ID>.yaml.
Every id in the highest-numbered keycheck/inbox/run-<n>.yaml, a YAML list of
ids, needs a key file whose run is n.

Columns: a question's column in the counts table comes from its id prefix,
never from its author field. CQ is the Claude column and GQ the GPT column.
Ids run <prefix>01 to <prefix>24, and a file's name is its id. All ids in one
half share one prefix. gpt-fallback/ is checked on its own against the GPT
column, so its ids are GQ. Key files take the prefix that author/ does not.

Trap notes: trap-notes.yaml maps each note id TN<nn> to its tables, plant and
effect. No note holds a question id, and every note a question names exists.

Neutral wording: question text fails when it holds a word with an underscore,
a platform word, or a whole-word, case-insensitive match of a table or column
name in data/manifest.json that is not a plain word. The platform words are
Databricks, Fabric, Unity Catalog, lakehouse, Genie, Neo4j and graph. A plain
word has only letters and at least one vowel, counting y as a vowel. So region
and plant pass and whslr fails. Digits elsewhere in the text are allowed.

It is standalone: it imports only the standard library, pydantic and yaml,
never src/, so the authors' small venv runs it.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    TypeAdapter,
    ValidationError,
    model_validator,
)

MANIFEST = Path(__file__).resolve().parents[2] / "data" / "manifest.json"
COLUMNS = {"CQ": "Claude", "GQ": "GPT"}
AUTHOR_HALVES = ("author", "gpt-fallback")
ID = re.compile(r"(CQ|GQ)(0[1-9]|1\d|2[0-4])")
QUESTION_ID = re.compile(r"\b[CG]Q\d+\b")
PLATFORM = re.compile(
    r"\b(databricks|fabric|unity\s+catalog|lakehouse|genie|neo4j|graph)\b",
    re.IGNORECASE,
)
PLAIN = re.compile(r"[a-z]*[aeiouy][a-z]*")
RUN = re.compile(r"run-(\d+)\.yaml")

Hops = Annotated[int, Field(ge=0, le=4)]
Names = tuple[str, ...]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Abs(Strict):
    abs_: float = Field(alias="abs", ge=0)


class Rel(Strict):
    rel: float = Field(ge=0)


class Fact(Strict):
    name: str
    type: Literal["value", "set", "ranked_list", "boolean"]
    tolerance: Literal["exact"] | Abs | Rel
    weight: Literal["main", "supporting"]
    key_source: Literal["sql", "spec", "policy"]
    prompt: str
    key: JsonValue
    sql: str | None = None
    policy_cite: str | None = None

    @model_validator(mode="after")
    def _one_source(self) -> Fact:
        if (self.sql is None) == (self.policy_cite is None):
            raise ValueError("give sql or policy_cite, not both")
        return self


class Tables(Strict):
    databricks: Names = ()
    fabric: Names = ()


class Crossing(Strict):
    from_: str | Names = Field(alias="from")
    to: str | Names
    declined: bool = False


class RouteKey(Strict):
    tables_of_record: Tables
    decoy_tables: Names
    crossing_keys: tuple[Crossing, ...]
    hop_count: Hops


class Misreading(Strict):
    sql: str
    fact: str
    reading: str
    output: JsonValue


class Question(Strict):
    id: str
    set_: Literal["dev", "eval"] = Field(alias="set")
    skill: Literal[
        "C1", "C2", "C3", "C4", "C5", "C6", "S1", "S2", "S3", "S4", "S5", "S6", "S7"
    ]
    platforms: frozenset[Literal["databricks", "fabric"]] = Field(min_length=1)
    difficulty: Literal["easy", "medium", "hard"]
    hop_count: Hops
    w_answerable: bool
    w_answerable_note: str
    tool_shaped: None
    author: Literal["GPT", "Claude"]
    role: str
    purpose: Names
    question: str
    reading: str
    route_key: RouteKey
    answer_schema: tuple[Fact, ...] = Field(min_length=1)
    forbidden_tables: Names
    key_status: Literal["final", "needs_trap"]
    current_output: dict[str, JsonValue]
    duckdb_seconds: dict[str, float]
    misreadings: tuple[Misreading, ...]
    trap_notes: Names
    dropped: Literal[True] | None = None


class Ambiguity(Strict):
    reading: str
    answer: JsonValue


class KeyFile(Strict):
    id: str
    run: int = Field(ge=1)
    answer_schema: tuple[Fact, ...] = Field(min_length=1)
    route_key: RouteKey
    w_answerable: bool
    w_answerable_note: str
    reading: str
    ambiguities: tuple[Ambiguity, ...]


class TrapNote(Strict):
    tables: Names = Field(min_length=1)
    plant: str
    effect: str


class _Column(BaseModel):
    name: str


class _Table(BaseModel):
    name: str
    columns: tuple[_Column, ...]


class Manifest(BaseModel):
    tables: tuple[_Table, ...]


QUESTION = TypeAdapter(Question)
KEY_FILE = TypeAdapter(KeyFile)
TRAP_NOTES = TypeAdapter(dict[Annotated[str, Field(pattern=r"^TN\d{2}$")], TrapNote])
RUN_LIST = TypeAdapter(Names)


class _Loader(yaml.SafeLoader):
    """Keeps a date as the ISO string the keys use."""


def _as_text(loader: _Loader, node: yaml.Node) -> str:
    return str(node.value)


_Loader.add_constructor("tag:yaml.org,2002:timestamp", _as_text)


def load[T](
    root: Path, path: Path, shape: TypeAdapter[T], fails: list[str]
) -> T | None:
    """The file in its model, or None after adding its failures to fails."""
    rel = path.relative_to(root)
    try:
        return shape.validate_python(yaml.load(path.read_text(), Loader=_Loader))  # noqa: S506 - a SafeLoader
    except yaml.YAMLError:
        fails.append(f"{rel}: not valid YAML")
    except ValidationError as err:
        for error in err.errors(include_url=False, include_input=False):
            field = ".".join(str(part) for part in error["loc"]) or "file"
            fails.append(f"{rel}: {field}: {error['msg']}")
    return None


def non_plain_names(manifest: Path) -> set[str]:
    """Every manifest table and column name that is not a plain word."""
    tables = Manifest.model_validate_json(manifest.read_text()).tables
    names = {t.name.lower() for t in tables}
    names |= {c.name.lower() for t in tables for c in t.columns}
    return {name for name in names if not PLAIN.fullmatch(name)}


def wording(text: str, names: set[str]) -> list[str]:
    """The neutral wording rules the question text breaks."""
    words = set(re.findall(r"\w+", text.lower()))
    rules = []
    if any("_" in word for word in words):
        rules.append("a word with an underscore")
    if PLATFORM.search(text):
        rules.append("a platform word")
    if words & names:
        rules.append("a table or column name")
    return rules


def require(folder: Path, rel: str, fails: list[str]) -> bool:
    """True when rel exists in folder: a folder when it ends in /."""
    path = folder / rel
    found = path.is_dir() if rel.endswith("/") else path.is_file()
    if not found:
        fails.append(f"{rel}: missing")
    return found


def check_ids(
    folder: Path, half: str, paths: list[Path], want: str | None, fails: list[str]
) -> str | None:
    """The one id prefix a half's file names share, after checking each name."""
    prefixes = set()
    for path in paths:
        if match := ID.fullmatch(path.stem):
            prefixes.add(match[1])
        else:
            fails.append(f"{path.relative_to(folder)}: name is not an id 01 to 24")
    if want is not None and prefixes - {want}:
        fails.append(f"{half}/: ids must have the {want} prefix")
    if len(prefixes) > 1:
        fails.append(f"{half}/: ids mix prefixes")
    return prefixes.pop() if len(prefixes) == 1 else None


def check_trap_notes(folder: Path, half: str, fails: list[str]) -> dict[str, TrapNote]:
    """The half's trap notes, after checking that none holds a question id."""
    rel = f"{half}/trap-notes.yaml"
    if not require(folder, rel, fails):
        return {}
    notes = load(folder, folder / rel, TRAP_NOTES, fails) or {}
    for note_id, note in notes.items():
        if any(QUESTION_ID.search(t) for t in (*note.tables, note.plant, note.effect)):
            fails.append(f"{rel}: {note_id}: holds a question id")
    return notes


def check_author_half(
    folder: Path, half: str, want: str | None, names: set[str], fails: list[str]
) -> str | None:
    """Check one author half and return its id prefix."""
    require(folder, f"{half}/sql/", fails)
    notes = check_trap_notes(folder, half, fails)
    if not require(folder, f"{half}/questions/", fails):
        return None
    paths = sorted((folder / half / "questions").glob("*.yaml"))
    prefix = check_ids(folder, half, paths, want, fails)
    for path in paths:
        question = load(folder, path, QUESTION, fails)
        if question is None:
            continue
        rel = path.relative_to(folder)
        if question.id != path.stem:
            fails.append(f"{rel}: id: is not the file name")
        fails.extend(f"{rel}: question: {r}" for r in wording(question.question, names))
        fails.extend(
            f"{rel}: trap_notes: {note} is not in {half}/trap-notes.yaml"
            for note in question.trap_notes
            if note not in notes
        )
    return prefix


def check_keycheck(folder: Path, want: str | None, fails: list[str]) -> None:
    """Check the key files and that they answer the latest run list."""
    require(folder, "keycheck/inbox/", fails)
    require(folder, "keycheck/keys/", fails)
    paths = sorted((folder / "keycheck" / "keys").glob("*.yaml"))
    check_ids(folder, "keycheck/keys", paths, want, fails)
    runs = {}
    for path in paths:
        key_file = load(folder, path, KEY_FILE, fails)
        if key_file is None:
            continue
        runs[path.stem] = key_file.run
        if key_file.id != path.stem:
            fails.append(f"{path.relative_to(folder)}: id: is not the file name")
    lists = {
        int(match[1]): path
        for path in (folder / "keycheck" / "inbox").glob("run-*.yaml")
        if (match := RUN.fullmatch(path.name))
    }
    if lists:
        latest = max(lists)
        fails.extend(
            f"keycheck/keys/{key_id}.yaml: needs run {latest}"
            for key_id in load(folder, lists[latest], RUN_LIST, fails) or ()
            if runs.get(key_id) != latest
        )


def check(folder: Path) -> list[str]:
    """Every failure in a sealed author folder."""
    fails: list[str] = []
    require(folder, "reads.log", fails)
    require(folder, "summary.yaml", fails)
    halves = [h for h in (*AUTHOR_HALVES, "keycheck") if (folder / h).is_dir()]
    if not halves:
        fails.append(".: needs author/, gpt-fallback/ or keycheck/")
    names = non_plain_names(MANIFEST)
    prefix = None
    if "author" in halves:
        prefix = check_author_half(folder, "author", None, names, fails)
    if "gpt-fallback" in halves:
        check_author_half(folder, "gpt-fallback", "GQ", names, fails)
    if "keycheck" in halves:
        other = None if prefix is None else next(p for p in COLUMNS if p != prefix)
        check_keycheck(folder, other, fails)
    return fails


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check a sealed author folder.")
    parser.add_argument("folder", type=Path)
    fails = check(parser.parse_args(argv).folder)
    print("\n".join(fails) or "OK")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
