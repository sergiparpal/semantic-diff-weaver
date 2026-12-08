"""An obligation names the input that tells a change's code from a plausible slip.

In the Action's field test, the change's own tests covered what each obligation asked, and what
they missed was such an input: a turn of 0 seconds that `if t['seconds']` dropped; a commit with no
`turn_number`, which `not isinstance(e.record.get('turn_number'), int)` let through; two sessions
with one turn number, which `(row.get('session'), row.get('turn_number'))` tells apart; a meal
registered as midnight passed between two reads of `date.today()`; the labels a new `LABELS`
tuple holds, each a case its readers handle; and a `KeyError`, which `type(exc) in (ValueError,
LookupError)` logs as an error where an exact `LookupError` is a warning.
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
            [("exact", "type(y) is int", 0), ("key", "a\nb", 0), ("none", "x['k']", 0)],
            [
                "a case where `x['k']` is `None`",
                "two items that differ only in `a`, and two that differ only in `b`",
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
        "    return pick, test\n"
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


def test_a_hint_spans_its_lines_and_counts_when_any_of_them_changed() -> None:
    source = (
        "def pick(entries):\n"
        "    return {(entry['a'],\n"
        "             entry['b']) for entry in entries}\n"
    )
    (symbol,) = [item for item in extract_symbols(source) if item.qualified_name == "pick"]
    key = "entry['a']\nentry['b']"
    assert symbol.inputs == (("key", key, 2, 3),)
    # The key's second line.
    assert changed_inputs(symbol, {3}) == [["key", key]]
    assert changed_inputs(symbol, {1}) == []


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
