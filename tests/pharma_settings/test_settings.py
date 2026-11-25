"""``pharma_settings``: reading, loading and updating the root ``.env``."""

from __future__ import annotations

import io
import shlex
import stat
from pathlib import Path

import pytest

from pharma_settings import (
    ENV_FILE_VAR,
    SAMPLE_ENV_FILE,
    EnvFileError,
    env_path,
    load_env,
    read_env_file,
    shell_overrides,
    update_env,
)


def test_read_env_file_follows_source_rules(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# comment line\n"
        "\n"
        "FABRIC_CAPACITY_SKU=                   # default F2\n"
        "AZURE_LOCATION=eastus2  # same region\n"
        "export FABRIC_WORKSPACE_NAME=pharma-ws\n"
        "FABRIC_CAPACITY_ADMINS='a@x.com, b@x.com'\n"
        'FABRIC_LAKEHOUSE_NAME="SUPPLY_DEMO"\n'
    )
    assert read_env_file(env_file) == {
        "FABRIC_CAPACITY_SKU": "",
        "AZURE_LOCATION": "eastus2",
        "FABRIC_WORKSPACE_NAME": "pharma-ws",
        "FABRIC_CAPACITY_ADMINS": "a@x.com, b@x.com",
        "FABRIC_LAKEHOUSE_NAME": "SUPPLY_DEMO",
    }


def test_read_env_file_rejects_bad_lines(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("NOT AN ASSIGNMENT\n")
    with pytest.raises(EnvFileError, match=r"\.env:1: expected NAME=value"):
        read_env_file(env_file)


def _shlex_reader(path: Path) -> dict[str, str]:
    """The shlex reader this module used before python-dotenv, kept to show the
    parser change leaves .env.sample's values as they were."""
    values: dict[str, str] = {}
    for line in path.read_text().splitlines():
        tokens = shlex.split(line, comments=True)
        if tokens[:1] == ["export"]:
            tokens = tokens[1:]
        if tokens:
            name, sep, value = tokens[0].partition("=")
            if not sep:
                raise ValueError("expected NAME=value")
            values[name] = value
    return values


def test_the_sample_reads_as_the_shlex_reader_read_it() -> None:
    values = read_env_file(SAMPLE_ENV_FILE)
    assert values == _shlex_reader(SAMPLE_ENV_FILE)
    assert len(values) > 50


@pytest.mark.parametrize(
    ("line", "value", "shlex_value"),
    [
        ("A=two words", "two words", "two"),
        (r'A="tab\tmark"', "tab\tmark", r"tab\tmark"),
        (r'A="bell\a"', "bell\a", r"bell\a"),
        (r"A=back\ slash", r"back\ slash", "back slash"),
        (r"A='it\'s'", "it's", None),
        ("A = spaced", "spaced", None),
        ("A=b#c", "b#c", "b"),
        ('A=pre"q r"', 'pre"q r"', "preq r"),
        (r"A='a\\b'", "a\\b", r"a\\b"),
    ],
    ids=[
        "unquoted spaces",
        "tab escape in double quotes",
        "bell escape in double quotes",
        "backslash outside quotes",
        "escaped single quote",
        "spaces around equals",
        "hash inside a word",
        "quotes inside a word",
        "two backslashes in single quotes",
    ],
)
def test_the_known_differences_from_the_shlex_reader(
    tmp_path: Path, line: str, value: str, shlex_value: str | None
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(line + "\n")
    assert read_env_file(env_file) == {"A": value}
    if shlex_value is None:
        with pytest.raises(ValueError):
            _shlex_reader(env_file)
    else:
        assert _shlex_reader(env_file) == {"A": shlex_value}


def test_double_quote_escapes_are_decoded(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text('A="tab\\there \\"q\\" back\\\\slash"\n')
    assert read_env_file(env_file) == {"A": 'tab\there "q" back\\slash'}


def test_a_line_the_shlex_writer_wrote_for_a_single_quote_raises(
    tmp_path: Path,
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("A=" + shlex.quote("it's") + "\n")
    assert _shlex_reader(env_file) == {"A": "it's"}
    with pytest.raises(EnvFileError, match=r"\.env:1: expected NAME=value"):
        read_env_file(env_file)


def test_references_are_not_expanded(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("A=x\nB=$A\nC=${A}-${HOME}\n")
    assert read_env_file(env_file) == {"A": "x", "B": "$A", "C": "${A}-${HOME}"}


LEAK_MARKER = "leak-marker-91c2"


@pytest.mark.parametrize(
    ("text", "line"),
    [
        ("# top\n\n\nNOT AN ASSIGNMENT\n", 4),
        ("A=a\nNAME_ONLY\n", 2),
        ("A=a\n1A=x\n", 2),
        ("A=a\nexport\n", 2),
        (f'A=a\nB="{LEAK_MARKER}"tail\n', 2),
        (f'A=a\n\nB="{LEAK_MARKER}\n', 3),
    ],
    ids=[
        "no equals sign",
        "name only",
        "bad name",
        "export alone",
        "text after a quote",
        "unclosed quote",
    ],
)
def test_a_bad_line_raises_with_its_number_but_not_its_text(
    tmp_path: Path, text: str, line: int
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(text)
    with pytest.raises(
        EnvFileError, match=rf"\.env:{line}: expected NAME=value"
    ) as exc:
        read_env_file(env_file)
    assert LEAK_MARKER not in str(exc.value)


def test_a_value_that_spans_lines_is_refused(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text('A=a\nB="one\ntwo"\nC=c\n')
    with pytest.raises(EnvFileError, match=r"\.env:2: a value cannot hold a line"):
        read_env_file(env_file)


def test_a_file_that_is_not_utf8_is_refused(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_bytes(b"A=caf\xe9\n")
    with pytest.raises(EnvFileError, match="not valid UTF-8"):
        read_env_file(env_file)


def test_env_path_prefers_the_variable(tmp_path: Path) -> None:
    assert env_path({ENV_FILE_VAR: str(tmp_path / "x.env")}) == tmp_path / "x.env"
    assert env_path({}).name == ".env"


def test_load_env_keeps_shell_values(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("A=file\nB=file\n")
    environ = {ENV_FILE_VAR: str(env_file), "A": "shell"}
    assert load_env(environ) == env_file
    assert environ["A"] == "shell"
    assert environ["B"] == "file"


def test_load_env_requires_a_named_file(tmp_path: Path) -> None:
    with pytest.raises(EnvFileError, match="does not exist"):
        load_env({ENV_FILE_VAR: str(tmp_path / "missing.env")})


def test_shell_overrides_lists_names_only(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("A=file\nB=same\nC=file\n")
    environ = {"A": "shell", "B": "same"}
    assert shell_overrides(environ, env_file) == ["A"]


def test_update_env_replaces_in_place_and_keeps_comments(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("# top\nA=old   # why A\nB='quoted # not a comment'\nC=c\n")
    update_env({"A": "new", "B": "plain"}, env_file)
    assert env_file.read_text() == "# top\nA=new   # why A\nB=plain\nC=c\n"


def test_update_env_appends_new_names_under_the_note(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("A=a\n")
    update_env({"NEW": "has space", "EMPTY": ""}, env_file, note="Written by x")
    assert env_file.read_text() == ("A=a\n\n# Written by x\nNEW='has space'\nEMPTY=\n")
    assert read_env_file(env_file) == {"A": "a", "NEW": "has space", "EMPTY": ""}


def test_update_env_creates_the_file_mode_600(tmp_path: Path) -> None:
    env_file = tmp_path / "sub" / ".env"
    update_env({"A": "a"}, env_file)
    assert stat.S_IMODE(env_file.stat().st_mode) == 0o600
    env_file.chmod(0o644)
    update_env({"A": "b"}, env_file)
    assert stat.S_IMODE(env_file.stat().st_mode) == 0o600


def test_update_env_reads_utf8_under_a_non_utf8_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # On Python 3.11+ Path.read_text with no encoding asks io.text_encoding,
    # which names the locale. Make that default latin-1, as a non-UTF-8
    # locale would, so a read that leaves out encoding misreads the file.
    real_text_encoding = io.text_encoding

    def latin1_default(encoding: str | None, stacklevel: int = 2) -> str:
        return "latin-1" if encoding is None else real_text_encoding(encoding)

    env_file = tmp_path / ".env"
    kept = "NAME='caf\u00e9 \u65e5\u672c'  # r\u00e9sum\u00e9"
    env_file.write_bytes(f"{kept}\nA=old\n".encode())
    monkeypatch.setattr(io, "text_encoding", latin1_default)
    assert env_file.read_text() != env_file.read_text(encoding="utf-8")
    update_env({"A": "new"}, env_file)
    assert env_file.read_bytes() == f"{kept}\nA=new\n".encode()


def test_update_env_follows_a_symlink(tmp_path: Path) -> None:
    real = tmp_path / ".env"
    real.write_text("A=a\n")
    link = tmp_path / "infra.env"
    link.symlink_to(real)
    update_env({"A": "b"}, link)
    assert link.is_symlink()
    assert read_env_file(real) == {"A": "b"}


@pytest.mark.parametrize(
    ("value", "written"),
    [
        ("plain-1.2/x@y:z", "plain-1.2/x@y:z"),
        ("has space", "'has space'"),
        ("=x", "'=x'"),
        ("x:=y", "'x:=y'"),
        ("a$b `c` #d", "'a$b `c` #d'"),
        ("it's", '"it\'s"'),
        ("back\\slash", '"back\\\\slash"'),
        ('say "hi" it\'s', '"say \\"hi\\" it\'s"'),
        ("tab\\t", '"tab\\\\t"'),
    ],
)
def test_update_env_writes_what_bash_and_the_reader_both_read_back(
    tmp_path: Path, value: str, written: str
) -> None:
    # Bash reads a single-quoted value as it stands, and in double quotes it
    # decodes only \\, \", \$, \` and a backslash before a line break. The
    # writer uses only forms where python-dotenv reads the same value.
    env_file = tmp_path / ".env"
    update_env({"A": value}, env_file)
    assert env_file.read_text() == f"A={written}\n"
    assert read_env_file(env_file) == {"A": value}


@pytest.mark.parametrize("value", ["it's $HOME", "back\\slash`cmd`"])
def test_update_env_refuses_a_value_no_quoting_keeps_for_both(
    tmp_path: Path, value: str
) -> None:
    env_file = tmp_path / ".env"
    with pytest.raises(EnvFileError, match="A: a value cannot hold"):
        update_env({"A": value}, env_file)
    assert not env_file.exists()


@pytest.mark.parametrize(
    "char", ["\x0b", "\x0c", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029"]
)
def test_update_env_refuses_every_character_splitlines_breaks_on(
    tmp_path: Path, char: str
) -> None:
    env_file = tmp_path / ".env"
    with pytest.raises(EnvFileError, match="line break"):
        update_env({"A": f"x{char}y"}, env_file)
    assert not env_file.exists()


def test_update_env_rejects_line_breaks_and_bad_names(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    with pytest.raises(EnvFileError, match="line break"):
        update_env({"A": "x\ny"}, env_file)
    with pytest.raises(EnvFileError, match="not a valid variable name"):
        update_env({"1A": "x"}, env_file)
    assert not env_file.exists()
