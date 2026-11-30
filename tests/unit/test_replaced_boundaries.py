"""A boundary that a comparison of another kind replaced, and one test written twice.

In the Action's field test on claim-ledger's push edf8501, `_patterns` came to test
`decided.position not in {…}` where it tested `decided_in < row['turn_number']`. Its obligations
asked for an input exactly at the boundary, and for inputs just below and just above it: the new
comparison is a membership, which has neither. And `_misplacement` came to test
`turn_of not in turns`: one obligation said that it "now compares" it where it compared another,
and one that it "now also tests" it, both asking for both outcomes of the changed condition.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from semantic_diff_weaver.ast_diff import analyze_ast
from semantic_diff_weaver.ast_diff.compare import compares_now
from semantic_diff_weaver.ast_diff.extract import extract_symbols
from semantic_diff_weaver.config import WeaverConfig
from semantic_diff_weaver.evidence_scenarios import _operators, changes_by_evidence, contexts_of
from semantic_diff_weaver.models import (
    BehaviorCategory,
    BehaviorChange,
    Origin,
    Presentation,
    RiskLabel,
    ScoreExplanation,
)
from semantic_diff_weaver.obligations import generate_obligations
from semantic_diff_weaver.semantic_candidates import build_candidates
from semantic_diff_weaver.source import SourceHunk, SourceRevisionPair

if TYPE_CHECKING:
    from semantic_diff_weaver.models import TestObligation

WIDE_HUNK = SourceHunk(id="hunk-001", old_start=1, old_count=400, new_start=1, new_count=400)


def _analysis(old: str, new: str) -> tuple[list[BehaviorChange], list[TestObligation]]:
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
        contexts=contexts_of(behaviors, changes, None),
    )
    return behaviors, obligations


def _boundary_titles(old: str, new: str) -> list[str]:
    behaviors, obligations = _analysis(old, new)
    ids = {item.id for item in behaviors if item.category is BehaviorCategory.BOUNDARY}
    assert ids
    return [item.title for item in obligations if ids & set(item.behavior_change_ids)]


ORDERED = (
    "def f(item, own):\n    if item.turn < own.turn:\n        return 'earlier'\n    return 'now'\n"
)


def test_a_membership_that_replaced_an_ordering_asks_for_what_it_tells_apart() -> None:
    new = ORDERED.replace("item.turn < own.turn", "item.position not in own.positions")
    behaviors, obligations = _analysis(ORDERED, new)
    ids = {item.id for item in behaviors if item.category is BehaviorCategory.BOUNDARY}
    (obligation,) = [item for item in obligations if ids & set(item.behavior_change_ids)]
    assert obligation.title == "Exercise the comparison that replaced the boundary in `f`"
    assert obligation.given == (
        "`f` now compares `item.position not in own.positions` where it compared "
        "`item.turn < own.turn`; inputs sit on each side of that former boundary, and the new "
        "comparison holds for one and not for another"
    )
    assert obligation.then == "Each gets the outcome the new comparison gives it, which is asserted"
    assert not any("just below" in item.given for item in obligations)


def test_an_ordering_that_replaced_an_ordering_keeps_both_sides_of_the_boundary() -> None:
    new = ORDERED.replace("item.turn < own.turn", "item.turn <= own.turn")
    assert _boundary_titles(ORDERED, new) == [
        "Exercise the exact changed boundary in `f`",
        "Exercise either side of the changed boundary in `f`",
    ]


def test_a_boundary_given_up_beside_another_change_keeps_both_sides_of_it() -> None:
    """meal-manager#68's handler stopped comparing `cooked_on > date.today()`, which moved to a
    helper, as its `raw_date is None` became `given is None`: two values gave way to one, and the
    boundary went elsewhere rather than to what was added."""
    old = (
        "def f(raw, today):\n    if raw is None:\n        return 0\n"
        "    if raw > today:\n        return 1\n    return 2\n"
    )
    new = "def f(raw, today):\n    if parse(raw) is None:\n        return 0\n    return 2\n"
    assert _boundary_titles(old, new) == [
        "Exercise the exact changed boundary in `f`",
        "Exercise either side of the changed boundary in `f`",
    ]


def test_an_equality_that_may_still_compare_a_length_keeps_both_sides_of_it() -> None:
    """more-itertools's `numeric_range.__eq__` came to compare `len_self != other._len` where it
    compared `len_self != len(other)`: no `len(...)` tells the probe that `_len` is a length, but
    the comparison tests no membership, so its boundary is not called replaced."""
    old = "def f(self, other):\n    if len(self) != len(other):\n        return False\n    return True\n"
    new = old.replace("len(self) != len(other)", "len(self) != other._len")
    assert _boundary_titles(old, new) == [
        "Exercise the exact changed boundary in `f`",
        "Exercise either side of the changed boundary in `f`",
    ]


def test_a_comparison_s_operators_are_read_from_where_extraction_tags_them() -> None:
    assert _operators("x < y <= z [Lt,LtE]") == {"Lt", "LtE"}
    assert _operators("decided.position not in {…} [NotIn]") == {"NotIn"}
    # Cut before its tag, a comparison names no operator, and no membership.
    assert _operators("a_comparison_cut_before_its_tag") == frozenset()


def test_whether_the_new_side_compares_a_boundary_is_read_from_its_changed_values() -> None:
    (before,) = [item for item in extract_symbols(ORDERED) if item.qualified_name == "f"]
    member = ORDERED.replace("item.turn < own.turn", "item.position not in own.positions")
    (after,) = [item for item in extract_symbols(member) if item.qualified_name == "f"]
    assert compares_now(before, after, "comparisons") is False
    assert compares_now(after, before, "comparisons") is True
    # A side that recorded no probe says nothing either way.
    assert compares_now(before, replace(after, probes={}), "conditions") is None


def test_one_test_written_from_a_comparison_and_from_its_condition_is_one_obligation() -> None:
    """The removed comparison fed the returned value, so its finding names a category, and the
    added condition alone does not, so it is a finding of its own."""
    old = (
        "def f(rows, commits):\n    out = []\n    for row in rows:\n"
        "        out.append(row.get('turn') in commits)\n    return out\n"
    )
    new = (
        "def f(rows, commits):\n    out = []\n    for row in rows:\n"
        "        turn_of = row.get('turn')\n        if turn_of not in commits:\n            continue\n"
        "        out.append(True)\n    return out\n"
    )
    behaviors, obligations = _analysis(old, new)
    title = "Exercise both outcomes of the changed condition in `f`"
    (obligation,) = [item for item in obligations if item.title == title]
    # The Given that quotes more says it, and the obligation covers both findings.
    assert obligation.given == (
        "`f` now compares `turn_of not in commits` where it compared `row.get('turn') in commits`"
    )
    quoting = {
        item.id
        for item in behaviors
        if {evidence.kind for evidence in item.evidence} & {"comparison_change", "condition_change"}
    }
    assert len(quoting) == 2
    assert quoting <= set(obligation.behavior_change_ids)


def test_tests_that_quote_different_values_stay_apart() -> None:
    old = (
        "def f(a, b):\n    if a.ready:\n        return 1\n    if b.ready:\n        return 2\n"
        "    return 0\n"
    )
    new = old.replace("a.ready", "a.done").replace("b.ready", "b.done")
    _, obligations = _analysis(old, new)
    givens = [item.given for item in obligations if "changed condition" in item.title]
    assert len(givens) == len(set(givens))
