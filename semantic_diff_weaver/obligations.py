"""Deterministic test obligations: their scenarios, priority, deduplication, and caps."""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
from typing import TYPE_CHECKING

from .evidence_scenarios import (
    LIFECYCLE_KINDS,
    NO_CONTEXT,
    Change,
    Context,
    UnrunLine,
    base_when,
    evidence_scenarios,
    primary_kind,
    weakly_anchored,
    with_inputs_of,
    with_passed_parameters,
    with_unrun_lines,
    without_empty_returns,
)
from .models import (
    OVERFLOW_OBLIGATION_ID,
    BehaviorCategory,
    BehaviorChange,
    CandidateTest,
    CoverageStatus,
    ObligationType,
    Origin,
    Presentation,
    RiskLabel,
    RulesConfig,
    TestObligation,
)
from .schema_scenarios import SchemaChange, schema_scenarios
from .scoring import obligation_priority
from .taxonomy import CATEGORY_PROFILES, Scenario
from .test_mapper import with_own_tests
from .textutil import canonical_phrase, split_code_spans

if TYPE_CHECKING:
    from .semantic_interpreter import SuggestedScenario

TEST_GAP_WITH_CANDIDATES = 60
TEST_GAP_WITHOUT_CANDIDATES = 90
LLM_SCENARIO_RELEVANCE = 85
REVIEW_SCENARIO_RELEVANCE = 80


def _pooled_candidates(
    mappings: Sequence[Sequence[CandidateTest]],
    limit: int,
    own: Mapping[tuple[str, str], bool],
) -> list[CandidateTest]:
    """Pool the candidate tests of the behaviors one obligation stands for, up to `limit`.

    `mappings` holds each behavior's candidates as the test mapper ranked them, in the order the
    behaviors came to the obligation: the one that wrote it first, then those that joined it.

    Each test keeps its strongest match and the reasons for it. Two behaviors can match one test
    for different reasons. Their union shown beside the best score no longer added up to it: a
    test at 0.60 listed four reasons worth 0.80.

    Among equal scores the test files take turns. Ordered by path, every place of an obligation
    that a new package's findings shared with a changed `CODE_ROOTS` tuple went to
    `test_escalations.py`, and none of the tests reading the tuple showed.

    Within a file, and among the files of one turn, the mappings' own order decides: each
    mapping's first choice of a score comes before any mapping's second, and of two first choices,
    the one of the behavior that came first. Pooled by name, a test lost what the mapper
    had ranked it by, such as a body that names the symbol: `mask_secrets` shares its obligation
    with its helper `_tokens`, and five tests reaching `_tokens` through `build` took every place
    from the test that calls `mask_secrets` itself.

    The analyzed change's own tests, `own`, keep places in the pool as they do in each mapping.
    """
    kept: dict[tuple[str, str], CandidateTest] = {}
    # Each test's best standing: its mapping's choice among that mapping's tests of its score,
    # the first being 0, and then that mapping's place among the obligation's.
    standing: dict[tuple[str, str], tuple[int, int]] = {}
    for order, mapping in enumerate(mappings):
        choices: Counter[float] = Counter()
        for item in mapping:
            key = (item.path, item.symbol)
            place = (choices[item.match_score], order)
            choices[item.match_score] += 1
            if key not in kept or item.match_score > kept[key].match_score:
                kept[key] = item
                standing[key] = place
            elif item.match_score == kept[key].match_score:
                standing[key] = min(standing[key], place)
    turns: Counter[tuple[float, str]] = Counter()
    ranked: list[tuple[tuple[float, int, tuple[int, int], tuple[str, str]], CandidateTest]] = []
    for key, item in sorted(
        kept.items(), key=lambda pair: (-pair[1].match_score, standing[pair[0]], pair[0])
    ):
        turn = turns[(item.match_score, item.path)]
        turns[(item.match_score, item.path)] += 1
        ranked.append(((-item.match_score, turn, standing[key], key), item))
    ranked.sort(key=lambda pair: pair[0])
    pooled = with_own_tests([item for _, item in ranked], limit, own)
    return [item.model_copy(deep=True) for item in pooled]


def _join(members: list[str], behavior_id: str) -> None:
    """Add a behavior to those an obligation stands for, once, after those that joined before."""
    if behavior_id not in members:
        members.append(behavior_id)


def _coverage_status(
    candidates: list[CandidateTest],
    mapping_incomplete: bool,
    grounded: str | None = None,
) -> CoverageStatus:
    """Prefer a grounded verdict from an ingested report over static candidate matching.

    A grounded verdict is only produced when every changed line the behavior rests on agrees;
    a mixed or unmatched range falls through to the static semantics unchanged. Coverage says
    a line was executed, never that a candidate test asserts the changed behavior — which is
    why ``CandidateTest.verified`` stays ``False`` regardless of what is returned here.
    """
    if grounded == "uncovered":
        return CoverageStatus.UNCOVERED
    if grounded == "covered":
        return CoverageStatus.COVERED
    if candidates:
        return CoverageStatus.CANDIDATE_UNVERIFIED
    if mapping_incomplete:
        return CoverageStatus.INCOMPLETE
    return CoverageStatus.NONE_FOUND


# From the least test evidence to the most.
_TEST_EVIDENCE_ORDER = (
    CoverageStatus.UNCOVERED,
    CoverageStatus.NONE_FOUND,
    CoverageStatus.INCOMPLETE,
    CoverageStatus.CANDIDATE_UNVERIFIED,
    CoverageStatus.COVERED,
)


def _least_tested(statuses: Iterable[CoverageStatus]) -> CoverageStatus:
    """The coverage status of the least-tested behavior a grouped obligation stands in for.

    Like its origin and confidence, the grouped obligation reports its weakest link, so it never
    claims a candidate test or an executed line that one of its behaviors lacks.
    """
    return min(statuses, key=_TEST_EVIDENCE_ORDER.index)


def _overflow_origin(behaviors: list[BehaviorChange]) -> Origin:
    """Report the weakest provenance among the behaviors a grouped obligation stands in for."""
    origins = {item.origin for item in behaviors}
    if origins == {Origin.LLM_SUPPORTED}:
        return Origin.LLM_SUPPORTED
    if Origin.DETERMINISTIC_FALLBACK in origins:
        return Origin.DETERMINISTIC_FALLBACK
    return Origin.DETERMINISTIC


def _group_overflow(
    overflow: list[TestObligation],
    required_behaviors: list[BehaviorChange],
    candidate_tests: dict[str, list[CandidateTest]],
    coverage_by_behavior: dict[str, CoverageStatus],
    rules: RulesConfig,
    own: Mapping[tuple[str, str], bool],
) -> TestObligation:
    """Collapse high-risk obligations past the global cap into one linked review obligation.

    Every high or critical behavior must stay linked to some obligation — the canonical schema
    rejects the result otherwise — so the cap sheds individual scenarios, never the link.
    """
    behavior_ids = sorted(
        {behavior_id for item in overflow for behavior_id in item.behavior_change_ids}
    )
    behaviors = [item for item in required_behaviors if item.id in behavior_ids]
    candidates = _pooled_candidates(
        [candidate_tests.get(behavior_id, []) for behavior_id in behavior_ids],
        rules.max_candidate_tests_per_obligation,
        own,
    )
    return TestObligation(
        id=OVERFLOW_OBLIGATION_ID,
        behavior_change_ids=behavior_ids,
        type=ObligationType.REVIEW,
        priority=max(item.risk_score for item in behaviors),
        title="Review remaining high-risk behavior changes",
        given="Multiple high-risk behavior changes exceed the individual obligation cap",
        when="The bounded review is planned",
        then="Each linked behavior receives an explicit regression scenario before release",
        candidate_existing_tests=candidates,
        coverage_status=_least_tested(coverage_by_behavior[item] for item in behavior_ids),
        origin=_overflow_origin(behaviors),
        confidence=min(item.confidence for item in behaviors),
    )


def _symbol(behavior: BehaviorChange) -> tuple[str, str]:
    first = behavior.evidence[0]
    return first.path, first.symbol or "<module>"


def _folded(
    behaviors: list[BehaviorChange],
    quoting: Mapping[str, tuple[Scenario, ...]],
    weak: set[str],
    kinds: Mapping[str, str | None],
    contexts: Mapping[str, Context],
    coverage_by_behavior: Mapping[str, CoverageStatus],
    joined: Mapping[str, str],
) -> dict[str, str]:
    """Each weakly anchored behavior another speaks for, to that other one.

    A behavior whose scenario quotes a call that only computes a value, an assignment, or a private
    symbol added or removed says where to look but not what to assert. The first behavior of its
    symbol whose scenario does say it stands for both. Else, for a symbol removed, the behavior
    whose changed call stopped calling it: distiller's `run` stopped calling `_evaluated_runs` among
    calls that now print its report, and its first behavior, a new handler, says nothing of what
    `_evaluated_runs` did; or that of a symbol removed with it that called it. Else one of a related
    symbol, the context's: the code calling an added private symbol, the code that stopped calling a
    removed one or went out with it, its class's own, and the class's other members where the change
    adds the class or removes the symbol. Without one, an assignment joins the symbol's call, whose
    scenario asks at least for the symbol's outcome, and a private symbol any behavior of a related
    symbol. A function that changed only as the functions nested in it did joins the behavior of its
    category on the first of them. And a behavior on nothing but an empty return joins the one
    `joined` names (see `without_empty_returns`). Only behaviors whose coverage status agrees are
    linked, so the obligation's status and candidates stay true of each, and a review question keeps
    its own. An anchor that is linked in turn hands the link on; behaviors that would link in a
    circle keep their own.
    """
    strong: dict[tuple[str, str], str] = {}
    calls: dict[tuple[str, str], str] = {}
    first: dict[tuple[str, str], str] = {}
    # The behaviors whose scenario can speak for another's.
    speaking: set[str] = set()
    # The first behavior of each symbol in each category.
    alike: dict[tuple[tuple[str, str], BehaviorCategory], str] = {}
    for behavior in behaviors:
        if not quoting[behavior.id] or behavior.presentation is Presentation.REVIEW_QUESTION:
            continue
        speaking.add(behavior.id)
        symbol = _symbol(behavior)
        first.setdefault(symbol, behavior.id)
        alike.setdefault((symbol, behavior.category), behavior.id)
        if behavior.id not in weak:
            strong.setdefault(symbol, behavior.id)
        elif kinds[behavior.id] == "call_change":
            calls.setdefault(symbol, behavior.id)
    folded: dict[str, str] = {
        behavior_id: anchor
        for behavior_id, anchor in joined.items()
        if coverage_by_behavior[behavior_id] is coverage_by_behavior[anchor]
    }
    for behavior in behaviors:
        if behavior.id not in weak or behavior.presentation is Presentation.REVIEW_QUESTION:
            continue
        symbol = _symbol(behavior)
        context = contexts.get(behavior.id, NO_CONTEXT)
        related = context.related
        candidates = [
            *(alike.get(((symbol[0], name), behavior.category)) for name in context.nested),
            strong.get(symbol),
            # A symbol removed: the behavior of the call that stopped calling it comes before the
            # first of the code's other behaviors.
            *(item for item in context.stopping if item in speaking),
            *(strong.get(node) for node in related),
        ]
        if kinds[behavior.id] == "assignment_change":
            candidates.append(calls.get(symbol))
        if kinds[behavior.id] in LIFECYCLE_KINDS or context.followed:
            # Any behavior of the code calling it, whose link, if it has one, is handed on.
            candidates.extend(first.get(node) for node in related)
        anchor = next(
            (
                item
                for item in candidates
                if item is not None
                and item != behavior.id
                and coverage_by_behavior[item] is coverage_by_behavior[behavior.id]
            ),
            None,
        )
        if anchor is not None:
            folded[behavior.id] = anchor
    resolved: dict[str, str] = {}
    for behavior_id, anchor in folded.items():
        seen = {behavior_id}
        while anchor in folded and anchor not in seen:
            seen.add(anchor)
            anchor = folded[anchor]
        if anchor not in folded:
            resolved[behavior_id] = anchor
    return resolved


def _name_unrun_lines(
    behaviors: list[BehaviorChange],
    unrun_lines: Mapping[str, Sequence[UnrunLine]],
    folded: Mapping[str, str],
    first_test: Mapping[str, TestObligation],
    first_obligation: Mapping[str, TestObligation],
) -> None:
    """Name in the Given of each behavior's first test obligation the changed lines of its own
    code that a coverage report says no test ran.

    Of what the obligation asks for, those are the paths the suite does not reach yet. A behavior
    folded into another's obligation names them there. Each line is named once: the findings of
    one symbol share its lines, and when each asks for a test of its own, the obligation that comes
    first names them. In the Action's field test, a handler's contract and its failure trigger both
    named the same rollback and messages. Without a report, nothing changes.
    """
    named: dict[int, tuple[TestObligation, list[UnrunLine]]] = {}
    for behavior in behaviors:
        lines = unrun_lines.get(behavior.id)
        if not lines:
            continue
        anchor = folded.get(behavior.id, behavior.id)
        target = first_test.get(anchor) or first_obligation.get(anchor)
        if target is None:
            continue
        _, gathered = named.setdefault(id(target), (target, []))
        gathered.extend(lines)
    seen: set[UnrunLine] = set()
    for target, gathered in sorted(
        named.values(),
        key=lambda pair: (-pair[0].priority, pair[0].behavior_change_ids[0], pair[0].title),
    ):
        fresh = [line for line in gathered if line not in seen]
        given = with_unrun_lines(target.given, fresh) if fresh else target.given
        if given != target.given:
            seen.update(fresh)
            target.given = given


def _quotes(text: str) -> frozenset[str]:
    """The code spans a scenario's text quotes."""
    return frozenset(part for part, code in split_code_spans(text) if code)


def _same_test(given: str, written: Sequence[TestObligation]) -> TestObligation | None:
    """The obligation already written that asks for the same test as a scenario with this Given:
    one that asks the same, of the same files and with the same coverage status, and quotes all
    the Given quotes or no more than it does.

    A changed comparison and the condition that is that comparison are two deltas, so a finding on
    each wrote its own obligation: claim-ledger's `_misplacement` came to test `turn_of not in turns`,
    and one obligation said that it "now compares" it where it compared another, the other that it
    "now also tests" it, both asking for both outcomes of the changed condition.
    """
    quoted = _quotes(given)
    return next(
        (
            item
            for item in written
            if (shown := _quotes(item.given)) and (shown <= quoted or quoted <= shown)
        ),
        None,
    )


def generate_obligations(
    behaviors: list[BehaviorChange],
    candidate_tests: dict[str, list[CandidateTest]],
    mapping_incomplete: bool,
    rules: RulesConfig,
    llm_suggestions: list[SuggestedScenario] | None = None,
    coverage_states: dict[str, str] | None = None,
    changes: Mapping[str, Change] | None = None,
    contexts: Mapping[str, Context] | None = None,
    unrun_lines: Mapping[str, Sequence[UnrunLine]] | None = None,
    schema_changes: Mapping[str, SchemaChange] | None = None,
    own_tests: Mapping[tuple[str, str], bool] | None = None,
    tested: Mapping[tuple[str, str], Collection[str]] | None = None,
) -> tuple[list[TestObligation], int]:
    """Each behavior's scenarios, deduplicated, prioritized, and capped.

    A behavior's scenarios quote what its evidence changed, by `changes` when a Python delta
    describes it and by `schema_changes` when a delta of an API schema does; any other takes its
    category's scenarios. `contexts` says, by behavior ID, what the call graph and the other
    findings say around it. A behavior whose scenario would say little is linked to a stronger
    one's obligation instead (see `_folded`). `unrun_lines` says, by behavior ID, which changed
    lines of its own code a coverage report says no test ran, and its first test obligation names
    them (see `_name_unrun_lines`). `own_tests` holds the tests the analyzed change adds or edits,
    as the test mapper finds them, for an obligation of several behaviors to keep their places.
    `tested` holds, by symbol, the optional parameters it gained that a test passes already, as
    `evidence_scenarios.tested_parameters` finds them.
    """
    own = own_tests or {}
    generated: list[TestObligation] = []
    # The behaviors each obligation stands for, by its ID, in the order they joined it.
    members: dict[str, list[str]] = {}
    by_semantics: dict[tuple[str, str, str, CoverageStatus, tuple[str, ...]], TestObligation] = {}
    # The obligations written from quoting scenarios, by what they ask apart from what they quote.
    by_test: dict[tuple[object, ...], list[TestObligation]] = {}
    coverage_by_behavior: dict[str, CoverageStatus] = {}
    for behavior in behaviors:
        grounded = (coverage_states or {}).get(behavior.id)
        coverage_by_behavior[behavior.id] = _coverage_status(
            candidate_tests.get(behavior.id, []), mapping_incomplete, grounded
        )
    contexts = contexts or {}
    # A finding is on Python code or on a document, never on both, so the two never compete.
    quoting = {
        behavior.id: evidence_scenarios(behavior, changes or {}, contexts.get(behavior.id))
        or schema_scenarios(behavior, schema_changes or {})
        for behavior in behaviors
    }
    quoting, joined = without_empty_returns(behaviors, changes or {}, contexts, quoting)
    weak = {
        behavior.id
        for behavior in behaviors
        if quoting[behavior.id]
        and weakly_anchored(behavior, changes or {}, contexts.get(behavior.id))
    }
    kinds = {
        behavior.id: primary_kind(behavior, changes or {}, contexts.get(behavior.id))
        for behavior in behaviors
    }
    folded = _folded(behaviors, quoting, weak, kinds, contexts, coverage_by_behavior, joined)
    quoting = with_passed_parameters(
        behaviors, changes or {}, contexts, quoting, folded, tested or {}
    )
    # The obligation each behavior's first scenario became, for a folded behavior to join, and the
    # one its first scenario that asks for a test became, a review question's not being one.
    first_obligation: dict[str, TestObligation] = {}
    first_test: dict[str, TestObligation] = {}
    for behavior in behaviors:
        candidates = candidate_tests.get(behavior.id, [])
        coverage = coverage_by_behavior[behavior.id]
        gap = TEST_GAP_WITH_CANDIDATES if candidates else TEST_GAP_WITHOUT_CANDIDATES
        scenarios: tuple[Scenario, ...] = (
            ()
            if behavior.id in folded
            else quoting[behavior.id] or CATEGORY_PROFILES[behavior.category].scenarios
        )
        # The files a quoting scenario's symbol lies in, which its text does not name.
        files = tuple(sorted({item.path for item in behavior.evidence}))
        behavior_evidence_ids = {item.id for item in behavior.evidence}
        supported_suggestions = [
            Scenario(
                item.type,
                item.title,
                item.given,
                item.when,
                item.then,
                LLM_SCENARIO_RELEVANCE,
                Origin.LLM_SUPPORTED,
            )
            for item in (llm_suggestions or [])
            if set(item.evidence_ids) <= behavior_evidence_ids
        ]
        scenarios = (*scenarios, *supported_suggestions)[: rules.max_obligations_per_behavior]
        if behavior.presentation is Presentation.REVIEW_QUESTION:
            scenarios = (
                Scenario(
                    ObligationType.REVIEW,
                    "Resolve the high-risk review question",
                    "The missing assumptions and external contract are available",
                    "The inferred behavior change is reviewed",
                    "The intended observable outcome is confirmed and captured by a regression test",
                    REVIEW_SCENARIO_RELEVANCE,
                ),
                *scenarios[: max(0, rules.max_obligations_per_behavior - 1)],
            )
        for position, scenario in enumerate(scenarios):
            # A category's scenarios name no symbol, so without the coverage status in the key
            # every behavior of a category shared one obligation, and a behavior with no test
            # showed another's candidates under `candidate_exists_unverified`. Merging only
            # behaviors whose status agrees keeps an obligation's status and candidates true of
            # each one. A scenario that quotes its evidence merges only with the same quotes in
            # the same files: it names a symbol but not its file, and two files' symbols can read
            # alike. Two handlers of one plugin, each its module's `HANDLER`, shared an obligation
            # that said nowhere which of them a test should call.
            key = (
                canonical_phrase(scenario.given),
                canonical_phrase(base_when(scenario.when)),
                canonical_phrase(scenario.then),
                coverage,
                files if scenario in quoting[behavior.id] else (),
            )
            priority = obligation_priority(
                behavior.risk_score, scenario.relevance, gap, behavior.confidence
            )
            scenario_origin = scenario.origin or behavior.origin
            quoted = scenario in quoting[behavior.id]
            test = (
                scenario.type,
                canonical_phrase(scenario.title),
                canonical_phrase(base_when(scenario.when)),
                canonical_phrase(scenario.then),
                coverage,
                files,
            )
            existing = by_semantics.get(key)
            if existing is None and quoted:
                existing = _same_test(scenario.given, by_test.get(test, ()))
            if existing is not None:
                # Of one test written twice, the Given that quotes more says it, and the input
                # that names more inputs to pass.
                richer = (
                    scenario.given
                    if _quotes(existing.given) < _quotes(scenario.given)
                    else existing.given
                )
                fuller = max(existing.when, scenario.when, key=len)
                existing.behavior_change_ids = sorted(
                    set([*existing.behavior_change_ids, behavior.id])
                )
                _join(members[existing.id], behavior.id)
                existing.priority = max(existing.priority, priority)
                if behavior.confidence > existing.confidence:
                    existing.type = scenario.type
                    existing.title = scenario.title
                    existing.given = scenario.given
                    existing.when = scenario.when
                    existing.then = scenario.then
                    existing.origin = scenario_origin
                if key not in by_semantics:
                    existing.given = richer
                existing.when = fuller
                existing.confidence = max(existing.confidence, behavior.confidence)
                if position == 0:
                    first_obligation.setdefault(behavior.id, existing)
                if scenario.type is not ObligationType.REVIEW:
                    first_test.setdefault(behavior.id, existing)
                continue
            obligation = TestObligation(
                id=f"to-{len(generated) + 1:03d}",
                behavior_change_ids=[behavior.id],
                type=scenario.type,
                priority=priority,
                title=scenario.title,
                given=scenario.given,
                when=scenario.when,
                then=scenario.then,
                candidate_existing_tests=candidates,
                coverage_status=coverage,
                origin=scenario_origin,
                confidence=behavior.confidence,
            )
            generated.append(obligation)
            members[obligation.id] = [behavior.id]
            by_semantics[key] = obligation
            if quoted:
                by_test.setdefault(test, []).append(obligation)
            if position == 0:
                first_obligation.setdefault(behavior.id, obligation)
            if scenario.type is not ObligationType.REVIEW:
                first_test.setdefault(behavior.id, obligation)
    by_id = {behavior.id: behavior for behavior in behaviors}
    for behavior_id, anchor in folded.items():
        target = first_obligation[anchor]
        behavior = by_id[behavior_id]
        candidates = candidate_tests.get(behavior_id, [])
        gap = TEST_GAP_WITH_CANDIDATES if candidates else TEST_GAP_WITHOUT_CANDIDATES
        relevance = quoting[behavior_id][0].relevance
        target.behavior_change_ids = sorted({*target.behavior_change_ids, behavior_id})
        _join(members[target.id], behavior_id)
        # An input is one its own symbol reads, and an obligation on a call written before the
        # signature changed asks only what that call does now: with `nodes` omitted, none of them
        # has a state left out.
        if _symbol(behavior) == _symbol(by_id[anchor]) and kinds[anchor] != "signature_change":
            target.when = with_inputs_of(target.when, quoting[behavior_id][0].when)
        target.priority = max(
            target.priority,
            obligation_priority(behavior.risk_score, relevance, gap, behavior.confidence),
        )
    # Pooled once every behavior has joined, from each one's own mapping: pooled as each joined,
    # a list already pooled and cut lost the order of the mappings it came from.
    for obligation in generated:
        if len(members[obligation.id]) > 1:
            obligation.candidate_existing_tests = _pooled_candidates(
                [candidate_tests.get(member, []) for member in members[obligation.id]],
                rules.max_candidate_tests_per_obligation,
                own,
            )
    _name_unrun_lines(behaviors, unrun_lines or {}, folded, first_test, first_obligation)
    ordered = sorted(
        generated, key=lambda item: (-item.priority, item.behavior_change_ids[0], item.title)
    )
    maximum = rules.max_test_obligations
    required_behaviors = [
        behavior for behavior in behaviors if behavior.risk in {RiskLabel.HIGH, RiskLabel.CRITICAL}
    ]
    required: list[TestObligation] = []
    required_ids: set[int] = set()
    for behavior in required_behaviors:
        # Every behavior emits at least one scenario, so a match is expected — but a bare
        # `next` would raise `StopIteration` rather than a `WeaverError` if that ever stopped
        # holding, and the tool boundary can only report that as an opaque internal error.
        linked = next((item for item in ordered if behavior.id in item.behavior_change_ids), None)
        if linked is None:
            continue
        if id(linked) not in required_ids:
            required_ids.add(id(linked))
            required.append(linked)
    if len(required) > maximum:
        selected = [
            *required[: max(0, maximum - 1)],
            _group_overflow(
                required[max(0, maximum - 1) :],
                required_behaviors,
                candidate_tests,
                coverage_by_behavior,
                rules,
                own,
            ),
        ]
    else:
        # Identity, not value equality: obligations are Pydantic models whose comparison is
        # field-wise, and reading a list while extend appends to it is too subtle to rely on.
        selected = list(required)
        taken = {id(item) for item in selected}
        selected.extend(item for item in ordered if id(item) not in taken)
        selected = selected[:maximum]
    # Count what was generated and then dropped. The grouped overflow obligation is synthetic,
    # so it is deliberately not credited as having emitted the behaviors it merely links.
    emitted_ids = {item.id for item in selected}
    omitted = sum(1 for item in generated if item.id not in emitted_ids)
    selected.sort(key=lambda item: (-item.priority, item.behavior_change_ids[0], item.title))
    for index, obligation in enumerate(selected, start=1):
        obligation.id = f"to-{index:03d}"
    return selected, omitted
