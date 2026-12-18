from __future__ import annotations

import pytest

from semantic_diff_weaver.models import (
    BehaviorCategory,
    BehaviorChange,
    CandidateTest,
    CoverageStatus,
    Evidence,
    ObligationType,
    Origin,
    Presentation,
    RiskLabel,
    ScoreExplanation,
    WeaverConfig,
)
from semantic_diff_weaver.obligations import generate_obligations
from semantic_diff_weaver.semantic_interpreter import SuggestedScenario


def behavior(category: BehaviorCategory, index: int = 1, risk: RiskLabel = RiskLabel.HIGH):
    return BehaviorChange(
        id=f"bc-{index:03d}",
        category=category,
        summary="Changed behavior.",
        observable_impact="An outcome appears to differ.",
        risk=risk,
        risk_score=70 if risk is RiskLabel.HIGH else 20,
        confidence=0.8,
        evidence=[Evidence(id=f"ev-{index:03d}", path="src/a.py", kind="comparison_change")],
        assumptions=[],
        presentation=Presentation.FINDING,
        origin=Origin.DETERMINISTIC,
        score_explanation=ScoreExplanation(
            behavioral_impact=70,
            critical_path_weight=10,
            test_gap_weight=90,
            change_surface_weight=30,
        ),
    )


def test_boundary_generates_below_at_above_obligations() -> None:
    obligations, omitted = generate_obligations(
        [behavior(BehaviorCategory.BOUNDARY)], {}, False, WeaverConfig().rules
    )
    assert omitted == 0
    assert len(obligations) == 3
    assert any("below" in item.title for item in obligations)
    assert any("exact" in item.title for item in obligations)
    assert any("above" in item.title for item in obligations)
    assert all(item.behavior_change_ids == ["bc-001"] for item in obligations)


def test_high_behavior_always_has_obligation_and_cap_is_visible() -> None:
    config = WeaverConfig()
    config.rules.max_test_obligations = 2
    obligations, omitted = generate_obligations(
        [behavior(BehaviorCategory.RETRY_TIMEOUT)], {}, False, config.rules
    )
    assert obligations
    assert len(obligations) == 2
    assert omitted == 1


def test_mapping_incomplete_is_not_claimed_as_coverage() -> None:
    obligations, _ = generate_obligations(
        [behavior(BehaviorCategory.ERROR_HANDLING)], {}, True, WeaverConfig().rules
    )
    assert all(item.coverage_status.value == "mapping_incomplete" for item in obligations)


def test_equivalent_templates_do_not_remove_another_high_risk_behaviors_obligation() -> None:
    obligations, _ = generate_obligations(
        [
            behavior(BehaviorCategory.BOUNDARY, index=1),
            behavior(BehaviorCategory.BOUNDARY, index=2),
        ],
        {},
        False,
        WeaverConfig().rules,
    )
    linked = {
        behavior_id for obligation in obligations for behavior_id in obligation.behavior_change_ids
    }
    assert {"bc-001", "bc-002"} <= linked
    assert len(obligations) == 3
    assert all(item.behavior_change_ids == ["bc-001", "bc-002"] for item in obligations)


def test_merged_obligations_union_and_cap_candidate_tests() -> None:
    candidate_tests = {
        f"bc-{behavior_index:03d}": [
            CandidateTest(
                path=f"tests/test_{behavior_index}_{test_index}.py",
                symbol=f"test_case_{test_index}",
                match_score=0.5 + test_index / 100,
                match_reasons=["direct module or symbol import"],
            )
            for test_index in range(4)
        ]
        for behavior_index in (1, 2)
    }
    obligations, _ = generate_obligations(
        [
            behavior(BehaviorCategory.BOUNDARY, index=1),
            behavior(BehaviorCategory.BOUNDARY, index=2),
        ],
        candidate_tests,
        False,
        WeaverConfig().rules,
    )
    assert all(len(item.candidate_existing_tests) == 5 for item in obligations)
    assert all(item.coverage_status.value == "candidate_exists_unverified" for item in obligations)


def test_a_behavior_without_tests_never_shares_an_obligation_with_one_that_has_them() -> None:
    """The templates name no symbol, so equivalent scenarios used to merge across behaviors.

    The untested behavior was then listed under the other's candidate tests, with a
    `candidate_exists_unverified` status that was false for it.
    """
    tested = CandidateTest(
        path="tests/test_pricing.py",
        symbol="test_discount_above_threshold",
        match_score=0.8,
        match_reasons=["mirrored source/test path"],
    )
    obligations, _ = generate_obligations(
        [
            behavior(BehaviorCategory.BOUNDARY, index=1),
            behavior(BehaviorCategory.BOUNDARY, index=2),
        ],
        {"bc-001": [tested]},
        False,
        WeaverConfig().rules,
    )
    assert len(obligations) == 6
    for obligation in obligations:
        if obligation.behavior_change_ids == ["bc-001"]:
            assert obligation.candidate_existing_tests == [tested]
            assert obligation.coverage_status is CoverageStatus.CANDIDATE_UNVERIFIED
        else:
            assert obligation.behavior_change_ids == ["bc-002"]
            assert obligation.candidate_existing_tests == []
            assert obligation.coverage_status is CoverageStatus.NONE_FOUND


def test_behaviors_share_an_obligation_only_when_their_coverage_status_agrees() -> None:
    obligations, _ = generate_obligations(
        [behavior(BehaviorCategory.BOUNDARY, index=index) for index in range(1, 5)],
        {},
        False,
        WeaverConfig().rules,
        coverage_states={"bc-001": "covered", "bc-002": "covered", "bc-003": "uncovered"},
    )
    statuses = {(tuple(item.behavior_change_ids), item.coverage_status) for item in obligations}
    assert statuses == {
        (("bc-001", "bc-002"), CoverageStatus.COVERED),
        (("bc-003",), CoverageStatus.UNCOVERED),
        (("bc-004",), CoverageStatus.NONE_FOUND),
    }
    assert len(obligations) == 9


@pytest.mark.parametrize(
    ("states", "with_candidate", "mapping_incomplete", "expected"),
    [
        ({"bc-002": "covered", "bc-003": "covered"}, False, False, CoverageStatus.COVERED),
        ({"bc-002": "covered"}, True, False, CoverageStatus.CANDIDATE_UNVERIFIED),
        ({"bc-002": "covered"}, False, True, CoverageStatus.INCOMPLETE),
        ({"bc-002": "covered"}, False, False, CoverageStatus.NONE_FOUND),
        ({"bc-002": "uncovered"}, False, False, CoverageStatus.UNCOVERED),
    ],
)
def test_a_grouped_overflow_obligation_reports_its_least_tested_behavior(
    states: dict[str, str],
    with_candidate: bool,
    mapping_incomplete: bool,
    expected: CoverageStatus,
) -> None:
    config = WeaverConfig()
    config.rules.max_test_obligations = 2
    candidate = CandidateTest(
        path="tests/test_a.py",
        symbol="test_retry",
        match_score=0.8,
        match_reasons=["direct module or symbol import"],
    )
    obligations, _ = generate_obligations(
        [
            behavior(BehaviorCategory.BOUNDARY, index=1),
            behavior(BehaviorCategory.AUTHORIZATION, index=2),
            behavior(BehaviorCategory.RETRY_TIMEOUT, index=3),
        ],
        {"bc-003": [candidate]} if with_candidate else {},
        mapping_incomplete,
        config.rules,
        coverage_states=states,
    )
    grouped = next(item for item in obligations if len(item.behavior_change_ids) > 1)
    assert grouped.behavior_change_ids == ["bc-002", "bc-003"]
    assert grouped.coverage_status is expected


@pytest.mark.parametrize("strong_first", [True, False])
def test_a_pooled_candidate_keeps_the_reasons_of_its_best_match(strong_first: bool) -> None:
    """Two behaviors matching one test for different reasons used to union them.

    Beside the best score, that union no longer added up: 0.60 with reasons worth 0.80.
    """
    weak = CandidateTest(
        path="tests/test_cli.py",
        symbol="test_options_become_run_args",
        match_score=0.5,
        match_reasons=["mirrored source/test path", "direct module or symbol import"],
    )
    strong = CandidateTest(
        path="tests/test_cli.py",
        symbol="test_options_become_run_args",
        match_score=0.55,
        match_reasons=[
            "direct module or symbol import",
            "changed symbol token in test name",
            "changed symbol token in bounded test body",
        ],
    )
    first, second = (strong, weak) if strong_first else (weak, strong)
    obligations, _ = generate_obligations(
        [
            behavior(BehaviorCategory.BOUNDARY, index=1),
            behavior(BehaviorCategory.BOUNDARY, index=2),
        ],
        {"bc-001": [first], "bc-002": [second]},
        False,
        WeaverConfig().rules,
    )
    assert all(item.candidate_existing_tests == [strong] for item in obligations)


def test_duplicate_llm_obligations_are_semantically_deduplicated() -> None:
    suggestion = SuggestedScenario(
        evidence_ids=("ev-001",),
        type=ObligationType.BOUNDARY,
        title="Model boundary scenario",
        given="A specially selected boundary input",
        when="The boundary operation runs",
        then="The intended boundary outcome is visible",
    )
    obligations, _ = generate_obligations(
        [behavior(BehaviorCategory.BOUNDARY)],
        {},
        False,
        WeaverConfig().rules,
        [suggestion, suggestion],
    )
    assert len(obligations) == 4
    model_obligation = next(item for item in obligations if item.title == "Model boundary scenario")
    assert model_obligation.origin is Origin.LLM_SUPPORTED


@pytest.mark.parametrize("confident_first", [True, False])
def test_a_shared_obligation_takes_the_words_of_its_most_confident_behavior(
    confident_first: bool,
) -> None:
    """Whichever behavior wrote an obligation two share, the more confident one's scenario says it.

    Two scenarios share an obligation when their Given, When, and Then read alike, so their type
    and title can differ, and so can the case and punctuation of their words. A more confident
    behavior that joins rewrites the obligation, origin included, and a less confident one leaves
    it as it was. Only the When keeps its own rule: it stays whichever names more inputs.
    """
    hesitant = behavior(BehaviorCategory.BOUNDARY, index=1)
    hesitant.confidence = 0.55
    hesitant.origin = Origin.LLM_SUPPORTED
    confident = behavior(BehaviorCategory.BOUNDARY, index=2)
    confident.confidence = 0.9
    suggestions = [
        SuggestedScenario(
            evidence_ids=("ev-001",),
            type=ObligationType.REGRESSION,
            title="Hesitant limit scenario",
            given="a limit of 10 and an input of 10",
            when="The limit check runs",
            then="the input is accepted",
        ),
        SuggestedScenario(
            evidence_ids=("ev-002",),
            type=ObligationType.BOUNDARY,
            title="Confident limit scenario",
            given="A limit of 10, and an input of 10",
            when="The limit check runs",
            then="The input is accepted.",
        ),
    ]
    obligations, _ = generate_obligations(
        [confident, hesitant] if confident_first else [hesitant, confident],
        {},
        False,
        WeaverConfig().rules,
        suggestions,
    )
    assert len(obligations) == 4
    assert all(item.behavior_change_ids == ["bc-001", "bc-002"] for item in obligations)
    assert all(item.confidence == 0.9 for item in obligations)
    model = next(item for item in obligations if item.title.endswith("limit scenario"))
    assert (model.type, model.title, model.given, model.when, model.then) == (
        ObligationType.BOUNDARY,
        "Confident limit scenario",
        "A limit of 10, and an input of 10",
        "The limit check runs",
        "The input is accepted.",
    )
    assert model.origin is Origin.LLM_SUPPORTED
    # The category's scenarios read alike for both, and take the behavior's origin.
    assert [item.origin for item in obligations if item is not model] == [Origin.DETERMINISTIC] * 3


def test_global_cap_groups_overflowing_high_risk_behavior_links() -> None:
    config = WeaverConfig()
    config.rules.max_test_obligations = 2
    obligations, omitted = generate_obligations(
        [behavior(BehaviorCategory.BOUNDARY, index=index) for index in range(1, 4)],
        {},
        False,
        config.rules,
    )
    linked = {
        behavior_id for obligation in obligations for behavior_id in obligation.behavior_change_ids
    }
    assert len(obligations) == 2
    assert omitted == 1
    assert linked == {"bc-001", "bc-002", "bc-003"}


def test_grouped_overflow_obligation_preserves_candidate_mapping() -> None:
    config = WeaverConfig()
    config.rules.max_test_obligations = 2
    mapped = CandidateTest(
        path="tests/test_a.py",
        symbol="test_boundary",
        match_score=0.8,
        match_reasons=["direct module or symbol import"],
    )
    behaviors = [
        behavior(BehaviorCategory.BOUNDARY, index=1),
        behavior(BehaviorCategory.AUTHORIZATION, index=2),
        behavior(BehaviorCategory.RETRY_TIMEOUT, index=3),
    ]
    for item in behaviors:
        item.origin = Origin.LLM_SUPPORTED
    obligations, _ = generate_obligations(
        behaviors,
        {"bc-003": [mapped]},
        True,
        config.rules,
    )
    grouped = next(item for item in obligations if len(item.behavior_change_ids) > 1)
    assert grouped.candidate_existing_tests == [mapped]
    # The candidate is bc-003's alone. bc-002 has none in an incomplete mapping, and a group
    # reports its least-tested behavior's status.
    assert grouped.coverage_status.value == "mapping_incomplete"
    assert grouped.origin is Origin.LLM_SUPPORTED


@pytest.mark.parametrize("origin", [Origin.DETERMINISTIC, Origin.DETERMINISTIC_FALLBACK])
def test_grouped_overflow_obligation_uses_conservative_origin(origin: Origin) -> None:
    config = WeaverConfig()
    config.rules.max_test_obligations = 2
    behaviors = [
        behavior(BehaviorCategory.BOUNDARY, index=1),
        behavior(BehaviorCategory.AUTHORIZATION, index=2),
        behavior(BehaviorCategory.RETRY_TIMEOUT, index=3),
    ]
    for item in behaviors:
        item.origin = origin
    obligations, _ = generate_obligations(behaviors, {}, False, config.rules)
    grouped = next(item for item in obligations if len(item.behavior_change_ids) > 1)
    assert grouped.origin is origin


def test_grouped_overflow_counts_the_absorbed_obligation_as_omitted() -> None:
    """The synthetic grouped obligation replaces a generated one, so it is not credited.

    The cap keeps ``maximum - 1`` real obligations plus one grouped review, so exactly
    ``len(generated) - (maximum - 1)`` generated obligations were dropped. The previous
    formula subtracted ``maximum`` and therefore under-reported the omission by one.
    """
    config = WeaverConfig()
    config.rules.max_test_obligations = 2
    behaviors = [
        behavior(BehaviorCategory.BOUNDARY, index=1),
        behavior(BehaviorCategory.AUTHORIZATION, index=2),
        behavior(BehaviorCategory.RETRY_TIMEOUT, index=3),
    ]
    obligations, omitted = generate_obligations(behaviors, {}, False, config.rules)
    grouped = [
        item for item in obligations if item.title == "Review remaining high-risk behavior changes"
    ]
    assert len(grouped) == 1
    assert len(obligations) == 2
    # Eight scenarios are generated; one real obligation survives beside the grouped review.
    assert omitted == 7
    linked = {
        behavior_id for obligation in obligations for behavior_id in obligation.behavior_change_ids
    }
    assert linked == {"bc-001", "bc-002", "bc-003"}


def test_pooled_candidates_of_equal_score_take_turns_between_test_files() -> None:
    """Ordered by path, one file took every place, and a behavior tested elsewhere showed none.

    A test of lower score still never comes before one of higher score.
    """

    def candidate(path: str, symbol: str, score: float) -> CandidateTest:
        return CandidateTest(
            path=path,
            symbol=symbol,
            match_score=score,
            match_reasons=["direct module or symbol import"],
        )

    package = [candidate("tests/test_escalations.py", f"test_{index}", 0.6) for index in range(5)]
    roots = [
        candidate("tests/test_provenance.py", "test_does_not_include_the_tests", 0.6),
        candidate("tests/test_provenance.py", "test_every_root_is_named", 0.6),
        candidate("tests/test_writer_lists.py", "test_it_walks_the_roots", 0.35),
    ]
    best = candidate("tests/test_zones.py", "test_the_strongest_match", 0.7)
    obligations, _ = generate_obligations(
        [
            behavior(BehaviorCategory.BOUNDARY, index=1),
            behavior(BehaviorCategory.BOUNDARY, index=2),
        ],
        {"bc-001": package, "bc-002": [*roots, best]},
        False,
        WeaverConfig().rules,
    )
    assert obligations
    for obligation in obligations:
        assert [(item.path, item.symbol) for item in obligation.candidate_existing_tests] == [
            ("tests/test_zones.py", "test_the_strongest_match"),
            ("tests/test_escalations.py", "test_0"),
            ("tests/test_provenance.py", "test_does_not_include_the_tests"),
            ("tests/test_escalations.py", "test_1"),
            ("tests/test_provenance.py", "test_every_root_is_named"),
        ]


def _candidate(path: str, symbol: str, score: float = 0.65) -> CandidateTest:
    return CandidateTest(
        path=path,
        symbol=symbol,
        match_score=score,
        match_reasons=["direct module or symbol import"],
    )


def _pooled(
    candidate_tests: dict[str, list[CandidateTest]],
    own: dict[tuple[str, str], bool] | None = None,
) -> list[tuple[str, str]]:
    """The candidates of the obligations that boundary behaviors with these mappings share."""
    obligations, _ = generate_obligations(
        [behavior(BehaviorCategory.BOUNDARY, index=int(key[3:])) for key in candidate_tests],
        candidate_tests,
        False,
        WeaverConfig().rules,
        own_tests=own,
    )
    assert all(item.behavior_change_ids == sorted(candidate_tests) for item in obligations)
    pooled = {
        tuple((item.path, item.symbol) for item in obligation.candidate_existing_tests)
        for obligation in obligations
    }
    assert len(pooled) == 1
    return list(pooled.pop())


def test_pooled_candidates_keep_the_order_each_mapping_gave() -> None:
    """Pooled by name, a test lost the place its mapping gave it.

    `mask_secrets` shared its obligation with its helper `_tokens`. Its mapping put first the test
    that calls it, but five tests reaching `_tokens` through `build` came first by name, in the
    same file and at the same score, and took every place.
    """
    own = _candidate("tests/test_record.py", "SecretMaskTest.test_masking_never_raises")
    through_build = [
        _candidate("tests/test_record.py", f"BuildTest.test_{name}")
        for name in ("hooks", "drops", "keeps", "masks", "writes")
    ]
    assert _pooled({"bc-001": [own], "bc-002": through_build}) == [
        ("tests/test_record.py", "SecretMaskTest.test_masking_never_raises"),
        ("tests/test_record.py", "BuildTest.test_hooks"),
        ("tests/test_record.py", "BuildTest.test_drops"),
        ("tests/test_record.py", "BuildTest.test_keeps"),
        ("tests/test_record.py", "BuildTest.test_masks"),
    ]


def test_the_first_choices_of_every_mapping_come_before_any_second() -> None:
    """Within a turn, the files come in the order their findings joined, not by name."""
    mappings = {
        f"bc-{index:03d}": [
            _candidate(f"tests/test_{name}.py", f"test_{rank}") for rank in range(3)
        ]
        for index, name in ((1, "c"), (2, "b"), (3, "a"))
    }
    assert _pooled(mappings) == [
        ("tests/test_c.py", "test_0"),
        ("tests/test_b.py", "test_0"),
        ("tests/test_a.py", "test_0"),
        ("tests/test_c.py", "test_1"),
        ("tests/test_b.py", "test_1"),
    ]


def test_a_test_two_mappings_choose_takes_its_better_place() -> None:
    """The second finding's first choice comes among the first choices, though the first finding's
    third.
    """
    shared = _candidate("tests/test_b.py", "test_shared")
    first = [
        _candidate("tests/test_a.py", "test_first"),
        _candidate("tests/test_a.py", "test_second"),
        shared,
    ]
    second = [shared, _candidate("tests/test_b.py", "test_other")]
    assert _pooled({"bc-001": first, "bc-002": second}) == [
        ("tests/test_a.py", "test_first"),
        ("tests/test_b.py", "test_shared"),
        ("tests/test_a.py", "test_second"),
        ("tests/test_b.py", "test_other"),
    ]


def test_a_mapping_chooses_among_the_tests_of_each_score() -> None:
    """A mapping whose first choice scored higher still has a first choice at the next score."""
    first = [
        _candidate("tests/test_a.py", "test_best", 0.9),
        _candidate("tests/test_a.py", "test_zeta", 0.6),
    ]
    second = [
        _candidate("tests/test_a.py", "test_alpha", 0.6),
        _candidate("tests/test_a.py", "test_beta", 0.6),
    ]
    assert _pooled({"bc-001": first, "bc-002": second}) == [
        ("tests/test_a.py", "test_best"),
        ("tests/test_a.py", "test_zeta"),
        ("tests/test_a.py", "test_alpha"),
        ("tests/test_a.py", "test_beta"),
    ]


# Two findings' lists as the test mapper makes them: older tests first, which score for what their
# file changed with, and then those of the file the change adds, in the places it kept for them.
OWN_LISTS = {
    "bc-001": [
        _candidate("tests/test_engine.py", "test_reads", 0.85),
        _candidate("tests/test_engine.py", "test_writes", 0.85),
        _candidate("tests/test_limit.py", "test_the_limit", 0.4),
        _candidate("tests/test_limit.py", "test_over_the_limit", 0.4),
        _candidate("tests/test_limit.py", "test_no_limit", 0.4),
    ],
    "bc-002": [
        _candidate("tests/test_server.py", "test_starts", 0.8),
        _candidate("tests/test_server.py", "test_stops", 0.8),
        _candidate("tests/test_server.py", "test_restarts", 0.8),
        _candidate("tests/test_server.py", "test_listens", 0.8),
        _candidate("tests/test_limit.py", "test_the_limit", 0.35),
    ],
}
OWN_TESTS = {
    ("tests/test_limit.py", name): True
    for name in ("test_the_limit", "test_over_the_limit", "test_no_limit")
}


def test_an_obligation_of_several_behaviors_keeps_places_for_the_changes_own_tests() -> None:
    """Pooled, the older tests of one finding took the places the other had kept."""
    assert _pooled(OWN_LISTS) == [
        ("tests/test_engine.py", "test_reads"),
        ("tests/test_engine.py", "test_writes"),
        ("tests/test_server.py", "test_starts"),
        ("tests/test_server.py", "test_stops"),
        ("tests/test_server.py", "test_restarts"),
    ]
    assert _pooled(OWN_LISTS, OWN_TESTS) == [
        ("tests/test_engine.py", "test_reads"),
        ("tests/test_engine.py", "test_writes"),
        ("tests/test_limit.py", "test_the_limit"),
        ("tests/test_limit.py", "test_over_the_limit"),
        ("tests/test_limit.py", "test_no_limit"),
    ]


def test_the_grouped_overflow_keeps_places_for_the_changes_own_tests() -> None:
    config = WeaverConfig()
    config.rules.max_test_obligations = 2
    obligations, _ = generate_obligations(
        [
            behavior(BehaviorCategory.AUTHORIZATION, index=1),
            behavior(BehaviorCategory.BOUNDARY, index=2),
            behavior(BehaviorCategory.RETRY_TIMEOUT, index=3),
        ],
        {"bc-002": OWN_LISTS["bc-001"], "bc-003": OWN_LISTS["bc-002"]},
        False,
        config.rules,
        own_tests=OWN_TESTS,
    )
    grouped = next(item for item in obligations if len(item.behavior_change_ids) > 1)
    assert grouped.behavior_change_ids == ["bc-002", "bc-003"]
    assert {(item.path, item.symbol) for item in grouped.candidate_existing_tests} >= set(OWN_TESTS)
    assert len(grouped.candidate_existing_tests) == 5
