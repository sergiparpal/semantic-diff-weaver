"""The inverse-mutant measurement: the mutants a change makes, and what a run of tests says."""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

from scripts.inverse_mutants import (
    STUB,
    Function,
    Mutant,
    SuiteRun,
    add_analysis,
    changed_lines,
    counterpart,
    dotted_names,
    functions,
    innermost,
    mutants_of,
    mutated_source,
    node_id,
    outcome_of,
    read_records,
    read_report,
    same_code,
    set_aside,
    summarize,
)


def _functions(source: str) -> dict[str, Function]:
    return {item.qualname: item for item in functions(ast.parse(source))}


NESTED = (
    "import functools\n"
    "\n"
    "\n"
    "class Box:\n"
    "    @functools.cache\n"
    "    def size(self):\n"
    "        def inner():\n"
    "            return 1\n"
    "\n"
    "        return inner()\n"
    "\n"
    "\n"
    "if True:\n"
    "    async def wait(): pass\n"
)


def test_a_function_is_named_by_where_it_is_defined() -> None:
    found = [(item.qualname, item.start, item.end) for item in functions(ast.parse(NESTED))]
    # Its decorators are part of it, and so are the lines of the functions nested in it.
    assert found == [("Box.size", 5, 10), ("Box.size.<locals>.inner", 7, 8), ("wait", 14, 14)]


def test_a_line_belongs_to_the_smallest_function_that_holds_it() -> None:
    found = functions(ast.parse(NESTED))
    names = {line: item.qualname for line in range(1, 15) if (item := innermost(found, line))}
    assert names == {
        5: "Box.size",
        6: "Box.size",
        7: "Box.size.<locals>.inner",
        8: "Box.size.<locals>.inner",
        9: "Box.size",
        10: "Box.size",
        14: "wait",
    }


def test_functions_of_one_name_are_told_apart_by_their_decorators_and_order() -> None:
    old = functions(
        ast.parse(
            "class A:\n"
            "    @property\n"
            "    def x(self): return 1\n"
            "    @x.setter\n"
            "    def x(self, value): self.y = value\n"
            "@overload\n"
            "def f(a: int): ...\n"
            "def f(a): return a\n"
        )
    )
    new = functions(
        ast.parse(
            "class A:\n"
            "    @property\n"
            "    def x(self): return 2\n"
            "    @x.setter\n"
            "    def x(self, value): self.z = value\n"
            "    @x.deleter\n"
            "    def x(self): del self.z\n"
            "@overload\n"
            "def f(a: int): ...\n"
            "@overload\n"
            "def f(a: str): ...\n"
            "def f(a): return [a]\n"
            "def g(): return 1\n"
        )
    )
    pairs = {item.start: counterpart(item, new, old) for item in new}
    # The deleter, the second overload, and `g` are new, and each of the rest was itself.
    assert {line: was.start if was else None for line, was in pairs.items()} == {
        2: 2,
        4: 4,
        6: None,
        8: 6,
        10: None,
        12: 8,
        13: None,
    }


def test_a_renamed_decorator_does_not_hide_a_function_alone_in_its_name() -> None:
    (old,) = functions(ast.parse("@cache\ndef f(): return 1\n"))
    (new,) = functions(ast.parse("@lru_cache\ndef f(): return 1\n"))
    assert counterpart(new, [new], [old]) is old


def test_a_diff_s_lines_are_those_it_adds_and_both_sides_of_those_it_only_deletes() -> None:
    diff = (
        "diff --git a/a.py b/a.py\n"
        "--- a/a.py\n"
        "+++ b/a.py\n"
        "@@ -3 +3 @@ def f():\n"
        "-    return 1\n"
        "+    return 2\n"
        "@@ -10,0 +11,2 @@ def g():\n"
        "+    x = 1\n"
        "+@@ -1 +90 @@\n"
        "@@ -20,3 +22,0 @@ def h():\n"
        "-    a\n-    b\n-    c\n"
    )
    assert changed_lines(diff) == {3, 11, 12, 22, 23}


def test_layout_and_comments_change_no_code_and_docstrings_only_when_asked() -> None:
    old = _functions('def f(a):\n    """Old."""\n    return (a +\n            1)\n')["f"].node
    new = _functions('def f(a):\n    """Old."""\n    # why\n    return a + 1\n')["f"].node
    told = _functions('def f(a):\n    """New."""\n    return a + 1\n')["f"].node
    other = _functions('def f(a):\n    """Old."""\n    return a + 2\n')["f"].node
    assert same_code(old, new)
    assert not same_code(old, told)
    assert same_code(old, told, docstrings=False)
    assert not same_code(old, other, docstrings=False)
    # A docstring that goes leaves the same code, and so does one of a function nested in it.
    bare = _functions("def f():\n    def g():\n        'g'\n    return g\n")["f"].node
    said = _functions("def f():\n    'f'\n    def g():\n        'h'\n    return g\n")["f"].node
    assert same_code(bare, said, docstrings=False)


def test_the_old_code_takes_the_new_code_s_place_and_nothing_else_changes() -> None:
    old_source = "def f():\n    return 'a\x0cb'  # old\n"
    source = "X = '\x0c'\n\n\n@cache\ndef f():\n    return 2\n\n\ndef g():\n    return 3"
    old, new = _functions(old_source)["f"], _functions(source)
    assert mutated_source(source, new["f"], old_source, old) == (
        # A form feed ends a line for `str.splitlines`, never for `ast` or `git diff`.
        "X = '\x0c'\n\n\ndef f():\n    return 'a\x0cb'  # old\n\n\ndef g():\n    return 3"
    )
    # A last function with no end of line keeps the file's other lines as they were.
    assert mutated_source(source, new["g"], "def g(): pass", _functions("def g(): pass")["g"]) == (
        "X = '\x0c'\n\n\n@cache\ndef f():\n    return 2\n\n\ndef g(): pass\n"
    )


def test_old_code_takes_the_new_indentation_or_makes_no_mutant() -> None:
    old_source = "def f():\n    return 1\n"
    source = "if True:\n    def f():\n        return 2\n"
    old, new = _functions(old_source)["f"], _functions(source)["f"]
    assert mutated_source(source, new, old_source, old) == (
        "if True:\n    def f():\n        return 1\n"
    )
    # Indenting this text would change what its string holds.
    old_source = 'def f():\n    return """a\nb"""\n'
    assert mutated_source(source, new, old_source, _functions(old_source)["f"]) is None


@pytest.mark.parametrize(
    ("source", "name", "mutated"),
    [
        ("def f():\n    return 1\n", "f", f"def f():\n    {STUB}\n    return 1\n"),
        ("def f(): return 1\n", "f", f"def f(): {STUB}; return 1\n"),
        # Columns are counted in bytes, and `é` takes two.
        ("def f(a='é'): return a\n", "f", f"def f(a='é'): {STUB}; return a\n"),
        (
            'def f():\n    """Says é."""  # so\n    return 1\n',
            "f",
            f'def f():\n    """Says é."""; {STUB}  # so\n    return 1\n',
        ),
        ('def f(): "Says."\n', "f", f'def f(): "Says."; {STUB}\n'),
        (
            "def f():\n    @cache\n    def g():\n        pass\n    return g\n",
            "f",
            f"def f():\n    {STUB}\n    @cache\n    def g():\n        pass\n    return g\n",
        ),
        (
            "class A:\n    def f(self):\n        yield 1\n",
            "A.f",
            f"class A:\n    def f(self):\n        {STUB}\n        yield 1\n",
        ),
    ],
)
def test_an_added_function_raises_as_its_body_runs_and_keeps_its_docstring(
    source: str, name: str, mutated: str
) -> None:
    assert mutated_source(source, _functions(source)[name]) == mutated


def test_a_file_s_mutants_are_its_changed_and_added_functions() -> None:
    old_source = (
        "def total(a):\n    return a\n"
        "def told():\n    'Old.'\n    return 1\n"
        "def same(a): return a+1\n"
        'def moved():\n    return """a\nb"""\n'
        "def left(): return 1\n"
    )
    source = (
        "def total(a):\n    return a + 1\n"
        "def told():\n    'New.'\n    return 1\n"
        "def same(a): return a + 1\n"
        "if True:\n    def moved():\n        return 2\n"
        "def left(): return 2\n"
        "def fresh(): return 2\n"
    )
    # Line 10 is `left`, which the diff does not name, so it makes no mutant.
    made, unbuilt = mutants_of("shop/a.py", source, old_source, {1, 2, 4, 6, 7, 8, 9, 11})
    assert [
        (mutant.path, mutant.qualname, mutant.kind, mutant.docstring_only) for mutant, _ in made
    ] == [
        ("shop/a.py", "total", "changed", False),
        ("shop/a.py", "told", "changed", True),
        ("shop/a.py", "fresh", "added", False),
    ]
    assert [(mutant.lines, mutant.old_lines) for mutant, _ in made] == [
        ((1, 2), (1, 2)),
        ((3, 5), (3, 5)),
        ((11, 11), None),
    ]
    assert made[0][1] == source.replace("return a + 1\ndef told", "return a\ndef told")
    assert unbuilt == ["shop/a.py::moved"]


FILES = [
    "shop/money.py",
    "tests/test_money.py",
    "tests/unit/test_a.py",
    "tools/tests/test_a.py",
    ".hooks/tests/test_stop.py",
]


def test_a_report_s_names_are_read_back_as_node_ids() -> None:
    files = dotted_names(FILES)
    assert node_id("tests.test_money", "test_a", files) == (
        "tests/test_money.py::test_a",
        "tests/test_money.py",
    )
    assert node_id("tests.unit.test_a.TestB.TestC", "test_d[a.b::c - d]", files) == (
        "tests/unit/test_a.py::TestB::TestC::test_d[a.b::c - d]",
        "tests/unit/test_a.py",
    )
    assert node_id(".hooks.tests.test_stop", "test_a", files)[1] == ".hooks/tests/test_stop.py"
    # A file that did not collect has no test to name.
    assert node_id("", "tests.unit.test_a", files) == ("tests/unit/test_a.py",) * 2
    # pytest names a file from the folder that holds its settings, here `.hooks` or `tests`.
    assert node_id("tests.test_stop", "test_a", files)[1] == ".hooks/tests/test_stop.py"
    assert node_id("unit.test_a", "test_b", files)[1] == "tests/unit/test_a.py"
    # `test_a` alone could be either of two files.
    assert node_id("test_a", "test_b", files) == ("test_a::test_b", None)


REPORT = """<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite name="pytest">
  <testcase classname="" name="tests.unit.test_a"><error message="collection failure">E</error></testcase>
  <testcase classname="" name="tools.tests.test_a"><skipped message="collection skipped">('/x/test_a.py', 2, "Skipped: could not import 'y': No module named 'y'")</skipped></testcase>
  <testcase classname="tests.test_money" name="test_ok" />
  <testcase classname="tests.test_money" name="test_wrong[c d]"><failure message="assert">E</failure></testcase>
  <testcase classname="tests.test_money" name="test_setup"><error message="failed on setup">E</error></testcase>
  <testcase classname="tests.test_money" name="test_off"><skipped type="pytest.skip" message="no printer">/x/test_money.py:7: no printer</skipped></testcase>
  <testcase classname="tests.test_money" name="test_known"><skipped type="pytest.xfail" message="known" /></testcase>
</testsuite></testsuites>
"""


def test_a_report_says_what_failed_what_did_not_run_and_why(tmp_path: Path) -> None:
    report = tmp_path / "report.xml"
    report.write_text(REPORT, encoding="utf-8")
    run = SuiteRun()
    read_report(report, dotted_names(FILES), run)
    assert run.failed == {
        "tests/test_money.py::test_wrong[c d]",
        "tests/test_money.py::test_setup",
    }
    assert run.uncollected == {"tests/unit/test_a.py"}
    assert run.skipped == {
        "tests/test_money.py::test_off": "no printer",
        "tools/tests/test_a.py": "could not import 'y': No module named 'y'",
    }
    # An expected failure ran; a skipped test and a file that did not collect did not.
    assert run.tests == 4
    assert run.files == {"tests/test_money.py", "tests/unit/test_a.py", "tools/tests/test_a.py"}


@pytest.mark.parametrize(
    ("run", "outcome", "killed"),
    [
        (SuiteRun(), "survived", []),
        (SuiteRun(failed={"t.py::known"}), "survived", []),
        (SuiteRun(failed={"t.py::known", "t.py::b", "t.py::a"}), "killed", ["t.py::a", "t.py::b"]),
        # A suite that failed before another one hung still caught the mutant.
        (SuiteRun(status="timeout", failed={"t.py::a"}), "killed", ["t.py::a"]),
        (SuiteRun(status="timeout"), "timeout", []),
        (SuiteRun(uncollected={"t.py"}), "broken", []),
        (SuiteRun(status="error 4: conftest.py does not import"), "broken", []),
        (SuiteRun(status="no test ran"), "broken", []),
    ],
)
def test_a_mutant_is_killed_by_the_tests_that_fail_with_it_alone(
    run: SuiteRun, outcome: str, killed: list[str]
) -> None:
    base = SuiteRun(failed={"t.py::known"})
    assert outcome_of(run, base, ["t.py::known"]) == (outcome, killed)


@pytest.mark.parametrize(
    ("base", "reason"),
    [
        (SuiteRun(tests=3), None),
        (SuiteRun(tests=3, failed={"t.py::known"}), None),
        (SuiteRun(status="no test ran"), "its suites did not run: no test ran"),
        (SuiteRun(status="timeout"), "its suites did not run: timeout"),
        (SuiteRun(uncollected={"u.py"}), "1 failed before any mutant: u.py"),
        (
            SuiteRun(failed={"t.py::known", "t.py::a", "t.py::b", "t.py::c", "t.py::d"}),
            "4 failed before any mutant: t.py::a, t.py::b, t.py::c, ...",
        ),
    ],
)
def test_a_commit_is_set_aside_when_its_tests_do_not_all_pass_before_any_mutant(
    base: SuiteRun, reason: str | None
) -> None:
    assert set_aside(base, ["t.py::known"]) == reason


def _mutant(**fields: object) -> Mutant:
    base = {"path": "shop/a.py", "qualname": "f", "kind": "changed", "docstring_only": False}
    return Mutant(**{**base, "lines": (10, 20), "old_lines": (30, 40), **fields})


def test_a_mutant_takes_the_findings_on_its_lines_before_or_after_the_change() -> None:
    def finding(name: str, path: str, new: tuple | None, old: tuple | None) -> dict:
        spans = {"new_lines": new, "old_lines": old}
        evidence = {
            key: {"start": span[0], "end": span[1]} if span else None for key, span in spans.items()
        }
        return {"id": name, "category": "c", "evidence": [{"path": path, **evidence}]}

    def obligation(name: str, findings: list[str], tests: list[str]) -> dict:
        candidates = [{"path": path, "symbol": "test"} for path in tests]
        return {
            "id": name,
            "behavior_change_ids": findings,
            "candidate_existing_tests": candidates,
        }

    analysis = {
        "behavior_changes": [
            finding("bc-1", "shop/a.py", (20, 25), None),
            finding("bc-2", "shop/a.py", None, (25, 30)),
            # Its old lines are the mutant's new ones, so it is another function's.
            finding("bc-3", "shop/a.py", (21, 22), (10, 20)),
            finding("bc-4", "shop/b.py", (10, 20), (30, 40)),
        ],
        "test_obligations": [
            obligation("to-1", ["bc-2", "bc-4"], ["tests/b.py", "tests/a.py"]),
            obligation("to-2", ["bc-1"], ["tests/a.py"]),
            obligation("to-3", ["bc-3", "bc-4"], ["tests/c.py"]),
        ],
    }
    mutant = _mutant()
    add_analysis(mutant, analysis)
    assert [item["id"] for item in mutant.findings] == ["bc-1", "bc-2"]
    assert mutant.obligations == ["to-1", "to-2"]
    assert mutant.candidate_files == ["tests/a.py", "tests/b.py"]
    # A commit with no analysis leaves its mutants as they are.
    bare = _mutant()
    add_analysis(bare, {})
    assert (bare.findings, bare.obligations, bare.candidate_files) == ([], [], [])


def _record(commit: str, *mutants: dict, **fields: object) -> dict:
    base = {
        "tests": 3,
        "failed": [],
        "skipped": {},
        "deselected": 0,
        "test_files_not_run": [],
    }
    record = {
        "repository": "shop",
        "commit": commit * 40,
        "set_aside": None,
        "known_failures": [],
        "unbuilt": [],
        "analysis_error": None,
        "base": base,
        "mutants": list(mutants),
    }
    return {**record, **fields}


def test_a_summary_says_what_no_test_caught_and_what_did_not_run(tmp_path: Path) -> None:
    def mutant(outcome: str, **fields: object) -> dict:
        base = {
            "path": "shop/a.py",
            "qualname": "f",
            "kind": "changed",
            "docstring_only": False,
            "lines": [7, 9],
            "outcome": outcome,
            "killed_in": [],
            "obligations": [],
            "candidate_files": [],
        }
        return {**base, **fields}

    caught = {"killed_in": ["tests/a.py", "tests/b.py"]}
    first = _record(
        "a",
        mutant("killed", **caught, candidate_files=["tests/b.py"]),
        mutant("killed", **caught, candidate_files=["tests/c.py"]),
        mutant("killed", **caught),
        mutant("survived", obligations=["to-1", "to-2"]),
        mutant("survived", qualname="A.g"),
        mutant("survived", docstring_only=True),
        mutant("not loaded", path="shop/b.py"),
        mutant("timeout", kind="added"),
        mutant("broken", kind="added"),
        base={
            "tests": 3,
            "failed": ["tests/a.py::known"],
            "skipped": {"tests/a.py::s": "no printer", "tests/a.py::t": "no printer"},
            "deselected": 7,
            "test_files_not_run": ["tools/test_x.py"],
        },
        known_failures=["tests/a.py::known", "tests/a.py::passes"],
        unbuilt=["shop/a.py::odd"],
    )
    second = _record("b", set_aside="2 failed before any mutant: t, u", base=None)
    third = _record("c", analysis_error="timed out", base=None)
    out = tmp_path / "shop.jsonl"
    # A commit measured again after it was set aside counts as its last record says.
    rows = [_record("a", set_aside="1 failed before any mutant: t"), first, second, third]
    out.write_text("\n".join(json.dumps(row) for row in rows) + "\n\n", encoding="utf-8")
    assert [record["commit"][0] for record in read_records([out])] == ["a", "b", "c"]
    assert summarize([out]).splitlines() == [
        "shop: 3 commits, 1 set aside",
        "  code changed: 6, 3 caught by a test, 2 by none, 1 in a file no test loads, 0 timed "
        "out, 0 broke the test run",
        "  docstrings alone changed: 1, 0 caught by a test, 1 by none, 0 in a file no test "
        "loads, 0 timed out, 0 broke the test run",
        "  functions added: 2, 0 caught by a test, 0 by none, 0 in a file no test loads, 1 timed "
        "out, 1 broke the test run",
        "  an obligation asks about 1 of the 2 code changes no test caught",
        "  candidate tests name a file that caught the mutant for 1 of the 2 that have any, of 3 "
        "caught",
        "    aaaaaaaaaaaa shop/a.py::f, line 7: no test caught it, 2 obligations",
        "    aaaaaaaaaaaa shop/a.py::A.g, line 7: no test caught it, 0 obligations",
        "    bbbbbbbbbbbb set aside: 2 failed before any mutant: t, u",
        "  skipped tests: 2: no printer",
        "  deselected tests: up to 7 a run",
        "  test files no suite ran: tools/test_x.py",
        "  files no test loads, unless another copy: shop/b.py",
        "  known failures left out: tests/a.py::known",
        "  functions with no mutant built: shop/a.py::odd",
        "  cccccccccccc has no analysis: timed out",
    ]
