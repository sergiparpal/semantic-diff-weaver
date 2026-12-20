"""A hostile Python file the analysis reads outside its AST stage cannot end it, hang it, or take the
machine's memory: a test file, a `conftest.py`, or a module the change leaves alone.

Every source here is Python that parses, within `max_file_bytes`. On most of them 0.35.2 failed as
"analysis failed unexpectedly", ran for minutes, or took gigabytes.
"""

from __future__ import annotations

import ast
import json
import math
import time
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

import pytest

from semantic_diff_weaver import call_graph, selection, service, test_mapper
from semantic_diff_weaver.ast_diff import AstResourceLimit, extract, module_references
from semantic_diff_weaver.ast_diff.extract import import_bindings, parse_python
from semantic_diff_weaver.call_graph import CUT_SHORT
from semantic_diff_weaver.change_groups import group_changes
from semantic_diff_weaver.git_diff import GitRepository, changed_files
from semantic_diff_weaver.models import TestSelection, WeaverConfig
from semantic_diff_weaver.selection import SLOW, UNPARSED, select_tests
from semantic_diff_weaver.service import analyze
from semantic_diff_weaver.source_layout import MAX_MODULE_PARTS, locate_module
from semantic_diff_weaver.test_mapper import (
    MAPPING_CUT_SHORT,
    MAX_CHAIN_PARTS,
    MAX_NAME_CHARS,
    ReadingBudget,
    defines_tests,
)

Factory = Callable[..., tuple[Path, str, str]]

MOD = "def f(x):\n    return x + {}\n"
REPOSITORY = {
    "mod.py": MOD.format(1),
    "other.py": "import mod\n\n\ndef g(x):\n    return mod.f(x)\n",
    "tests/test_mod.py": "import mod\n\n\ndef test_f():\n    assert mod.f(1) == 3\n",
    "tests/test_other.py": "import other\n\n\ndef test_g():\n    assert other.g(1)\n",
}
# The test that shows the rest of the analysis was kept: it imports and calls what changed.
KEPT = "tests/test_mod.py::test_f"
HOSTILE_TEST = "import mod\n{top}\n\ndef test_hostile():\n    assert mod.f(1)\n    {body}\n"
HOSTILE_MODULE = "import mod\n{top}\n\ndef g(x):\n    {body}\n    return mod.f(x)\n"

UNREAD_TEST = (
    "Candidate test file {path!r} exceeded the bounds for reading it; mapping is incomplete."
)
INDEX_FULL = (
    "Candidate test indexing reached its aggregate size or time limit; mapping is incomplete."
)
UNREAD_MODULE = (
    "At least one module could not be read within bounds for following calls; tests and connected "
    "changes that reach a change through it may be missing."
)

# Too long a name for an import, which Python's parser still takes.
LONG = ".".join(["a"] * 300)


def _dotted(parts: int) -> str:
    return ".".join(["a"] * parts)


def _analyzed(
    repo_factory: Factory, hostile: dict[str, str], changed: dict[str, str] | None = None
) -> dict:
    path, base, head = repo_factory(
        {**REPOSITORY, **hostile}, {"mod.py": MOD.format(2), **(changed or {})}
    )
    envelope = analyze({"repo_path": str(path), "base_ref": base, "head_ref": head})
    assert envelope["success"] is True
    analysis = envelope["analysis"]
    assert "mod.py" in {
        evidence["path"] for item in analysis["behavior_changes"] for evidence in item["evidence"]
    }
    return analysis


def _candidates(analysis: dict) -> set[str]:
    return {
        f"{test['path']}::{test['symbol']}"
        for obligation in analysis["test_obligations"]
        for test in obligation["candidate_existing_tests"]
    }


def _selected(path: Path, base: str, head: str) -> TestSelection:
    repo = GitRepository.open(str(path))
    return select_tests(repo, base, head, changed_files(repo, base, head), WeaverConfig())


# Expressions Python parses and cannot write out again: `ast.unparse` recurses past its limit.
DEEP = {
    "attributes": "mod" + ".a" * 5000,
    "operators": "not " * 3000 + "mod",
    "operands": "mod" + " + a" * 2000,
}


@pytest.mark.parametrize("expression", [pytest.param(text, id=name) for name, text in DEEP.items()])
def test_a_test_nested_too_deep_is_unread_and_the_rest_is_kept(
    repo_factory: Factory, expression: str
) -> None:
    """Ten kilobytes in one test file ended the whole analysis with "failed unexpectedly"."""
    source = HOSTILE_TEST.format(top="", body=f"assert {expression}")
    analysis = _analyzed(repo_factory, {"tests/test_deep.py": source})
    assert UNREAD_TEST.format(path="tests/test_deep.py") in analysis["warnings"]
    assert KEPT in _candidates(analysis)


@pytest.mark.parametrize("expression", [pytest.param(text, id=name) for name, text in DEEP.items()])
def test_a_changed_test_whose_old_code_is_too_deep_is_not_called_new(
    repo_factory: Factory, expression: str
) -> None:
    """Both revisions of a changed test file are read to tell which tests the change wrote."""
    path, base, head = repo_factory(
        {
            **REPOSITORY,
            "tests/test_deep.py": HOSTILE_TEST.format(top="", body=f"assert {expression}"),
        },
        {"mod.py": MOD.format(2), "tests/test_deep.py": HOSTILE_TEST.format(top="", body="pass")},
    )
    repo = GitRepository.open(str(path))
    changed = changed_files(repo, base, head)
    index = test_mapper.build_test_index(repo, head, WeaverConfig())
    assert ("tests/test_deep.py", "test_hostile") in {
        (item.path, item.symbol) for item in index.tests
    }
    assert test_mapper.changed_tests(repo, base, head, index, changed, WeaverConfig()) == {}
    assert _analyzed(
        repo_factory,
        {"tests/test_deep.py": HOSTILE_TEST.format(top="", body=f"assert {expression}")},
        {"tests/test_deep.py": HOSTILE_TEST.format(top="", body="pass")},
    )


@pytest.mark.parametrize(
    ("path", "warning"),
    [
        ("tests/test_hostile.py", UNREAD_TEST.format(path="tests/test_hostile.py")),
        ("tests/conftest.py", UNREAD_TEST.format(path="tests/conftest.py")),
        ("other.py", UNREAD_MODULE),
    ],
)
def test_an_import_the_parser_cannot_afford_leaves_its_file_unread(
    repo_factory: Factory, path: str, warning: str
) -> None:
    """Python's parser keeps every prefix of an imported name: 40,000 parts, 80 KB, took 1.7 GB, and
    no deadline stops a parse."""
    form = HOSTILE_MODULE if path == "other.py" else HOSTILE_TEST
    source = form.format(top="", body=f"import {_dotted(4000)}")
    analysis = _analyzed(repo_factory, {path: source})
    assert warning in analysis["warnings"]
    assert KEPT in _candidates(analysis)
    # What such a file imports is unknown, so any test may be affected.
    assert analysis["test_selection"]["run_all"] is True
    assert analysis["test_selection"]["reasons"] == [UNPARSED.format(path=path)]


def test_a_changed_module_the_parser_cannot_afford_is_unread_and_the_rest_is_kept(
    repo_factory: Factory,
) -> None:
    hostile = f"def h():\n    import {_dotted(4000)}\n    return {{}}\n"
    analysis = _analyzed(repo_factory, {"bad.py": hostile.format(1)}, {"bad.py": hostile.format(2)})
    assert any(
        "'bad.py' exceeded an immutable AST safety budget" in item for item in analysis["warnings"]
    )
    assert KEPT in _candidates(analysis)


@pytest.mark.parametrize(
    "source",
    [
        pytest.param(f"import {LONG}\n", id="import"),
        pytest.param(f"import b, {LONG} as c\n", id="second-name"),
        pytest.param(f"from {LONG} import b\n", id="from"),
        pytest.param(f"from .{LONG} import b\n", id="relative"),
        pytest.param(f"def f():\n\tif a:\n\t\timport {LONG}\n", id="nested"),
        pytest.param(f"a = 1; import {LONG}\n", id="after-a-statement"),
        pytest.param(f"import {' . '.join(['a'] * 300)}\n", id="spaced"),
        pytest.param(f"import {chr(12).join(['a.'] * 300)}a\n", id="form-feeds"),
        pytest.param(f"import {'.'.join(['a' + chr(92) + chr(10)] * 300)}\n", id="continued"),
        pytest.param(
            f"import {'.'.join(['a' + chr(92) + chr(13) + chr(10)] * 300)}\n", id="continued-crlf"
        ),
        pytest.param(f"import\\\n {LONG}\n", id="continued-before-the-name"),
        pytest.param(f"import {'.'.join([chr(0xE9)] * 300)}\n", id="not-ascii"),
        pytest.param(f"import {'a' * 600}\n", id="one-part"),
    ],
)
def test_an_import_of_too_long_a_name_is_refused_before_it_is_parsed(source: str) -> None:
    assert isinstance(ast.parse(source), ast.Module)
    with pytest.raises(AstResourceLimit, match="imported name budget exceeded"):
        parse_python(source)


@pytest.mark.parametrize(
    "source",
    [
        f"import {'.'.join(['abcdefghi'] * 49)}\n",
        f"from a import {', '.join(f'name_{index}' for index in range(500))}\n",
        "from a import (\n" + ",\n".join(f"    name_{index}" for index in range(500)) + ",\n)\n",
        f"import {', '.join(f'module_{index}' for index in range(500))}\n",
        f"importing = imported.{LONG}\n",
    ],
    ids=["longest", "names", "names-in-parentheses", "modules", "attributes"],
)
def test_imports_no_longer_than_real_ones_are_parsed(source: str) -> None:
    assert isinstance(parse_python(source), ast.Module)


@pytest.mark.parametrize("prefix", ["f", "F", "rf", "Rf", "fr", "fR"])
def test_an_fstring_the_parser_reads_for_minutes_is_refused(prefix: str) -> None:
    """The parser may read the rest of the source again at each field: a megabyte of them took it 6
    seconds, or 49 on Python 3.11, and more take time with their square."""
    fields = "{a}" * 45_000
    with pytest.raises(AstResourceLimit, match="f-string budget exceeded"):
        parse_python(f"x = {prefix}'{fields}'\n")
    # The same braces anywhere else cost nothing more than other code.
    assert isinstance(parse_python(f"x = '{fields}'\n"), ast.Module)


def test_a_source_whose_tree_would_take_gigabytes_is_refused() -> None:
    """Only past a million characters, the default `max_file_bytes`, which a repository's own
    configuration may raise."""
    with pytest.raises(AstResourceLimit, match="source token budget exceeded"):
        parse_python("a;" * 500_001)
    assert isinstance(parse_python('"""' + "word " * 250_000 + '"""\n'), ast.Module)


TOO_MANY_TOKENS = "source token budget exceeded"
# Two million characters of each thing that the check before a parse looks for, and why it refuses
# them, or None where it does not.
CHECKED = {
    "import a" + " " * 2_000_000: None,
    "import a" + " ." * 1_000_000: TOO_MANY_TOKENS,
    "import a " * 222_000: None,
    "import " + "a " * 1_000_000: TOO_MANY_TOKENS,
    "import " + "a," * 1_000_000: TOO_MANY_TOKENS,
    "\\\n" * 1_000_000: TOO_MANY_TOKENS,
    "from " * 400_000: None,
    "f'" * 1_000_000: TOO_MANY_TOKENS,
    "{!" * 1_000_000: TOO_MANY_TOKENS,
}


def _refusal(source: str) -> str | None:
    """Why the check before a parse refuses a source, or None where it does not."""
    try:
        extract._check_parsable(source)
    except AstResourceLimit as error:
        return str(error)
    return None


@pytest.mark.parametrize("source", CHECKED, ids=lambda source: repr(source[:10]))
def test_a_source_long_to_check_is_refused_for_its_tokens_alone(source: str) -> None:
    assert _refusal(source) == CHECKED[source]


@pytest.mark.performance
@pytest.mark.no_cover
@pytest.mark.parametrize("source", CHECKED, ids=lambda source: repr(source[:10]))
def test_checking_a_source_takes_time_linear_in_it(source: str) -> None:
    """The check runs before every parse, so it must not be what a hostile source slows down.

    Timed alone, as a performance test: on 2026-12-19, with three pytest-xdist workers loading the
    processors, the check of `import a,a` took 11.87 seconds on CI's macOS leg, and from 1.85 to
    9.43 in the runs that passed there."""
    started = time.perf_counter()
    _refusal(source)
    assert time.perf_counter() - started < 10.0


class _Counting(dict[str, str]):
    """The located modules, counting how often a name is looked up."""

    lookups = 0

    def get(self, key: str, default: str | None = None) -> str | None:  # type: ignore[override]
        self.lookups += 1
        return super().get(key, default)


def test_a_module_is_looked_up_by_a_bounded_number_of_prefixes() -> None:
    """Every prefix of a name was looked up and spelled out, in time that grew with its square: one
    call took two seconds for 20,000 parts."""
    located = _Counting({"pkg.mod": "pkg/mod.py"})
    assert locate_module(located, _dotted(50_000)) is None
    assert located.lookups <= MAX_MODULE_PARTS
    # A name goes on past its module with what is read from it, however much that is.
    assert locate_module(located, f"pkg.mod.{_dotted(1000)}") == ("pkg/mod.py", ["a"] * 1000)
    deepest = _dotted(MAX_MODULE_PARTS)
    assert locate_module({deepest: "deep.py"}, f"{deepest}.b") == ("deep.py", ["b"])


# A module's name of 150,000 parts, however a file loads or runs the module.
LOADS = {
    "import-module": ("import importlib", "importlib.import_module('{name}')"),
    "within-a-module": ("import importlib", "importlib.import_module('mod.{name}')"),
    "dunder-import": ("", "__import__('mod.{name}')"),
    "plugins": ("pytest_plugins = '{name}'", "pass"),
    "run-as-a-program": ("", "command = 'python -m mod.{name}'"),
}


@pytest.mark.parametrize("path", ["tests/test_hostile.py", "tests/conftest.py", "other.py"])
@pytest.mark.parametrize("load", LOADS.values(), ids=LOADS)
def test_a_module_loaded_by_a_name_without_end_hangs_nothing(
    repo_factory: Factory, load: tuple[str, str], path: str
) -> None:
    """One name of a hundred kilobytes kept the analysis up to 44 seconds; these are three times as
    long, for nine times that."""
    form = HOSTILE_MODULE if path == "other.py" else HOSTILE_TEST
    top, body = (text.format(name=_dotted(150_000)) for text in load)
    analysis = _analyzed(repo_factory, {path: form.format(top=top, body=body)})
    assert KEPT in _candidates(analysis)


@pytest.mark.parametrize(
    "line", ["c{after} = c{before} + c{before}\n", "c{after} = f'{{c{before}}}{{c{before}}}'\n"]
)
def test_a_name_joined_from_names_stays_short(line: str) -> None:
    """Forty lines of `b = a + a` made a name of a terabyte."""
    source = "c0 = 'abcdefghij'\n" + "".join(
        line.format(before=index, after=index + 1) for index in range(20)
    )
    tree = parse_python(source)
    constants = test_mapper._DynamicImports(tree, "", ReadingBudget()).scope.constants
    assert constants["c1"] == "abcdefghij" * 2
    assert max(map(len, constants.values())) <= MAX_NAME_CHARS


def test_names_bound_one_to_another_stay_short() -> None:
    """Twenty thousand lines of `b = a.x` bound names of 20,000 parts, 400 MB in all."""
    source = "import mod as b0\n" + "".join(
        f"b{index + 1} = b{index}.attribute\n" for index in range(500)
    )
    [test] = test_mapper._index_source("tests/test_a.py", source + "def test_a():\n    b1\n")
    bound = dict(test.bound)
    assert bound["b1"] == "mod.attribute"
    assert max(map(len, bound.values())) <= MAX_NAME_CHARS


def test_an_attribute_chain_is_read_once_and_followed_so_far() -> None:
    """Each link of a chain starts one of its own, and was read and spelled whole."""
    nodes = list(ast.walk(parse_python("x = a" + ".b" * 1000 + "\ny = c.d.e\nz = f().g.h\n")))
    chains = test_mapper._chains(nodes)
    followed = {"a" + ".b" * size for size in range(1, MAX_CHAIN_PARTS + 1)}
    assert chains == followed | {"c.d", "c.d.e"}
    wide = list(ast.walk(parse_python("x = a" + f".{'b' * 300}" * 9 + "\n")))
    assert {len(chain) for chain in test_mapper._chains(wide)} == {302, 603, 904}


def test_a_file_with_names_for_too_many_tests_is_unread_and_the_rest_is_kept(
    repo_factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A file imports for each of its tests: 20,000 modules for 10,000 tests, half a megabyte, ended
    the analysis out of memory."""
    monkeypatch.setattr(test_mapper, "MAX_NAMES_PER_TEST_FILE", 10_000)
    imports = "".join(f"import m{index}\n" for index in range(100))
    tests = "".join(f"def test_{index}(): pass\n" for index in range(100))
    analysis = _analyzed(repo_factory, {"tests/test_hostile.py": f"import mod\n{imports}{tests}"})
    assert UNREAD_TEST.format(path="tests/test_hostile.py") in analysis["warnings"]
    assert KEPT in _candidates(analysis)


def test_a_refused_file_leaves_the_index_its_room(
    repo_factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One hostile file costs its own tests: those read after it have all the room there was."""
    monkeypatch.setattr(test_mapper, "MAX_NAMES_PER_TEST_FILE", 10_000)
    monkeypatch.setattr(test_mapper, "MAX_NAMES_PER_TEST_INDEX", 10_500)
    tests = "".join(f"def test_{index}(): pass\n" for index in range(300))
    analysis = _analyzed(repo_factory, {"tests/test_first.py": f"import mod\n{tests}"})
    assert UNREAD_TEST.format(path="tests/test_first.py") in analysis["warnings"]
    assert INDEX_FULL not in analysis["warnings"]
    assert KEPT in _candidates(analysis)


def test_an_index_out_of_names_or_time_keeps_what_it_read(
    repo_factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    path, _, head = repo_factory(REPOSITORY, {"mod.py": MOD.format(2)})
    repo = GitRepository.open(str(path))
    [first, second] = test_mapper.build_test_index(repo, head, WeaverConfig()).tests
    assert (first.symbol, second.symbol) == ("test_f", "test_g")

    # Room for the first file's test and not for the second's.
    monkeypatch.setattr(test_mapper, "MAX_NAMES_PER_TEST_INDEX", 80)
    index = test_mapper.build_test_index(repo, head, WeaverConfig())
    assert index.tests == [first]
    assert (index.incomplete, index.warnings) == (True, [INDEX_FULL])

    monkeypatch.setattr(test_mapper, "TEST_INDEX_TIMEOUT_SECONDS", -1.0)
    index = test_mapper.build_test_index(repo, head, WeaverConfig())
    assert (index.tests, index.incomplete, index.warnings) == ([], True, [INDEX_FULL])


@pytest.mark.parametrize(
    ("bound", "value", "kept"),
    [("MAPPING_TIMEOUT_SECONDS", -1.0, set()), ("MAX_TEST_ENTRIES", 0, {KEPT})],
)
def test_mapping_out_of_time_or_room_says_so(
    repo_factory: Factory,
    monkeypatch: pytest.MonkeyPatch,
    bound: str,
    value: float,
    kept: set[str],
) -> None:
    """Out of time, the changes left get no test. Out of room, tests are followed no further, and
    one that only calls reach the change from is lost, not one that names it."""
    assert _candidates(_analyzed(repo_factory, {})) == {KEPT, "tests/test_other.py::test_g"}
    monkeypatch.setattr(test_mapper, bound, value)
    analysis = _analyzed(repo_factory, {})
    assert MAPPING_CUT_SHORT in analysis["warnings"]
    assert _candidates(analysis) == kept


def test_mapping_cut_short_rules_no_test_out(
    repo_factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A private helper that no test reaches is left without candidates, which a graph cut short
    cannot tell, and neither can tests that were not followed."""
    files = {
        "mod.py": "def _f(x):\n    return x + {}\n",
        "tests/test_mod.py": "import mod\n\n\ndef test_it():\n    assert mod\n",
    }
    path, base, head = repo_factory(
        {**files, "mod.py": files["mod.py"].format(1)}, {"mod.py": files["mod.py"].format(2)}
    )
    request = {"repo_path": str(path), "base_ref": base, "head_ref": head}
    assert _candidates(analyze(request)["analysis"]) == set()
    monkeypatch.setattr(test_mapper, "MAX_TEST_ENTRIES", 0)
    assert _candidates(analyze(request)["analysis"]) == {"tests/test_mod.py::test_it"}


def test_tests_left_when_the_budget_is_spent_are_not_followed(
    repo_factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Eight thousand tests used a name that 24,000 methods have, and the methods were gathered for
    each test before the spent budget refused them."""
    followed: list[str] = []
    named = call_graph.CallGraph.named

    def counting(graph: call_graph.CallGraph, path: str, name: str) -> frozenset[str]:
        followed.append(name)
        return named(graph, path, name)

    monkeypatch.setattr(call_graph.CallGraph, "named", counting)
    monkeypatch.setattr(test_mapper, "MAX_TEST_ENTRIES", 50)
    tests = "".join(f"def test_{index}(): mod.f(1)\n" for index in range(300))
    analysis = _analyzed(repo_factory, {"tests/test_many.py": f"import mod\n{tests}"})
    assert MAPPING_CUT_SHORT in analysis["warnings"]
    assert 0 < followed.count("f") < 60


def test_what_is_asked_of_the_call_graph_past_its_budget_is_said(
    repo_factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What reaches a symbol is asked for each changed one, as many as the repository's own
    configuration admits: 1,400 that one function calls, with 77,000 others calling it, took all the
    memory there was."""
    module = "def f(x):\n    return x + {0}\n\n\ndef hub(x):\n    return f(x) + {0}\n"

    def analyzed() -> dict:
        return _analyzed(repo_factory, {"mod.py": module.format(1)}, {"mod.py": module.format(2)})

    whole = analyzed()
    [group] = whole["change_groups"]
    assert len(group["behavior_change_ids"]) == 2
    assert CUT_SHORT not in whole["warnings"]

    # The last to ask is the grouping of the changes, after the tests are mapped.
    monkeypatch.setattr(call_graph, "MAX_KEPT_ANSWERS", 0)

    def grouped_past_it(*arguments: object) -> object:
        with monkeypatch.context() as patch:
            patch.setattr(call_graph, "MAX_WALKED_SYMBOLS", 0)
            return group_changes(*arguments)  # type: ignore[arg-type]

    monkeypatch.setattr(service, "group_changes", grouped_past_it)
    late = analyzed()
    assert late["change_groups"] == []
    assert CUT_SHORT in late["warnings"]
    assert _candidates(late) == _candidates(whole)

    monkeypatch.setattr(call_graph, "MAX_WALKED_SYMBOLS", 0)
    none = analyzed()
    assert CUT_SHORT in none["warnings"]
    assert KEPT in _candidates(none)


def test_what_many_functions_reach_is_not_written_without_end(repo_factory: Factory) -> None:
    """A group of connected changes names what its entry point reaches, so ten variables with names
    of 400,000 characters that sixty functions reach made a result of 240 megabytes."""
    name = "V" * 300_000
    entries = "".join(f"\n\ndef f{index}():\n    return read() + {{0}}\n" for index in range(60))
    module = f"{name} = {{0}}\n\n\ndef read():\n    return {name}\n{entries}"
    analysis = _analyzed(repo_factory, {"mod.py": module.format(1)}, {"mod.py": module.format(2)})
    assert len(analysis["behavior_changes"]) == 61
    assert analysis["change_groups"] == []
    assert CUT_SHORT in analysis["warnings"]
    assert len(json.dumps(analysis)) < 500_000


def test_a_base_class_is_read_once_for_every_class_that_derives_from_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ten thousand classes of a base with ten thousand methods read them all, each for itself."""
    read = []

    class Counting(test_mapper._Method):
        def __init__(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
            read.append(node.name)
            super().__init__(node)

    monkeypatch.setattr(test_mapper, "_Method", Counting)
    source = (
        "import mod\n\n\nclass Base:\n"
        + "".join(f"    def step{index}(self): return mod.f(1)\n" for index in range(40))
        + "".join(
            f"class Test{index}(Base):\n    def test_a(self): self.step{index}()\n"
            for index in range(40)
        )
    )
    tests = test_mapper._index_source("tests/test_steps.py", source)
    assert len(tests) == 40
    assert all("f" in test.reach_names for test in tests)
    assert sorted(read) == sorted([*(f"step{index}" for index in range(40)), *["test_a"] * 40])


def test_the_words_of_a_long_path_are_kept_once(
    repo_factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ranking kept the words of a test's path with its name: a path of 100 KB, which Git holds, over
    30,000 tests ended the analysis out of memory."""
    words = test_mapper._words
    asked: list[str] = []

    def counting(text: str) -> frozenset[str]:
        asked.append(text)
        return words(text)

    monkeypatch.setattr(test_mapper, "_words", counting)
    stem = "test_" + "mod_" * 20
    tests = "".join(f"def test_{index}(): mod.f(1)\n" for index in range(30))
    analysis = _analyzed(repo_factory, {f"tests/{stem}.py": f"import mod\n{tests}"})
    assert any(item.startswith(f"tests/{stem}.py::") for item in _candidates(analysis))
    assert [text for text in asked if stem in text] == [stem]


@pytest.mark.parametrize(
    "source",
    [
        f"class {'A' * 600}:\n    class {'B' * 600}:\n        def test_a(self): pass\n",
        f"from mod import ({'a' * 1001})\ndef test_a(): pass\n",
        f"from mod import (a as {'a' * 1001})\ndef test_a(): pass\n",
        f"import mod\n{'a' * 1001} = mod.b\ndef test_a(): pass\n",
    ],
    ids=["classes", "imported", "bound", "assigned"],
)
def test_a_name_every_test_repeats_is_refused_when_too_long(source: str) -> None:
    """Each test of a file spells its class's name and reads what the file imports: a name of most of
    a megabyte, for each of thousands of tests, took gigabytes."""
    with pytest.raises(AstResourceLimit, match="name budget exceeded"):
        test_mapper._index_source("tests/test_a.py", source)


def test_a_symbol_name_every_method_repeats_is_refused_when_too_long() -> None:
    source = "class {}:\n    def f(self): pass\n"
    assert set(module_references(source.format("A" * 900), "").symbols) >= {f"{'A' * 900}.f"}
    with pytest.raises(AstResourceLimit, match="symbol name budget exceeded"):
        module_references(source.format("A" * 1001), "")


def test_imported_names_are_spelled_with_their_module_within_a_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A megabyte of `from a.b import c, d, ...` was written out as gigabytes of `a.b.c`."""
    monkeypatch.setattr(extract, "MAX_IMPORTED_CHARS", 100)
    assert import_bindings(ast.parse("from pack import a, b"), "")[0] == {
        "a": "pack.a",
        "b": "pack.b",
    }
    many = ast.parse("from pack import " + ", ".join(f"n{index}" for index in range(26)))
    with pytest.raises(AstResourceLimit, match="imported name budget exceeded"):
        import_bindings(many, "")


def test_a_file_the_parser_cannot_afford_defines_no_test() -> None:
    """As one that does not parse: it is analyzed as code, and the AST stage says it is unread."""
    tests = "def test_a():\n    pass\n"
    assert defines_tests(tests) is True
    assert defines_tests(f"import {LONG}\n{tests}") is False


def test_selection_reads_code_run_as_text_within_the_same_bounds(repo_factory: Factory) -> None:
    """The parser reads that code too, so what it cannot afford may import anything. Written with an
    escape, the import is none in the file itself."""
    code = chr(92) + f"x69mport {LONG}"
    path, base, head = repo_factory(
        {**REPOSITORY, "tests/test_run.py": f"def test_run():\n    exec('{code}')\n"},
        {"mod.py": MOD.format(2)},
    )
    result = _selected(path, base, head)
    assert result.run_all is False
    assert "tests/test_run.py" in {item.path for item in result.tests}


def test_selection_keeps_its_time_limit_inside_a_file(
    repo_factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A file is read within what is left of the time, not only begun within it."""
    spent = selection._Reading(budget=ReadingBudget(deadline=-math.inf))
    with pytest.raises(AstResourceLimit, match="deadline exceeded"):
        selection._read(ast.parse("exec('import mod')"), "", spent)

    path, base, head = repo_factory(REPOSITORY, {"mod.py": MOD.format(2)})
    clock = SimpleNamespace(now=0.0)
    monkeypatch.setattr(selection, "time", SimpleNamespace(monotonic=lambda: clock.now))

    def stopped(*_: object) -> None:
        raise AstResourceLimit("test file deadline exceeded")

    monkeypatch.setattr(selection, "_read", stopped)
    assert _selected(path, base, head).reasons == [UNPARSED.format(path="tests/test_mod.py")]

    def slow(*_: object) -> None:
        clock.now += selection.SELECTION_TIMEOUT_SECONDS
        stopped()

    monkeypatch.setattr(selection, "_read", slow)
    assert _selected(path, base, head).reasons == [SLOW]
