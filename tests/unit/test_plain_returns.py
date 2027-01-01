"""A changed return that gives a boolean, a number, or `None` is not asked for fields or a shape.

In the Action's field test, claim-ledger 9841daa gave `commits` a second `return False`, and its
obligation asked that "the returned value, its type, fields, and shape included, is asserted
exactly". The user's note said that what changed there is behavior, and not the return's type. Notes
on two other findings do ask that a boolean's type be checked, so the type stays.
"""

from __future__ import annotations

import ast

import pytest

from semantic_diff_weaver.ast_diff import analyze_ast
from semantic_diff_weaver.ast_diff.extract import plain_annotation, plain_value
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

WIDE_HUNK = SourceHunk(id="hunk-001", old_start=1, old_count=400, new_start=1, new_count=400)
PLAIN = "The returned value, its type included, is asserted exactly"
SHAPED = "The returned value, its type, fields, and shape included, is asserted exactly"


def _return_change(old: str, new: str) -> Change:
    pair = SourceRevisionPair(
        path="m.py",
        old_path="m.py",
        new_path="m.py",
        hunks=(WIDE_HUNK,),
        old_text=old,
        new_text=new,
    )
    changes = changes_by_evidence(analyze_ast([pair]).deltas).values()
    (change,) = [change for change in changes if change.kind == "return_change"]
    return change


def _then(change: Change) -> str:
    """What the obligation of a finding on `f` that rests on one changed return asserts."""
    behavior = BehaviorChange(
        id="bc-001",
        category=BehaviorCategory.OUTPUT_CONTRACT,
        summary="summary",
        observable_impact="impact",
        risk=RiskLabel.MEDIUM,
        risk_score=50,
        confidence=0.8,
        evidence=[Evidence(id="ev-001", path="m.py", symbol="f", kind=change.kind)],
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
    (scenario,) = scenarios
    return scenario.then


def _function(body: str, returns: str = "", *, keyword: str = "def") -> str:
    lines = "".join(f"    {line}\n" for line in body.split("\n"))
    return f"{keyword} f(x, y){returns}:\n{lines}"


GUARDED = "if x:\n    return {}\nreturn {}"


@pytest.mark.parametrize(
    ("before", "after", "then"),
    [
        # claim-ledger's `commits`, and its `run`'s exit codes.
        pytest.param("return True", GUARDED.format("False", "True"), PLAIN, id="boolean"),
        pytest.param("return 0", GUARDED.format("2", "0"), PLAIN, id="exit-code"),
        pytest.param("return x", "return not x", PLAIN, id="negated"),
        # What the change added is what its input reaches, whatever the other returns are.
        pytest.param(
            "return {'x': x}", GUARDED.format("None", "{'x': x}"), PLAIN, id="none-beside-a-dict"
        ),
        pytest.param(
            GUARDED.format("None", "0"),
            "if x:\n    return None\nif y:\n    return {'x': x}\nreturn 0",
            SHAPED,
            id="a-dict-beside-none",
        ),
        pytest.param(
            GUARDED.format("None", "0"), GUARDED.format("[]", "1"), SHAPED, id="one-of-two-plain"
        ),
        # Where the change only removed returns, its input now reaches one that is left.
        pytest.param(GUARDED.format("None", "0"), "return 0", PLAIN, id="a-number-is-left"),
        pytest.param(
            GUARDED.format("None", "{'x': x}"), "return {'x': x}", SHAPED, id="a-dict-is-left"
        ),
        pytest.param("x()\nreturn None", "x()", SHAPED, id="no-return-is-left"),
        # A handler's string holds JSON, whose fields the user's notes ask for.
        pytest.param("return 'a'", "return 'b'", SHAPED, id="string"),
        pytest.param("return x", "return y", SHAPED, id="unknown"),
        # What a generator hands to `yield from`. Its bare `return` is `test_generator_returns`'s.
        pytest.param("yield x\nreturn x", "yield x\nreturn y", SHAPED, id="yields"),
    ],
)
def test_a_changed_return_asks_for_fields_only_where_it_may_have_them(
    before: str, after: str, then: str
) -> None:
    assert _then(_return_change(_function(before), _function(after))) == then


@pytest.mark.parametrize("keyword", ["def", "async def"])
@pytest.mark.parametrize(
    ("returns", "then"),
    [
        (" -> bool", PLAIN),
        (" -> 'int | None'", PLAIN),
        (" -> dict", SHAPED),
        (" -> str", SHAPED),
        ("", SHAPED),
    ],
)
def test_the_annotation_settles_what_the_code_does_not(
    returns: str, then: str, keyword: str
) -> None:
    old, new = (_function(f"return {name}", returns, keyword=keyword) for name in "xy")

    assert _then(_return_change(old, new)) == then


def test_two_values_that_read_alike_once_cut_are_plain_only_where_both_are() -> None:
    # Each is recorded as far as 500 characters, where the two still read the same.
    long = " and ".join(["x is None"] * 60)
    old = _function("return 0")

    plain = _return_change(old, _function(f"if x:\n    return {long}\nreturn {long} and not y"))
    either = _return_change(old, _function(f"if x:\n    return {long}\nreturn {long} and y"))

    assert (_then(plain), _then(either)) == (PLAIN, SHAPED)


def test_a_method_and_a_nested_function_are_read_as_their_own() -> None:
    old = (
        "class C:\n    def m(self, x):\n        def g(y):\n            return y\n        return 0\n"
    )
    nested = _return_change(old, old.replace("return y", "return y is None"))
    method = _return_change(old, old.replace("return 0", "return g"))

    assert (_then(nested), _then(method)) == (PLAIN, SHAPED)


@pytest.mark.parametrize(
    ("code", "plain"),
    [
        ("None", True),
        ("True", True),
        ("-1", True),
        ("2.5", True),
        ("not x", True),
        ("x is None", True),
        ("x not in y", True),
        ("x in y in z", True),
        ("len(x) + 1", True),
        ("isinstance(x, y) and x is not y", True),
        ("0 if x == y else 1", True),
        ("bool(x == y)", True),
        # An array, a column, or a query defines these, and gives one of its own.
        ("x == y", False),
        ("x < 1", False),
        ("x is y == z", False),
        ("-x", False),
        ("x and y is None", False),
        ("x if y else None", False),
        ("len(x) + y", False),
        ("x.any()", False),
        ("sum(x)", False),
        ("'a'", False),
        ("b'a'", False),
        ("f'{x}'", False),
        ("...", False),
        ("1j", False),
        ("(1, 2)", False),
        ("[x is None]", False),
        ("await x", False),
        ("lambda: 0", False),
    ],
)
def test_a_value_is_plain_only_where_its_code_settles_it(code: str, plain: bool) -> None:
    assert plain_value(ast.parse(code, mode="eval").body) is plain


def test_a_bare_return_gives_none() -> None:
    assert plain_value(None)


@pytest.mark.parametrize(
    ("annotation", "plain"),
    [
        ("bool", True),
        ("None", True),
        ("int | float | None", True),
        ("Optional[bool]", True),
        ("t.Optional[int]", True),
        ("'bool'", True),
        ("'int | None'", True),
        ("str", False),
        ("bool | str", False),
        ("Optional[dict]", False),
        ("'dict | None'", False),
        ("''", False),
        ("list[int]", False),
        ("Literal[1]", False),
        ("bool & int", False),
        ("np.bool", False),
        ("1", False),
        pytest.param("'" + "|".join(["int"] * 30) + "'", False, id="longer-than-any"),
    ],
)
def test_an_annotation_is_plain_only_where_every_type_it_names_is(
    annotation: str, plain: bool
) -> None:
    assert plain_annotation(ast.parse(annotation, mode="eval").body) is plain


def test_no_annotation_settles_nothing() -> None:
    assert not plain_annotation(None)
