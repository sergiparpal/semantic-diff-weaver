"""Configuration files are untrusted repository content, and the ones a repository names hold its
secrets more often than any other file: values reach the output redacted, documents are read under
budgets and constructed into nothing, and a link is never followed."""

from __future__ import annotations

import json
import tracemalloc
from pathlib import Path

import pytest

from semantic_diff_weaver.cli import EXIT_SUCCESS, main
from semantic_diff_weaver.schema_diff.deltas import MAX_SYMBOL_CHARS
from semantic_diff_weaver.schema_diff.load import DocumentError, load_document
from semantic_diff_weaver.service import analyze
from tests.conftest import git

NAMED = "version: 1\npaths:\n  config_files: ['config/**', 'settings.toml']\n"
ESC, RLO = chr(0x1B), chr(0x202E)
BACKSLASH = chr(92)


def _aliased(key: str, value: int) -> str:
    """A key under an anchor, which four levels of nine aliases set 6,561 times over."""
    lines = [f"a0: &a0\n  ? {key}\n  : {value}\n"]
    for level in range(1, 5):
        aliases = ", ".join(f"x{index}: *a{level - 1}" for index in range(9))
        lines.append(f"a{level}: &a{level} {{{aliases}}}\n")
    return "".join(lines)


def _dotted(parts: int) -> str:
    return ".".join(["a"] * parts)


def _lines(line: str, size: int, tail: str = "") -> str:
    """`line`, numbered from 0, as many times as reach `size` characters, then `tail`."""
    lines, length = [], 0
    while length < size:
        lines.append(line.format(len(lines)))
        length += len(lines[-1])
    return "".join(lines) + tail


# A key of 16,000 parts, in 32 KB, and 40,000 short dotted keys below a header of 1,000 parts, in
# 511 KB: `tomllib` took 1.0 GB to parse the first and 6.4 seconds the second.
LONG_TOML_KEY = f"{_dotted(16_000)} = 1\n"
KEYS_BELOW_A_LONG_HEADER = f"[{_dotted(1_000)}]\n" + "".join(
    f"k{index}.b = 1\n" for index in range(40_000)
)


def _envelope(repo_factory, old: dict[str, str], new: dict[str, str]) -> dict:
    repo, base, head = repo_factory(
        {".semantic-diff-weaver.yaml": NAMED, **old}, {".semantic-diff-weaver.yaml": NAMED, **new}
    )
    envelope = analyze({"repo_path": str(repo), "base_ref": base, "head_ref": head})
    assert envelope["success"] is True
    return envelope


SECRETS = {
    "password": "hunter2-correct-horse",
    "uri": "s3cr3t-in-a-dsn",
    "github": "ghp_" + "Q" * 36,
    "bearer": "abcDEF123456789xyz",
}


def test_secrets_a_configuration_file_holds_reach_no_output(repo_factory) -> None:
    old_yaml = (
        "database:\n"
        f"  password: {SECRETS['password']}\n"
        f"  dsn: postgres://app:{SECRETS['uri']}@db.internal/app\n"
        "http:\n"
        f"  authorization: Bearer {SECRETS['bearer']}\n"
    )
    new_yaml = "database:\n  password: other\n  dsn: postgres://db.internal/app\nhttp: {}\n"
    old_toml = f"[github]\ntoken = '{SECRETS['github']}'\n"
    new_toml = "[github]\ntoken = 'none'\n"
    envelope = _envelope(
        repo_factory,
        {"config/app.yaml": old_yaml, "settings.toml": old_toml},
        {"config/app.yaml": new_yaml, "settings.toml": new_toml},
    )
    symbols = {item["evidence"][0]["symbol"] for item in envelope["analysis"]["behavior_changes"]}
    assert {"database.password", "database.dsn", "http.authorization", "github.token"} <= symbols
    shown = json.dumps(envelope)
    assert "[REDACTED]" in shown
    for secret in SECRETS.values():
        assert secret not in shown


@pytest.mark.parametrize(
    "shape",
    [
        "[password: {0}]",
        "!!omap [password: {0}]",
        "!!pairs [password: {0}]",
        "!!set {{password={0}}}",
    ],
    ids=["list", "omap", "pairs", "set"],
)
def test_a_secret_in_a_tagged_collection_reaches_no_output(repo_factory, shape: str) -> None:
    """The pairs of `!!omap` and `!!pairs` were shown as the text of Python's tuples, where a name
    is followed by a comma, which redaction does not read as giving it a value."""
    envelope = _envelope(
        repo_factory,
        *(
            {"config/app.yaml": f"database: {shape.format(secret)}\n"}
            for secret in (SECRETS["password"], SECRETS["uri"])
        ),
    )
    (behavior,) = envelope["analysis"]["behavior_changes"]
    assert behavior["evidence"][0]["symbol"] == "database"
    shown = json.dumps(envelope)
    assert "password" in shown and "[REDACTED]" in shown
    assert SECRETS["password"] not in shown and SECRETS["uri"] not in shown


@pytest.mark.parametrize(
    ("name", "text"),
    [
        (
            "config/bomb.yaml",
            "l0: &l0 [lol, lol, lol, lol, lol, lol, lol, lol, lol]\n"
            + "".join(
                f"l{level}: &l{level} [{', '.join([f'*l{level - 1}'] * 9)}]\n"
                for level in range(1, 9)
            ),
        ),
        (
            "config/merged.yaml",
            "l0: &l0 {k: 1}\n"
            + "".join(
                f"l{level}: &l{level} {{<<: [{', '.join([f'*l{level - 1}'] * 10)}]}}\n"
                for level in range(1, 7)
            ),
        ),
        (
            "config/pairs.yaml",
            "a: !!pairs\n  - l0: &l0 [lol, lol]\n"
            + "".join(
                f"  - l{level}: &l{level} [{', '.join([f'*l{level - 1}'] * 10)}]\n"
                for level in range(1, 7)
            ),
        ),
        ("settings.toml", "a = " + "[" * 50_000 + "]" * 50_000 + "\n"),
        ("config/deep.json", "[" * 100_000 + "]" * 100_000),
        ("config/tagged.yaml", "hook: !!python/object/apply:os.getcwd []\n"),
        # Each dot of a key is one more name on the way to its value, and an alias takes them
        # again: 262,440 names, past the 200,000 a revision's keys may hold.
        ("config/names.yaml", _aliased(".".join(["n"] * 40), 1)),
        # A key of 40,000 characters, of which aliases repeat 295 million: 40 KB.
        ("config/text.yaml", _aliased("k" * 40_000, 1)),
        # 4,817 decimal digits, where Python writes no integer of more than 4,300.
        ("config/huge.yaml", "a: 0x" + "f" * 4_000 + "\n"),
        ("settings.toml", "a = 0x" + "f" * 4_000 + "\n"),
        ("settings.toml", LONG_TOML_KEY),
        ("settings.toml", KEYS_BELOW_A_LONG_HEADER),
    ],
    ids=[
        "alias-bomb",
        "merge-keys",
        "pairs",
        "deep-toml",
        "deep-json",
        "python-tag",
        "aliased-names",
        "aliased-text",
        "huge-yaml-integer",
        "huge-toml-integer",
        "long-toml-key",
        "toml-keys-below-a-long-header",
    ],
)
def test_a_hostile_configuration_file_is_left_unread_not_run(
    repo_factory, name: str, text: str
) -> None:
    empty = "{}" if name.endswith(".json") else "a = 1\n" if name.endswith(".toml") else "a: 1\n"
    analysis = _envelope(repo_factory, {name: empty}, {name: text})["analysis"]
    assert [item["evidence"][0]["symbol"] for item in analysis["behavior_changes"]] == [
        "<document>"
    ]
    assert {"reason": "parse_incomplete_config_files", "count": 1} in analysis["scope"]["omitted"]
    assert analysis["summary"]["verdict"] != "pass"


@pytest.mark.parametrize("name", ["config/app.json", "config/app.yaml"])
def test_half_a_surrogate_pair_in_a_key_and_a_value_is_printed(
    repo_factory, capsys, name: str
) -> None:
    """UTF-8 writes none, so one in a configuration file, as a message cut in the middle of an
    emoji holds, ended the command in a traceback. A whole pair is the character it stands for,
    which PyYAML reads as its two halves."""
    half, pair = BACKSLASH + "ud83d", BACKSLASH + "ud83d" + BACKSLASH + "ude80"
    files = [
        {".semantic-diff-weaver.yaml": NAMED, name: f'{{"sale{half}": "{value}", "{pair}": 1}}'}
        for value in ("none", f"{pair} today {half}")
    ]
    repo, base, head = repo_factory(*files)
    arguments = ["--repo", str(repo), "--base", base, "--head", head, "--no-llm"]
    assert main([*arguments, "--format", "both"]) == EXIT_SUCCESS
    envelope = json.loads(capsys.readouterr().out)
    (behavior,) = envelope["analysis"]["behavior_changes"]
    (evidence,) = behavior["evidence"]
    assert evidence["symbol"] == f"sale{half}"
    # The value is shown as JSON, where the backslash of the escape is two.
    assert evidence["new"] == f'sale{half}: "{chr(0x1F680)} today {BACKSLASH}{half}"'


@pytest.mark.parametrize("shape", ["long-key", "aliases"])
def test_a_long_key_above_many_values_is_compared_in_memory_linear_in_the_file(
    repo_factory, shape: str
) -> None:
    """Each value's dotted key path was written out whole: a key of 40,000 characters above 5,000
    values, in a file of 99 KB, took 400 MB to compare, and one of 2,000 above the 6,561 values that
    aliases make of one, in a file of 2 KB, 35 MB."""
    if shape == "long-key":
        name, key, most = "config/app.json", "k" * 40_000, 40_000_000
        old, new = (
            json.dumps({key: {f"v{index}": value for index in range(5_000)}}) for value in (0, 1)
        )
    else:
        name, key, most = "config/app.yaml", "k" * 2_000, 15_000_000
        old, new = _aliased(key, 0), _aliased(key, 1)
    repo, base, head = repo_factory(
        {".semantic-diff-weaver.yaml": NAMED, name: old},
        {".semantic-diff-weaver.yaml": NAMED, name: new},
    )
    tracemalloc.start()
    try:
        envelope = analyze({"repo_path": str(repo), "base_ref": base, "head_ref": head})
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < most
    analysis = envelope["analysis"]
    # Every value changed, and the first changes are each named by its path, cut as a symbol is.
    warning = f"Only the first changes of the configuration file {name!r} were compared."
    assert warning in analysis["warnings"]
    symbols = {item["evidence"][0]["symbol"] for item in analysis["behavior_changes"]}
    assert symbols and all(len(symbol) == MAX_SYMBOL_CHARS for symbol in symbols)


@pytest.mark.parametrize(
    ("text", "message", "most"),
    [
        (f"{_dotted(8_000)} = 1\n", "depth", 1_000_000),
        (f"[{_dotted(1_000)}]\n" + _lines("k{}.b = 1\n", 50_000), "depth", 1_000_000),
        (_lines("k{}." + _dotted(63) + " = 1\n", 1_000_000, "[z]\n"), "node", 64_000_000),
    ],
    ids=["long-key", "keys-below-a-long-header", "keys-at-the-depth-budget"],
)
def test_a_toml_document_past_its_budgets_is_refused_before_it_is_parsed(
    text: str, message: str, most: int
) -> None:
    """Every key with dots kept `tomllib` a tuple for each table on its way, the header's parts and
    as many of its own: a key of 8,000 parts, in 16 KB, took 260 MB, 1,000 parts of a header over
    4,500 dotted keys, in 50 KB, 37 MB, and a megabyte of dotted keys of 64 parts 640 MB, each of
    them refused only after the parse. A megabyte of keys at the depth budget is the most that the
    reading before it takes."""
    tracemalloc.start()
    try:
        with pytest.raises(DocumentError, match=message):
            load_document("settings.toml", text)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < most


def test_a_symlinked_configuration_file_is_not_read_and_is_not_complete(tmp_path: Path) -> None:
    outside = tmp_path / "secret.yaml"
    outside.write_text("password: hunter2-correct-horse\n", encoding="utf-8")
    repo = tmp_path / "repo"
    (repo / "config").mkdir(parents=True)
    git(repo, "init", "-q")
    (repo / ".semantic-diff-weaver.yaml").write_text(NAMED, encoding="utf-8")
    link = repo / "config" / "app.yaml"
    try:
        link.symlink_to(Path("..") / ".." / "secret.yaml")
    except OSError:
        pytest.skip("symlink creation is unavailable")
    git(repo, "add", "--all")
    git(repo, "commit", "-q", "-m", "base")
    base = git(repo, "rev-parse", "HEAD")
    link.unlink()
    link.symlink_to(Path("..") / ".." / "repo" / ".." / "secret.yaml")
    git(repo, "add", "--all")
    git(repo, "commit", "-q", "-m", "head")
    envelope = analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": "HEAD", "output_format": "json"}
    )
    assert envelope["scope"]["excluded_counts"] == {"unreadable_config_file": 1}
    assert envelope["scope"]["truncated"] is True
    assert "hunter2" not in json.dumps(envelope)


def test_controls_and_markdown_in_a_key_are_shown_escaped(repo_factory) -> None:
    key = f"flags{ESC}[31m{RLO}**bold**[link](javascript:alert)````"
    envelope = _envelope(
        repo_factory,
        {"config/app.json": json.dumps({key: False})},
        {"config/app.json": json.dumps({key: True})},
    )
    (behavior,) = envelope["analysis"]["behavior_changes"]
    assert behavior["evidence"][0]["symbol"] == key
    markdown = envelope["markdown"]
    assert ESC not in markdown and RLO not in markdown
    # The key is a code span its own four backticks cannot close, with its controls made
    # visible, and the evidence's fence below stays whole.
    shown = key.replace(ESC, r"\u001b").replace(RLO, r"\u202e")
    (line,) = (line for line in markdown.splitlines() if "Evidence `ev-" in line)
    assert line.endswith(f"— ````` {shown} `````")
    fences = [item.strip() for item in markdown.splitlines() if item.lstrip().startswith("````")]
    assert fences == ["````text", "````"]
