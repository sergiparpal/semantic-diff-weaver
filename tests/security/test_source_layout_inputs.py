"""Where a repository keeps its packages is read from its paths and its tests' imports, both
untrusted: they are compared with each other, and never opened, imported, or run."""

from __future__ import annotations

import builtins
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from semantic_diff_weaver import call_graph, source_layout, test_mapper
from semantic_diff_weaver.git_diff import GitRepository
from semantic_diff_weaver.models import WeaverConfig
from semantic_diff_weaver.service import analyze
from semantic_diff_weaver.source_layout import SourceLayout

Factory = Callable[..., tuple[Path, str, str]]

TEST = "from ledger.gate import check\n\n\ndef test_check():\n    assert check(1)\n"


def _request(repo: Path, base: str, head: str) -> dict[str, Any]:
    return {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}


@pytest.mark.parametrize(
    "name",
    [
        "",
        ".",
        "..",
        "...ledger.gate",
        "ledger..gate",
        "/etc/passwd",
        "../../etc/passwd",
        "scripts/ledger/gate",
        "ledger.gate\x00.check",
        "ledger\ngate",
        "{home}.ledger",
        # With names of their own: pytest keeps a test's in an environment variable, which Windows
        # limits to 32,767 characters.
        pytest.param("a" * 1_000_000, id="a-million-characters"),
        pytest.param(".".join("a" * 200_000), id="two-hundred-thousand-parts"),
    ],
)
def test_a_name_that_is_no_module_s_finds_nothing_and_opens_nothing(
    name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`importlib.import_module` takes any string, so a test file can import any."""

    def refuse(*arguments: object, **options: object) -> None:
        raise AssertionError(f"read the file system: {arguments!r:.80}")

    files = ["scripts/ledger/gate.py", "scripts/a.py", "tests/test_gate.py"]
    with monkeypatch.context() as patched:
        patched.setattr(builtins, "open", refuse)
        for function in ("open", "stat", "lstat", "scandir", "listdir"):
            patched.setattr(os, function, refuse)
        layout = SourceLayout.of(files, {"tests/test_gate.py": {name}}, lambda path: True)
        homes = layout.homes("tests/test_gate.py", {name})
    # `a.a.a...` starts with the module `scripts/a.py` is from `scripts`.
    assert layout.found == ({("scripts", "a")} if name.startswith("a.a") else frozenset())
    assert set(homes) == ({name} if layout.found else set())


def test_a_package_found_below_a_directory_is_parsed_and_never_run(
    repo_factory: Factory, tmp_path: Path
) -> None:
    marker = tmp_path / "ran"
    module = f"open({str(marker)!r}, 'w').close()\n\n\ndef check(value):\n    return value > {{}}\n"
    unchanged = {"scripts/ledger/__init__.py": f"open({str(marker)!r}, 'w').close()\n"}
    repo, base, head = repo_factory(
        {**unchanged, "scripts/ledger/gate.py": module.format(0), "tests/test_gate.py": TEST},
        {**unchanged, "scripts/ledger/gate.py": module.format(1)},
    )
    result = analyze(_request(repo, base, head))
    [reasons] = {
        tuple(test["match_reasons"])
        for obligation in result["test_obligations"]
        for test in obligation["candidate_existing_tests"]
    }
    assert "changed symbol reached through calls" in reasons
    assert not marker.exists()
    assert "ledger" not in sys.modules


def test_a_repository_past_the_bound_is_analyzed_without_the_directories(
    repo_factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Paths repeating one name at every depth fill the search, which says it stopped."""
    monkeypatch.setattr(source_layout, "MAX_PLACES", 4)
    gate = "def check(value):\n    return value > {}\n"
    repeated = {f"scripts/{'ledger/' * depth}x{depth}.py": "" for depth in range(1, 6)}
    repo, base, head = repo_factory(
        {**repeated, "scripts/ledger/gate.py": gate.format(0), "tests/test_gate.py": TEST},
        {**repeated, "scripts/ledger/gate.py": gate.format(1)},
    )
    result = analyze(_request(repo, base, head))
    assert result["behavior_changes"]
    assert result["warnings"] == [
        "Finding the directories that tests import from exceeded its bound; mapping is incomplete."
    ]


def _indexed(repo_factory: Factory, files: dict[str, str]) -> test_mapper.TestIndex:
    path, _, head = repo_factory(files, {"README.md": "# Ledger\n"})
    return test_mapper.build_test_index(GitRepository.open(str(path)), head, WeaverConfig())


@pytest.mark.parametrize(("directory", "cost"), [("scripts", 2), ("d" * 40, 10)])
def test_names_take_their_directory_s_within_the_index_s_budget(
    repo_factory: Factory, monkeypatch: pytest.MonkeyPatch, directory: str, cost: int
) -> None:
    """Git holds a path as long as a file, and one test file can import a hundred thousand names:
    one written before each of the other would take gigabytes."""
    budget = test_mapper.ReadingBudget()
    test_mapper._index_source("tests/test_gate.py", TEST, budget)
    read = test_mapper.MAX_NAMES_PER_TEST_FILE - budget.names
    files = {f"{directory}/ledger/gate.py": "def check(value):\n    return value\n"}
    for left, full in ((cost - 1, False), (cost, True)):
        monkeypatch.setattr(test_mapper, "MAX_NAMES_PER_TEST_INDEX", read + left)
        index = _indexed(repo_factory, {**files, "tests/test_gate.py": TEST})
        above = f"{directory}." if full else ""
        assert index.tests[0].imports == {f"{above}ledger.gate", f"{above}ledger.gate.check"}
        assert index.incomplete is not full
        assert index.warnings == ([] if full else [test_mapper.INDEX_CUT_SHORT])


def test_the_tests_of_a_file_go_on_sharing_what_it_imports(repo_factory: Factory) -> None:
    """A set for each test would hold the twenty thousand names of a file ten thousand times."""
    tests = "".join(f"\n\ndef test_{index}():\n    assert check({index})\n" for index in range(9))
    index = _indexed(
        repo_factory,
        {
            "scripts/ledger/gate.py": "",
            "tests/test_gate.py": f"from ledger.gate import check\n{tests}",
            "tests/test_other.py": "import json\n\n\ndef test_it():\n    assert json\n",
        },
    )
    *own, other = index.tests
    assert len(own) == 9
    assert own[0].imports == {"scripts.ledger.gate", "scripts.ledger.gate.check"}
    assert dict(own[0].bound) == {"check": "scripts.ledger.gate.check"}
    for shared in ("imports", "modules_run", "bound"):
        assert len({id(getattr(test, shared)) for test in own}) == 1
    assert other.imports == {"json"}


def test_a_module_s_names_take_their_directory_s_within_its_budget(
    repo_factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = {
        "scripts/ledger/gate.py": "from ledger.rules import allow\n\n\ndef check(value):\n"
        "    return allow(value)\n",
        "scripts/ledger/rules.py": "def allow(value):\n    return value\n",
        "tests/test_gate.py": TEST,
    }
    path, _, head = repo_factory(files, {"README.md": "# Ledger\n"})
    repo = GitRepository.open(str(path))
    index = test_mapper.build_test_index(repo, head, WeaverConfig())

    def graph() -> call_graph.CallGraph:
        imports = [name for test in index.tests for name in test.imports]
        return call_graph.build_call_graph(
            repo, head, WeaverConfig(), imports=imports, changed=[], layout=index.layout
        )

    # `ledger.rules` and `ledger.rules.allow`, each with `scripts` before it.
    characters = sum(map(len, ("scripts", "ledger.rules", "scripts", "ledger.rules.allow")))
    monkeypatch.setattr(call_graph, "MAX_IMPORTED_CHARS", characters)
    assert set(graph().modules) == {"scripts/ledger/gate.py", "scripts/ledger/rules.py"}
    monkeypatch.setattr(call_graph, "MAX_IMPORTED_CHARS", characters - 1)
    unread = graph()
    assert set(unread.modules) == set()
    assert unread.incomplete
    assert [warning.partition(" within ")[0] for warning in unread.warnings] == [
        "At least one module could not be read"
    ]
