"""A value the symbol held before the change is not told as new, nor one it still holds as gone.

In the Action's field test, claim-ledger 9841daa gave `commits` a second `return False`, and its
obligation said that `commits` "now also returns `False`". A note on an earlier one, e4da52e's
"`run` now also returns `2`", said that the code 2 was there already. The delta tells how many more
times one side holds a value, and the sentence was written as if the other side held none.
"""

from __future__ import annotations

import pytest

from semantic_diff_weaver.ast_diff import analyze_ast
from semantic_diff_weaver.ast_diff.limits import MAX_CHANGED_VALUE_CHARS, MAX_CHANGED_VALUES
from semantic_diff_weaver.evidence_scenarios import (
    Change,
    changes_by_evidence,
    evidence_scenarios,
)
from semantic_diff_weaver.models import (
    BehaviorCategory,
    BehaviorChange,
    Evidence,
    Origin,
    RiskLabel,
    ScoreExplanation,
)
from semantic_diff_weaver.source import SourceHunk, SourceRevisionPair
from semantic_diff_weaver.taxonomy import Scenario

WIDE_HUNK = SourceHunk(id="hunk-001", old_start=1, old_count=400, new_start=1, new_count=400)


def _changes(old: str, new: str) -> dict[str, Change]:
    """What changed between two versions of a module, by kind."""
    pair = SourceRevisionPair(
        path="m.py",
        old_path="m.py",
        new_path="m.py",
        hunks=(WIDE_HUNK,),
        old_text=old,
        new_text=new,
    )
    changes = changes_by_evidence(analyze_ast([pair]).deltas)
    return {change.kind: change for change in changes.values()}


def _scenario(
    change: Change, category: BehaviorCategory = BehaviorCategory.UNKNOWN, new: str | None = None
) -> Scenario:
    """The first scenario of a finding on `f` that rests on one change."""
    behavior = BehaviorChange(
        id="bc-001",
        category=category,
        summary="summary",
        observable_impact="impact",
        risk=RiskLabel.MEDIUM,
        risk_score=50,
        confidence=0.8,
        evidence=[Evidence(id="ev-001", path="m.py", symbol="f", kind=change.kind, new=new)],
        assumptions=[],
        origin=Origin.DETERMINISTIC,
        score_explanation=ScoreExplanation(
            behavioral_impact=50,
            critical_path_weight=0,
            test_gap_weight=90,
            change_surface_weight=10,
        ),
    )
    scenarios = evidence_scenarios(behavior, {"ev-001": change})
    assert scenarios is not None
    return scenarios[0]


def _given(old: str, new: str, kind: str) -> str:
    return _scenario(_changes(_function(old), _function(new))[kind]).given


def _function(body: str) -> str:
    return "def f(x, y):\n" + "".join(f"    {line}\n" for line in body.split("\n"))


ONE_FALSE = "if x:\n    return False\nreturn y"
TWO_FALSE = "if x:\n    return False\nif y:\n    return False\nreturn y"
THREE_FALSE = (
    "if x:\n    return False\nif y:\n    return False\nif x.y:\n    return False\nreturn y"
)
FALSE_AND_NONE = "if x:\n    return False\nif y:\n    return None\nreturn y"


@pytest.mark.parametrize(
    ("before", "after", "given"),
    [
        pytest.param(
            ONE_FALSE, TWO_FALSE, "`f` now returns `False` in one more place", id="once-more"
        ),
        pytest.param(
            ONE_FALSE, THREE_FALSE, "`f` now returns `False` in more places", id="twice-more"
        ),
        pytest.param(
            TWO_FALSE, ONE_FALSE, "`f` now returns `False` in one place fewer", id="once-less"
        ),
        pytest.param(
            THREE_FALSE, ONE_FALSE, "`f` now returns `False` in fewer places", id="twice-less"
        ),
        # A value one side alone holds is told as it was.
        pytest.param("return y", ONE_FALSE, "`f` now also returns `False`", id="new"),
        pytest.param("return y", TWO_FALSE, "`f` now also returns `False`", id="new-twice"),
        pytest.param(ONE_FALSE, "return y", "`f` no longer returns `False`", id="gone"),
        pytest.param(TWO_FALSE, "return y", "`f` no longer returns `False`", id="gone-twice"),
        # One value new and another held before, whichever the code writes first.
        pytest.param(
            ONE_FALSE,
            FALSE_AND_NONE + "\nreturn False",
            "`f` now also returns `None`, and `False` in one more place",
            id="new-and-once-more",
        ),
        pytest.param(
            FALSE_AND_NONE + "\nreturn False",
            ONE_FALSE,
            "`f` no longer returns `None`, and returns `False` in one place fewer",
            id="gone-and-once-less",
        ),
        # What replaced another value at one place says so, as before.
        pytest.param(
            FALSE_AND_NONE,
            TWO_FALSE,
            "`f` now returns `False` where it returned `None`",
            id="replaced",
        ),
    ],
)
def test_a_returned_value_is_new_or_gone_only_where_the_other_side_has_none(
    before: str, after: str, given: str
) -> None:
    assert _given(before, after, "return_change") == given


@pytest.mark.parametrize(
    ("kind", "before", "after", "said"),
    [
        pytest.param("call_change", "x.a()", "x.a()\nx.a()", "calls `x.a()`", id="call"),
        pytest.param(
            "comparison_change",
            "y = x < 5",
            "y = x < 5\ny = x < 5",
            "compares `x < 5`",
            id="comparison",
        ),
        pytest.param(
            "condition_change",
            "if x:\n    y = 1",
            "if x:\n    y = 1\nif x:\n    y = 2",
            "tests `x`",
            id="condition",
        ),
        pytest.param("assignment_change", "y = 1", "y = 1\ny = 1", "assigns `y = 1`", id="assign"),
        pytest.param(
            "loop_change",
            "for i in x:\n    pass",
            "for i in x:\n    pass\nfor i in x:\n    pass",
            "runs the loop `for i in x`",
            id="loop",
        ),
        pytest.param(
            "context_manager_change",
            "with x:\n    pass",
            "with x:\n    pass\nwith x:\n    pass",
            "enters `x`",
            id="with",
        ),
        pytest.param(
            "raise_change",
            "if x:\n    raise KeyError(x)",
            "if x:\n    raise KeyError(x)\nif y:\n    raise KeyError(x)",
            "raises `KeyError(x)`",
            id="raise",
        ),
        pytest.param(
            "exception_handler_change",
            "try:\n    x()\nexcept OSError:\n    pass",
            "try:\n    x()\nexcept OSError:\n    pass\ntry:\n    y()\nexcept OSError:\n    pass",
            "handles `OSError`",
            id="handler",
        ),
    ],
)
def test_every_kind_of_change_says_so(kind: str, before: str, after: str, said: str) -> None:
    assert _given(before, after, kind) == f"`f` now {said} in one more place"
    # A symbol that still raises something says what: here, what it raises in one place fewer.
    fewer = _given(after, before, kind)
    assert fewer.startswith(f"`f` now {said} in one place fewer")


def test_a_removed_raise_still_held_names_what_is_raised() -> None:
    before = "if x:\n    raise KeyError(x)\nif y:\n    raise KeyError(x)"
    change = _changes(_function(before), _function("if x:\n    raise KeyError(x)"))["raise_change"]
    scenario = _scenario(change, BehaviorCategory.ERROR_HANDLING, "KeyError(x)")
    assert scenario.given == (
        "`f` now raises `KeyError(x)` in one place fewer; it still raises `KeyError(x)`"
    )


def test_a_bare_raise_held_before_raises_again_in_one_more_place() -> None:
    once = "try:\n    x()\nexcept OSError:\n    raise"
    twice = once + "\ntry:\n    y()\nexcept KeyError:\n    raise"
    assert _given(once, twice, "raise_change") == (
        "`f` now raises again what it caught in one more place"
    )


def _calls(*names: str, before: tuple[str, ...] = (), unseen: int = 0) -> str:
    """What a change that added calls says, those of `before` made already."""
    added = tuple(f"{name}()" for name in names)
    held = tuple(f"{name}()" for name in before)
    change = Change(
        kind="call_change", added=added, added_total=len(added) + unseen, held_before=held
    )
    return _scenario(change).given


def _calls_gone(*names: str, after: tuple[str, ...] = (), unseen: int = 0) -> str:
    """What a change that removed calls says, those of `after` made still."""
    removed = tuple(f"{name}()" for name in names)
    held = tuple(f"{name}()" for name in after)
    change = Change(
        kind="call_change", removed=removed, removed_total=len(removed) + unseen, held_after=held
    )
    return _scenario(change).given


def test_new_values_are_quoted_before_those_held_already() -> None:
    assert _calls("a", "b", "c", before=("a",)) == "`f` now also calls `b()`, `c()`, and 1 more"
    assert (
        _calls("a", "b", before=("a",)) == "`f` now also calls `b()`, and `a()` in one more place"
    )
    assert _calls("a", "b", before=("a", "b")) == "`f` now calls `a()` and `b()` in more places"


def test_values_gone_are_quoted_before_those_still_held() -> None:
    assert _calls_gone("a", "b", "c", after=("a",)) == (
        "`f` no longer calls `b()`, `c()`, and 1 more"
    )
    assert (
        _calls_gone("a", "b", after=("a", "b")) == "`f` now calls `a()` and `b()` in fewer places"
    )


def test_what_is_not_quoted_is_counted() -> None:
    assert _calls("a", "b", "c", before=("a", "b", "c")) == (
        "`f` now calls `a()` and `b()` in more places, with 1 more added"
    )
    assert _calls("a", "b", "c", before=("a", "b")) == (
        "`f` now also calls `c()`, and `a()` in one more place, with 1 more added"
    )
    assert _calls_gone("a", "b", "c", after=("a", "b", "c")) == (
        "`f` now calls `a()` and `b()` in fewer places, with 1 more removed"
    )
    # Values the delta counted and did not show may be the same one again: no count of places.
    assert (
        _calls("a", before=("a",), unseen=2)
        == "`f` now calls `a()` in more places, with 2 more added"
    )
    assert _calls_gone("a", after=("a",), unseen=2) == (
        "`f` now calls `a()` in fewer places, with 2 more removed"
    )


def test_a_handler_still_held_elsewhere_is_gone_only_from_one_place() -> None:
    guarded = "try:\n    {}()\nexcept OSError:\n    pass"
    both = f"{guarded.format('x')}\n{guarded.format('y')}"
    one = f"{guarded.format('x')}\ny()"

    def scenario(after: str) -> Scenario:
        change = _changes(_function(both), _function(after))["exception_handler_change"]
        return _scenario(change, BehaviorCategory.ERROR_HANDLING)

    assert scenario(one).title == "Verify what propagates where `f` no longer handles the exception"
    assert scenario(one).given == "`f` now handles `OSError` in one place fewer"
    assert scenario("x()\ny()").title == (
        "Verify what propagates now that `f` no longer handles the exception"
    )


def test_a_call_still_made_elsewhere_is_gone_only_from_one_place() -> None:
    twice = "if x:\n    requests.get(y)\nrequests.get(y)"

    def scenario(after: str) -> Scenario:
        change = _changes(_function(twice), _function(after))["call_change"]
        return _scenario(change, BehaviorCategory.DEPENDENCY_INTERACTION)

    once = scenario("if x:\n    pass\nrequests.get(y)")
    assert once.given == "`f` now calls `requests.get(y)` in one place fewer"
    assert once.then == "The call no longer happens there, and what takes its place is asserted"
    never = scenario("if x:\n    pass")
    assert never.given == "`f` no longer calls `requests.get(y)`"
    assert never.then == "The call no longer happens, and what takes its place is asserted"


@pytest.mark.parametrize(
    ("category", "kind", "then"),
    [
        pytest.param(
            BehaviorCategory.UNKNOWN,
            "condition_change",
            "Each gets the outcome intended now that the condition is gone{}, which is asserted",
            id="condition",
        ),
        pytest.param(
            BehaviorCategory.VALIDATION,
            "condition_change",
            "Each gets the outcome intended now that the condition is gone{}, which is asserted",
            id="validation",
        ),
        pytest.param(
            BehaviorCategory.BOUNDARY,
            "comparison_change",
            "Each gets the outcome intended now that nothing{} tells them apart, which is asserted",
            id="boundary",
        ),
    ],
)
def test_what_is_gone_from_one_place_is_not_said_to_be_gone(
    category: BehaviorCategory, kind: str, then: str
) -> None:
    twice = "if x < 5:\n    y = 1\nif x < 5:\n    y = 2"
    fewer = _changes(_function(twice), _function("if x < 5:\n    y = 1\ny = 2"))[kind]
    assert _scenario(fewer, category).then == then.format(" there")
    gone = _changes(_function(twice), _function("y = 1\ny = 2"))[kind]
    assert _scenario(gone, category).then == then.format("")


def test_whose_code_a_call_is_does_not_read_as_where_it_is_made() -> None:
    helper = "def g(x):\n    return x\n\n\n"
    once, twice = _function("g(x)\nreturn y"), _function("g(x)\ng(x)\nreturn y")

    def given(old: str, new: str) -> str:
        return _scenario(_changes(helper + old, helper + new)["call_change"]).given

    assert given(once, twice) == (
        "`f` now calls `g(x)` in one more place; what it calls is its own project's code"
    )
    assert given(_function("return y"), once) == (
        "`f` now also calls `g(x)`, its own project's code"
    )


def test_a_value_that_only_reads_like_one_held_before_is_new() -> None:
    long = "a" * MAX_CHANGED_VALUE_CHARS
    held, other = f"x.{long}_one()", f"x.{long}_two()"
    change = _changes(_function(held), _function(f"{held}\n{held}\n{other}"))["call_change"]
    # Cut, the two read alike, and one of them is new.
    assert change.added[0] == change.added[1]
    assert change.held_before == ()


def test_a_withheld_value_is_held_before_only_when_it_is_the_same_one() -> None:
    def calls(*secrets: str) -> str:
        return _function("\n".join(f"x.login(password='{secret}')" for secret in secrets))

    again = _changes(calls("hunter2-alpha"), calls("hunter2-alpha", "hunter2-alpha"))
    assert again["call_change"].held_before == again["call_change"].added
    other = _changes(calls("hunter2-alpha"), calls("hunter2-alpha", "hunter2-omega"))
    assert other["call_change"].held_before == ()
    for changes in (again, other):
        assert "hunter2" not in repr(changes)


def test_only_the_values_shown_are_told_apart() -> None:
    body = "\n".join(f"x.a{index}()" for index in range(MAX_CHANGED_VALUES + 3))
    change = _changes(_function(body), _function(f"{body}\n{body}"))["call_change"]
    assert change.held_before == change.added
    assert len(change.added) == MAX_CHANGED_VALUES
    assert (
        _scenario(change).given
        == "`f` now calls `x.a0()` and `x.a1()` in more places, with 5 more added"
    )
