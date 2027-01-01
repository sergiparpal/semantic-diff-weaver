"""A `return` without a value in a generator ends its iteration, and gives its caller nothing.

An obligation said of black's `generate_ignored_nodes`, which gained one, that it "now returns `None`
in one more place", and asked that "the returned value" be asserted. Calling it gives an iterator
whichever `return` it reaches, so what a test can assert is what it yields up to there. The user
chose the text that says so in 3 of 3 pairs, judged blind.
"""

from __future__ import annotations

import pytest

from semantic_diff_weaver.ast_diff import analyze_ast
from semantic_diff_weaver.ast_diff.extract import extract_symbols
from semantic_diff_weaver.evidence_scenarios import (
    Change,
    Scenario,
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


def _scenario(old: str, new: str) -> Scenario:
    """What a finding on `f` that rests on its changed return asks for."""
    change = _return_change(old, new)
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
    return scenario


def _function(body: str, *, keyword: str = "def", decorator: str = "") -> str:
    lines = "".join(f"    {line}\n" for line in body.split("\n"))
    return f"{decorator}{keyword} f(x, y):\n{lines}"


PLAIN = "yield x\nyield y"
GUARDED = "yield x\nif x:\n    return\nyield y"
TWICE = "yield x\nif x:\n    return\nif y:\n    return None\nyield y"


@pytest.mark.parametrize("keyword", ["def", "async def"])
def test_a_generator_that_gains_a_return_is_asked_for_what_it_yields_up_to_there(
    keyword: str,
) -> None:
    old, new = (_function(body, keyword=keyword) for body in (PLAIN, GUARDED))
    scenario = _scenario(old, new)
    assert scenario.title == "Assert what `f` yields where it now ends"
    assert scenario.given == "`f` now ends at one more `return`"
    assert scenario.when == "`f` is iterated to its end with input that reaches the added `return`"
    assert scenario.then == "What it yields up to there, and nothing after it, is asserted"


def test_a_generator_that_loses_a_return_is_asked_for_what_it_yields_past_it() -> None:
    scenario = _scenario(_function(GUARDED), _function(PLAIN))
    assert scenario.title == "Assert what `f` yields where it no longer ends"
    assert scenario.given == "`f` now ends at one fewer `return`"
    assert scenario.when == (
        "`f` is iterated to its end with input that reached the removed `return`"
    )
    assert scenario.then == "What it yields past that point is asserted"


@pytest.mark.parametrize(
    ("before", "after", "given"),
    [
        pytest.param(PLAIN, TWICE, "`f` now ends at 2 more `return`s", id="two-more"),
        pytest.param(TWICE, PLAIN, "`f` now ends at 2 fewer `return`s", id="two-fewer"),
        # It ended at one already, and ends at one more.
        pytest.param(GUARDED, TWICE, "`f` now ends at one more `return`", id="another"),
        # One more than an obligation quotes of a change's values, all counted.
        pytest.param(
            PLAIN,
            "\n".join(["yield x", *(f"if x == {n}:\n    return" for n in range(12)), "yield y"]),
            "`f` now ends at 12 more `return`s",
            id="a-dozen",
        ),
        pytest.param(
            "yield from x",
            "if y:\n    return\nyield from x",
            "`f` now ends at one more `return`",
            id="yields-from",
        ),
        # Where it gives `yield from` a value too, the added `return` still gives none.
        pytest.param(
            "yield x\nreturn y",
            "yield x\nif x:\n    return\nreturn y",
            "`f` now ends at one more `return`",
            id="beside-a-value",
        ),
    ],
)
def test_the_returns_a_generator_gains_or_loses_are_counted(
    before: str, after: str, given: str
) -> None:
    assert _scenario(_function(before), _function(after)).given == given


@pytest.mark.parametrize(
    ("before", "after"),
    [
        # A value, which `yield from` gives to the code that delegates to it.
        pytest.param(PLAIN, "yield x\nif x:\n    return y\nyield y", id="a-value"),
        pytest.param(
            PLAIN, "yield x\nif x:\n    return\nif y:\n    return x\nyield y", id="a-value-too"
        ),
        pytest.param("yield x\nreturn y", "yield x\nreturn", id="a-value-before"),
        # The same values in other places: it ends at as many as it did.
        pytest.param(
            "yield x\nif x:\n    return y\nif y:\n    return\nyield y",
            "yield x\nif x:\n    return\nif y:\n    return y\nyield y",
            id="in-another-order",
        ),
        # No generator on one side: calling it gave a value, or ran it.
        pytest.param("save(x)", "if x:\n    return\nyield y", id="a-generator-now"),
        pytest.param("yield x", "if x:\n    return\nsave(y)", id="a-generator-before"),
        # What a nested function yields is its own.
        pytest.param(
            "def items():\n    yield x\nsave(items)",
            "def items():\n    yield x\nif y:\n    return\nsave(items)",
            id="nested",
        ),
    ],
)
def test_any_other_changed_return_is_still_asked_for_as_a_value(before: str, after: str) -> None:
    scenario = _scenario(_function(before), _function(after))
    assert scenario.title == "Assert the consumer-visible contract of what `f` returns"
    assert " ends at " not in scenario.given


@pytest.mark.parametrize(
    ("decorator", "ends"),
    [
        ("@contextmanager\n", False),
        ("@contextlib.asynccontextmanager\n", False),
        ("@pytest.fixture\n", False),
        ("@pytest.fixture(scope='module')\n", False),
        ("@traced\n@contextmanager\n", False),
        ("@traced\n", True),
        ("@fixture.register(int)\n", True),
    ],
)
def test_a_generator_its_decorator_runs_is_not_iterated_by_its_caller(
    decorator: str, ends: bool
) -> None:
    old, new = (_function(body, decorator=decorator) for body in (PLAIN, GUARDED))
    assert _return_change(old, new).ends is ends


@pytest.mark.parametrize(
    ("source", "yields"),
    [
        (_function("yield"), True),
        (_function("got = yield x\nsave(got)"), True),
        (_function("yield from x"), True),
        (_function("yield x", keyword="async def"), True),
        (_function("return (item for item in x)"), False),
        (_function("def items():\n    yield x\nreturn items"), False),
        (_function("return x"), False),
    ],
)
def test_a_callable_that_yields_is_a_generator(source: str, yields: bool) -> None:
    symbols = {item.qualified_name: item for item in extract_symbols(source)}
    assert symbols["f"].yields is yields


def test_only_a_callable_yields() -> None:
    symbols = {
        item.qualified_name: item
        for item in extract_symbols("class C:\n    def m(self):\n        yield 1\n")
    }
    assert symbols["C.m"].yields
    assert not symbols["C"].yields
