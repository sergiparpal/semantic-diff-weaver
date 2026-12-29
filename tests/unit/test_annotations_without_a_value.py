"""An annotation without a value, `b: int`, assigns nothing, and no finding says it does.

In the Action's field test, claim-ledger 9d90546 gave the dataclass `_Turn` a required field,
`commits_elsewhere: tuple[int, ...]`, and its obligation said that `_Turn` "now also assigns
`commits_elsewhere = None`". Extraction wrote the missing value as `None`, so a required field, and
one that lost its default, read as a field whose default is `None`, and one that lost a default of
`None` read as no assignment changed at all.
"""

from __future__ import annotations

import pytest

from semantic_diff_weaver.ast_diff import analyze_ast
from semantic_diff_weaver.evidence_scenarios import (
    Context,
    changes_by_evidence,
    evidence_scenarios,
)
from semantic_diff_weaver.models import (
    BehaviorCategory,
    BehaviorChange,
    Origin,
    RiskLabel,
    ScoreExplanation,
)
from semantic_diff_weaver.semantic_candidates import SemanticCandidate, build_candidates
from semantic_diff_weaver.source import SourceHunk, SourceRevisionPair
from semantic_diff_weaver.taxonomy import Scenario

WIDE_HUNK = SourceHunk(id="hunk-001", old_start=1, old_count=400, new_start=1, new_count=400)

RECORD = "from dataclasses import dataclass\n\n\n@dataclass\nclass C:\n    a: int\n"


def _found(
    old: str, new: str, context: Context | None = None
) -> tuple[SemanticCandidate, Scenario]:
    """The first finding between two versions of a module, and its first obligation's scenario."""
    pair = SourceRevisionPair(
        path="m.py",
        old_path="m.py",
        new_path="m.py",
        hunks=(WIDE_HUNK,),
        old_text=old,
        new_text=new,
    )
    deltas = analyze_ast([pair]).deltas
    candidate = build_candidates(deltas)[0]
    behavior = BehaviorChange(
        id="bc-001",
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
    scenarios = evidence_scenarios(behavior, changes_by_evidence(deltas), context or Context())
    assert scenarios is not None
    return candidate, scenarios[0]


@pytest.mark.parametrize(
    ("before", "after", "given"),
    [
        pytest.param(
            "", "    b: tuple[int, ...]\n", "`C` now also declares `b` without a value", id="gained"
        ),
        pytest.param(
            "    b: int = 3\n",
            "    b: int\n",
            "`C` now declares `b` without a value where it assigned `b = 3`",
            id="lost-its-default",
        ),
        pytest.param(
            "    b: int | None = None\n",
            "    b: int | None\n",
            "`C` now declares `b` without a value where it assigned `b = None`",
            id="lost-a-default-of-none",
        ),
        pytest.param(
            "    b: int\n",
            "    b: int = 3\n",
            "`C` now assigns `b = 3` where it declared `b` without a value",
            id="gained-a-default",
        ),
        pytest.param(
            "    b: int\n",
            "    c: int\n",
            "`C` now declares `c` without a value where it declared `b` without a value",
            id="renamed",
        ),
        pytest.param("    b: int\n", "", "`C` no longer declares `b`", id="lost"),
        pytest.param(
            "",
            "    b: int\n    c: int = 3\n",
            "`C` now also assigns `c = 3` and declares `b` without a value",
            id="one-with-a-value",
        ),
        pytest.param(
            "    b: int\n    c: int = 3\n",
            "",
            "`C` no longer assigns `c = 3` or declares `b`",
            id="lost-one-with-a-value",
        ),
        pytest.param(
            "",
            "    b: int\n    c: int\n    d: int\n",
            "`C` now also declares `b` and `c` without a value, and 1 more",
            id="more-than-are-quoted",
        ),
        pytest.param(
            "",
            "    b: int | None = None\n",
            "`C` now also assigns `b = None`",
            id="a-real-none",
        ),
    ],
)
def test_a_field_is_said_to_be_assigned_only_what_it_is(
    before: str, after: str, given: str
) -> None:
    _, scenario = _found(RECORD + before, RECORD + after)
    assert scenario.given == given


def test_a_field_without_a_value_gives_its_readers_no_new_one() -> None:
    candidate, scenario = _found(RECORD, RECORD + "    b: int\n")
    assert candidate.category is BehaviorCategory.OUTPUT_CONTRACT
    assert candidate.rule_ids == ("SDW-RULE-CLASS-ATTRIBUTE",)
    assert candidate.summary == "The attributes a class declares without a value changed."
    assert "different value" not in candidate.observable_impact
    assert scenario.title == "Clarify and characterize the code that reads `b`"
    assert scenario.when == "Code that reads `b` runs"
    assert scenario.then == "Its outcome is asserted"


def test_a_field_with_a_value_gives_its_readers_a_new_one() -> None:
    for before, after in (("", "    b: int = 3\n"), ("    b: int\n", "    b: int = 3\n")):
        candidate, scenario = _found(RECORD + before, RECORD + after)
        assert candidate.summary == "A class attribute's value changed."
        assert scenario.when == "Code that reads the new value runs"
        assert scenario.then == "Its outcome with the new value is asserted"


def test_a_retyped_field_is_no_changed_assignment() -> None:
    """An assignment's text never held its annotation, and a declaration's holds none either."""
    candidate, _ = _found(RECORD + "    b: int\n", RECORD + "    b: str\n")
    assert [item.kind for item in candidate.evidence] == ["unknown_structure"]


def test_a_module_name_left_without_a_value_is_said_to_be() -> None:
    reader = "\n\ndef f():\n    return LIMIT\n"
    candidate, scenario = _found("LIMIT: int = 3\n" + reader, "LIMIT: int\n" + reader)
    assert candidate.category is BehaviorCategory.UNKNOWN
    assert scenario.given == (
        "The top-level code of `m.py` now declares `LIMIT` without a value where it assigned "
        "`LIMIT = 3`"
    )
    assert scenario.when == "Code that reads `LIMIT` runs"
    assert scenario.then == "Its outcome is asserted"


def test_the_reader_of_a_name_left_without_a_value_is_still_named() -> None:
    reader = "\n\ndef f():\n    return LIMIT\n"
    _, scenario = _found(
        "LIMIT: int = 3\n" + reader, "LIMIT: int\n" + reader, Context(readers=("f",))
    )
    assert scenario.title == "Clarify and characterize what `f` does with the changed `LIMIT`"
    assert scenario.given.endswith("where it assigned `LIMIT = 3`, which `f` reads")
    assert scenario.then == "What it does without the value is asserted"


def test_a_long_assignment_cut_before_its_value_is_still_one() -> None:
    """What is shown of it holds no ` = `, so the text alone would not tell."""
    targets = ", ".join(f"name_{index:03d}_{'x' * 60}" for index in range(4))
    old = "def f(v):\n    b: int\n    return v\n"
    new = f"def f(v):\n    b: int\n    ({targets}) = v\n    return v\n"
    _, scenario = _found(old, new)
    assert " assigns " in scenario.given
    assert " declares " not in scenario.given
