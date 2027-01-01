"""A callable that gives nothing but `None` is not asked for the `None` it returns, where another of
its obligations asks for the path that reaches it.

It gained an early `return`, and the obligation asked that "the returned value, its type included, is
asserted exactly". Such a test passes before the change too, since the callable gave `None` by
running to its end. The user judged none of 8 such obligations useful, and wrote of them that what
matters is what the `return` skips, which the obligation on the condition already covers.
"""

from __future__ import annotations

from collections.abc import Mapping

import pytest

from semantic_diff_weaver import models
from semantic_diff_weaver.ast_diff import analyze_ast
from semantic_diff_weaver.ast_diff.extract import extract_symbols
from semantic_diff_weaver.config import WeaverConfig
from semantic_diff_weaver.evidence_scenarios import (
    Change,
    changes_by_evidence,
    contexts_of,
    evidence_scenarios,
    without_empty_returns,
)
from semantic_diff_weaver.models import (
    BehaviorCategory,
    BehaviorChange,
    Evidence,
    Origin,
    Presentation,
    RiskLabel,
    ScoreExplanation,
)
from semantic_diff_weaver.obligations import generate_obligations
from semantic_diff_weaver.semantic_candidates import build_candidates
from semantic_diff_weaver.source import SourceHunk, SourceRevisionPair

WIDE_HUNK = SourceHunk(id="hunk-001", old_start=1, old_count=400, new_start=1, new_count=400)


def _behavior(
    number: int,
    category: BehaviorCategory,
    evidence: list[Evidence],
    presentation: Presentation = Presentation.FINDING,
) -> BehaviorChange:
    return BehaviorChange(
        id=f"bc-{number:03d}",
        category=category,
        summary="summary",
        observable_impact="impact",
        risk=RiskLabel.MEDIUM,
        risk_score=50 + number,
        confidence=0.8,
        evidence=evidence,
        assumptions=["An assumption."],
        presentation=presentation,
        origin=Origin.DETERMINISTIC,
        score_explanation=ScoreExplanation(
            behavioral_impact=50,
            critical_path_weight=0,
            test_gap_weight=90,
            change_surface_weight=10,
        ),
    )


def _analyzed(
    old: str, new: str, returns: Presentation = Presentation.FINDING
) -> tuple[list[BehaviorChange], Mapping[str, Change]]:
    """The findings of a change to `m.py`, and what their evidence changed. `returns` is how the
    finding on the changed return is presented."""
    pair = SourceRevisionPair(
        path="m.py",
        old_path="m.py",
        new_path="m.py",
        hunks=(WIDE_HUNK,),
        old_text=old,
        new_text=new,
    )
    deltas = analyze_ast([pair]).deltas
    behaviors = []
    for number, candidate in enumerate(build_candidates(deltas), start=1):
        output = candidate.category is BehaviorCategory.OUTPUT_CONTRACT
        behaviors.append(
            _behavior(
                number,
                candidate.category,
                list(candidate.evidence),
                returns if output else Presentation.FINDING,
            )
        )
    return behaviors, changes_by_evidence(deltas)


def _obligations(
    behaviors: list[BehaviorChange],
    changes: Mapping[str, Change],
    coverage: dict[str, str] | None = None,
) -> list[models.TestObligation]:
    obligations, _ = generate_obligations(
        behaviors,
        {},
        False,
        WeaverConfig().rules,
        coverage_states=coverage,
        changes=changes,
        contexts=contexts_of(behaviors, changes, None),
    )
    # No finding goes without an obligation.
    linked = {item for obligation in obligations for item in obligation.behavior_change_ids}
    assert linked == {item.id for item in behaviors}
    return obligations


def _asks_for_the_return(obligations: list[models.TestObligation]) -> bool:
    """What a generator's asks for is what it yields."""
    return any(
        item.then.startswith(("The returned value", "What it yields")) for item in obligations
    )


def _function(body: str, returns: str = "", *, keyword: str = "def") -> str:
    lines = "".join(f"    {line}\n" for line in body.split("\n"))
    return f"{keyword} f(x, y){returns}:\n{lines}"


SAVE = "save(x)"
GUARDED = "if not x:\n    return\nsave(x)"


@pytest.mark.parametrize(
    ("before", "after", "asked"),
    [
        pytest.param(SAVE, GUARDED, "`f` now also tests `not x`", id="early-return"),
        # Written out, the `None` is a value the condition beside it feeds: one finding holds both.
        pytest.param(
            SAVE,
            "if not x:\n    return None\nsave(x)",
            "`f` now also tests `not x`",
            id="early-return-none",
        ),
        pytest.param(
            "save(x)\nflush(y)",
            "try:\n    save(x)\nexcept OSError:\n    return\nflush(y)",
            "`f` now also handles `OSError`",
            id="in-a-handler",
        ),
        pytest.param(
            SAVE,
            "if x > 3:\n    return\nsave(x)",
            "`f` now also compares `x > 3`; an input sits exactly at that boundary",
            id="past-a-boundary",
        ),
        pytest.param(
            f"{GUARDED}\nif y:\n    return\nflush(x)",
            "save(x)\nif y:\n    return\nflush(x)",
            "`f` no longer tests `not x`",
            id="one-return-fewer",
        ),
        pytest.param(
            GUARDED,
            "if x:\n    save(x)",
            "`f` now tests `x` where it tested `not x`",
            id="no-return-left",
        ),
    ],
)
def test_an_empty_return_is_not_asked_for_where_the_path_to_it_is(
    before: str, after: str, asked: str
) -> None:
    obligations = _obligations(*_analyzed(_function(before), _function(after)))
    assert not _asks_for_the_return(obligations)
    assert asked in {item.given for item in obligations}


@pytest.mark.parametrize(
    ("before", "after"),
    [
        # Nothing else asks for a path: the finding would go without an obligation.
        pytest.param(_function(SAVE), _function("save(x)\nreturn"), id="at-the-end"),
        pytest.param(
            _function(SAVE), _function("for item in x:\n    save(item)\n    return"), id="in-a-loop"
        ),
        # The caller gets something else, before the change, after it, or from an override.
        pytest.param(
            _function("save(x)\nreturn x"), _function(f"{GUARDED}\nreturn x"), id="a-value-too"
        ),
        pytest.param(_function("return save(x)"), _function(GUARDED), id="a-value-before"),
        pytest.param(
            _function(SAVE), _function("if not x:\n    return False\nsave(x)"), id="a-boolean"
        ),
        pytest.param(
            _function(SAVE, " -> int | None"), _function(GUARDED, " -> int | None"), id="annotated"
        ),
        pytest.param(
            _function("yield x"), _function("if not x:\n    return\nyield x"), id="yields"
        ),
        # The condition is another callable's.
        pytest.param(
            _function(SAVE) + "\n\ndef g(x):\n    save(x)\n",
            _function("save(x)\nreturn") + "\n\ndef g(x):\n    if x:\n        save(x)\n",
            id="another-callable",
        ),
    ],
)
def test_a_changed_return_is_asked_for_where_it_says_something_or_nothing_else_does(
    before: str, after: str
) -> None:
    assert _asks_for_the_return(_obligations(*_analyzed(before, after)))


def test_a_finding_keeps_its_scenario_on_the_change_beside_the_return() -> None:
    before = _function("for item in x:\n    save(item)")
    looped = "for item in y:\n    save(item)\n    return None"
    behaviors, changes = _analyzed(before, _function(looped))
    (output,) = [item for item in behaviors if item.category is BehaviorCategory.OUTPUT_CONTRACT]
    assert {changes[item.id].kind for item in output.evidence} == {"return_change", "loop_change"}
    # No condition asks for a path, and a loop alone says nothing of what guards the return.
    assert _asks_for_the_return(_obligations(behaviors, changes))

    behaviors, changes = _analyzed(before, _function(f"{looped}\nif x > 3:\n    flush(x)"))
    obligations = _obligations(behaviors, changes)
    assert not _asks_for_the_return(obligations)
    assert "`f` now runs the loop `for item in y` where it ran the loop `for item in x`" in {
        item.given for item in obligations
    }


def test_the_obligation_joined_stands_for_the_finding() -> None:
    behaviors, changes = _analyzed(_function(SAVE), _function(GUARDED))
    assert [item.category for item in behaviors] == [
        BehaviorCategory.OUTPUT_CONTRACT,
        BehaviorCategory.UNKNOWN,
    ]
    alone = _obligations(behaviors[1:], changes)
    # The finding on the return is the riskier one.
    behaviors[0].risk, behaviors[0].risk_score = RiskLabel.HIGH, 90
    (obligation,) = _obligations(behaviors, changes)
    assert obligation.behavior_change_ids == ["bc-001", "bc-002"]
    assert obligation.priority > alone[0].priority
    assert (obligation.given, obligation.when, obligation.then) == (
        alone[0].given,
        alone[0].when,
        alone[0].then,
    )


def test_a_finding_joins_only_one_with_its_coverage_status() -> None:
    behaviors, changes = _analyzed(_function(SAVE), _function(GUARDED))
    covered = _obligations(behaviors, changes, {"bc-001": "uncovered", "bc-002": "covered"})
    assert _asks_for_the_return(covered)
    assert not _asks_for_the_return(
        _obligations(behaviors, changes, {"bc-001": "uncovered", "bc-002": "uncovered"})
    )


def test_a_review_question_keeps_its_own_obligations() -> None:
    behaviors, changes = _analyzed(
        _function(SAVE), _function(GUARDED), Presentation.REVIEW_QUESTION
    )
    assert _asks_for_the_return(_obligations(behaviors, changes))


def _found(number: int, symbol: str) -> Evidence:
    return Evidence(id=f"ev-{number:03d}", path="m.py", symbol=symbol, kind="condition_change")


def test_the_path_asked_for_is_the_callable_s_own() -> None:
    """A finding's scenario may rest on evidence of another symbol than its first."""
    returned = Change(kind="return_change", removed=(), added=("None",), plain=True, nothing=True)
    tested = Change(kind="condition_change", removed=(), added=("x",))
    changes = {"ev-001": returned, "ev-003": tested}
    behaviors = [
        _behavior(1, BehaviorCategory.OUTPUT_CONTRACT, [_found(1, "f")]),
        # Nothing describes its first evidence, which is on `f`.
        _behavior(2, BehaviorCategory.VALIDATION, [_found(2, "f"), _found(3, "g")]),
    ]
    quoting = {item.id: evidence_scenarios(item, changes) for item in behaviors}
    assert without_empty_returns(behaviors, changes, {}, quoting) == (quoting, {})
    behaviors[1] = _behavior(2, BehaviorCategory.VALIDATION, [_found(2, "g"), _found(3, "f")])
    quoting = {item.id: evidence_scenarios(item, changes) for item in behaviors}
    assert without_empty_returns(behaviors, changes, {}, quoting) == (quoting, {"bc-001": "bc-002"})


@pytest.mark.parametrize(
    ("source", "nothing"),
    [
        (_function(SAVE), True),
        (_function(GUARDED), True),
        (_function("return None"), True),
        (_function(GUARDED, keyword="async def"), True),
        (_function(GUARDED, " -> None"), True),
        (_function(GUARDED, " -> 'None'"), True),
        # What a nested callable gives is its own.
        (_function("def key():\n    return x\nsave(key)"), True),
        (_function("def items():\n    yield x\nsave(items)"), True),
        (_function("return save(x)"), False),
        (_function("return 'None'"), False),
        (_function("if x:\n    return\nreturn x"), False),
        (_function("yield"), False),
        (_function("got = yield x\nsave(got)"), False),
        (_function("yield from x"), False),
        (_function(GUARDED, " -> int | None"), False),
        (_function(GUARDED, " -> Optional[int]"), False),
        (_function(GUARDED, " -> NoReturn"), False),
    ],
)
def test_a_callable_gives_nothing_but_none(source: str, nothing: bool) -> None:
    symbols = {item.qualified_name: item for item in extract_symbols(source)}
    assert symbols["f"].returns_nothing is nothing


def test_only_a_callable_gives_nothing() -> None:
    symbols = {
        item.qualified_name: item
        for item in extract_symbols("class C:\n    def m(self):\n        self.x = 1\n")
    }
    assert symbols["C.m"].returns_nothing
    assert not symbols["C"].returns_nothing
