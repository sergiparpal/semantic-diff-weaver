"""An obligation names the input that tells a change's code from a plausible slip.

In the Action's field test, the change's own tests covered what each obligation asked, and what
they missed was such an input: a turn of 0 seconds that `if t['seconds']` dropped; a commit with no
`turn_number`, which `not isinstance(e.record.get('turn_number'), int)` let through; two sessions
with one turn number, which `(row.get('session'), row.get('turn_number'))` tells apart; a meal
registered as midnight passed between two reads of `date.today()`; the labels a new `LABELS`
tuple holds, each a case its readers handle; a plugin listing that mixes other plugins, scopes,
and projects, each entry failing one condition of the filter that picks the installed one; a turn
whose claims carried a malformed route and then two valid ones, of which the first is kept; and a
`KeyError`, which `type(exc) in (ValueError, LookupError)` logs as an error where an exact
`LookupError` is a warning; and the limits of `ago`, 60 seconds, 2 hours, and 48 hours, each at
and just below.
"""

from __future__ import annotations

import ast
import builtins
import types
from dataclasses import replace

import pytest

from semantic_diff_weaver.ast_diff import analyze_ast, limits, module_references
from semantic_diff_weaver.ast_diff.analyze import changed_inputs
from semantic_diff_weaver.ast_diff.compare import _gained_items
from semantic_diff_weaver.ast_diff.extract import (
    FIXED_TYPES,
    exact_type_parts,
    extract_symbols,
    input_hints,
    key_makers,
    listed_items,
    threshold_parts,
)
from semantic_diff_weaver.call_graph import CallGraph, package_of, source_roots
from semantic_diff_weaver.config import WeaverConfig
from semantic_diff_weaver.evidence_scenarios import (
    Change,
    _gained,
    _gained_phrases,
    _including,
    _input_phrases,
    _inputs,
    _with_inputs,
    base_when,
    changes_by_evidence,
    contexts_of,
)
from semantic_diff_weaver.models import (
    MAX_OBLIGATION_TEXT_CHARS,
    BehaviorCategory,
    BehaviorChange,
    Evidence,
    ObligationType,
    Origin,
    Presentation,
    RiskLabel,
    ScoreExplanation,
)
from semantic_diff_weaver.obligations import generate_obligations
from semantic_diff_weaver.semantic_candidates import build_candidates
from semantic_diff_weaver.source import SourceHunk, SourceRevisionPair
from semantic_diff_weaver.taxonomy import Scenario

WIDE_HUNK = SourceHunk(id="hunk-001", old_start=1, old_count=400, new_start=1, new_count=400)


def _function(source: str) -> ast.FunctionDef:
    node = ast.parse(source).body[0]
    assert isinstance(node, ast.FunctionDef)
    return node


def _hints(source: str, makers: frozenset[str] = frozenset()) -> list[tuple[str, str]]:
    return [(kind, text) for kind, text, _, _ in input_hints(_function(source), makers)]


def test_a_record_field_whose_truth_or_absence_decides_a_test_is_a_hint() -> None:
    source = (
        "def summarize(turns, rows, entries):\n"
        "    timed = [t for t in turns if t['seconds']]\n"
        "    if rows and not rows[0].get('closed'):\n"
        "        pass\n"
        "    while entries['more']:\n"
        "        pass\n"
        "    shown = 'yes' if entries.get('shown') else 'no'\n"
        "    if entries.get('id') is None:\n"
        "        pass\n"
        "    if not isinstance(entries.get('n'), int) or entries['n'] <= 3:\n"
        "        pass\n"
        "    if self.debug or plain or plain is None or name.strip():\n"
        "        pass\n"
        "    def inner(row):\n"
        "        return row['nested'] if row['nested'] else 0\n"
        "    return timed\n"
    )
    assert _hints(source) == [
        ("falsy", "t['seconds']"),
        ("falsy", "entries['more']"),
        ("falsy", "entries.get('shown')"),
        ("none", "entries.get('id')"),
        ("type", "entries.get('n')"),
        # A field compared with a number is a threshold, which the other hints come before.
        ("threshold", "entries['n'] <= 3"),
    ]


def test_a_field_of_a_subscripted_record_is_no_record_field() -> None:
    # `rows[0].get('closed')` reads a field of an item, not of a record a name holds.
    assert _hints("def f(rows):\n    if rows[0].get('closed'):\n        pass\n") == []


def test_two_reads_of_the_calendar_clock_are_hints() -> None:
    source = (
        "def register(given):\n"
        "    cooked_on = date.today() if given is None else given\n"
        "    backdated = cooked_on != dt.date.today()\n"
        "    started = datetime.now(UTC)\n"
        "    timer = time.monotonic()\n"
        "    return backdated\n"
    )
    assert _hints(source) == [
        ("clock", "date.today()"),
        ("clock", "dt.date.today()"),
        ("clock", "datetime.now()"),
    ]


ROW = "row['a']\nrow['b']"


@pytest.mark.parametrize(
    ("source", "makers"),
    [
        pytest.param(
            "def f(groups, row):\n    groups[(row['a'], row['b'])].append(row)\n", (), id="index"
        ),
        pytest.param(
            "def f(groups, row):\n    groups[row['a'], row['b']].append(row)\n", (), id="bare-index"
        ),
        pytest.param(
            "def f(rows):\n    return len({(row['a'], row['b']) for row in rows})\n",
            (),
            id="set-element",
        ),
        pytest.param(
            "def f(rows):\n    return {(row['a'], row['b']): row for row in rows}\n",
            (),
            id="dict-key",
        ),
        pytest.param(
            "def f(row, seen):\n    return (row['a'], row['b']) in seen\n", (), id="membership"
        ),
        pytest.param(
            "def f(row, done):\n    key = (row['a'], row['b'])\n    done[key] = True\n",
            (),
            id="named-index",
        ),
        pytest.param(
            "def f(row, done):\n    key = (row['a'], row['b'])\n    return key in done\n",
            (),
            id="named-membership",
        ),
        pytest.param("def f(row):\n    return {(row['a'], row['b'])}\n", (), id="set-display"),
        pytest.param(
            "def f(row):\n    return (row['a'], row['b'])\n", ("f",), id="returned-to-key"
        ),
    ],
)
def test_a_tuple_of_one_record_s_fields_that_keys_something_is_a_hint(
    source: str, makers: tuple[str, ...]
) -> None:
    assert ("key", ROW) in _hints(source, frozenset(makers))


@pytest.mark.parametrize(
    "source",
    [
        pytest.param("def f(row):\n    return (row['a'], row['b'])\n", id="returned-only"),
        pytest.param("def f(a, b, d):\n    d[(a['x'], b['y'])] = 1\n", id="two-records"),
        pytest.param("def f(row, d):\n    d[(row['a'], 1)] = 1\n", id="one-field"),
    ],
)
def test_a_tuple_that_keys_nothing_or_holds_one_field_of_a_record_is_no_hint(source: str) -> None:
    assert [kind for kind, _ in _hints(source)] == []


def test_at_most_a_bounded_number_of_hints_is_kept_in_line_order() -> None:
    body = "".join(f"    if row['f{index}']:\n        pass\n" for index in range(20))
    hints = input_hints(_function(f"def f(row):\n{body}"))
    assert len(hints) == limits.MAX_INPUT_HINTS
    assert [line for _, _, line, _ in hints] == sorted(line for _, _, line, _ in hints)


def test_the_functions_a_file_keys_something_by() -> None:
    tree = ast.parse(
        "s = {turn_of(r) for r in rows}\n"
        "d = {key(r): r for r in rows}\n"
        "g[group.of(r)] = 1\n"
        "sorted(rows, key=rank)\n"
        "sorted(rows, key=self.order)\n"
        "sorted(rows, key=lambda r: r)\n"
        "t = {makers[0](r) for r in rows}\n"
        "plain(r)\n"
    )
    assert key_makers(tree) == {"turn_of", "key", "of", "rank", "order"}


def test_the_items_of_a_value_that_lists_cases() -> None:
    def items(source: str) -> tuple[str, ...]:
        return listed_items(ast.parse(source, mode="eval").body)

    assert items("('ok', 'plan')") == ("'ok'", "'plan'")
    assert items("{'a': 1, **more}") == ("'a'",)
    assert items("frozenset({'x'})") == ("'x'",)
    assert items("compute()") == ()
    assert listed_items(None) == ()
    many = "(" + ", ".join(str(index) for index in range(limits.MAX_LISTED_ITEMS + 5)) + ")"
    assert len(items(many)) == limits.MAX_LISTED_ITEMS


def _module(source: str):
    return next(item for item in extract_symbols(source) if item.qualified_name == "<module>")


def test_a_listing_variable_s_gained_items_and_whether_it_is_new() -> None:
    old = _module("LABELS = ('ok', 'plan')\nNAME = 'x'\nKEEP = ('a',)\n")
    new = _module(
        "LABELS = ('ok', 'plan', 'desc')\nNAME = 'x'\nKEEP = ('a',)\n"
        "FLAGGED = {'fallback'}\n__slots__ = ('_cache',)\n"
    )
    assert _gained_items(old, new) == [
        ["LABELS", ["'desc'"], 1, True],
        ["FLAGGED", ["'fallback'"], 1, False],
    ]
    assert _gained_items(old, replace(new, items=())) == []
    assert _gained_items(replace(old, items=()), new) == []


def test_what_a_symbol_s_changed_lines_read_once_and_the_clock_once_read_twice() -> None:
    source = (
        "def f(t, row):\n"
        "    if t['seconds']:\n"
        "        pass\n"
        "    if t['seconds']:\n"
        "        pass\n"
        "    a = date.today()\n"
        "    b = date.today()\n"
        "    if row['other']:\n"
        "        pass\n"
    )
    (symbol,) = [item for item in extract_symbols(source) if item.qualified_name == "f"]
    assert changed_inputs(symbol, {2, 4, 7}) == [
        ["falsy", "t['seconds']"],
        ["clock", "date.today()", 2],
    ]
    # One read changed, but only one read: no clock.
    one = next(
        item
        for item in extract_symbols("def g():\n    return date.today()\n")
        if item.qualified_name == "g"
    )
    assert changed_inputs(one, {2}) == []
    assert changed_inputs(symbol, set()) == []


def test_inputs_and_gained_items_out_of_shape_are_dropped() -> None:
    assert _inputs("junk") == ()
    assert _inputs(
        [
            ["falsy", "t['x']"],
            ["clock", "date.today()", 2],
            ["clock", "date.today()", True],
            ["clock", "date.today()", -1],
            ["unknown", "x"],
            ["falsy", ""],
            ["falsy"],
            "junk",
        ]
    ) == (("falsy", "t['x']", 0), ("clock", "date.today()", 2))
    assert _inputs([["filter", "a\nb"]]) == (("filter", "a\nb", 0),)
    assert _inputs([["first", "a"]]) == (("first", "a", 0),)
    assert _inputs([["exact", "type(x) is int"]]) == (("exact", "type(x) is int", 0),)
    assert _gained("junk") == ()
    assert _gained(
        [
            ["LABELS", ["'a'"], 3, True],
            ["EMPTY", [], 0, True],
            ["BAD", [1], 1, True],
            ["FLAG", ["'b'"], 1, "yes"],
            ["SHORT"],
        ]
    ) == (("LABELS", ("'a'",), 3, True),)


@pytest.mark.parametrize(
    ("inputs", "phrases"),
    [
        (
            [("clock", "date.today()", 2)],
            ["a call during which the date changes between its 2 reads of `date.today()`"],
        ),
        (
            [("falsy", "t['a']", 0), ("falsy", "t['b']", 0), ("falsy", "t['c']", 0)],
            ["a case where `t['a']`, `t['b']`, or 1 more is `0` or empty"],
        ),
        ([("none", "x.get('k')", 0)], ["a case where `x.get('k')` is missing or `None`"]),
        ([("none", "x['k']", 0)], ["a case where `x['k']` is `None`"]),
        ([("type", "x.get('n')", 0)], ["a case where `x.get('n')` is missing or of another type"]),
        (
            [("key", "row['a']\nrow['b']", 0)],
            ["two items that differ only in `row['a']`, and two that differ only in `row['b']`"],
        ),
        (
            [("key", "r['a']\nr['b']\nr['c']", 0)],
            ["two items that differ only in one of `r['a']`, `r['b']`, and `r['c']`"],
        ),
        (
            [("filter", "e.id == x\nnot e.active", 0)],
            ["an item that fails only `e.id == x`, and one that fails only `not e.active`"],
        ),
        (
            [("filter", "a\nb\nc", 0), ("filter", "d\ne", 0)],
            ["for each of `a`, `b`, and `c`, an item that fails only that condition"],
        ),
        (
            [("filter", "a\nb", 0), ("falsy", "t['x']", 0)],
            [
                "a case where `t['x']` is `0` or empty",
                "an item that fails only `a`, and one that fails only `b`",
            ],
        ),
        (
            [("first", "e.id == x", 0)],
            ["an item that fails `e.id == x` before two that pass it, the first of which must win"],
        ),
        (
            [("first", "a\nb", 0)],
            [
                "an item that fails one of `a` and `b` before two that pass both, the first of "
                "which must win"
            ],
        ),
        (
            [("first", "a\nb\nc", 0)],
            [
                "an item that fails one of `a`, `b`, and `c` before two that pass them all, the "
                "first of which must win"
            ],
        ),
        (
            [("filter", "a\nb", 0), ("first", "a\nb", 0)],
            [
                "an item that fails only `a`, and one that fails only `b`, before two that pass "
                "both, the first of which must win"
            ],
        ),
        (
            [("first", "a\nb\nc", 0), ("filter", "a\nb\nc", 0)],
            [
                "for each of `a`, `b`, and `c`, an item that fails only that condition, before "
                "two that pass them all, the first of which must win"
            ],
        ),
        (
            [("filter", "a\nb", 0), ("first", "c", 0), ("none", "x['k']", 0)],
            [
                "a case where `x['k']` is `None`",
                "an item that fails only `a`, and one that fails only `b`",
                "an item that fails `c` before two that pass it, the first of which must win",
            ],
        ),
        (
            [("exact", "type(exc) in (ValueError, LookupError)", 0)],
            ["a case where `exc` is an instance of a subclass of `ValueError` or `LookupError`"],
        ),
        (
            [("exact", "type(x) in {list, tuple, set}", 0)],
            ["a case where `x` is an instance of a subclass of `list`, `tuple`, or 1 more"],
        ),
        (
            [("exact", "type(j) not in _ATOMIC_TYPES", 0)],
            ["a case where `j` is an instance of a subclass of a type in `_ATOMIC_TYPES`"],
        ),
        (
            # Redaction left no type to read in the first test, so the next one is named.
            [("exact", "type(x) is [REDACTED]", 0), ("exact", "type(y) is int", 0)],
            ["a case where `y` is an instance of a subclass of `int`"],
        ),
        (
            [("exact", "type(y) is int", 0), ("first", "c", 0), ("none", "x['k']", 0)],
            [
                "a case where `x['k']` is `None`",
                "an item that fails `c` before two that pass it, the first of which must win",
                "a case where `y` is an instance of a subclass of `int`",
            ],
        ),
    ],
)
def test_each_input_reads_as_what_a_test_passes(
    inputs: list[tuple[str, str, int]], phrases: list[str]
) -> None:
    assert _input_phrases(inputs) == phrases


def test_inputs_fill_what_the_obligation_s_text_allows() -> None:
    assert _including("`f` runs", ["a", "b", "c"]) == "`f` runs, including a; b; and c"
    # Both do not fit, so the first alone is named.
    long = "x" * (MAX_OBLIGATION_TEXT_CHARS - 25)
    assert _including("`f` runs", [long, "b"]) == f"`f` runs, including {long}"
    assert _including("`f` runs", ["y" * MAX_OBLIGATION_TEXT_CHARS]) == "`f` runs"
    assert base_when("`f` runs, including a; and b") == "`f` runs"


SCENARIO = Scenario(ObligationType.REGRESSION, "Exercise", "Given", "`f` runs", "Then")


def test_a_changed_symbol_s_finding_names_the_inputs_its_evidence_quotes() -> None:
    inputs = (("clock", "date.today()", 2), ("falsy", "t['seconds']", 0))
    added = Change(kind="symbol_added", inputs=inputs)
    ((scenario,),) = (_with_inputs((SCENARIO,), added),)
    assert "date.today()" in scenario.when and "t['seconds']" in scenario.when
    compared = Change(kind="comparison_change", added=("cooked_on != date.today()",), inputs=inputs)
    (scenario,) = _with_inputs((SCENARIO,), compared)
    assert scenario.when == (
        "`f` runs, including a call during which the date changes between its 2 reads of "
        "`date.today()`"
    )
    raised = Change(kind="raise_change", removed=("ValueError('date')",), inputs=inputs)
    assert _with_inputs((SCENARIO,), raised) == (SCENARIO,)
    assert _with_inputs((), added) == ()


def _graph(sources: dict[str, str]) -> CallGraph:
    roots = source_roots(sources)
    modules = {
        path: module_references(source, package_of(path, roots)) for path, source in sources.items()
    }
    return CallGraph(modules, incomplete=False, roots=roots)


def _obligations(old: str, new: str) -> list[tuple[str, str]]:
    """The obligations of a change to `m.py`, each as its title and when."""
    deltas = analyze_ast(
        [
            SourceRevisionPair(
                path="m.py",
                old_path="m.py",
                new_path="m.py",
                hunks=(WIDE_HUNK,),
                old_text=old,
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
    return [(item.title, item.when) for item in obligations]


BASE = '"""Tools."""\n'


def test_an_added_function_s_obligation_names_a_falsy_field_and_a_key() -> None:
    added = (
        "def _turn_of(row):\n    return (row.get('session'), row.get('turn_number'))\n\n\n"
        "def turns(rows):\n"
        "    timed = [row for row in rows if row['seconds']]\n"
        "    return len({_turn_of(row) for row in timed})\n"
    )
    whens = dict(_obligations(BASE, BASE + added))
    assert whens["Exercise the new `_turn_of` through `turns`"].endswith(
        "including two items that differ only in `row.get('session')`, and two that differ only "
        "in `row.get('turn_number')`"
    )
    assert whens["Assert what the new `turns` returns"].endswith(
        "including a case where `row['seconds']` is `0` or empty"
    )


def test_a_changed_comparison_that_reads_the_clock_twice_names_the_day_changing() -> None:
    old = (
        "def register(given):\n"
        "    cooked_on = given\n"
        "    backdated = cooked_on != date.today()\n"
        "    return backdated\n"
    )
    new = (
        "def register(given):\n"
        "    cooked_on = date.today() if given is None else given\n"
        "    backdated = cooked_on > date.today()\n"
        "    return backdated\n"
    )
    whens = [when for _, when in _obligations(old, new)]
    assert any(
        when.endswith(
            "including a call during which the date changes between its 2 reads of `date.today()`"
        )
        for when in whens
    )


def test_a_module_s_listing_constant_names_each_value_it_gained() -> None:
    old = (
        "LABELS = ('ok', 'plan')\nNAME = 'x'\n\n\ndef accept(label):\n    return label in LABELS\n"
    )
    new = (
        "LABELS = ('ok', 'plan', 'desc', 'fallback')\nNAME = 'x'\n\n\n"
        "def accept(label):\n    return label in LABELS\n"
    )
    # `accept` moved down a line, a refactor with an obligation of its own.
    whens = dict(_obligations(old, new))
    when = whens["Clarify and characterize what `accept` does with the changed `LABELS`"]
    assert when == (
        "`accept` is called with input the changed value decides, including each value `LABELS` "
        "gained, `'desc'` and `'fallback'`"
    )


def _condition_finding(identifier: str) -> BehaviorChange:
    return BehaviorChange(
        id=identifier,
        category=BehaviorCategory.UNKNOWN,
        summary="A condition changed.",
        observable_impact="Different paths may run.",
        risk=RiskLabel.MEDIUM,
        risk_score=50,
        confidence=0.8,
        evidence=[
            Evidence(
                id=f"ev-{identifier[3:]}",
                path="m.py",
                symbol="misplacement",
                kind="condition_change",
                new_lines={"start": 1, "end": 5},
            )
        ],
        presentation=Presentation.FINDING,
        origin=Origin.DETERMINISTIC,
        score_explanation=ScoreExplanation(
            behavioral_impact=50,
            critical_path_weight=0,
            test_gap_weight=90,
            change_surface_weight=10,
        ),
    )


def test_two_findings_on_one_test_keep_the_fuller_input() -> None:
    # A changed comparison and the condition that is that comparison write one test, and only
    # one's evidence came with the key it looks up.
    shown = Change(
        kind="condition_change",
        added=("(row.get('a'), row.get('b')) not in turns",),
        removed=("row['id'] in turns",),
    )
    changes = {
        "ev-001": shown,
        "ev-002": replace(shown, inputs=(("key", "row.get('a')\nrow.get('b')", 0),)),
    }
    obligations, _ = generate_obligations(
        [_condition_finding("bc-001"), _condition_finding("bc-002")],
        {},
        False,
        WeaverConfig().rules,
        changes=changes,
        contexts={},
    )
    (merged,) = obligations
    assert merged.behavior_change_ids == ["bc-001", "bc-002"]
    assert merged.when.endswith(
        "including two items that differ only in `row.get('a')`, and two that differ only in "
        "`row.get('b')`"
    )


def test_a_narrowed_module_finding_names_only_its_own_variables_gained_items() -> None:
    change = Change(
        kind="assignment_change",
        assigned_names=("LABELS",),
        gained_items=(("OTHER", ("'x'",), 1, True), ("LABELS", ("'desc'",), 3, False)),
    )
    assert _gained_phrases(change) == ["each value `LABELS` holds, `'desc'` and 2 more"]


def test_code_in_a_lambda_is_code_of_its_own() -> None:
    source = (
        "def f(rows, seen):\n"
        "    pick = lambda r: r['x'] if r['x'] else [s for s in r if s['y']]\n"
        "    test = lambda r: (r['a'], r['b']) in seen or date.today()\n"
        "    keep = lambda rs: [r for r in rs if r['open'] and r['mine']]\n"
        "    return pick, test, keep\n"
    )
    assert _hints(source) == []


def test_the_key_makers_are_found_only_for_a_function_that_returns_a_record_s_fields(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import semantic_diff_weaver.ast_diff.extract as extract

    walks: list[int] = []
    found = extract.key_makers
    monkeypatch.setattr(extract, "key_makers", lambda tree: walks.append(1) or found(tree))
    extract_symbols("def f(row):\n    return row['a']\n\n\ndef g(x):\n    return (x, 1)\n")
    assert walks == []
    symbols = extract_symbols(
        "def turn_of(row):\n    return (row['s'], row['t'])\n\n\n"
        "def other(row):\n    return (row['u'], row['v'])\n\n\n"
        "def count(rows):\n    return len({turn_of(r) for r in rows})\n"
    )
    # One walk of the file serves every function in it.
    assert walks == [1]
    inputs = {item.qualified_name: item.inputs for item in symbols}
    assert inputs["turn_of"] == (("key", "row['s']\nrow['t']", 2, 2),)
    assert inputs["other"] == ()


def test_a_comprehension_s_plain_key_and_another_now_are_no_hints() -> None:
    source = (
        "def f(self, rows):\n"
        "    by_id = {row['id']: row for row in rows}\n"
        "    pairs = lambda r: {(r['a'], r['b'])}\n"
        "    stamp = self.clock.now()\n"
        "    return by_id, pairs, stamp, self.now()\n"
    )
    assert _hints(source) == []


def _any_function(source: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    node = ast.parse(source).body[0]
    assert isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    return node


FILTER = "e.id == wanted\nnot e.active"


@pytest.mark.parametrize(
    "source",
    [
        pytest.param(
            "def f(events, wanted):\n"
            "    return [e for e in events if e.id == wanted and not e.active]\n",
            id="comprehension-and",
        ),
        pytest.param(
            "def f(events, wanted):\n"
            "    return [e for e in events if e.id == wanted if not e.active]\n",
            id="comprehension-ifs",
        ),
        pytest.param(
            "def f(events, wanted):\n"
            "    for e in events:\n"
            "        if e.id == wanted and not e.active:\n"
            "            return e\n",
            id="loop-return",
        ),
        pytest.param(
            "def f(events, wanted, kept):\n"
            "    for e in events:\n"
            "        if e.id == wanted and not e.active:\n"
            "            kept.append(e)\n",
            id="loop-append",
        ),
        pytest.param(
            "def f(events, wanted, kept):\n"
            "    for e in events:\n"
            "        if e.id == wanted and not e.active:\n"
            "            kept.add(e)\n",
            id="loop-add",
        ),
        pytest.param(
            "def f(events, wanted):\n"
            "    for e in events:\n"
            "        if e.id == wanted and not e.active:\n"
            "            continue\n"
            "        show(e)\n",
            id="loop-continue",
        ),
        pytest.param(
            "def f(events, wanted):\n"
            "    for e in events:\n"
            "        if e.id == wanted and not e.active:\n"
            "            yield e\n",
            id="loop-yield",
        ),
        pytest.param(
            "async def f(events, wanted):\n"
            "    async for e in events:\n"
            "        if e.id == wanted and not e.active:\n"
            "            return e\n",
            id="async-loop",
        ),
    ],
)
def test_a_compound_filter_s_conditions_are_a_hint(source: str) -> None:
    hints = input_hints(_any_function(source))
    # A loop that returns the first item passing the filter is also a selection, a hint of its own.
    assert [(kind, text) for kind, text, _, _ in hints if kind != "first"] == [("filter", FILTER)]


def test_an_and_inside_a_filter_s_condition_gives_its_own_conditions() -> None:
    source = "def f(rows):\n    return [r for r in rows if r.a and (r.b and r.c) if r.d or r.e]\n"
    assert _hints(source) == [("filter", "r.a\nr.b\nr.c\nr.d or r.e")]


@pytest.mark.parametrize(
    "source",
    [
        pytest.param("def f(rows):\n    return [r for r in rows if r.open]\n", id="one-part"),
        pytest.param(
            "def f(rows):\n    return [r for r in rows if r.open or r.mine]\n", id="an-or"
        ),
        pytest.param(
            "def f(row):\n    if row.open and row.mine:\n        return row\n",
            id="outside-a-loop",
        ),
        pytest.param(
            "def f(rows):\n"
            "    for r in rows:\n"
            "        if r.open and r.mine:\n"
            "            show(r)\n",
            id="keeps-nothing",
        ),
        pytest.param(
            "def f(rows):\n"
            "    for r in rows:\n"
            "        if r.ready:\n"
            "            if r.open and r.mine:\n"
            "                return r\n",
            id="not-directly-in-the-loop",
        ),
        pytest.param(
            "def f(rows):\n"
            "    while rows:\n"
            "        r = rows.pop()\n"
            "        if r.open and r.mine:\n"
            "            return r\n",
            id="a-while-loop",
        ),
        pytest.param(
            "def f(rows):\n"
            "    def inner():\n"
            "        return [r for r in rows if r.open and r.mine]\n"
            "    return inner\n",
            id="a-nested-function",
        ),
    ],
)
def test_a_condition_of_one_part_or_one_that_filters_no_items_is_no_filter(source: str) -> None:
    # The `if` inside an `if` of the loop still selects the first item passing it.
    assert [hint for hint in _hints(source) if hint[0] != "first"] == []


def test_a_hint_spans_its_lines_and_counts_when_any_of_them_changed() -> None:
    source = (
        "def pick(entries):\n"
        "    for entry in entries:\n"
        "        if (isinstance(entry, dict)\n"
        "                and entry.get('scope') == 'local'):\n"
        "            return entry\n"
        "    return {(entry['a'],\n"
        "             entry['b']) for entry in entries}\n"
    )
    (symbol,) = [item for item in extract_symbols(source) if item.qualified_name == "pick"]
    conditions = "isinstance(entry, dict)\nentry.get('scope') == 'local'"
    key = "entry['a']\nentry['b']"
    # The loop returns the first entry passing the filter, a selection that spans what it returns.
    assert symbol.inputs == (
        ("first", conditions, 3, 5),
        ("filter", conditions, 3, 4),
        ("key", key, 6, 7),
    )
    # A condition added to the filter on a line of its own, and a key's second line.
    assert changed_inputs(symbol, {4, 7}) == [
        ["first", conditions],
        ["filter", conditions],
        ["key", key],
    ]
    # What the selection returns changed, not which entries pass.
    assert changed_inputs(symbol, {5}) == [["first", conditions]]
    assert changed_inputs(symbol, {2}) == []


def test_a_condition_added_on_a_line_of_its_own_carries_the_filter_on_the_delta() -> None:
    old = (
        "def open_rows(rows, owner):\n"
        "    kept = [row for row in rows\n"
        "            if row.open\n"
        "            and row.owner]\n"
        "    return kept\n"
    )
    new = old.replace("and row.owner]", "and row.owner == owner]")
    hunk = SourceHunk(id="hunk-001", old_start=4, old_count=1, new_start=4, new_count=1)
    deltas = analyze_ast(
        [
            SourceRevisionPair(
                path="m.py",
                old_path="m.py",
                new_path="m.py",
                hunks=(hunk,),
                old_text=old,
                new_text=new,
            )
        ]
    ).deltas
    assert deltas
    for delta in deltas:
        assert delta.metadata["inputs"] == [["filter", "row.open\nrow.owner == owner"]]


def test_a_changed_symbol_s_finding_names_a_filter_its_evidence_quotes() -> None:
    inputs = (("filter", "cooked_on is not None\nevent.cooked_on != cooked_on", 0),)
    quoted = Change(
        kind="condition_change",
        added=("cooked_on is not None and event.cooked_on != cooked_on",),
        inputs=inputs,
    )
    (scenario,) = _with_inputs((SCENARIO,), quoted)
    assert scenario.when == (
        "`f` runs, including an item that fails only `cooked_on is not None`, and one that fails "
        "only `event.cooked_on != cooked_on`"
    )
    # The change is to another condition, which says nothing of the filter.
    elsewhere = Change(kind="condition_change", added=("lang not in langs",), inputs=inputs)
    assert _with_inputs((SCENARIO,), elsewhere) == (SCENARIO,)


def test_an_added_function_s_obligation_names_each_condition_of_its_filter() -> None:
    added = (
        "def install(entries, project):\n"
        "    for entry in entries:\n"
        "        if (isinstance(entry, dict) and entry.get('id') == 'sdw'\n"
        "                and entry.get('scope') == 'local' and entry.get('path') == project):\n"
        "            return entry\n"
        "    raise LookupError(project)\n"
    )
    whens = [when for _, when in _obligations(BASE, BASE + added)]
    assert any(
        when.endswith(
            "including for each of `isinstance(entry, dict)`, `entry.get('id') == 'sdw'`, "
            "`entry.get('scope') == 'local'`, and `entry.get('path') == project`, an item that "
            "fails only that condition, before two that pass them all, the first of which must win"
        )
        for when in whens
    ), whens


def _firsts(source: str) -> list[str]:
    """The conditions of each selection the first item passing them wins in a function's code."""
    return [text for kind, text, _, _ in input_hints(_any_function(source)) if kind == "first"]


KEPT = (
    "def kept(claims):\n"
    "    what = {'route': None}\n"
    "    for claim in claims:\n"
    "        route = claim.get('route')\n"
    "        if what['route'] is None and isinstance(route, dict):\n"
    "            what['route'] = route\n"
    "    return what\n"
)


@pytest.mark.parametrize(
    ("source", "firsts"),
    [
        pytest.param(
            "def f(rows, wanted):\n"
            "    for row in rows:\n"
            "        if row.id == wanted:\n"
            "            return row\n",
            ["row.id == wanted"],
            id="loop-return",
        ),
        pytest.param(
            "def f(rows):\n    for row in rows:\n        if row.ok:\n            return row['name']\n",
            ["row.ok"],
            id="a-field-of-the-item",
        ),
        pytest.param(
            "def f(entries):\n"
            "    for entry in entries:\n"
            "        route = entry.get('route')\n"
            "        if isinstance(route, dict):\n"
            "            return route\n",
            ["isinstance(route, dict)"],
            id="a-name-the-loop-makes",
        ),
        pytest.param(
            "def f(rows):\n"
            "    for row in rows:\n"
            "        if (name := row.name) and name.startswith('x'):\n"
            "            return name\n",
            ["(name := row.name)\nname.startswith('x')"],
            id="a-name-the-test-makes",
        ),
        pytest.param(
            "def f(rows):\n"
            "    for row in rows:\n"
            "        total: int = row.size\n"
            "        total += row.extra\n"
            "        if total > 10:\n"
            "            return total\n",
            ["total > 10"],
            id="an-annotated-name",
        ),
        pytest.param(
            "def f(groups):\n"
            "    for group in groups:\n"
            "        for row in group.rows:\n"
            "            best = row\n"
            "        if best.closed:\n"
            "            return best\n",
            ["best.closed"],
            id="a-name-an-inner-loop-makes",
        ),
        pytest.param(
            "def f(groups, wanted):\n"
            "    for group in groups:\n"
            "        for key in wanted:\n"
            "            if key in group:\n"
            "                return group\n",
            ["key in group"],
            id="an-enclosing-loop-s-item-once",
        ),
        pytest.param(
            "def f(rows):\n"
            "    for row in rows:\n"
            "        if row.ready:\n"
            "            if row.open and row.mine:\n"
            "                return row\n",
            ["row.open\nrow.mine"],
            id="inside-an-if",
        ),
        pytest.param(
            "def f(paths, lock):\n"
            "    for path in paths:\n"
            "        with lock:\n"
            "            try:\n"
            "                with open(path) as handle:\n"
            "                    if handle.read().startswith('#!'):\n"
            "                        return path\n"
            "            except OSError:\n"
            "                continue\n",
            ["handle.read().startswith('#!')"],
            id="inside-a-with-or-try",
        ),
        pytest.param(
            "def f(rows):\n"
            "    for row in rows:\n"
            "        def check(other):\n"
            "            found = other\n"
            "            return found\n"
            "        pick = lambda other: other.id\n"
            "        if check(row) and pick(row) == 3:\n"
            "            return row\n",
            ["check(row)\npick(row) == 3"],
            id="beside-a-function-and-a-lambda",
        ),
        pytest.param(
            "def f(rows):\n"
            "    for row in rows:\n"
            "        if row.a:\n"
            "            return row\n"
            "        if row.b:\n"
            "            return row.b\n",
            ["row.a", "row.b"],
            id="two-in-one-loop",
        ),
        pytest.param(
            "def f(rows, wanted):\n"
            "    found = None\n"
            "    for row in rows:\n"
            "        if row.id == wanted:\n"
            "            found = row\n"
            "            break\n"
            "    return found\n",
            ["row.id == wanted"],
            id="assigned-then-break",
        ),
        pytest.param(
            "def f(rows):\n"
            "    for row in rows:\n"
            "        if row.ok:\n"
            "            found: Row = row\n"
            "            break\n",
            ["row.ok"],
            id="annotated-then-break",
        ),
        pytest.param(KEPT, ["isinstance(route, dict)"], id="kept-in-a-slot"),
        pytest.param(
            "def f(rows):\n"
            "    best: Row | None = None\n"
            "    for row in rows:\n"
            "        if best is None and row.ok:\n"
            "            best: Row = row\n"
            "    return best\n",
            ["row.ok"],
            id="kept-in-an-annotated-slot",
        ),
        pytest.param(
            "def f(rows, wanted):\n    return next(row for row in rows if row.id == wanted)\n",
            ["row.id == wanted"],
            id="next-of-a-generator",
        ),
        pytest.param(
            "def f(rows, wanted):\n"
            "    return next((row.name for row in rows if row.id == wanted and row.open), None)\n",
            ["row.id == wanted\nrow.open"],
            id="next-with-a-default",
        ),
        pytest.param(
            "def f(rows):\n    return next(cell for row in rows for cell in row if cell.ok)\n",
            ["cell.ok"],
            id="next-of-nested-generators",
        ),
        pytest.param(
            "async def f(rows, wanted):\n"
            "    async for row in rows:\n"
            "        if row.id == wanted:\n"
            "            return row\n",
            ["row.id == wanted"],
            id="async-loop",
        ),
    ],
)
def test_a_selection_the_first_item_passing_wins_is_a_hint(source: str, firsts: list[str]) -> None:
    assert _firsts(source) == firsts


@pytest.mark.parametrize(
    "source",
    [
        pytest.param(
            "def f(rows):\n"
            "    for row in rows:\n"
            "        if row.last:\n"
            "            break\n"
            "        show(row)\n",
            id="a-stop-condition",
        ),
        pytest.param(
            "def f(rows):\n"
            "    found = False\n"
            "    for row in rows:\n"
            "        if row.ok:\n"
            "            found = True\n"
            "            break\n"
            "    return found\n",
            id="a-break-that-keeps-a-constant",
        ),
        pytest.param(
            "def f(rows):\n"
            "    for row in rows:\n"
            "        if row.bad:\n"
            "            return False\n"
            "    return True\n",
            id="a-constant-return",
        ),
        pytest.param(
            "def f(rows):\n    for row in rows:\n        if row.bad:\n            return\n",
            id="a-bare-return",
        ),
        pytest.param(
            "def get(self, request, tokens):\n"
            "    for token in tokens:\n"
            "        if token.allows(request.scopes):\n"
            "            uri, headers = self.authorize(request)\n"
            "            return self.redirect(uri)\n",
            id="made-from-the-request-alone",
        ),
        pytest.param(
            "def f(rows):\n    for row in rows:\n        if row.ok:\n            show(row)\n",
            id="keeps-nothing",
        ),
        pytest.param(
            "def f(rows):\n"
            "    kept = None\n"
            "    for row in rows:\n"
            "        if kept is None:\n"
            "            kept = row\n"
            "    return kept\n",
            id="a-slot-and-nothing-else",
        ),
        pytest.param(
            "def f(rows):\n"
            "    while rows:\n"
            "        row = rows.pop()\n"
            "        if row.ok:\n"
            "            return row\n",
            id="a-while-loop",
        ),
        pytest.param(
            "def f(rows):\n    return next((True for row in rows if row.ok), False)\n",
            id="next-of-a-constant",
        ),
        pytest.param("def f(rows):\n    return next(row for row in rows)\n", id="next-of-all"),
        pytest.param("def f(rows):\n    return next(iter(rows))\n", id="next-of-a-call"),
        pytest.param(
            "def f(rows):\n"
            "    def inner():\n"
            "        for row in rows:\n"
            "            if row.ok:\n"
            "                return row\n"
            "    return inner\n",
            id="a-nested-function",
        ),
        pytest.param(
            "def f(rows):\n    pick = lambda rs: next(r for r in rs if r.ok)\n    return pick\n",
            id="a-lambda",
        ),
    ],
)
def test_a_selection_whose_result_no_item_makes_is_no_hint(source: str) -> None:
    assert _firsts(source) == []


def test_a_selection_s_hint_spans_its_if_up_to_what_its_body_takes_or_its_call() -> None:
    source = (
        "def f(rows, claims):\n"
        "    for row in rows:\n"
        "        if row.ok:\n"
        "            log(row)\n"
        "            found = row\n"
        "            break\n"
        "    return next(\n"
        "        (claim for claim in claims if claim.ok),\n"
        "        found,\n"
        "    )\n"
    )
    assert [hint for hint in input_hints(_function(source)) if hint[0] == "first"] == [
        ("first", "row.ok", 3, 6),
        ("first", "claim.ok", 7, 10),
    ]


def test_a_slot_a_selection_keeps_the_item_in_is_no_input_of_its_own() -> None:
    # Whether `what['route']` is `None` only says a route was kept already.
    assert input_hints(_function(KEPT)) == (("first", "isinstance(route, dict)", 5, 6),)
    # The same test, where the body keeps nothing in the field, reads whether it is `None`.
    unkept = KEPT.replace("what['route'] = route", "show(route)")
    assert _hints(unkept) == [("none", "what['route']")]


def test_an_added_function_s_obligation_names_the_item_that_must_win() -> None:
    whens = [when for _, when in _obligations(BASE, BASE + KEPT)]
    assert any(
        when.endswith(
            "including an item that fails `isinstance(route, dict)` before two that pass it, the "
            "first of which must win"
        )
        for when in whens
    ), whens
    assert not any("`None`" in when for when in whens), whens


def test_a_changed_selection_carries_its_conditions_on_the_delta() -> None:
    old = KEPT.replace("isinstance(route, dict)", "route")
    hunk = SourceHunk(id="hunk-001", old_start=5, old_count=1, new_start=5, new_count=1)
    deltas = analyze_ast(
        [
            SourceRevisionPair(
                path="m.py",
                old_path="m.py",
                new_path="m.py",
                hunks=(hunk,),
                old_text=old,
                new_text=KEPT,
            )
        ]
    ).deltas
    assert deltas
    for delta in deltas:
        assert delta.metadata["inputs"] == [["first", "isinstance(route, dict)"]]


def test_a_changed_symbol_s_finding_names_a_selection_its_evidence_quotes() -> None:
    inputs = (("first", "isinstance(route, dict)", 0),)
    quoted = Change(
        kind="condition_change",
        added=("what['route'] is None and isinstance(route, dict)",),
        inputs=inputs,
    )
    (scenario,) = _with_inputs((SCENARIO,), quoted)
    assert scenario.when == (
        "`f` runs, including an item that fails `isinstance(route, dict)` before two that pass "
        "it, the first of which must win"
    )
    elsewhere = Change(kind="condition_change", added=("lang not in langs",), inputs=inputs)
    assert _with_inputs((SCENARIO,), elsewhere) == (SCENARIO,)


EXACT = "type(exc) in (ValueError, LookupError)"


def _exacts(source: str) -> list[str]:
    return [text for kind, text, _, _ in input_hints(_any_function(source)) if kind == "exact"]


@pytest.mark.parametrize(
    ("source", "exacts"),
    [
        pytest.param("def f(x):\n    return type(x) is int\n", ["type(x) is int"], id="is"),
        pytest.param(
            "def f(x):\n    if type(x) is not dict:\n        raise TypeError(x)\n",
            ["type(x) is not dict"],
            id="is-not",
        ),
        pytest.param("def f(x, T):\n    return type(x) == T\n", ["type(x) == T"], id="equal"),
        pytest.param("def f(x, T):\n    return type(x) != T\n", ["type(x) != T"], id="not-equal"),
        pytest.param("def f(x):\n    return int is type(x)\n", ["int is type(x)"], id="swapped"),
        pytest.param(
            "def f(self, other):\n    return type(self) is type(other)\n",
            ["type(self) is type(other)"],
            id="type-against-type",
        ),
        pytest.param(f"def f(exc):\n    return {EXACT}\n", [EXACT], id="in-place"),
        pytest.param(
            "def f(j):\n    return type(j) not in _ATOMIC_TYPES\n",
            ["type(j) not in _ATOMIC_TYPES"],
            id="held-elsewhere",
        ),
        pytest.param(
            "def f(self, e):\n    return type(e) in self.__class__.ERRORS\n",
            ["type(e) in self.__class__.ERRORS"],
            id="held-by-an-attribute",
        ),
        pytest.param(
            "def f(x):\n    return type(x) in [list, tuple] or type(x) in {set}\n",
            ["type(x) in [list, tuple]", "type(x) in {set}"],
            id="a-list-and-a-set",
        ),
        pytest.param(
            "def f(x):\n    return type(x) in (bool, int)\n",
            ["type(x) in (bool, int)"],
            id="one-type-left",
        ),
        pytest.param(
            "def f(x, TYPES):\n    return type(x) is TYPES[0] or type(x) is kind_of(x)\n",
            ["type(x) is TYPES[0]", "type(x) is kind_of(x)"],
            id="an-item-and-a-call",
        ),
        pytest.param(
            "def f(items):\n    return [i for i in items if type(i) is str]\n",
            ["type(i) is str"],
            id="in-a-comprehension",
        ),
        pytest.param(
            "async def f(x):\n    return type(x) is int\n", ["type(x) is int"], id="async"
        ),
    ],
)
def test_an_exact_type_test_is_a_hint(source: str, exacts: list[str]) -> None:
    assert _exacts(source) == exacts


@pytest.mark.parametrize(
    "source",
    [
        pytest.param("def f(x):\n    return type(x) is bool\n", id="bool"),
        pytest.param(
            "def f(x):\n    return type(x) is type(None) or type(x) is type(...)\n",
            id="the-type-of-none-or-of-ellipsis",
        ),
        pytest.param(
            "def f(x):\n    return type(x) is type(NotImplemented) or type(x) == type(True)\n",
            id="the-type-of-not-implemented-or-of-a-bool",
        ),
        pytest.param(
            "def f(x):\n    return type(x) is types.FunctionType or type(x) is MethodType\n",
            id="the-types-module",
        ),
        pytest.param(
            "def f(x):\n    return type(x) in (bool, range, type(None))\n", id="no-type-left"
        ),
        pytest.param("def f(x):\n    return type(x) == 'dict'\n", id="a-constant"),
        pytest.param("def f(x):\n    return type(x) in 'abc'\n", id="a-constant-listing"),
        pytest.param("def f(x, A):\n    return type(x) == [A]\n", id="a-display"),
        pytest.param("def f(x, A, B):\n    return type(x) in (A,) + B\n", id="an-expression"),
        pytest.param("def f(x, A, B):\n    return type(x) in (*A, B)\n", id="a-starred-type"),
        pytest.param(
            "def f(*args):\n    return type(*args) is int or type(x=1) is int\n",
            id="no-plain-argument",
        ),
        pytest.param(
            "def f(name, bases):\n    return type(name, bases, {}) is int\n", id="three-arguments"
        ),
        pytest.param("def f(x):\n    return isinstance(x, int)\n", id="isinstance"),
        pytest.param(
            "def f(x):\n    return x.__class__ is int or type(x).__name__ == 'int'\n",
            id="a-class-attribute-or-a-name",
        ),
        pytest.param(
            "def f(x, A, B):\n    return x in (A, B) or x.__class__ not in (A, B)\n",
            id="a-membership-of-the-value-or-its-class",
        ),
        pytest.param("def f(x, T):\n    return type(x) < T\n", id="an-ordering"),
        pytest.param(
            "def f(a, b, T):\n    return type(a) is type(b) is T\n", id="a-chained-comparison"
        ),
        pytest.param(
            "def f(xs):\n    keep = lambda v: type(v) is int\n    return keep\n", id="a-lambda"
        ),
        pytest.param(
            "def f(xs):\n    def keep(v):\n        return type(v) is int\n    return keep\n",
            id="a-nested-function",
        ),
    ],
)
def test_a_comparison_that_names_no_type_a_class_can_subclass_is_no_hint(source: str) -> None:
    assert _exacts(source) == []


def test_an_exact_type_test_s_hint_spans_it_and_counts_when_any_of_its_lines_changed() -> None:
    source = (
        "def f(exc):\n    return type(exc) in (\n        ValueError,\n        LookupError,\n    )\n"
    )
    assert input_hints(_function(source)) == (("exact", EXACT, 2, 5),)
    (symbol,) = [item for item in extract_symbols(source) if item.qualified_name == "f"]
    # A type added on a line of its own changes the test.
    assert changed_inputs(symbol, {4}) == [["exact", EXACT]]
    assert changed_inputs(symbol, {1}) == []


@pytest.mark.parametrize(
    ("text", "parts"),
    [
        (EXACT, ("exc", ("ValueError", "LookupError"), "")),
        ("type(j) not in _ATOMIC_TYPES", ("j", (), "_ATOMIC_TYPES")),
        ("type(x) in (bool, int)", ("x", ("int",), "")),
        ("int is type(x)", ("x", ("int",), "")),
        ("type(a) is type(b)", ("a", ("type(b)",), "")),
        # Redaction left a list where a name was: no part is read from it.
        ("type(x) is [REDACTED]", None),
        ("type([REDACTED]) is str", None),
        # A text cut short, two statements, an assignment, or no code at all.
        ("type(x) in (ValueError, Look…#0123456789ab", None),
        ("type(x) is int; import os", None),
        ("y = type(x) is int", None),
        ("not code at all", None),
    ],
)
def test_an_exact_type_test_s_parts_are_read_from_its_text(
    text: str, parts: tuple[str, tuple[str, ...], str] | None
) -> None:
    assert exact_type_parts(text) == parts


def _python_type(name: str) -> type | None:
    """The class a name of `FIXED_TYPES` names on the running Python, where it has one."""
    module, _, attribute = name.rpartition(".")
    owners = (types,) if module == "types" else (builtins, types)
    found = next((getattr(owner, attribute) for owner in owners if hasattr(owner, attribute)), None)
    return found if isinstance(found, type) else None


def _refused_as_a_base(value: type) -> bool:
    try:
        type("Sub", (value,), {})
    except TypeError:
        return True
    return False


def test_python_refuses_each_fixed_type_as_a_base_and_every_one_it_refuses_is_listed() -> None:
    named = {name: _python_type(name) for name in FIXED_TYPES}
    assert all(_refused_as_a_base(value) for value in named.values() if value is not None), named
    refused = {
        f"{prefix}{name}"
        for owner, prefix in ((builtins, ""), (types, "types."))
        for name in dir(owner)
        if isinstance(getattr(owner, name), type) and _refused_as_a_base(getattr(owner, name))
    }
    assert refused <= FIXED_TYPES, refused - FIXED_TYPES


DELIBERATE = (
    "def _is_deliberate_error(exc):\n"
    f"    return {EXACT}\n\n\n"
    "def handle(exc):\n"
    "    if _is_deliberate_error(exc):\n"
    "        return 'warning'\n"
    "    return 'error'\n"
)
SUBCLASS_INPUT = (
    "including a case where `exc` is an instance of a subclass of `ValueError` or `LookupError`"
)


def test_an_added_function_s_obligation_names_a_subclass_of_the_types_it_tests_exactly() -> None:
    whens = [when for _, when in _obligations(BASE, BASE + DELIBERATE)]
    assert any(when.endswith(SUBCLASS_INPUT) for when in whens), whens


def test_a_changed_exact_type_test_carries_it_on_the_delta_and_names_it_in_its_obligation() -> None:
    old = BASE + DELIBERATE.replace(EXACT, "isinstance(exc, (ValueError, LookupError))")
    hunk = SourceHunk(id="hunk-001", old_start=3, old_count=1, new_start=3, new_count=1)
    deltas = analyze_ast(
        [
            SourceRevisionPair(
                path="m.py",
                old_path="m.py",
                new_path="m.py",
                hunks=(hunk,),
                old_text=old,
                new_text=BASE + DELIBERATE,
            )
        ]
    ).deltas
    assert deltas
    for delta in deltas:
        assert delta.metadata["inputs"] == [["exact", EXACT]]
    whens = [when for _, when in _obligations(old, BASE + DELIBERATE)]
    assert any(when.endswith(SUBCLASS_INPUT) for when in whens), whens


def test_a_changed_symbol_s_finding_names_an_exact_type_test_its_evidence_quotes() -> None:
    inputs = (("exact", "type(j) not in _ATOMIC_TYPES", 0),)
    quoted = Change(
        kind="condition_change",
        added=("type(j) not in _ATOMIC_TYPES and has(j.__class__)",),
        inputs=inputs,
    )
    (scenario,) = _with_inputs((SCENARIO,), quoted)
    assert scenario.when == (
        "`f` runs, including a case where `j` is an instance of a subclass of a type in "
        "`_ATOMIC_TYPES`"
    )
    elsewhere = Change(kind="condition_change", added=("has(j.__class__)",), inputs=inputs)
    assert _with_inputs((SCENARIO,), elsewhere) == (SCENARIO,)


def _thresholds(source: str) -> list[str]:
    return [text for kind, text, _, _ in input_hints(_any_function(source)) if kind == "threshold"]


@pytest.mark.parametrize(
    ("source", "thresholds"),
    [
        pytest.param("def f(m):\n    return m < 120\n", ["m < 120"], id="less"),
        pytest.param("def f(m):\n    return m <= 120\n", ["m <= 120"], id="less-or-equal"),
        pytest.param("def f(m):\n    return m > 0\n", ["m > 0"], id="greater"),
        pytest.param("def f(m):\n    return m >= -1.5\n", ["m >= -1.5"], id="a-negative-float"),
        pytest.param("def f(m):\n    return 120 > m\n", ["120 > m"], id="the-number-on-the-left"),
        pytest.param("def f(m):\n    return m < 48 * 60\n", ["m < 48 * 60"], id="a-product"),
        pytest.param(
            "def f(m):\n    return m < 24 * 60 + 1\n", ["m < 24 * 60 + 1"], id="a-sum-of-a-product"
        ),
        pytest.param("def f(x):\n    return 0 <= x < 10\n", ["0 <= x", "x < 10"], id="a-chain"),
        pytest.param(
            "def f(x, y):\n    return x == y < 5\n", ["y < 5"], id="a-chain-beside-an-equality"
        ),
        pytest.param(
            "def f(tokens):\n    return [t for t in tokens if len(t) > 1]\n",
            ["len(t) > 1"],
            id="in-a-comprehension",
        ),
        pytest.param(
            "def f(x):\n    if x < 1:\n        return 0\n    return x <= 2\n",
            ["x < 1", "x <= 2"],
            id="in-line-order",
        ),
        pytest.param("async def f(x):\n    return x > 0\n", ["x > 0"], id="async"),
    ],
)
def test_an_ordering_against_a_number_written_as_a_literal_is_a_threshold(
    source: str, thresholds: list[str]
) -> None:
    assert _thresholds(source) == thresholds


@pytest.mark.parametrize(
    "source",
    [
        pytest.param("def f(x):\n    return x == 1 or x != 2\n", id="an-equality"),
        pytest.param("def f(x):\n    return x in (1, 2)\n", id="a-membership"),
        pytest.param("def f(x, y):\n    return x < y\n", id="no-number"),
        pytest.param("def f():\n    return 1 < 2\n", id="two-numbers"),
        pytest.param("def f():\n    return 'a' < 3 or None < 3\n", id="a-constant-of-another-kind"),
        pytest.param("def f(x):\n    return x < True\n", id="a-bool"),
        pytest.param("def f(x):\n    return x < 2**8 or x < 8 - 1\n", id="a-power-or-a-difference"),
        pytest.param(
            "def f(x):\n    return x < +1 or x < -y\n", id="a-plus-sign-or-a-negated-name"
        ),
        pytest.param("def f(x):\n    return x < LIMIT\n", id="a-named-constant"),
        pytest.param("def f(xs):\n    return sorted(xs, key=lambda v: v > 3)\n", id="a-lambda"),
        pytest.param(
            "def f(xs):\n    def keep(v):\n        return v > 3\n    return keep\n",
            id="a-nested-function",
        ),
    ],
)
def test_a_comparison_that_orders_no_value_against_a_number_is_no_threshold(source: str) -> None:
    assert _thresholds(source) == []


def test_a_threshold_s_hint_spans_its_comparison_and_counts_when_any_of_its_lines_changed() -> None:
    source = "def f(minutes):\n    return (\n        minutes\n        < 120\n    )\n"
    assert input_hints(_function(source)) == (("threshold", "minutes < 120", 3, 4),)
    (symbol,) = [item for item in extract_symbols(source) if item.qualified_name == "f"]
    assert changed_inputs(symbol, {4}) == [["threshold", "minutes < 120"]]
    assert changed_inputs(symbol, {2}) == []


def test_the_thresholds_are_capped_apart_so_they_push_out_no_other_hint() -> None:
    numbers = "".join(f"    if x > {index}:\n        pass\n" for index in range(20))
    fields = "".join(f"    if row['f{index}']:\n        pass\n" for index in range(20))
    hints = input_hints(_function(f"def f(x, row):\n{numbers}{fields}"))
    assert [kind for kind, _, _, _ in hints] == (
        ["falsy"] * limits.MAX_INPUT_HINTS + ["threshold"] * limits.MAX_INPUT_HINTS
    )
    assert [text for kind, text, _, _ in hints if kind == "threshold"] == [
        f"x > {index}" for index in range(limits.MAX_INPUT_HINTS)
    ]


@pytest.mark.parametrize(
    ("text", "parts"),
    [
        ("minutes < 120", ("minutes", "120", 120.0, False)),
        ("minutes <= 120", ("minutes", "120", 120.0, True)),
        ("x > 0", ("x", "0", 0.0, True)),
        ("x >= -1", ("x", "-1", -1.0, False)),
        # The number on the left: `120 > m` is `m < 120`, and `0 <= x` is `x >= 0`.
        ("120 > m", ("m", "120", 120.0, False)),
        ("0 < x", ("x", "0", 0.0, True)),
        ("0 <= x", ("x", "0", 0.0, False)),
        ("10 >= x", ("x", "10", 10.0, True)),
        ("minutes < 48 * 60", ("minutes", "48 * 60", 2880.0, False)),
        ("x < 24 * 60 + 0.5", ("x", "24 * 60 + 0.5", 1440.5, False)),
        ("len(token) > 1", ("len(token)", "1", 1.0, True)),
        ("x" * 195 + " < 1", ("x" * 195, "1", 1.0, False)),
        # Redaction left a list where a name was: no part is read from it.
        ("x < [REDACTED]", None),
        ("len([REDACTED]) > 1", None),
        # A text as long as a hint's limit may have been cut, as `x < 1000` cut after `x < 10`.
        ("x" * 196 + " < 1", None),
        ("x < " + "9" * 400, None),
        # No longer one pair ordering a value against a number, two statements, an assignment,
        # or no code at all.
        ("x < y", None),
        ("x == 1", None),
        ("0 <= x < 10", None),
        ("1 < 2", None),
        ("x <", None),
        ("x < 1; import os", None),
        ("y = x < 1", None),
        ("not code at all", None),
    ],
)
def test_a_threshold_s_parts_are_read_from_its_text(
    text: str, parts: tuple[str, str, float, bool] | None
) -> None:
    assert threshold_parts(text) == parts


def test_a_number_too_long_to_record_whole_is_read_without_computing_it_and_names_nothing() -> None:
    (text,) = _thresholds(f"def f(x):\n    return x < {'9' * 400}\n")
    assert len(text) == limits.MAX_EXIT_CHARS
    assert threshold_parts(text) is None
    assert _input_phrases([("threshold", text, 0)]) == []


@pytest.mark.parametrize(
    ("thresholds", "phrase"),
    [
        pytest.param(
            ["minutes < 1", "minutes < 120", "minutes < 48 * 60"],
            "a case where `minutes` is exactly `1`, `120`, or `48 * 60`, and one where it is just "
            "below each",
            id="several-one-way",
        ),
        pytest.param(
            ["earlier > 1", "earlier > 0"],
            "a case where `earlier` is exactly `0` or `1`, and one where it is just above each",
            id="ordered-by-value",
        ),
        pytest.param(
            ["len(token) > 1"],
            "a case where `len(token)` is exactly `1`, and one where it is just above `1`",
            id="one",
        ),
        pytest.param(
            ["0 < x", "x < 10"],
            "a case where `x` is exactly `0` or `10`, and one where it is just above `0` or just "
            "below `10`",
            id="two-ways",
        ),
        pytest.param(
            ["x > 0", "x < 0"],
            "a case where `x` is exactly `0`, and one where it is just above `0` or just below `0`",
            id="one-number-two-ways",
        ),
        pytest.param(
            ["x > 1", "x > 1"],
            "a case where `x` is exactly `1`, and one where it is just above `1`",
            id="one-number-twice",
        ),
        pytest.param(
            [f"x < {number}" for number in range(6)],
            "a case where `x` is exactly `0`, `1`, `2`, `3`, or 2 more, and one where it is just "
            "below each",
            id="more-than-four",
        ),
        pytest.param(
            ["x > 0", "x < 1", "x > 2", "x < 3", "x > 4"],
            "a case where `x` is exactly `0`, `1`, `2`, `3`, or 1 more, and one where it is just "
            "above `0`, just below `1`, just above `2`, just below `3`, or 1 more",
            id="more-than-four-two-ways",
        ),
        pytest.param(
            ["b > 5", "a < 3", "b < 9"],
            "a case where `b` is exactly `5` or `9`, and one where it is just above `5` or just "
            "below `9`",
            id="the-first-value-s",
        ),
        pytest.param(
            # Redaction left nothing to read in the first, so the next one is named.
            ["x < [REDACTED]", "y > 2"],
            "a case where `y` is exactly `2`, and one where it is just above `2`",
            id="an-unreadable-one-skipped",
        ),
    ],
)
def test_a_threshold_reads_as_the_value_at_each_number_and_next_to_it(
    thresholds: list[str], phrase: str
) -> None:
    assert _input_phrases([("threshold", text, 0) for text in thresholds]) == [phrase]


def test_a_threshold_s_phrase_comes_after_every_other_input() -> None:
    inputs = [("threshold", "x < 5", 0), ("exact", "type(y) is int", 0), ("none", "x['k']", 0)]
    assert _input_phrases(inputs) == [
        "a case where `x['k']` is `None`",
        "a case where `y` is an instance of a subclass of `int`",
        "a case where `x` is exactly `5`, and one where it is just below `5`",
    ]


def test_only_an_added_symbol_s_finding_names_a_threshold() -> None:
    inputs = (("threshold", "minutes < 120", 0),)
    (scenario,) = _with_inputs((SCENARIO,), Change(kind="symbol_added", inputs=inputs))
    assert scenario.when == (
        "`f` runs, including a case where `minutes` is exactly `120`, and one where it is just "
        "below `120`"
    )
    # A changed comparison's boundary is the boundary scenarios', even where its evidence quotes it.
    compared = Change(kind="comparison_change", added=("minutes < 120",), inputs=inputs)
    assert _with_inputs((SCENARIO,), compared) == (SCENARIO,)


AGO = (
    "def ago(seconds):\n"
    "    minutes = int(seconds // 60)\n"
    "    if minutes < 1:\n"
    "        return 'less than a minute ago'\n"
    "    if minutes < 120:\n"
    "        return f'{minutes} minutes ago'\n"
    "    if minutes < 48 * 60:\n"
    "        return f'{minutes // 60} hours ago'\n"
    "    return f'{minutes // (24 * 60)} days ago'\n"
)
AT_AND_BELOW = (
    "including a case where `minutes` is exactly `1`, `120`, or `48 * 60`, and one where it is "
    "just below each"
)


def test_an_added_function_s_obligation_names_each_number_it_compares_at_and_next_to() -> None:
    whens = [when for _, when in _obligations(BASE, BASE + AGO)]
    assert any(when.endswith(AT_AND_BELOW) for when in whens), whens


def test_a_changed_threshold_is_carried_on_the_delta_and_named_by_the_boundary_scenarios() -> None:
    old = BASE + AGO.replace("minutes < 120", "minutes < 60")
    hunk = SourceHunk(id="hunk-001", old_start=6, old_count=1, new_start=6, new_count=1)
    deltas = analyze_ast(
        [
            SourceRevisionPair(
                path="m.py",
                old_path="m.py",
                new_path="m.py",
                hunks=(hunk,),
                old_text=old,
                new_text=BASE + AGO,
            )
        ]
    ).deltas
    assert deltas
    for delta in deltas:
        assert delta.metadata["inputs"] == [["threshold", "minutes < 120"]]
    whens = [when for _, when in _obligations(old, BASE + AGO)]
    assert whens and not any("is exactly" in when for when in whens), whens
