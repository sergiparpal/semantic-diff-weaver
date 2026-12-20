"""A repository chooses its files' names and the keys of the tool's own configuration, and errors,
warnings, and reasons that name them reach a terminal, the log of a workflow run, or an agent.

A runner of GitHub Actions takes a line of standard output or of standard error that starts with
`::warning::` for a command, and `##[warning]` wherever a line holds it. Such a command forges an
annotation, masks words in the rest of the log, or sets an output of the step, which a later one may
trust. So each place that names something names it as text alone: escaped, and cut where it is long.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from semantic_diff_weaver.ast_diff.extract import MAX_SYMBOL_NAME_CHARS
from semantic_diff_weaver.cli import EXIT_ANALYSIS_ERROR, EXIT_WHOLE_SUITE, main
from semantic_diff_weaver.schema_diff.deltas import MAX_DOCUMENT_DELTAS
from semantic_diff_weaver.service import analyze, select
from semantic_diff_weaver.test_mapper import MAX_NAME_CHARS
from semantic_diff_weaver.textutil import MAX_SHOWN_NAME_CHARS

Factory = Callable[..., tuple[Path, str, str]]

ESC, RLO, SELECTOR = chr(0x1B), chr(0x202E), chr(0xFE0F)
ON_POSIX = pytest.mark.skipif(os.name == "nt", reason="no such name on Windows")
# A name, and how a message shows it.
NAMES = [
    pytest.param("x\n::warning::w", "x\\n::warning::w", id="new-line", marks=ON_POSIX),
    pytest.param("##[warning]w", "##\\[warning]w", id="command"),
    pytest.param(f"#{SELECTOR}#[warning]w", f"#{SELECTOR}#\\[warning]w", id="weightless"),
    pytest.param(f"{ESC}[31mred", "\\x1b[31mred", id="terminal", marks=ON_POSIX),
    pytest.param(f"{RLO}abc", "\\u202eabc", id="bidirectional"),
]
named = pytest.mark.parametrize(("name", "shown"), NAMES)

MONEY = "def cents(amount):\n    return amount\n"
SHOP = {
    "shop/__init__.py": "",
    "shop/money.py": MONEY,
    "tests/test_money.py": "from shop.money import cents\n\n\ndef test_cents():\n    cents(1)\n",
}
CHANGED = {"shop/money.py": MONEY.replace("return amount", "return 0")}
NAMED = {".semantic-diff-weaver.yaml": "version: 1\npaths: {config_files: ['conf/**']}\n"}
API = "openapi: 3.0.3\npaths: {}\ncomponents: {schemas: {A: {type: object, properties: {%s}}}}\n"


def _schema(kind: str) -> str:
    """An API schema with more properties of a type than a comparison records changes of."""
    return API % ", ".join(f"p{n}: {{type: {kind}}}" for n in range(MAX_DOCUMENT_DELTAS + 1))


def _settings(value: int) -> str:
    return json.dumps({f"k{n}": value for n in range(MAX_DOCUMENT_DELTAS + 1)})


def _assert_text_alone(text: str) -> None:
    assert text.isprintable()
    # No `[` after a `#`, whatever is between them, but escaped.
    assert re.search(r"#[^\[]*(?<!\\)\[", text) is None


def _errors(capsys: pytest.CaptureFixture[str], *arguments: str) -> tuple[int, list[str]]:
    """The exit code of one run of the command line, and the lines it wrote on standard error,
    without its name, which each starts with."""
    status = main(list(arguments))
    # Wherever any reader of the stream would end a line, not only at a line feed.
    lines = capsys.readouterr().err.splitlines()
    assert lines
    for line in lines:
        assert line.startswith("semantic-diff-weaver: ")
        _assert_text_alone(line)
    return status, [line.removeprefix("semantic-diff-weaver: ") for line in lines]


@pytest.mark.parametrize("command", ["analyze", "select"])
@pytest.mark.parametrize(
    ("key", "shown"),
    [
        *(pytest.param(*item.values, id=item.id) for item in NAMES),
        pytest.param("k" * 100_000, "k" * (MAX_SHOWN_NAME_CHARS - 3) + "...", id="long"),
        # A line separator, the C1 control that starts an escape sequence, and an ordinary key.
        pytest.param(f"a{chr(0x2028)}b", "a\\u2028b", id="line-separator"),
        pytest.param(f"{chr(0x9B)}31mred", "\\x9b31mred", id="c1"),
        pytest.param("unknown option", "unknown option", id="ordinary"),
    ],
)
def test_a_key_the_configuration_may_not_hold_is_named_as_text(
    repo_factory: Factory, capsys, command: str, key: str, shown: str
) -> None:
    """The key was printed as it is, on a line of its own where it held a line break."""
    config = f"version: 1\n? {json.dumps(key)}\n: 1\n"
    repo, base, _ = repo_factory(SHOP, {**CHANGED, ".semantic-diff-weaver.yaml": config})
    arguments = ["--repo", str(repo), "--base", base]
    arguments = ["select", *arguments] if command == "select" else [*arguments, "--no-llm"]
    status, lines = _errors(capsys, *arguments)
    assert status == EXIT_ANALYSIS_ERROR
    assert lines == [
        f"configuration_error: Invalid configuration value at {shown}.",
        "Correct the YAML configuration or remove the invalid override and retry.",
    ]


@named
def test_the_files_the_whole_suite_runs_for_are_named_as_text(
    repo_factory: Factory, capsys, name: str, shown: str
) -> None:
    changed = {f"docs/{name}.md": "x\n", f"{name}/setup.py": "X = 1\n"}
    repo, base, _ = repo_factory(SHOP, {**CHANGED, **changed})
    status, lines = _errors(capsys, "select", "--repo", str(repo), "--base", base)
    assert status == EXIT_WHOLE_SUITE
    assert lines == [
        f"run the whole suite: Tests may read changed files that are not Python: docs/{shown}.md.",
        f"run the whole suite: Changed {shown}/setup.py set up how the repository builds or starts "
        "Python, which every test runs on.",
    ]


@named
def test_a_test_whose_imports_are_not_followed_is_named_as_text(
    repo_factory: Factory, capsys, name: str, shown: str
) -> None:
    for source, reason in (
        ("def test_it(:\n", "could not be parsed to follow its imports."),
        ("# \n" * 400_000, "could not be read within the bounds for following imports."),
    ):
        repo, base, _ = repo_factory({**SHOP, f"tests/{name}/test_it.py": source}, CHANGED)
        status, lines = _errors(capsys, "select", "--repo", str(repo), "--base", base)
        assert status == EXIT_WHOLE_SUITE
        assert lines == [f"run the whole suite: tests/{shown}/test_it.py {reason}"]


@named
def test_the_files_a_selected_test_reaches_are_named_as_text(
    repo_factory: Factory, name: str, shown: str
) -> None:
    """A test names a module it loads in a string, which can hold any name a file can have."""
    loads = "def test_it():\n    __import__({!r})\n"
    old = {
        **SHOP,
        f"shop/{name}.py": "from shop import money\n",
        f"shop/{name}-any.py": "def load(name):\n    return __import__(name)\n",
        "tests/test_changed.py": loads.format(f"shop.{name}-any"),
        "tests/test_through.py": loads.format(f"shop.{name}"),
    }
    new = {**CHANGED, f"shop/{name}-any.py": "def load(name):\n    return __import__(name, {})\n"}
    repo, base, head = repo_factory(old, new)
    selection = select({"repo_path": str(repo), "base_ref": base, "head_ref": head})
    reasons = {item["path"]: item["reasons"] for item in selection["tests"]}
    assert reasons["tests/test_changed.py"] == [
        f"It loads shop/{shown}-any.py, which changed.",
        f"It reaches shop/{shown}-any.py, which loads modules it does not name, so any change may "
        "reach it.",
    ]
    assert reasons["tests/test_through.py"] == [
        f"It reaches shop/money.py, which changed, through shop/{shown}.py."
    ]


def _everything(name: str) -> tuple[dict[str, str], dict[str, str]]:
    """A change with a file under the directory `name` for each warning that names a file."""
    broken, huge = "def broken(:\n", f"def {'k' * (MAX_SYMBOL_NAME_CHARS + 1)}():\n    pass\n"
    test_name = "t" * MAX_NAME_CHARS
    old = {
        **SHOP,
        **NAMED,
        **{f"shop/{name}/{file}.py": "X = 1\n" for file in ("broken", "huge", "binary")},
        f"api/{name}/broken.yaml": API % "",
        f"api/{name}/many.yaml": _schema("string"),
        f"conf/{name}/broken.json": "{}",
        f"conf/{name}/many.json": _settings(0),
        f"tests/{name}/test_broken.py": broken,
        f"tests/{name}/test_huge.py": f"def test_{test_name}():\n    pass\n",
    }
    new = {
        **CHANGED,
        f"shop/{name}/broken.py": broken,
        f"shop/{name}/huge.py": huge,
        f"shop/{name}/binary.py": f"X = 1\n# {chr(0)}\n",
        f"api/{name}/broken.yaml": "openapi: 3.0.3\npaths: {{\n",
        f"api/{name}/many.yaml": _schema("integer"),
        f"conf/{name}/broken.json": "{",
        f"conf/{name}/many.json": _settings(1),
    }
    return old, new


def _warnings(shown: Callable[[str], str]) -> list[str]:
    """What an analysis of `_everything` warns of, given how each path is shown."""
    return [
        f"Skipped bounded source parsing for '{shown('shop/{}/binary.py')}'.",
        f"Could not parse changed Python source '{shown('shop/{}/broken.py')}'; analysis is "
        "incomplete.",
        f"Changed Python source '{shown('shop/{}/huge.py')}' exceeded an immutable AST safety "
        "budget; analysis is incomplete.",
        f"Could not parse the API schema '{shown('api/{}/broken.yaml')}' within its budgets.",
        f"Only the first changes of the API schema '{shown('api/{}/many.yaml')}' were compared.",
        f"Could not parse the configuration file '{shown('conf/{}/broken.json')}' within its "
        "budgets.",
        f"Only the first changes of the configuration file '{shown('conf/{}/many.json')}' were "
        "compared.",
        f"Could not parse candidate test file '{shown('tests/{}/test_broken.py')}'; mapping is "
        "incomplete.",
        f"Candidate test file '{shown('tests/{}/test_huge.py')}' exceeded the bounds for reading "
        "it; mapping is incomplete.",
    ]


def _analysis(repo: Path, base: str, head: str, **arguments: str) -> dict[str, Any]:
    request = {"repo_path": str(repo), "base_ref": base, "head_ref": head, **arguments}
    return analyze({**request, "output_format": "json"})


@named
def test_the_files_an_analysis_warns_of_are_named_as_text(
    repo_factory: Factory, name: str, shown: str
) -> None:
    analysis = _analysis(*repo_factory(*_everything(name)))
    warnings = analysis["warnings"]
    for expected in _warnings(lambda path: path.format(shown)):
        assert expected in warnings
    for text in (*warnings, *analysis["test_selection"]["reasons"]):
        _assert_text_alone(text)


@ON_POSIX
def test_a_long_path_is_cut_in_each_message(repo_factory: Factory) -> None:
    # A file system takes 255 bytes for each part of a path.
    name = "/".join(["k" * 200] * 3)
    analysis = _analysis(*repo_factory(*_everything(name)))

    def cut(path: str) -> str:
        return path.format(name)[: MAX_SHOWN_NAME_CHARS - 3] + "..."

    for expected in _warnings(cut):
        assert expected in analysis["warnings"]
    for text in (*analysis["warnings"], *analysis["test_selection"]["reasons"]):
        assert len(text) < 4 * MAX_SHOWN_NAME_CHARS


def _saved(tmp_path: Path, head: str, version: str = "1.2") -> str:
    """An analysis of one finding and one obligation on the code of `SHOP`, written by hand."""
    finding = {
        "id": "bc-001",
        "category": "boundary_change",
        "risk": "high",
        "evidence": [{"kind": "return_change", "path": "shop/money.py", "symbol": "cents"}],
    }
    obligation = {
        "id": "to-001",
        "behavior_change_ids": ["bc-001"],
        "type": "boundary",
        "priority": 90,
        **dict.fromkeys(("title", "given", "when", "then"), "x"),
    }
    document = {
        "schema_version": version,
        "analysis_id": "sdw_crafted",
        "repository": {"head_commit": head},
        "behavior_changes": [finding],
        "test_obligations": [obligation],
    }
    path = tmp_path / "saved.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return str(path)


@named
def test_the_test_file_a_skeleton_cannot_go_to_is_named_as_text(
    repo_factory: Factory, tmp_path: Path, capsys, name: str, shown: str
) -> None:
    files = {path: text for path, text in SHOP.items() if path != "tests/test_money.py"}
    repo, _, head = repo_factory(files, {**CHANGED, f"tests/{name}/test_money.py": MONEY})
    saved = _saved(tmp_path, head)
    arguments = ["skeletons", "--repo", str(repo), "--analysis", saved, "--obligation", "to-001"]
    status, lines = _errors(capsys, *arguments)
    assert status == EXIT_ANALYSIS_ERROR
    assert lines == [
        f"no skeleton for to-001: its test file tests/{shown}/test_money.py is not a path a patch "
        "names as it is.",
        "no approved obligation could be given a skeleton.",
    ]


@pytest.mark.parametrize("read_as", ["analysis", "baseline"])
@named
def test_the_schema_version_of_an_earlier_analysis_is_named_as_text(
    repo_factory: Factory, tmp_path: Path, capsys, name: str, shown: str, read_as: str
) -> None:
    """The file may be one of the repository's, as the Action takes a baseline from the checkout."""
    repo, base, head = repo_factory(SHOP, CHANGED)
    saved = _saved(tmp_path, head, version=name)
    if read_as == "analysis":
        arguments = ["skeletons", "--analysis", saved, "--obligation", "to-001"]
        message = f"The analysis has schema version '{shown}'; only 1.x can be read."
    else:
        arguments = ["--base", base, "--baseline", saved, "--no-llm"]
        message = f"The baseline analysis has schema version '{shown}'; only 1.x can be compared."
    status, lines = _errors(capsys, *arguments, "--repo", str(repo))
    assert status == EXIT_ANALYSIS_ERROR
    assert lines[0] == f"{read_as}_unreadable: {message}"
