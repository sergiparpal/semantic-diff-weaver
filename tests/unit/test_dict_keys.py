"""A changed dict literal, quoted by the keys it gained, lost, and changed.

In the Action's field test, meal-manager#68's tool `SCHEMA` gained the property `date`, and its
obligation said that the module "now assigns `SCHEMA = {'description': "Retract the most recent
cook of a dish. This is the undo for register_cooked_meal: use it whe…` (it differs from what it
assigned only past the part shown)". claim-ledger's `VERDICT_TABLE` gained three keys, and its
obligation quoted the value cut where the two sides first differ: "`…passed', UNCLEAR): UNKNOWN,
('s` where it assigned `…passed', UNCLEAR): UNKNOWN, ('c`".
"""

from __future__ import annotations

import ast
from dataclasses import replace

from semantic_diff_weaver.ast_diff import analyze_ast
from semantic_diff_weaver.ast_diff.compare import compare_symbol, own_call_names
from semantic_diff_weaver.ast_diff.extract import VALUE_DIGEST_CHARS, dict_keys, extract_symbols
from semantic_diff_weaver.ast_diff.limits import MAX_DICT_KEY_DEPTH, MAX_DICT_KEYS
from semantic_diff_weaver.evidence_scenarios import (
    _rekeyed,
    changes_by_evidence,
    describe_change,
    evidence_scenarios,
)
from semantic_diff_weaver.models import (
    BehaviorChange,
    Origin,
    RiskLabel,
    ScoreExplanation,
)
from semantic_diff_weaver.semantic_candidates import build_candidates
from semantic_diff_weaver.source import SourceHunk, SourceRevisionPair

WIDE_HUNK = SourceHunk(id="hunk-001", old_start=1, old_count=400, new_start=1, new_count=400)


def _value(source: str) -> ast.expr:
    return ast.parse(source, mode="eval").body


def _paths(source: str) -> list[tuple[str, ...]]:
    return [path for path, _ in dict_keys(_value(source))]


def _module_change(old: str, new: str):
    before, after = extract_symbols(old), extract_symbols(new)
    deltas = [
        delta
        for delta in compare_symbol(
            "m.py",
            next(item for item in before if item.qualified_name == "<module>"),
            next(item for item in after if item.qualified_name == "<module>"),
            (WIDE_HUNK,),
            own_calls=own_call_names(before, after),
        )
        if delta.kind == "assignment_change"
    ]
    (delta,) = deltas
    change = describe_change(delta)
    assert change is not None
    return delta, change


def _givens(old: str, new: str) -> list[str]:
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
    changes = changes_by_evidence(deltas)
    givens: list[str] = []
    for index, candidate in enumerate(build_candidates(deltas), start=1):
        behavior = BehaviorChange(
            id=f"bc-{index:03d}",
            category=candidate.category,
            summary=candidate.summary,
            observable_impact=candidate.observable_impact,
            risk=RiskLabel.MEDIUM,
            risk_score=50,
            confidence=0.8,
            evidence=list(candidate.evidence),
            assumptions=list(candidate.assumptions),
            origin=Origin.DETERMINISTIC,
            score_explanation=ScoreExplanation(
                behavioral_impact=50,
                critical_path_weight=0,
                test_gap_weight=90,
                change_surface_weight=10,
            ),
        )
        givens.extend(item.given for item in evidence_scenarios(behavior, changes))
    return givens


def test_a_dict_literal_records_each_key_with_a_digest_of_its_value() -> None:
    keys = dict_keys(_value("{'a': 1, ('b', B): f(x), 'c': {'d': [1, 2]}}"))
    assert [path for path, _ in keys] == [("'a'",), ("('b', B)",), ("'c'", "'d'")]
    assert all(len(digest) == VALUE_DIGEST_CHARS for _, digest in keys)
    # The same value has the same digest wherever it is.
    assert dict_keys(_value("{'x': 1}"))[0][1] == dict_keys(_value("{'y': 1}"))[0][1]


def test_a_dict_unpacked_into_another_or_any_other_value_records_no_keys() -> None:
    assert dict_keys(_value("{'a': 1, **defaults}")) == ()
    assert dict_keys(_value("{'a': {'b': 1, **more}}")) == ()
    assert dict_keys(_value("dict(a=1)")) == ()
    assert dict_keys(None) == ()


def test_dicts_are_read_down_to_their_depth_and_no_further() -> None:
    nested = "1"
    for name in "edcba":
        nested = f"{{'{name}': {nested}}}"
    (path,) = _paths(nested)
    assert len(path) == MAX_DICT_KEY_DEPTH
    # An empty dict is a value of its own, not a level of keys.
    assert _paths("{'a': {}}") == [("'a'",)]


def test_a_dict_with_too_many_keys_records_none() -> None:
    items = ", ".join(f"'k{index}': {index}" for index in range(MAX_DICT_KEYS + 1))
    assert dict_keys(_value(f"{{{items}}}")) == ()
    fits = ", ".join(f"'k{index}': {index}" for index in range(MAX_DICT_KEYS))
    assert len(dict_keys(_value(f"{{{fits}}}"))) == MAX_DICT_KEYS


def test_a_key_is_redacted_before_it_is_recorded() -> None:
    token = "ghp_" + "a" * 36
    ((path, _),) = dict_keys(_value(f"{{'{token}': 1}}"))
    assert token not in path[0]


def test_the_keys_a_changed_dict_gained_lost_and_changed() -> None:
    old = "TABLE = {'a': 1, 'b': 2, 'c': {'d': 3}}\n"
    new = "TABLE = {'a': 1, 'b': 20, 'e': {'f': 4, 'g': 5}}\n"
    delta, change = _module_change(old, new)
    assert delta.metadata["rekeyed"] == [
        # A dict that came or went whole is named by its own key.
        ["TABLE", [["'e'"]], 1, [["'c'"]], 1, [["'b'"]], 1]
    ]
    (rekeyed,) = change.rekeyed
    assert rekeyed.paths(rekeyed.added) == ["TABLE['e']"]


def test_keys_alike_on_both_sides_say_nothing_changed_in_them() -> None:
    # The same keys and values in another order: no key says what changed.
    old = "TABLE = {'a': 1, 'b': 2}\nOTHER = 1\n"
    new = "TABLE = {'b': 2, 'a': 1}\nOTHER = 2\n"
    delta, change = _module_change(old, new)
    assert "rekeyed" not in delta.metadata
    assert change.rekeyed == ()


def test_a_target_assigned_twice_on_a_side_is_not_read_key_by_key() -> None:
    old = "TABLE = {'a': 1}\nTABLE = {'b': 1}\n"
    new = "TABLE = {'a': 2}\nTABLE = {'b': 2}\n"
    delta, _ = _module_change(old, new)
    assert "rekeyed" not in delta.metadata


def test_a_schema_that_gained_a_property_is_quoted_by_its_keys() -> None:
    description = "Retract the most recent cook of a dish, " * 4
    old = (
        f"SCHEMA = {{'description': '{description}', 'properties': "
        "{'dish_name': {'type': 'string'}}}\n"
    )
    new = (
        f"SCHEMA = {{'description': '{description}Or the one of a date.', 'properties': "
        "{'dish_name': {'type': 'string'}, 'date': {'type': 'string'}}}\n"
    )
    assert any(
        given.startswith(
            "The top-level code of `m.py` now assigns `SCHEMA` with "
            "`SCHEMA['properties']['date']` added; `SCHEMA['description']` changed"
        )
        for given in _givens(old, new)
    ), _givens(old, new)


def test_a_table_that_gained_keys_names_them_and_how_many_more() -> None:
    old = "TABLE = {('a', NONE): 1, ('b', NONE): 2}\n"
    new = (
        "TABLE = {('a', NONE): 1, ('b', NONE): 2, ('a', EARLIER): 3, ('b', EARLIER): 3, "
        "('c', EARLIER): 3}\n"
    )
    assert any(
        given.startswith(
            "The top-level code of `m.py` now assigns `TABLE` with `TABLE[('a', EARLIER)]`, "
            "`TABLE[('b', EARLIER)]`, and 1 more added"
        )
        for given in _givens(old, new)
    ), _givens(old, new)


def test_rekeyed_metadata_out_of_shape_says_nothing() -> None:
    assert _rekeyed(None) == ()
    assert _rekeyed([["TABLE", [["'a'"]], 1, [], 0, []]]) == ()
    assert _rekeyed([["", [], 0, [], 0, [], 0]]) == ()
    assert _rekeyed([["TABLE", [[1]], 1, [], 0, [], 0]]) == ()
    assert _rekeyed(["TABLE"]) == ()
    assert _rekeyed([["TABLE", "'a'", 1, [], 0, [], 0]]) == ()


def test_a_snapshot_built_without_keys_reads_no_dict_key_by_key() -> None:
    before, after = extract_symbols("TABLE = {'a': 1}\n"), extract_symbols("TABLE = {'a': 2}\n")
    old, new = (
        replace(next(item for item in side if item.qualified_name == "<module>"), keys=())
        for side in (before, after)
    )
    (delta,) = compare_symbol("m.py", old, new, (WIDE_HUNK,))
    assert "rekeyed" not in delta.metadata
