"""A hostile module or repository takes no more time than the analysis allows itself, nor memory.

Every source here is valid Python within the size budgets: only how the work over it grows is
hostile. 0.35.2 ran most of them for minutes, or until no memory was left.
"""

from __future__ import annotations

import ast
import time
import tracemalloc
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from semantic_diff_weaver import call_graph
from semantic_diff_weaver.ast_diff import AstResourceLimit, analyze_ast, limits, module_references
from semantic_diff_weaver.ast_diff.analyze import attach_reached_steps
from semantic_diff_weaver.ast_diff.extract import extract_symbols
from semantic_diff_weaver.ast_diff.limits import CLOCK_PER_PROCESSOR_TIME, AstBudget, Deadline
from semantic_diff_weaver.ast_diff.withheld import redacted_source, withhold
from semantic_diff_weaver.call_graph import CUT_SHORT, CallGraph
from semantic_diff_weaver.path_policy import redact_text
from semantic_diff_weaver.service import analyze
from semantic_diff_weaver.source import SourceHunk, SourceRevisionPair
from semantic_diff_weaver.source_layout import package_of
from tests.conftest import PassingTime

Factory = Callable[..., tuple[Path, str, str]]

# How many names fill a module to just under the node limit, with what is nested around them: each
# takes two nodes. The other size budgets admit it too.
WIDE = limits.MAX_AST_NODES_PER_FILE // 2 - 500


def _pair(source: str, path: str = "mod.py") -> SourceRevisionPair:
    lines = source.count("\n") + 1
    return SourceRevisionPair(
        path=path,
        old_path=path,
        new_path=path,
        old_text=source,
        new_text=source.replace("marker = 1", "marker = 2", 1),
        hunks=(
            SourceHunk(id="hunk-001", old_start=1, old_count=lines, new_start=1, new_count=lines),
        ),
    )


def _graph(sources: dict[str, str], deadline: Deadline | None = None) -> CallGraph:
    modules = {path: module_references(text, package_of(path)) for path, text in sources.items()}
    return CallGraph(modules, deadline=deadline)


# Each writes a wide value out whole again for every construct nested around it.
NESTED = {
    "functions": "marker = 1\n"
    + "".join(f"{' ' * depth}def f{depth}():\n" for depth in range(95))
    + "".join(" " * 95 + ";".join(["a=b"] * 50) + "\n" for _ in range(WIDE // 125)),
    "calls": "marker = 1\nz = " + "f(" * 180 + "(" + "a," * WIDE + ")" + ")" * 180 + "\n",
    "conditions": "marker = 1\nz = "
    + "(1 if " * 90
    + "("
    + "a," * WIDE
    + ")"
    + " else 2)" * 90
    + "\n",
    # Few nodes, and a string as long as the byte budget allows.
    "long-text": "marker = 1\nz = " + "f(" * 180 + '"' + "A b=" * 200_000 + '"' + ")" * 180 + "\n",
}


# Half a second for the whole analysis, which no module above can be read in.
HALF_A_SECOND = replace(AstBudget.default(), analysis_timeout_seconds=0.5)


@pytest.mark.parametrize("source", NESTED.values(), ids=NESTED)
def test_a_module_past_the_time_budget_goes_unread(source: str) -> None:
    # Past the node limit it would go unread too, and say nothing of the time.
    assert sum(1 for _ in ast.walk(ast.parse(source))) <= HALF_A_SECOND.max_nodes_per_file
    result = analyze_ast([_pair(source)], HALF_A_SECOND)
    assert (result.parsed_files, result.resource_limited_files) == (0, 1)
    assert [(item.symbol, item.kind) for item in result.deltas] == [
        ("<unparsed>", "parse_incomplete")
    ]
    assert "exceeded an immutable AST safety budget" in result.warnings[0]


@pytest.mark.performance
@pytest.mark.no_cover
@pytest.mark.parametrize("source", NESTED.values(), ids=NESTED)
def test_the_time_budget_holds_inside_one_module(source: str) -> None:
    """The deadline was checked between files alone, so one module under every size budget ran for
    as long as it liked: these four took from half a minute to more than a minute each.

    Timed alone, as a performance test: on 2026-12-30, with three pytest-xdist workers loading the
    processors, `conditions` took 10.79 seconds on CI's macOS leg, and from 1.25 to 8.45, with the
    parse before it, in the runs that passed there."""
    # What the test above made of the text, if it ran in this process, is remembered.
    redact_text.cache_clear()
    started = time.perf_counter()
    analyze_ast([_pair(source)], HALF_A_SECOND)
    assert time.perf_counter() - started < 10.0


# Every `'a'` is given a sensitive name, by as much code as the size budgets admit.
SENSITIVE = {
    "targets": "password = " * WIDE + "'a'\n",
    "targets-of-many-items": f"({'password, ' * 200}) = " * (WIDE // 200)
    + "("
    + "'a', " * 200
    + ")\n",
    "a-loop-over-nested-items": f"for {'(' * 60}password{', b)' * 60} in (\n"
    + f"{'(' * 60}'a'{', 1)' * 60},\n" * (WIDE // 120)
    + "): c\n",
    "a-line": "password='a';" * (WIDE // 2) + "\n",
    "a-string-of-lines": 'password = """' + "'a'\n" * 200_000 + '"""\n',
    "a-lookup-of-many-names": "get(" + "'password', 'a', " * (WIDE // 2) + ")\n",
    "a-lookup-after-another": "b = " + "get('password') or 'a' or " * (WIDE // 4) + "c\n",
}


@pytest.mark.no_cover
@pytest.mark.parametrize(
    "source", [pytest.param(text, id=name) for name, text in SENSITIVE.items()]
)
def test_what_sensitive_names_are_given_is_found_in_time_linear_in_the_code(source: str) -> None:
    """The deadline is not checked while a module is searched for it, nor while its lines are
    written without it."""
    tree = ast.parse(source)
    started = time.perf_counter()
    shown = redacted_source(source, withhold(tree, source))
    assert time.perf_counter() - started < 10.0
    assert "'a'" not in shown and "[REDACTED]" in shown


def test_a_chain_of_assignments_in_reverse_is_followed_in_one_walk() -> None:
    """What feeds the returned value was found in passes over the whole body, each reaching one
    assignment further: a variable a line, ten thousand of them ran for minutes."""
    count = 5_000
    source = (
        "marker = 1\ndef f():\n"
        + "".join(f"    x{index} = x{index + 1}\n" for index in range(count))
        + "    unrelated = 1\n    return x0\n"
    )
    started = time.perf_counter()
    symbols = {item.qualified_name: item for item in extract_symbols(source)}
    elapsed = time.perf_counter() - started
    # Every assignment feeds what `f` returns, and the one after them does not.
    assert symbols["f"].output_lines == frozenset({*range(3, count + 3), count + 4})
    assert elapsed < 10.0


def test_classes_that_name_one_base_many_times_are_followed_once_each() -> None:
    """Nine classes, each naming the one before it as all of its twelve bases, are 600 bytes that
    never ended: each base was followed anew, twelve to the ninth of them."""
    source = "marker = 1\nclass C0: pass\n" + "".join(
        f"class C{level}({', '.join([f'C{level - 1}'] * 12)}): pass\n" for level in range(1, 10)
    )
    result = analyze_ast([_pair(source)])
    assert (result.parsed_files, result.resource_limited_files) == (1, 0)


def test_file_steps_reached_through_many_calls_are_counted_not_listed() -> None:
    """A function that calls another `n` times, which calls a third `n` times, reaches `n` times
    `n` of its file steps: listing them took four gigabytes from a module of 65 KB."""
    count = 300
    symbols = extract_symbols(
        "import os\n"
        f"def last(a): {';'.join(['os.remove(a)'] * limits.MAX_FILE_STEPS)}\n"
        f"def middle(): {';'.join(['last(1)'] * count)}\n"
        f"def first(): {';'.join(['middle()'] * count)}\n"
    )
    tracemalloc.start()
    try:
        attach_reached_steps(symbols)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    (first,) = [item for item in symbols if item.qualified_name == "first"]
    assert first.reached_steps_total == limits.MAX_FILE_STEPS * count * count
    assert peak < 5_000_000


class TimeOfChecks(PassingTime):
    """Each check of a deadline takes a thousandth of a second of work, and the machine then runs
    other programs for `others` times as long: how much is read does not depend on the machine."""

    def __init__(self, others: float = 0.0) -> None:
        super().__init__()
        self.others = others

    def monotonic(self) -> float:
        now = super().monotonic()
        self.work(0.001)
        self.wait(0.001 * self.others)
        return now


# Read and compared in 6,818 checks, so nearly seven seconds of work.
LARGE = "marker = 1\n" + "".join(f"def f{index}(x): return x + {index}\n" for index in range(400))


@pytest.mark.parametrize(
    ("seconds", "others", "read"),
    [(10.0, 0.0, 1), (10.0, 2.0, 1), (10.0, 9.0, 0), (5.0, 2.0, 0)],
    ids=["quiet", "busy", "starved", "busy-and-too-large"],
)
def test_what_is_read_does_not_depend_on_what_else_the_machine_runs(
    seconds: float, others: float, read: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The deadline counted the time other programs took: with three to a processor, it left
    unread a module that takes two thirds of the time there is. A module that takes more than
    there is gets no more on a busy machine, and where the analysis hardly runs, the clock ends
    it."""
    taken = TimeOfChecks(others)
    monkeypatch.setattr(limits, "time", taken)
    budget = replace(AstBudget.default(), analysis_timeout_seconds=seconds)
    result = analyze_ast([_pair(LARGE)], budget)
    assert (result.parsed_files, result.resource_limited_files) == (read, 1 - read)
    assert taken.processor < seconds
    assert taken.clock < seconds * CLOCK_PER_PROCESSOR_TIME


def test_the_small_files_of_a_change_are_read_before_its_large_ones(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Four modules of 660 KB, changed beside ten short files, took all the time there was to
    read them, and none of the fourteen was compared."""
    monkeypatch.setattr(limits, "time", TimeOfChecks())
    files = [_pair(LARGE, f"large{index}.py") for index in range(4)]
    files += [_pair("marker = 1\n", f"small{index}.py") for index in range(10)]
    result = analyze_ast(files, replace(AstBudget.default(), analysis_timeout_seconds=10.0))
    unread = {item.path for item in result.deltas if item.symbol == "<unparsed>"}
    assert len(files) == result.parsed_files + result.resource_limited_files
    assert 1 <= len(unread) <= 3
    assert all(path.startswith("large") for path in unread)
    assert {item.path for item in result.deltas} == {item.path for item in files}


def test_a_hostile_module_leaves_the_rest_of_the_analysis(
    repo_factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(limits, "AST_ANALYSIS_TIMEOUT_SECONDS", 2.0)
    benign = "def paid(total):\n    return total > 0\n"
    path, base, head = repo_factory(
        {"a_benign.py": benign, "b_hostile.py": NESTED["calls"]},
        {
            "a_benign.py": benign.replace(">", ">="),
            "b_hostile.py": NESTED["calls"].replace("marker = 1", "marker = 2"),
        },
    )
    started = time.perf_counter()
    result = analyze({"repo_path": str(path), "base_ref": base, "head_ref": head})["analysis"]
    elapsed = time.perf_counter() - started
    found = {
        evidence["path"]: evidence["symbol"]
        for change in result["behavior_changes"]
        for evidence in change["evidence"]
    }
    assert found == {"a_benign.py": "paid", "b_hostile.py": "<unparsed>"}
    assert any("'b_hostile.py' exceeded an immutable AST" in item for item in result["warnings"])
    assert elapsed < 20.0


def _table_readers(count: int) -> dict[str, str]:
    """Every function of a module reads one table of every function of another."""
    return {
        "table.py": "".join(f"def f{index}(): 0\n" for index in range(count))
        + f"TABLE = [{', '.join(f'f{index}' for index in range(count))}]\n",
        "readers.py": "from table import TABLE\n"
        + "".join(f"def g{index}(): TABLE\n" for index in range(count)),
    }


# How the links of a graph grow with the square of its symbols, each in its own way.
SQUARED: dict[str, Callable[[int], dict[str, str]]] = {
    "readers-of-one-table": _table_readers,
    "one-name": lambda count: {
        "m.py": "".join(
            f"class C{index}:\n    def a(self): self.a\n" for index in range(count // 2)
        )
    },
    "heirs": lambda count: {
        "m.py": "class K0:\n    def a(self): 0\n"
        + "".join(
            f"class K{index + 1}(K{index}):\n    def b{index}(self): K0().a()\n"
            for index in range(count // 2)
        )
    },
    "copies-of-a-table": lambda count: {
        "m.py": _table_readers(count)["table.py"]
        + "".join(f"T{index} = [TABLE, f{index}]\n" for index in range(count))
    },
    "holders-of-every-class": lambda count: {
        "m.py": "".join(f"class C{index}: pass\n" for index in range(count))
        + f"ALL = [{', '.join(f'C{index}()' for index in range(count))}]\n"
        + "".join(f"H{index} = [ALL, C0()]\n" for index in range(count))
    },
}


@pytest.mark.parametrize("shape", list(SQUARED))
def test_a_graph_stops_at_its_link_budget(shape: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Links grow with the square of the symbols, and each takes a hundred bytes or more: eleven
    modules of functions that read one table, 300 KB, took more than three gigabytes."""
    sources = SQUARED[shape](200)
    assert _graph(sources).incomplete is False
    monkeypatch.setattr(call_graph, "MAX_CALL_GRAPH_LINKS", 5_000)
    graph = _graph(sources)
    assert graph.incomplete is True
    assert graph.warnings == [CUT_SHORT]


def test_the_largest_modules_stay_within_the_link_budget() -> None:
    graph = _graph(_table_readers(1_980))
    assert (graph.incomplete, graph.warnings) == (True, [CUT_SHORT])
    found = sum(len(graph.users(("table.py", f"f{index}"))) for index in range(1_980))
    # What was found before the budget ended is kept.
    assert 0 < found <= call_graph.MAX_CALL_GRAPH_LINKS


def test_linking_stops_at_its_deadline() -> None:
    sources = {"m.py": "def a():\n    return 1\n\n\ndef b():\n    return a()\n"}
    assert _graph(sources).users(("m.py", "a")) == {("m.py", "b")}
    graph = _graph(sources, deadline=Deadline(0.0))
    assert (graph.incomplete, graph.warnings) == (True, [CUT_SHORT])
    assert graph.reaching(("m.py", "a")) == {("m.py", "a")}


@pytest.mark.parametrize(
    ("first", "following"),
    [("X0 = target", "X{} = X{}"), ("X0 = Kept()", "X{} = X{}.next()")],
    ids=["copies", "method-calls"],
)
def test_a_chain_of_module_variables_is_followed_whole(
    repo_factory: Factory, first: str, following: str
) -> None:
    """Each variable read from the one before it was followed in a call inside the last, and four
    hundred of them ended the analysis: "failed unexpectedly", with no result at all."""
    count = 2_000
    last = f"X{count}" if "Kept" not in first else f"X{count}.target()"
    source = (
        "class Kept:\n    def next(self) -> Kept:\n        return self\n\n"
        "    def target(self):\n        return LIMIT\n\n\n"
        "def target():\n    return LIMIT\n\n\nLIMIT = 1\n"
        f"{first}\n"
        + "".join(f"{following.format(index + 1, index)}\n" for index in range(count))
        + f"\n\ndef reads():\n    return {last}\n"
    )
    graph = _graph({"m.py": source})
    assert graph.incomplete is False
    target = "target" if "Kept" not in first else "Kept.target"
    assert ("m.py", "reads") in graph.callers(("m.py", target))

    test = "from m import reads\n\n\ndef test_reads():\n    assert reads()\n"
    path, base, head = repo_factory(
        {"m.py": source, "tests/test_m.py": test},
        {"m.py": source.replace("return LIMIT", "return LIMIT + 1")},
    )
    result = analyze({"repo_path": str(path), "base_ref": base, "head_ref": head})["analysis"]
    assert result["behavior_changes"]
    assert not [item for item in result["warnings"] if "Following calls" in item]


def test_an_import_of_a_name_no_module_has_is_not_spelled_out_for_each_use() -> None:
    """The graph writes an imported name whole for every attribute read through it: one of a
    hundred thousand characters, read nine thousand times, took 1.8 gigabytes."""
    longest = "x" * (limits.MAX_IMPORTED_NAME_CHARS - len("pkg."))
    assert module_references(f"from pkg import {longest} as x\n", "").imports["x"].endswith("x")
    with pytest.raises(AstResourceLimit):
        module_references(f"from pkg import {longest}x as x\n", "")


def test_what_a_test_asks_of_the_graph_is_bounded_too(monkeypatch: pytest.MonkeyPatch) -> None:
    """A test names a variable no indexed code reads, and what its classes return is found then,
    through every class they inherit from, after the links are made."""
    count = 60
    source = (
        "class K0:\n    def made(self) -> K0: ...\n"
        + "".join(f"class K{index + 1}(K{index}): ...\n" for index in range(count))
        + f"ALL = [{', '.join(f'K{index}()' for index in range(count))}]\nSAME = ALL\n"
    )
    assert _graph({"m.py": source}).instances("m.ALL.made") == {("m.py", "K0")}
    graph = _graph({"m.py": source})
    assert graph.incomplete is False
    # As though linking had taken the whole budget.
    monkeypatch.setattr(call_graph, "MAX_CALL_GRAPH_LINKS", graph._links)
    assert graph.instances("m.ALL.made") == graph.instances("m.SAME.made") == frozenset()
    assert (graph.incomplete, graph.warnings) == (True, [CUT_SHORT])
