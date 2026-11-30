"""A variable named for a state that a function binds in its own scope is no state.

In the Action's field test on claim-ledger's push 0c45914, `_judge` came to assign
`(state, note) = (EARLIER, EARLIER_NOTE)`: two locals it reads to pick the verdict it returns. The
finding was a state transition, `SDW-RULE-STATE`, and its obligation asked for "the allowed
transition `_judge` now makes" and for "the state a repeated call leaves". Each call binds the two
anew; what they decide is what `_judge` returns.
"""

from __future__ import annotations

import ast
from dataclasses import replace

from semantic_diff_weaver.ast_diff.compare import compare_symbol, own_call_names
from semantic_diff_weaver.ast_diff.extract import declared_names, extract_symbols, local_names
from semantic_diff_weaver.models import BehaviorCategory, RulesConfig
from semantic_diff_weaver.semantic_candidates import classify_delta
from semantic_diff_weaver.source import SourceHunk

WIDE_HUNK = SourceHunk(id="hunk-001", old_start=1, old_count=400, new_start=1, new_count=400)


def _rules(old: str, new: str, name: str) -> set[tuple[BehaviorCategory, str]]:
    before, after = extract_symbols(old), extract_symbols(new)
    deltas = compare_symbol(
        "m.py",
        {item.qualified_name: item for item in before}.get(name),
        {item.qualified_name: item for item in after}.get(name),
        (WIDE_HUNK,),
        own_calls=own_call_names(before, after),
    )
    found = set()
    for delta in deltas:
        if delta.kind == "assignment_change":
            category, *_, rule = classify_delta(delta, RulesConfig())
            found.add((category, rule))
    return found


def _targets(source: str) -> list[ast.expr]:
    (statement,) = ast.parse(source).body
    assert isinstance(statement, ast.Assign)
    return statement.targets


STATE = (BehaviorCategory.STATE_TRANSITION, "SDW-RULE-STATE")
FLOW = (BehaviorCategory.OUTPUT_CONTRACT, "SDW-RULE-OUTPUT-FLOW")
UNKNOWN = (BehaviorCategory.UNKNOWN, "SDW-RULE-UNKNOWN-ASSIGNMENT")

JUDGE_BEFORE = (
    "def judge(claim, entry):\n    state, note = check(claim, entry)\n"
    "    return TABLE[state], note\n"
)
JUDGE_AFTER = (
    "def judge(claim, entry):\n    state, note = check(claim, entry)\n"
    "    if entry.earlier:\n        state, note = EARLIER, EARLIER_NOTE\n"
    "    return TABLE[state], note\n"
)


def test_a_state_bound_in_the_function_s_own_scope_is_what_it_returns() -> None:
    assert _rules(JUDGE_BEFORE, JUDGE_AFTER, "judge") == {FLOW}


def test_a_local_state_that_feeds_nothing_returned_is_an_unknown_assignment() -> None:
    old = "def f(x):\n    state = 1\n    log(state)\n"
    new = "def f(x):\n    state = 2\n    log(state)\n"
    assert _rules(old, new, "f") == {UNKNOWN}


def test_a_state_that_outlives_the_call_stays_one() -> None:
    kept = {
        # What a method keeps on its instance.
        "class Job:\n    def run(self):\n        self.state = {value}\n": "Job.run",
        # A name the function declares global, and the module's own.
        "state = 0\n\n\ndef run():\n    global state\n    state = {value}\n": "run",
        "STATE = {value}\n": "<module>",
        # A state named by the variable whose attribute is set.
        "def run(machine_state):\n    machine_state.phase = {value}\n": "run",
    }
    for template, name in kept.items():
        old, new = template.format(value=1), template.format(value=2)
        assert STATE in _rules(old, new, name), template


def test_a_function_named_for_a_state_still_names_its_assignments_by_it() -> None:
    old = "def set_state(x):\n    value = x\n    store(value)\n"
    new = "def set_state(x):\n    value = x + 1\n    store(value)\n"
    assert _rules(old, new, "set_state") == {STATE}


def test_the_names_a_function_binds_in_its_own_scope() -> None:
    function = ast.parse(
        "def f():\n    global kept\n    def inner():\n        nonlocal other\n    pass\n"
    ).body[0]
    declared = declared_names(function)
    assert declared == {"kept"}
    assert local_names(declared, *_targets("state, (note, *rest) = values")) == {
        "state",
        "note",
        "rest",
    }
    assert local_names(declared, *_targets("kept = 1")) == frozenset()
    assert local_names(declared, *_targets("self.state = items[0] = 1")) == frozenset()
    # A module's or a class's names all outlive any call.
    assert local_names(None, *_targets("state = 1")) == frozenset()


def test_a_snapshot_built_without_local_names_keeps_the_rule() -> None:
    before, after = extract_symbols(JUDGE_BEFORE), extract_symbols(JUDGE_AFTER)
    old, new = (
        replace(next(item for item in side if item.qualified_name == "judge"), local=())
        for side in (before, after)
    )
    rules = set()
    for delta in compare_symbol("m.py", old, new, (WIDE_HUNK,)):
        if delta.kind == "assignment_change":
            assert "local_names" not in delta.metadata
            category, *_, rule = classify_delta(delta, RulesConfig())
            rules.add((category, rule))
    assert rules == {STATE}
