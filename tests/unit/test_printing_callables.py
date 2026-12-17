"""An added callable whose outcomes tell nothing apart is tested by what it prints.

In the Action's field test on claim-ledger, the new commands `misplaced` and `earlier` each printed
a report and returned `0`, the exit status, and each obligation asked to assert that it "returns
`0`". Their helpers `_calibrate`, `_by_configuration`, and `_set_against` only printed, and the
obligation of each asked what its caller "returns, raises, or leaves", or was the caller's own.
"""

from __future__ import annotations

import ast

import pytest

from semantic_diff_weaver.ast_diff import analyze_ast, limits, module_references
from semantic_diff_weaver.ast_diff.extract import callable_exits, extract_symbols
from semantic_diff_weaver.call_graph import CallGraph
from semantic_diff_weaver.config import WeaverConfig
from semantic_diff_weaver.evidence_scenarios import (
    Change,
    _Outcome,
    _printed,
    _printed_text,
    changes_by_evidence,
    contexts_of,
    says_little,
)
from semantic_diff_weaver.models import (
    BehaviorChange,
    Origin,
    Presentation,
    RiskLabel,
    ScoreExplanation,
)
from semantic_diff_weaver.obligations import generate_obligations
from semantic_diff_weaver.semantic_candidates import build_candidates
from semantic_diff_weaver.source import SourceHunk, SourceRevisionPair
from semantic_diff_weaver.source_layout import package_of, source_roots

WIDE_HUNK = SourceHunk(id="hunk-001", old_start=1, old_count=400, new_start=1, new_count=400)
# The module the functions are added to: its own top-level code, a docstring, runs nothing.
BASE = '"""Tools."""\n'


def _printed_by(source: str):
    function = ast.parse(source).body[0]
    assert isinstance(function, ast.FunctionDef)
    found = callable_exits(function)
    return found.printed, found.printed_total


def test_what_a_function_prints_is_recorded_with_the_conditions_on_its_path() -> None:
    source = (
        "def report(rows, verbose):\n"
        "    print('rows:', len(rows))\n"
        "    for row in rows:\n"
        "        sys.stdout.write(row)\n"
        "    if verbose:\n"
        "        print()\n"
        "        sys.stderr.write('done')\n"
        "    print(*rows, sep=', ')\n"
        "    stream.write('a file, not the terminal')\n"
        "    sys.stdout.flush()\n"
        "    sys.stdout.write(row, 'two arguments')\n"
        "    def inner():\n"
        "        print('code of its own')\n"
        "    return 0\n"
    )
    assert _printed_by(source) == (
        (
            ("'rows:', len(rows)", ()),
            ("row", (("for", "rows"),)),
            ("", (("if", "verbose"),)),
            ("'done'", (("if", "verbose"),)),
            ("*rows", ()),
        ),
        5,
    )


def test_a_function_that_assigns_nothing_records_what_it_prints_too() -> None:
    assert _printed_by("def hello(name):\n    print('hello', name)\n") == (
        (("'hello', name", ()),),
        1,
    )


def test_a_generator_records_nothing_it_prints() -> None:
    assert _printed_by("def rows():\n    print('start')\n    yield 1\n") == ((), 0)


def test_at_most_a_bounded_number_of_prints_is_kept_and_all_are_counted() -> None:
    count = limits.MAX_FUNCTION_PRINTS + 2
    body = "".join(f"    print({index})\n" for index in range(count))
    printed, total = _printed_by(f"def many():\n{body}")
    assert len(printed) == limits.MAX_FUNCTION_PRINTS
    assert total == count


def test_a_function_s_snapshot_keeps_what_it_prints_and_a_class_has_none() -> None:
    symbols = {
        item.qualified_name: item
        for item in extract_symbols("class Box:\n    pass\n\n\ndef show(x):\n    print(x)\n")
    }
    assert symbols["show"].printed == (("x", ()),)
    assert symbols["show"].printed_total == 1
    assert symbols["Box"].printed == ()


def _added_delta(added: str):
    (delta,) = [
        delta
        for delta in analyze_ast(
            [
                SourceRevisionPair(
                    path="m.py",
                    old_path="m.py",
                    new_path="m.py",
                    hunks=(WIDE_HUNK,),
                    old_text=BASE,
                    new_text=BASE + added,
                )
            ]
        ).deltas
        if delta.kind == "symbol_added"
    ]
    return delta


def test_an_added_callable_s_delta_says_what_it_prints_only_when_it_prints() -> None:
    delta = _added_delta("def show(x):\n    if x:\n        print(x)\n")
    assert delta.metadata["printed"] == [["x", [["if", "x"]]]]
    assert delta.metadata["printed_total"] == 1
    assert "printed" not in _added_delta("def quiet(x):\n    return x\n").metadata


def test_a_print_out_of_shape_is_dropped() -> None:
    assert _printed("not a list") == ()
    assert _printed(
        [["x", [["if", "y"]]], ["short"], [1, []], ["z", [["if"]]], ["w", "no path"], "junk"]
    ) == (("x", (("if", "y"),)),)


@pytest.mark.parametrize(
    ("outcomes", "little"),
    [
        ([], True),
        ([_Outcome("return", "0", ())], True),
        ([_Outcome("return", "-1", ())], True),
        ([_Outcome("return", "'done'", ())], True),
        ([_Outcome("return", "False", ())], True),
        ([_Outcome("return", "len(rows)", ())], False),
        ([_Outcome("raise", "SystemExit(0)", ())], False),
        ([_Outcome("return", "1", ((("if", "x"),),)), _Outcome("return", "0", ())], False),
    ],
)
def test_outcomes_say_little_when_none_or_one_constant_returned(
    outcomes: list[_Outcome], little: bool
) -> None:
    assert says_little(outcomes) is little


def _graph(sources: dict[str, str]) -> CallGraph:
    roots = source_roots(sources)
    modules = {
        path: module_references(source, package_of(path, roots)) for path, source in sources.items()
    }
    return CallGraph(modules, incomplete=False, roots=roots)


def _obligations(added: str) -> list[tuple[str, str, str, str]]:
    """The obligations of a change that adds `added` to `m.py`, each as its title, given, when,
    and then."""
    new = BASE + added
    deltas = analyze_ast(
        [
            SourceRevisionPair(
                path="m.py",
                old_path="m.py",
                new_path="m.py",
                hunks=(WIDE_HUNK,),
                old_text=BASE,
                new_text=new,
            )
        ]
    ).deltas
    behaviors = [
        BehaviorChange(
            id=f"bc-{index:03d}",
            category=candidate.category,
            summary=candidate.summary,
            observable_impact=candidate.observable_impact,
            risk=RiskLabel.MEDIUM,
            risk_score=50,
            confidence=0.8,
            evidence=list(candidate.evidence),
            assumptions=list(candidate.assumptions),
            presentation=Presentation.FINDING,
            origin=Origin.DETERMINISTIC,
            score_explanation=ScoreExplanation(
                behavioral_impact=50,
                critical_path_weight=0,
                test_gap_weight=90,
                change_surface_weight=10,
            ),
        )
        for index, candidate in enumerate(build_candidates(deltas), start=1)
    ]
    changes = changes_by_evidence(deltas)
    obligations, _ = generate_obligations(
        behaviors,
        {},
        False,
        WeaverConfig().rules,
        changes=changes,
        contexts=contexts_of(behaviors, changes, _graph({"m.py": new})),
    )
    return [(item.title, item.given, item.when, item.then) for item in obligations]


def test_a_command_that_returns_its_exit_status_is_asserted_by_what_it_prints() -> None:
    command = (
        "def report(rows, verbose):\n"
        "    print('rows:', len(rows))\n"
        "    if verbose:\n"
        "        for row in rows:\n"
        "            print(row)\n"
        "    return 0\n"
    )
    assert _obligations(command) == [
        (
            "Assert what the new `report` prints",
            "`report` is new: `(rows, verbose)`; it prints `'rows:', len(rows)` and `row` when "
            "`verbose`, and returns `0`",
            "`report` is called once for each path to what it prints",
            "What it prints is asserted line by line, not only what it returns",
        )
    ]


def test_a_callable_that_only_prints_is_asserted_by_what_it_prints() -> None:
    assert _obligations("def hello(name):\n    print('hello', name)\n") == [
        (
            "Assert what the new `hello` prints",
            "`hello` is new: `(name)`; it prints `'hello', name`",
            "`hello` is called, and what it prints is captured",
            "What it prints is asserted line by line",
        )
    ]


def test_a_private_helper_that_prints_keeps_an_obligation_through_its_caller() -> None:
    added = (
        "def _footer(total):\n    print('total:', total)\n\n\n"
        "def report(rows):\n    _footer(len(rows))\n    return len(rows)\n"
    )
    obligations = _obligations(added)
    assert (
        "Exercise the new `_footer` through `report`",
        "`_footer` is new: `(total)`, and `report` calls it; it prints `'total:', total`",
        "`report` runs with input that reaches `_footer`",
        "What `_footer` prints, through `report`, is asserted line by line",
    ) in obligations
    # Its caller's outcome tells something apart, and stays what its obligation asserts.
    assert any(title == "Assert what the new `report` returns" for title, *_ in obligations)


def test_a_callable_that_prints_and_returns_more_than_a_constant_keeps_its_outcomes() -> None:
    added = (
        "def check(x):\n    if x < 0:\n        print('negative')\n        return 1\n    return 0\n"
    )
    ((title, _, _, _),) = _obligations(added)
    assert title == "Assert each outcome of the new `check`"


def test_what_it_prints_names_fewer_lines_where_all_would_not_fit() -> None:
    long = "f'" + "x" * 60 + "'"
    path = (("if", "verbose and " + "y" * 40), ("for", "rows"))
    change = Change(kind="symbol_added", printed=((long, path),) * 5, printed_total=7)
    outcomes = [_Outcome("return", "0", ())]
    every = _printed_text(change, outcomes, 10_000)
    assert every.startswith("it prints `f'xxx")
    assert every.endswith(", and 2 more, and returns `0`")
    fewer = _printed_text(change, outcomes, 200)
    assert fewer == f"it prints `{long}` on a path through 2 conditions and 6 more, and returns `0`"
    # Where even one line is too long, the shortest form is what the obligation cuts.
    assert _printed_text(change, [], 10) == _printed_text(change, [], 0)
