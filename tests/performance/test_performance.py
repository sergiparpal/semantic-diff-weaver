from __future__ import annotations

import ast
import contextlib
import time

import pytest

from semantic_diff_weaver.ast_diff import StructuralDelta, analyze_ast, module_references
from semantic_diff_weaver.ast_diff.limits import MAX_AST_NODES_PER_FILE
from semantic_diff_weaver.call_graph import MAX_CALL_GRAPH_FILES, CallGraph
from semantic_diff_weaver.change_groups import group_changes
from semantic_diff_weaver.git_diff import ChangedFile, GitTreeEntry
from semantic_diff_weaver.models import (
    BehaviorCategory,
    BehaviorChange,
    Evidence,
    LineRange,
    Origin,
    RiskLabel,
    ScoreExplanation,
    WeaverConfig,
)
from semantic_diff_weaver.schema_diff.load import DocumentError, load_document
from semantic_diff_weaver.selection import MAX_SELECTION_FILES, select_tests
from semantic_diff_weaver.semantic_candidates import build_candidates
from semantic_diff_weaver.service import analyze
from semantic_diff_weaver.source import SourceHunk, SourceRevisionPair
from semantic_diff_weaver.source_layout import SourceLayout, package_of
from semantic_diff_weaver.test_mapper import TestIndex, _index_source, map_candidate_tests


@pytest.mark.performance
@pytest.mark.no_cover
def test_near_symbol_limit_preprocessing_is_under_reference_target() -> None:
    old = "\n\n".join(f"def function_{index}(x):\n    return x < {index}" for index in range(100))
    new = "\n\n".join(f"def function_{index}(x):\n    return x <= {index}" for index in range(100))
    changed = SourceRevisionPair(
        path="src/generated_fixture.py",
        old_path="src/generated_fixture.py",
        new_path="src/generated_fixture.py",
        old_text=old,
        new_text=new,
        hunks=(
            SourceHunk(id="hunk-001", old_start=1, old_count=1000, new_start=1, new_count=1000),
        ),
    )
    started = time.perf_counter()
    result = analyze_ast([changed])
    elapsed = time.perf_counter() - started
    assert result.changed_symbols == 100
    assert elapsed < 5.0


@pytest.mark.performance
@pytest.mark.no_cover
def test_mass_rename_matching_is_bounded() -> None:
    count = 500
    old = "".join(f"def old_{index}(x):\n    return x + {index}\n" for index in range(count))
    new = "".join(f"def new_{index}(x):\n    return x - {index}\n" for index in range(count))
    changed = SourceRevisionPair(
        path="src/many.py",
        old_path="src/many.py",
        new_path="src/many.py",
        old_text=old,
        new_text=new,
        hunks=(
            SourceHunk(
                id="hunk-001",
                old_start=1,
                old_count=count * 2,
                new_start=1,
                new_count=count * 2,
            ),
        ),
    )
    started = time.perf_counter()
    result = analyze_ast([changed])
    elapsed = time.perf_counter() - started
    assert result.changed_symbols == count * 2
    assert elapsed < 2.0


def _settling(index: int, operator: str) -> str:
    """Thirteen lines, as much syntax to a line as code has."""
    return (
        f"def settle{index}(order, rates, limit={index}):\n"
        '    """Total an order at its rates, and refuse one past the limit."""\n'
        "    total = 0\n"
        "    for line in order.lines:\n"
        f"        if line.quantity {operator} 0 or line.sku in order.held:\n"
        "            continue\n"
        "        total += line.quantity * rates.get(line.sku, 1)\n"
        "    if total > limit:\n"
        "        raise ValueError(order.id)\n"
        f"    record(order.id, total=total, previous=settle{max(index - 1, 0)})\n"
        "    return {'id': order.id, 'total': total}\n\n\n"
    )


@pytest.mark.performance
@pytest.mark.no_cover
def test_a_module_at_the_node_limit_is_read_whole_in_time() -> None:
    """The largest module the analysis reads, one function in ten changed, then its calls. Past
    the stage's deadline it would go unread, so what is left of it is the room a slower machine
    has: a step that comes to cost more here asks for a lower limit, not for a higher ceiling.

    The ceiling is under half that deadline, and leaves less room than the others here: about three
    times what a quiet machine takes, and CI's slowest leg in 120 took three times as long for this
    suite. So a first reading that is too slow, as on a runner busy elsewhere, gets a second.
    """
    nodes = sum(1 for _ in ast.walk(ast.parse(_settling(1, "<")))) - 1
    count = (MAX_AST_NODES_PER_FILE - 1) // nodes
    edited = range(0, count, 10)
    changed = SourceRevisionPair(
        path="src/orders.py",
        old_path="src/orders.py",
        new_path="src/orders.py",
        old_text="".join(_settling(index, "<") for index in range(count)),
        new_text="".join(
            _settling(index, "<=" if index in edited else "<") for index in range(count)
        ),
        hunks=tuple(
            SourceHunk(
                id=f"hunk-{index}",
                old_start=index * 13 + 5,
                old_count=1,
                new_start=index * 13 + 5,
                new_count=1,
            )
            for index in edited
        ),
    )
    for _ in range(2):
        started = time.perf_counter()
        result = analyze_ast([changed])
        read = time.perf_counter() - started
        if read < 8.0:
            break
    started = time.perf_counter()
    graph = CallGraph({changed.path: module_references(changed.new_text, "src")})
    followed = time.perf_counter() - started
    # The times first: past the deadline the module is unread, and what is missing says less.
    assert read < 8.0
    assert followed < 5.0
    assert (result.parsed_files, result.changed_symbols) == (1, len(edited))
    assert len(graph.callers((changed.path, "settle0"))) == count


@pytest.mark.performance
@pytest.mark.no_cover
def test_full_deterministic_pipeline_near_default_limits(repo_factory) -> None:
    old_files: dict[str, str] = {}
    new_files: dict[str, str] = {}
    symbol_index = 0
    for file_index in range(40):
        functions = 3 if file_index < 20 else 2
        old_symbols: list[str] = []
        new_symbols: list[str] = []
        for _ in range(functions):
            assignments_old = "\n".join(f"    item_{line} = value + {line}" for line in range(15))
            assignments_new = "\n".join(f"    item_{line} = value - {line}" for line in range(15))
            old_symbols.append(
                f"def function_{symbol_index}(value):\n{assignments_old}\n    return item_14\n"
            )
            new_symbols.append(
                f"def function_{symbol_index}(value):\n{assignments_new}\n    return item_14\n"
            )
            symbol_index += 1
        path = f"src/module_{file_index:02d}.py"
        old_files[path] = "\n".join(old_symbols)
        new_files[path] = "\n".join(new_symbols)
    repo, base, head = repo_factory(old_files, new_files)
    arguments = {
        "repo_path": str(repo),
        "base_ref": base,
        "head_ref": head,
        "output_format": "json",
    }
    analyze(arguments)
    started = time.perf_counter()
    result = analyze(arguments)
    elapsed = time.perf_counter() - started
    assert result["scope"]["changed_files_total"] == 40
    assert result["scope"]["changed_lines"] == 3000
    assert result["scope"]["changed_symbols"] == 100
    assert elapsed < 5.0


@pytest.mark.performance
@pytest.mark.no_cover
def test_calls_on_instances_are_followed_at_the_graph_module_limit() -> None:
    """Each class's `step` returns the next class, so `use` in any module knows all of them.

    Recomputing every symbol once per link of such a chain took 57 seconds at the module limit.
    """
    count = MAX_CALL_GRAPH_FILES
    sources = {}
    for index in range(count):
        following = (index + 1) % count
        sources[f"src/pkg/m{index}.py"] = (
            f"from pkg.m{following} import Thing{following}\n\n\n"
            f"class Thing{index}:\n"
            f"    def step(self) -> Thing{following}:\n        return Thing{following}()\n\n"
            f"    def total(self):\n        return 0\n\n\n"
            f"def make() -> Thing{index}:\n    return Thing{index}()\n\n\n"
            f"def use():\n    return make().step().step().total()\n"
        )
    modules = {path: module_references(text, package_of(path)) for path, text in sources.items()}
    tests = [
        test
        for index in range(0, count, 5)
        for test in _index_source(
            f"tests/test_use_{index}.py",
            f"from pkg import m{index}\n\ndef test_a_made_thing_totals_nothing():\n"
            f"    assert m{index}.make().step().total() == 0\n",
        )
    ]
    candidates = build_candidates(
        [
            StructuralDelta(
                path=f"src/pkg/m{index}.py",
                symbol=f"Thing{index}.total",
                kind="symbol_added",
                old=None,
                new="(self)",
                old_lines=None,
                new_lines=LineRange(start=8, end=9),
                hunk_id=f"src/pkg/m{index}.py#hunk-001",
            )
            for index in range(0, count, 10)
        ]
    )
    started = time.perf_counter()
    graph = CallGraph(modules)
    mapped = map_candidate_tests(
        candidates, TestIndex(tests=tests, incomplete=False, warnings=[]), WeaverConfig(), graph
    )
    elapsed = time.perf_counter() - started
    assert ("src/pkg/m250.py", "use") in graph.reaching(("src/pkg/m0.py", "Thing0.total"))
    # Each test holds what `make()` returns and calls `total` on it.
    assert all(
        "changed symbol reached through calls" in items[0].match_reasons
        for items in mapped.values()
    )
    assert len(mapped) == len(candidates)
    assert elapsed < 5.0


@pytest.mark.performance
@pytest.mark.no_cover
def test_a_test_file_chaining_its_helpers_and_classes_is_read_in_bounded_time() -> None:
    """Each helper calls the one before it, each class derives from the one before it, and each
    test calls the last of them. Following every helper and base took 8 seconds for 1,000
    helpers and 16 for 1,000 classes."""
    count = 1000
    functions = "def helper0():\n    return 0\n" + "".join(
        f"\n\ndef helper{i}():\n    return helper{i - 1}()\n\n\ndef test_{i}():\n    helper{i}()\n"
        for i in range(1, count)
    )
    classes = "import unittest\n\n\nclass C0(unittest.TestCase):\n    def step0(self):\n        return 0\n"
    classes += "".join(
        f"\n\nclass C{i}(C{i - 1}):\n    def step{i}(self):\n        return self.step{i - 1}()\n"
        f"\n    def test_{i}(self):\n        self.step{i}()\n"
        for i in range(1, count)
    )
    started = time.perf_counter()
    by_function = _index_source("tests/test_functions.py", functions)
    by_class = _index_source("tests/test_classes.py", classes)
    elapsed = time.perf_counter() - started
    assert len(by_function) == len(by_class) == count - 1
    assert "helper0" not in by_function[-1].reach_names
    assert "step0" not in by_class[-1].reach_names
    assert elapsed < 5.0


def _finding(index: int, path: str, symbol: str) -> BehaviorChange:
    return BehaviorChange(
        id=f"bc-{index:03d}",
        category=BehaviorCategory.BOUNDARY,
        summary="Changed behavior.",
        observable_impact="An outcome appears to differ.",
        risk=RiskLabel.MEDIUM,
        risk_score=50,
        confidence=0.8,
        evidence=[Evidence(id=f"ev-{index:03d}", path=path, symbol=symbol, kind="x")],
        origin=Origin.DETERMINISTIC,
        score_explanation=ScoreExplanation(
            behavioral_impact=50,
            critical_path_weight=10,
            test_gap_weight=90,
            change_surface_weight=30,
        ),
    )


@pytest.mark.performance
@pytest.mark.no_cover
def test_a_variable_every_module_reads_is_grouped_in_one_walk() -> None:
    """Ten functions of each module read `limits.TIMEOUT`, and a chain of ten more calls them and
    the next module's chain, round the graph's module limit. Walking up from each of the 4,990
    readers in turn repeated the whole graph once per reader, about five seconds; with one walk
    from all of them, the whole grouping takes a tenth of one.
    """
    count = MAX_CALL_GRAPH_FILES - 1
    sources = {"src/pkg/limits.py": "TIMEOUT = 30\n"}
    for index in range(count):
        reads = "".join(f"def read{n}():\n    return limits.TIMEOUT\n\n\n" for n in range(10))
        chain = "".join(f"def run{n}():\n    return run{n + 1}()\n\n\n" for n in range(1, 9))
        calls = " + ".join(f"read{n}()" for n in range(10))
        following = f"pkg.m{(index + 1) % count}"
        sources[f"src/pkg/m{index}.py"] = (
            f"from pkg import limits\nfrom {following} import run0 as following\n\n\n"
            f"{reads}{chain}def run9():\n    return following()\n\n\n"
            f"def run0():\n    return run1() + {calls}\n"
        )
    modules = {path: module_references(text, package_of(path)) for path, text in sources.items()}
    graph = CallGraph(modules)
    behaviors = [
        _finding(1, "src/pkg/limits.py", "<module>"),
        *(_finding(index + 2, f"src/pkg/m{index}.py", "run0") for index in range(0, count, 5)),
    ]
    started = time.perf_counter()
    (group,) = group_changes(behaviors, graph, {"bc-001": frozenset({"TIMEOUT"})})
    elapsed = time.perf_counter() - started
    assert len(graph.readers("src/pkg/limits.py", "TIMEOUT")) == count * 10
    assert len(group.behavior_change_ids) == len(behaviors)
    assert [item.names for item in group.variables] == [["TIMEOUT"]]
    assert elapsed < 1.0


class _Tree:
    """A head revision held in memory, read the way test selection reads a repository's."""

    def __init__(self, files: dict[str, str]) -> None:
        self.files = files
        self.ids = {path: f"{index:040x}" for index, path in enumerate(sorted(files))}
        self.paths = {object_id: path for path, object_id in self.ids.items()}

    def list_files(self, commit: str, *, strict: bool = False) -> list[str]:
        return sorted(self.files)

    def tree_entries(self, commit: str, paths: list[str]) -> dict[str, GitTreeEntry]:
        return {path: GitTreeEntry(mode="100644", object_id=self.ids[path]) for path in paths}

    def read_blob_objects(
        self, object_ids: set[str], max_bytes: int, *, max_total_bytes: int
    ) -> dict[str, str | None]:
        return {object_id: self.files[self.paths[object_id]] for object_id in object_ids}


@pytest.mark.performance
@pytest.mark.no_cover
def test_test_selection_follows_imports_at_its_file_limit() -> None:
    """Round the selection's file limit, half the files are tests, each importing one module of
    a chain whose last module changed, so every test reaches the change."""
    count = (MAX_SELECTION_FILES - 1) // 2
    files = {"pkg/__init__.py": ""}
    functions = "".join(f"def f{n}(x):\n    return x + {n}\n\n\n" for n in range(20))
    tests = "".join(f"def test_{n}():\n    assert f1({n}) == {n + 1}\n\n\n" for n in range(10))
    for index in range(count):
        following = f"from pkg import m{index + 1}\n" if index + 1 < count else ""
        files[f"pkg/m{index}.py"] = f"{following}import json\n\n\n{functions}"
        files[f"tests/test_{index}.py"] = f"import pytest\nfrom pkg.m{index} import f1\n\n\n{tests}"
    last = f"pkg/m{count - 1}.py"
    changed = [ChangedFile(status="M", old_path=last, new_path=last)]
    started = time.perf_counter()
    result = select_tests(_Tree(files), "a" * 40, "b" * 40, changed, WeaverConfig())
    elapsed = time.perf_counter() - started
    assert not result.run_all
    assert len(result.tests) == count
    assert elapsed < 5.0


@pytest.mark.performance
@pytest.mark.no_cover
def test_finding_where_packages_are_is_bounded_in_time() -> None:
    """Every name of a path can be one some test imports, which fills the search's bound, and one
    file can import a hundred thousand names of a module: looked up one by one, those of eight
    such files took 55 seconds. Names that share a module now share its answer."""
    names = "abcdefgh"
    crowded_paths = [
        "/".join([*(names[(n >> (3 * depth)) % 8] for depth in range(8)), f"m{n}.py"])
        for n in range(60_000)
    ]
    module = ".".join(names)
    imports = {
        f"tests/a/b/c/d/e/f/g/test_{n}.py": {f"{module}.x{n}_{item}" for item in range(50_000)}
        for n in range(8)
    }
    started = time.perf_counter()
    crowded = SourceLayout.of(crowded_paths, {"tests/test_it.py": set(names)}, lambda path: True)
    layout = SourceLayout.of([f"scripts/{'/'.join(names)}.py"], imports, lambda path: True)
    homes = {path: layout.homes(path, imported) for path, imported in imports.items()}
    elapsed = time.perf_counter() - started
    assert crowded.incomplete and not crowded.found
    assert layout.found == {("scripts", "a")}
    assert all(len(homes[path]) == 50_000 for path in imports)
    assert elapsed < 5.0


def _toml_lines(line: str, size: int, tail: str = "") -> str:
    """`line`, numbered from 0, as many times as reach `size` characters, then `tail`."""
    lines, length = [], 0
    while length < size:
        lines.append(line.format(len(lines)))
        length += len(lines[-1])
    return "".join(lines) + tail


A_MEGABYTE_OF_TOML = {
    "keys-at-the-depth-budget": _toml_lines(
        "k{}." + ".".join("a" * 63) + " = 1\n", 1_000_000, "[z]\n"
    ),
    "keys-of-8": _toml_lines("k{}." + ".".join("a" * 7) + " = 1\n", 1_000_000, "[z]\n"),
    "headers-at-the-depth-budget": _toml_lines("[" + ".".join("a" * 63) + ".t{}]\n", 1_000_000),
}


@pytest.mark.performance
@pytest.mark.no_cover
@pytest.mark.parametrize("text", A_MEGABYTE_OF_TOML.values(), ids=A_MEGABYTE_OF_TOML)
def test_a_megabyte_of_toml_at_its_budgets_is_read_in_time(text: str) -> None:
    """Dotted keys of as many parts as the depth budget, and of eight, each opening tables of its
    own, took `tomllib` 5.5 and 3.0 seconds, and only then were they refused for their nodes. They
    are refused as the reading before the parse reaches the node budget. Headers of as many parts
    are read whole, and then parsed."""
    started = time.process_time()
    with contextlib.suppress(DocumentError):
        load_document("a.toml", text)
    assert time.process_time() - started < 2.0
