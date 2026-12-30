"""Typed orchestration for the bounded read-only semantic diff pipeline."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any
from uuid import uuid4

from pydantic import ValidationError

from .ast_diff import AstAnalysis, StructuralDelta, analyze_ast
from .ast_diff.limits import MAX_CHANGED_VALUE_CHARS, Deadline
from .ast_diff.withheld import Span, redacted_source
from .baseline import Baseline, compare_with_baseline, load_baseline
from .call_graph import build_call_graph
from .change_groups import group_changes
from .config import load_config
from .coverage_map import (
    ContextTests,
    CoverageMap,
    load_coverage,
    load_coverage_data,
    summarize,
)
from .errors import ErrorCode, WeaverError, refused_location
from .evidence_scenarios import (
    Change,
    Context,
    UnrunLine,
    changes_by_evidence,
    contexts_of,
    tested_parameters,
)
from .git_diff import (
    ChangedFile,
    DiffCollection,
    GitRepository,
    changed_files,
    collect_diff,
    read_history,
)
from .llm_client import LlmClient
from .models import (
    AnalysisResult,
    AnalyzeRequest,
    BehaviorCategory,
    BehaviorChange,
    CandidateTest,
    CoverageSummary,
    Evidence,
    LlmStatus,
    OmittedScope,
    Origin,
    Presentation,
    RepositoryIdentity,
    RiskLabel,
    ScopeMetadata,
    Summary,
    TestObligation,
    WeaverConfig,
)
from .obligations import generate_obligations
from .path_policy import (
    critical_weight,
    ensure_authorized_path,
    exclusion_reason,
    glob_matches,
    has_test_module_name,
    redact_text,
)
from .renderer import render_transport
from .schema_diff import DocumentAnalysis, analyze_schemas, analyze_settings
from .schema_diff.load import DOCUMENTS_TIMEOUT_SECONDS
from .schema_scenarios import schema_changes_by_evidence
from .scoring import advisory_verdict, confidence_score, score_risk
from .selection import select_tests
from .semantic_candidates import (
    NAMING_NOTHING,
    SemanticCandidate,
    build_candidates,
    evidence_id,
    evidence_identity,
)
from .semantic_interpreter import InterpreterResult, interpret_candidates
from .test_mapper import (
    Executed,
    TestIndex,
    build_test_index,
    changed_tests,
    defines_tests,
    map_candidate_tests,
    passed_in,
)
from .textutil import canonical_phrase

HIGH_IMPACT_DELTA_KINDS = {
    "signature_change",
    "comparison_change",
    "raise_change",
    "call_change",
}
README_NAMES = frozenset({"readme", "readme.md", "readme.rst", "readme.txt"})
INCOMPLETE_EXCLUSION_REASONS = (
    "aggregate_source_limit",
    "binary",
    "oversized_or_non_utf8",
    "symlink_or_gitlink",
)


def _validation_error(exc: ValidationError) -> WeaverError:
    return WeaverError(
        ErrorCode.CONFIGURATION_ERROR,
        f"Invalid tool argument at {refused_location(exc, 'request')}.",
        "Check required fields, output_format, include/exclude patterns, and unknown fields.",
    )


def _prioritize_deltas(
    deltas: list[StructuralDelta], maximum: int, config: WeaverConfig
) -> tuple[list[StructuralDelta], int]:
    grouped: dict[tuple[str, str], list[StructuralDelta]] = defaultdict(list)
    for delta in deltas:
        grouped[(delta.path, delta.symbol)].append(delta)
    ordered = sorted(
        grouped.items(),
        key=lambda item: (
            -critical_weight(item[0][0], config.critical_paths),
            -sum(delta.kind in HIGH_IMPACT_DELTA_KINDS for delta in item[1]),
            item[0],
        ),
    )
    selected = ordered[:maximum]
    return [delta for _, items in selected for delta in items], max(0, len(ordered) - maximum)


def _head_files(repo: GitRepository, head_commit: str) -> list[str]:
    """The head revision's paths, or none where listing them crosses a safe Git boundary."""
    try:
        return repo.list_files(head_commit)
    except WeaverError:
        return []


def _read_readme_excerpt(repo: GitRepository, head_commit: str, config: WeaverConfig) -> str | None:
    if config.rules.max_readme_chars == 0:
        return None
    readme = next(
        (
            path
            for path in _head_files(repo, head_commit)
            # Repository-root only, so the path is already its own basename.
            if "/" not in path
            and path.casefold() in README_NAMES
            and not exclusion_reason(path)
            and not any(glob_matches(path, pattern) for pattern in config.paths.exclude)
        ),
        None,
    )
    if readme is None:
        return None
    source = repo.read_blob(
        head_commit,
        readme,
        min(config.rules.max_file_bytes, max(4096, config.rules.max_readme_chars * 4)),
    )
    if source is None:
        return None
    return redact_text(source, max_chars=config.rules.max_readme_chars)


@dataclass
class _DedupEntry:
    """A retained candidate's slot plus the derived keys the merge scan would otherwise recompute.

    Holds the output index rather than the candidate itself, because candidates are immutable
    and merging therefore replaces the retained entry instead of editing it.
    """

    index: int
    evidence_ids: set[str]
    phrase: str


def _merge_duplicate(existing: SemanticCandidate, incoming: SemanticCandidate) -> SemanticCandidate:
    """Fold a duplicate into the retained candidate, keeping the retained ``(path, symbol)``."""
    evidence_by_id = {item.id: item for item in existing.evidence}
    for evidence in incoming.evidence:
        evidence_by_id.setdefault(evidence.id, evidence)
    own = (existing.path, existing.symbol)
    stronger = incoming.confidence_baseline > existing.confidence_baseline
    return replace(
        existing,
        summary=incoming.summary if stronger else existing.summary,
        observable_impact=incoming.observable_impact if stronger else existing.observable_impact,
        confidence_baseline=max(existing.confidence_baseline, incoming.confidence_baseline),
        # By ID, but the retained symbol's own evidence first. The report reads a finding's
        # symbol from its first evidence, and a model's claim can cite another symbol's beside
        # it: sorted by ID alone, a claim on a removed method that also cited its class's
        # evidence moved the method's finding to the class.
        evidence=tuple(
            sorted(
                evidence_by_id.values(),
                key=lambda item: (evidence_identity((item,)) != own, item.id),
            )
        ),
        assumptions=tuple(sorted({*existing.assumptions, *incoming.assumptions})),
        rule_ids=tuple(sorted({*existing.rule_ids, *incoming.rule_ids})),
        related_calls=existing.related_calls | incoming.related_calls,
        related_paths=existing.related_paths | incoming.related_paths,
        assigned_names=existing.assigned_names | incoming.assigned_names,
        origin=(
            Origin.LLM_SUPPORTED if incoming.origin is Origin.LLM_SUPPORTED else existing.origin
        ),
    )


def _deduplicate_candidates(candidates: list[SemanticCandidate]) -> list[SemanticCandidate]:
    output: list[SemanticCandidate] = []
    # Bucketing by identity keeps the scan to same-symbol peers, and each entry carries its
    # evidence set and normalized phrase so neither is rebuilt per comparison.
    buckets: dict[tuple[str, str, BehaviorCategory], list[_DedupEntry]] = defaultdict(list)
    for candidate in candidates:
        candidate_evidence = {item.id for item in candidate.evidence}
        candidate_phrase = canonical_phrase(candidate.observable_impact)
        bucket = buckets[(candidate.path, candidate.symbol, candidate.category)]
        entry = next(
            (
                item
                for item in bucket
                if candidate_evidence & item.evidence_ids or item.phrase == candidate_phrase
            ),
            None,
        )
        if entry is None:
            bucket.append(_DedupEntry(len(output), candidate_evidence, candidate_phrase))
            output.append(candidate)
            continue
        existing = output[entry.index]
        entry.evidence_ids |= candidate_evidence
        if candidate.confidence_baseline > existing.confidence_baseline:
            entry.phrase = candidate_phrase
        output[entry.index] = _merge_duplicate(existing, candidate)
    return output


def _bootstrap(
    arguments: dict[str, Any],
) -> tuple[AnalyzeRequest, GitRepository, str, str, WeaverConfig, list[str]]:
    try:
        request = AnalyzeRequest.model_validate(arguments)
    except ValidationError as exc:
        raise _validation_error(exc) from exc
    authorized_request_path = ensure_authorized_path(Path(request.repo_path))
    repo = GitRepository.open(str(authorized_request_path))
    ensure_authorized_path(repo.root)
    base_commit = repo.resolve_ref(request.base_ref)
    head_commit = repo.resolve_ref(request.head_ref)
    config, config_warnings = load_config(repo.root, request)
    return request, repo, base_commit, head_commit, config, config_warnings


@dataclass
class _PipelineState:
    """Cross-stage accounting every stage contributes to.

    Scope omissions, warnings, and the two truncation flags used to be seven separate values
    threaded through six-element return tuples. Collecting them here means a stage records what
    it dropped at the point it drops it, and adding a new omission reason touches one call site.
    """

    omitted: list[OmittedScope] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    scope_truncated: bool = False
    confidence_truncated: bool = False

    def record_omitted(
        self, reason: str, count: int, *, scope: bool = False, confidence: bool = False
    ) -> None:
        """Record a non-zero omission and, when asked, the truncation it implies."""
        if not count:
            return
        self.omitted.append(OmittedScope(reason=reason, count=count))
        self.scope_truncated |= scope
        self.confidence_truncated |= confidence


@dataclass(frozen=True)
class _ScoredCandidate:
    """A reportable candidate carried together with everything later stages derived for it.

    Replaces two parallel dictionaries that were keyed differently — one by ``id(candidate)``
    and one by list position — and could disagree the moment a candidate was copied.
    """

    candidate: SemanticCandidate
    confidence: float
    tests: list[CandidateTest] = field(default_factory=list)


def _is_test_module(item: ChangedFile) -> bool:
    source = item.new_text if item.new_text is not None else item.old_text
    return source is not None and has_test_module_name(item.path) and defines_tests(source)


def _set_aside_test_modules(collection: DiffCollection, config: WeaverConfig) -> None:
    """Leave out a changed file named like a test module once its source shows it is one.

    Collection already left out what a path settles: test roots and `conftest.py`. A name such
    as `test_*.py` does not settle it — this repository's own `test_mapper.py` is production
    code — so such a file is test code only when candidate-test discovery would find a test in
    it: the head revision decides, or the base one for a deleted file.
    """
    if config.rules.analyze_test_files:
        return
    kept = [item for item in collection.files if not _is_test_module(item)]
    set_aside = len(collection.files) - len(kept)
    if not set_aside:
        return
    collection.files = kept
    counts = Counter(collection.excluded_counts)
    counts["test_file"] += set_aside
    collection.excluded_counts = dict(sorted(counts.items()))


def _collect_scope(
    collection: DiffCollection,
    ast_result: AstAnalysis,
    schema_result: DocumentAnalysis,
    settings_result: DocumentAnalysis,
    config: WeaverConfig,
    state: _PipelineState,
) -> tuple[list[StructuralDelta], int, int]:
    incomplete_exclusions = sum(
        collection.excluded_counts.get(reason, 0) for reason in INCOMPLETE_EXCLUSION_REASONS
    )
    if schema_result.out_of_time:
        # Past the documents' time, as others are past their count or their bytes.
        collection.omitted_counts["document_limit"] = (
            collection.omitted_counts.get("document_limit", 0) + schema_result.out_of_time
        )
        collection.truncated = True
    state.omitted.extend(
        OmittedScope(reason=reason, count=count)
        for reason, count in sorted(collection.omitted_counts.items())
        if count
    )
    # A configuration file the repository names was asked for, so one left unread leaves the
    # analysis incomplete, as an unreadable Python file does.
    truncated_input = (
        collection.truncated
        or bool(incomplete_exclusions)
        or bool(collection.excluded_counts.get("unreadable_config_file"))
    )
    state.scope_truncated |= truncated_input
    state.confidence_truncated |= truncated_input
    state.record_omitted(
        "parse_incomplete_files",
        ast_result.failed_files - ast_result.resource_limited_files,
        scope=True,
    )
    state.record_omitted("ast_resource_limit", ast_result.resource_limited_files, scope=True)
    # A YAML or JSON file neither revision of which is an API schema was read only to tell.
    if schema_result.not_schema:
        collection.excluded_counts["not_api_schema"] = schema_result.not_schema
        collection.excluded_counts = dict(sorted(collection.excluded_counts.items()))
    state.record_omitted("parse_incomplete_documents", schema_result.parse_incomplete, scope=True)
    state.record_omitted("schema_delta_limit", schema_result.truncated_documents, scope=True)
    state.record_omitted(
        "parse_incomplete_config_files", settings_result.parse_incomplete, scope=True
    )
    state.record_omitted("config_delta_limit", settings_result.truncated_documents, scope=True)
    deltas = [*ast_result.deltas, *schema_result.deltas, *settings_result.deltas]
    changed_symbols = (
        ast_result.changed_symbols + schema_result.changed_symbols + settings_result.changed_symbols
    )
    if changed_symbols > config.rules.max_changed_symbols:
        deltas, omitted_count = _prioritize_deltas(deltas, config.rules.max_changed_symbols, config)
        # Reaching the cap is itself the truncation, independently of how many symbol groups
        # the prioritization happened to shed, so the flags are not conditional on the count.
        state.scope_truncated = True
        state.confidence_truncated = True
        state.record_omitted("changed_symbol_limit", omitted_count)
        changed_symbols = config.rules.max_changed_symbols
    return deltas, changed_symbols, incomplete_exclusions


def _filter_reportable(
    candidates: list[SemanticCandidate],
    config: WeaverConfig,
    state: _PipelineState,
) -> tuple[list[_ScoredCandidate], int]:
    reportable: list[_ScoredCandidate] = []
    low_confidence_omitted = 0
    refactors_omitted = 0
    for candidate in candidates:
        if (
            candidate.category is BehaviorCategory.REFACTOR
            and not config.rules.emit_low_risk_refactors
        ):
            refactors_omitted += 1
            continue
        confidence = confidence_score(candidate, truncated=state.confidence_truncated)
        if confidence < config.rules.minimum_report_confidence:
            low_confidence_omitted += 1
            continue
        reportable.append(_ScoredCandidate(candidate=candidate, confidence=confidence))
    if low_confidence_omitted:
        state.warnings.append(
            f"Moved {low_confidence_omitted} finding(s) below the minimum confidence into limitations."
        )
        state.record_omitted("minimum_confidence", low_confidence_omitted)
    state.record_omitted("low_risk_refactor_policy", refactors_omitted)
    return reportable, low_confidence_omitted


def _load_coverage(config: WeaverConfig, state: _PipelineState) -> CoverageMap | None:
    """Ingest the configured coverage report, if any.

    The report is untrusted input data: bounded, parsed with the standard library, and never
    executed. An unreadable report is a hard `COVERAGE_UNREADABLE` error rather than a silent
    downgrade — a reviewer who asked for grounded coverage should not be handed ungrounded
    output that looks identical.
    """
    report_path = config.coverage.report_path
    if not report_path:
        return None
    return load_coverage(ensure_authorized_path(Path(report_path)), config)


def _load_coverage_data(config: WeaverConfig) -> CoverageMap | None:
    """Ingest the configured coverage.py data file, if any, for which test ran each line.

    Untrusted like the report, and as hard an error when unreadable: someone who asked which
    tests ran a change should not be handed candidates that look as if none had. It is read
    only beside the report: the data file says which test ran a line, never which lines did not
    run, which coverage.py computes from the source for the report.
    """
    data_path = config.coverage.data_path
    if not data_path:
        return None
    if not config.coverage.report_path:
        raise WeaverError(
            ErrorCode.CONFIGURATION_ERROR,
            "A coverage data file was named without the coverage report of the same run.",
            "Pass the run's coverage.py JSON or lcov report beside it, as coverage_report, "
            "--coverage, or coverage.report_path.",
        )
    return load_coverage_data(ensure_authorized_path(Path(data_path)), config)


def _load_baseline(request: AnalyzeRequest, config: WeaverConfig) -> Baseline | None:
    """Read the earlier analysis to compare with, if the request names one.

    Like a coverage report, an unreadable baseline is a hard `BASELINE_UNREADABLE` error: a
    reviewer who asked what changed since should not be handed an analysis that compared
    nothing and looks the same as one that did.
    """
    if not request.baseline_report:
        return None
    return load_baseline(
        ensure_authorized_path(Path(request.baseline_report)), config.rules.max_baseline_bytes
    )


def _changed_head_lines(collection: DiffCollection) -> dict[str, frozenset[int]]:
    """Per path, the head-side lines the diff added or replaced.

    Hunks are collected with `--unified=0`, so a hunk's new-side span is exactly its changed
    lines, with no context around them; a pure deletion has none.
    """
    lines: dict[str, set[int]] = defaultdict(set)
    for item in collection.files:
        for hunk in item.hunks:
            lines[item.path].update(range(hunk.new_start, hunk.new_start + hunk.new_count))
    return {path: frozenset(values) for path, values in lines.items()}


def _finding_lines(
    candidate: SemanticCandidate, changed_lines: Mapping[str, frozenset[int]]
) -> dict[str, set[int]]:
    """The changed head-side lines a finding rests on: its evidence spans, cut to the diff.

    An evidence span is a whole symbol — for `<module>`, the whole file — so judging the span
    itself judged lines the diff never touched: one uncovered line anywhere in a function hid a
    fully covered change, and the summary counted unchanged lines, some of them twice.
    """
    lines: dict[str, set[int]] = defaultdict(set)
    for item in candidate.evidence:
        if item.new_lines is None:
            continue
        span = range(item.new_lines.start, item.new_lines.end + 1)
        lines[item.path].update(line for line in changed_lines.get(item.path, ()) if line in span)
    return {path: values for path, values in lines.items() if values}


def _executed_tests(
    coverage: CoverageMap | None,
    contexts: CoverageMap | None,
    reportable: list[_ScoredCandidate],
    index: TestIndex,
    changed_lines: Mapping[str, frozenset[int]],
    state: _PipelineState,
) -> dict[int, Executed]:
    """Per Python finding, by position, the indexed tests the test contexts say executed its
    changed lines: those of the coverage data file when there is one, and of the report itself
    otherwise.

    Contexts that ran the changed lines, but none of whose tests is one the analysis found, are
    named in a warning, as unmatched files are: their test IDs and the repository's paths may
    share no suffix. So are contexts that give each line one test, as Python 3.14's default
    coverage core records them, which may leave out tests that ran the change.
    """
    if coverage is None:
        return {}
    source = contexts or coverage
    if contexts is not None and not contexts.tests:
        state.warnings.append(
            "The coverage data file records no per-test contexts; record them with "
            "pytest --cov-context=test."
        )
    if source.contexts_incomplete:
        state.warnings.append(
            "The coverage test contexts exceeded their bounds and were read in part; tests that "
            "executed the changed lines may be missing."
        )
    if source.one_test_per_line():
        state.warnings.append(
            "The coverage test contexts name several tests but no line that more than one of "
            "them ran, as coverage.py's sys.monitoring core, its default on Python 3.14 and "
            "later, records them; tests that executed the changed lines may be missing. Record "
            "the run with COVERAGE_CORE=ctrace."
        )
    if not source.tests:
        return {}
    tests = ContextTests([(test.path, test.symbol) for test in index.tests])
    executed: dict[int, Executed] = {}
    named = False
    for position, item in enumerate(reportable):
        if not item.candidate.path.endswith(".py"):
            continue
        lines_by_path = _finding_lines(item.candidate, changed_lines)
        by_label = source.executed(lines_by_path)
        lines: dict[int, set[tuple[str, int]]] = defaultdict(set)
        for label, ran in by_label.items():
            named = True
            for test in tests.positions(label):
                lines[test] |= ran
        if lines:
            # A line some test ran was measured, whether or not the report knows its file.
            ran_at_all = len(set().union(*by_label.values()))
            executed[position] = Executed(
                measured=max(coverage.measured(lines_by_path), ran_at_all),
                tests={test: len(ran) for test, ran in lines.items()},
            )
    if named and not executed:
        state.warnings.append(
            "The coverage test contexts name tests that executed the changed lines, but none of "
            "them is a test the analysis found; check that their test IDs share a path suffix "
            "with the repository's."
        )
    return executed


def _candidate_coverage_state(
    coverage: CoverageMap,
    candidate: SemanticCandidate,
    changed_lines: Mapping[str, frozenset[int]],
) -> str:
    """Grounded verdict for one finding: unanimous or nothing.

    Any disagreement, any file the report does not cover, or a finding with no changed head-side
    line to judge yields `unknown`, which leaves the existing static semantics in place.
    """
    states = {
        coverage.status_for_lines(path, lines)
        for path, lines in _finding_lines(candidate, changed_lines).items()
    }
    if states == {"covered"}:
        return "covered"
    if states == {"uncovered"}:
        return "uncovered"
    return "unknown"


def _unrun_lines(
    coverage: CoverageMap | None,
    behaviors: list[BehaviorChange],
    deltas: list[StructuralDelta],
    collection: DiffCollection,
    withheld: Mapping[str, tuple[Span, ...]],
) -> dict[str, tuple[UnrunLine, ...]]:
    """Per behavior, the changed lines of its symbols' own code that the report says no test ran,
    each with its file and its text, redacted as evidence is, without the literals `withheld`
    places in the file: the name that tells one to be a secret may be on another line.

    A behavior's evidence span is its whole symbol, and a function's holds the functions nested
    in it, whose lines are theirs. So the lines are each delta's `own_lines`: inside the symbol,
    outside what it holds, and never its docstring, or for `<module>` a definition. A file the
    report does not cover names none. In the Action's field test, where a change's own tests ran
    every other changed line of a callable it added, these were the error paths: an `except`
    clause and what it raised, or a `raise` under a check.
    """
    if coverage is None:
        return {}
    own = {
        evidence_id(position): delta.own_lines
        for position, delta in enumerate(deltas, start=1)
        if delta.own_lines
    }
    texts = {item.path: item.new_text for item in collection.files if item.new_text is not None}
    rows_of: dict[str, list[str]] = {}
    found: dict[str, tuple[UnrunLine, ...]] = {}
    for behavior in behaviors:
        by_path: dict[str, set[int]] = defaultdict(set)
        for item in behavior.evidence:
            by_path[item.path].update(own.get(item.id, ()))
        lines: list[UnrunLine] = []
        for path in sorted(by_path):
            if path not in rows_of:
                source = redacted_source(texts.get(path) or "", withheld.get(path, ()))
                rows_of[path] = source.splitlines()
            rows = rows_of[path]
            # Own lines are read from this same text, so each is one of its rows.
            unrun = [n for n in sorted(coverage.unexecuted(path, by_path[path])) if n <= len(rows)]
            lines.extend(
                UnrunLine(
                    path,
                    number,
                    redact_text(rows[number - 1].strip(), max_chars=MAX_CHANGED_VALUE_CHARS),
                )
                for number in unrun
            )
        if lines:
            found[behavior.id] = tuple(lines)
    return found


def _materialize_behaviors(
    reportable: list[_ScoredCandidate],
    config: WeaverConfig,
    *,
    fallback_mode: bool,
    partial_fallback: bool,
    coverage: CoverageMap | None = None,
    changed_lines: Mapping[str, frozenset[int]] | None = None,
) -> tuple[list[BehaviorChange], dict[str, list[CandidateTest]], dict[str, str]]:
    behaviors: list[BehaviorChange] = []
    tests_by_behavior: dict[str, list[CandidateTest]] = {}
    coverage_states: dict[str, str] = {}
    for index, scored in enumerate(reportable, start=1):
        candidate = scored.candidate
        coverage_state = (
            _candidate_coverage_state(coverage, candidate, changed_lines or {})
            if coverage is not None
            else None
        )
        risk_score, risk, explanation = score_risk(
            candidate, scored.tests, config.critical_paths, coverage_state
        )
        presentation = (
            Presentation.REVIEW_QUESTION
            if risk in {RiskLabel.HIGH, RiskLabel.CRITICAL}
            and scored.confidence < config.rules.review_question_confidence
            else Presentation.FINDING
        )
        origin = candidate.origin
        if (fallback_mode or partial_fallback) and origin is Origin.DETERMINISTIC:
            origin = Origin.DETERMINISTIC_FALLBACK
        behavior = BehaviorChange(
            id=f"bc-{index:03d}",
            category=candidate.category,
            summary=candidate.summary,
            observable_impact=candidate.observable_impact,
            risk=risk,
            risk_score=risk_score,
            confidence=scored.confidence,
            evidence=list(candidate.evidence),
            assumptions=list(candidate.assumptions),
            presentation=presentation,
            origin=origin,
            score_explanation=explanation,
        )
        behaviors.append(behavior)
        tests_by_behavior[behavior.id] = scored.tests
        if coverage_state is not None:
            coverage_states[behavior.id] = coverage_state
    return behaviors, tests_by_behavior, coverage_states


def _join_unknown_to_named(
    behaviors: list[BehaviorChange],
    obligations: list[TestObligation],
    reportable: list[_ScoredCandidate],
) -> tuple[list[BehaviorChange], list[TestObligation], list[_ScoredCandidate]]:
    """An unknown finding beside one that names a category, on the same symbol, joins it.

    The named finding already says how the symbol changed, and the unknown one only that something
    else in it did: on the labeled benchmark's development cases, 81 unknown findings stood beside
    a named one on their symbol, each a finding in no expected category. The unknown finding's
    evidence is appended to the named one's, and its obligations, written before the join, now
    point to it, so a changed condition keeps the scenario that exercises both its outcomes. The
    named finding keeps its own summary, confidence, risk, and assumptions. Of several named
    findings, the one of the highest confidence takes it. An unknown finding beside a refactor
    alone stays, as does a review question, which asks what static analysis cannot tell.
    Findings and obligations are numbered again in their order.
    """
    targets: dict[tuple[str, str], BehaviorChange] = {}
    for behavior in behaviors:
        if behavior.category in NAMING_NOTHING:
            continue
        symbol = evidence_identity(behavior.evidence)
        current = targets.get(symbol)
        if current is None or (behavior.confidence, behavior.category.value) > (
            current.confidence,
            current.category.value,
        ):
            targets[symbol] = behavior
    joined: dict[str, str] = {}
    for behavior in behaviors:
        target = targets.get(evidence_identity(behavior.evidence))
        if (
            target is not None
            and behavior.category is BehaviorCategory.UNKNOWN
            and behavior.presentation is not Presentation.REVIEW_QUESTION
        ):
            joined[behavior.id] = target.id
    return _join_findings(behaviors, obligations, reportable, joined, relink=True)


def _join_findings(
    behaviors: list[BehaviorChange],
    obligations: list[TestObligation],
    reportable: list[_ScoredCandidate],
    joined: Mapping[str, str],
    *,
    relink: bool,
) -> tuple[list[BehaviorChange], list[TestObligation], list[_ScoredCandidate]]:
    """Each finding `joined` maps to another joins it: its evidence is appended to the other's.
    Its obligations, written before the join, point to that one where `relink` says so, and
    otherwise go with it, kept only for the other findings they cover. Findings and obligations are
    numbered again in their order.
    """
    if not joined:
        return behaviors, obligations, reportable
    by_id = {
        behavior.id: (behavior, item) for behavior, item in zip(behaviors, reportable, strict=True)
    }
    added_evidence: dict[str, list[Evidence]] = defaultdict(list)
    added_names: dict[str, set[str]] = defaultdict(set)
    for joining_id, target_id in joined.items():
        joining, item = by_id[joining_id]
        added_evidence[target_id].extend(joining.evidence)
        added_names[target_id].update(item.candidate.assigned_names)
    numbered: dict[str, str] = {}
    kept: list[BehaviorChange] = []
    kept_items: list[_ScoredCandidate] = []
    for behavior, item in zip(behaviors, reportable, strict=True):
        if behavior.id in joined:
            continue
        numbered[behavior.id] = f"bc-{len(kept) + 1:03d}"
        kept.append(
            behavior.model_copy(
                update={
                    "id": numbered[behavior.id],
                    "evidence": [*behavior.evidence, *added_evidence.get(behavior.id, [])],
                }
            )
        )
        # Change groups read the variables a finding's top-level code writes, the joined
        # finding's among them.
        names = added_names.get(behavior.id)
        kept_items.append(
            replace(
                item,
                candidate=replace(
                    item.candidate, assigned_names=item.candidate.assigned_names | names
                ),
            )
            if names
            else item
        )
    if relink:
        for joining_id, target_id in joined.items():
            numbered[joining_id] = numbered[target_id]
    relinked = [
        obligation.model_copy(
            update={
                "behavior_change_ids": sorted(
                    {numbered[item] for item in obligation.behavior_change_ids if item in numbered}
                )
            }
        )
        for obligation in obligations
        if any(item in numbered for item in obligation.behavior_change_ids)
    ]
    relinked.sort(key=lambda item: (-item.priority, item.behavior_change_ids[0], item.title))
    for index, obligation in enumerate(relinked, start=1):
        obligation.id = f"to-{index:03d}"
    return kept, relinked, kept_items


# The kinds of symbol a method is, the only kind that implements what a class declares.
METHOD_KINDS = frozenset({"method", "async_method"})


def _implements(owner: str, owner_bases: tuple[str, ...], declaring: str) -> bool:
    """Whether a class implements the one that declares a method: it names that class among its
    bases, or its name holds that class's name, `JsonFridgeRepository` for `FridgeRepository`.
    The declaring class's own method of that name is the declaration, never among the others."""
    name = owner.rpartition(".")[2]
    return declaring in name or any(base.rpartition(".")[2] == declaring for base in owner_bases)


def _join_declared_to_implementation(
    behaviors: list[BehaviorChange],
    obligations: list[TestObligation],
    reportable: list[_ScoredCandidate],
    changes: Mapping[str, Change],
) -> tuple[list[BehaviorChange], list[TestObligation], list[_ScoredCandidate]]:
    """A finding on a method that only declares what the implementations of its class define
    joins the finding on an implementation of it that the same change touches.

    A member of a `Protocol`, or an abstract method, whose body is only `...` has no code of its
    own: a call through it reaches an implementation, where a test asserts its contract. The
    Action's field test on meal-manager had five findings on a repository `Protocol`'s new or
    changed members. Each stood beside the finding on its JSON implementation's method of the same
    name, which said what to test. The declared finding's evidence is appended to the
    implementation's. Its own obligation, to test it through each class that implements it, goes
    with it. An implementation is a method of the same name on another class that names the
    declaring class among its bases, or whose name holds the declaring class's name. Of several,
    the finding in the declared one's category comes first, then the one of the highest confidence.
    A declared finding with no such implementation stays, with that obligation, as does a review
    question, and a declaration removed.
    """
    declared: list[BehaviorChange] = []
    implementations: list[tuple[BehaviorChange, Change]] = []
    for behavior in behaviors:
        change = changes.get(behavior.evidence[0].id)
        if change is None or "." not in (behavior.evidence[0].symbol or ""):
            continue
        if change.declared_only:
            if (
                behavior.presentation is not Presentation.REVIEW_QUESTION
                and change.kind != "symbol_removed"
            ):
                declared.append(behavior)
        elif change.symbol_kind in METHOD_KINDS:
            implementations.append((behavior, change))
    joined: dict[str, str] = {}
    for behavior in declared:
        owner, _, method = (behavior.evidence[0].symbol or "").rpartition(".")
        declaring = owner.rpartition(".")[2]
        candidates = [
            other
            for other, change in implementations
            if (other.evidence[0].symbol or "").rpartition(".")[2] == method
            and _implements(
                (other.evidence[0].symbol or "").rpartition(".")[0], change.owner_bases, declaring
            )
        ]
        if candidates:
            target = min(
                candidates,
                key=lambda other: (
                    other.category is not behavior.category,
                    -other.confidence,
                    other.evidence[0].path,
                    other.evidence[0].symbol or "",
                ),
            )
            joined[behavior.id] = target.id
    return _join_findings(behaviors, obligations, reportable, joined, relink=False)


def _raised_name(text: str) -> str:
    """The class a raised expression names: `LabelError` for `LabelError(f'...')`, and for
    `errors.LabelError`."""
    return text.partition("(")[0].strip().rpartition(".")[2]


def _raises(change: Change, name: str) -> bool:
    """Whether a delta shows its symbol raising the class `name`: a raise the change adds to it, or
    an outcome of the callable the change adds."""
    if change.kind == "raise_change" and any(_raised_name(text) == name for text in change.added):
        return True
    return any(kind == "raise" and _raised_name(value) == name for kind, value, _ in change.exits)


def _join_exception_to_raiser(
    behaviors: list[BehaviorChange],
    obligations: list[TestObligation],
    reportable: list[_ScoredCandidate],
    changes: Mapping[str, Change],
) -> tuple[list[BehaviorChange], list[TestObligation], list[_ScoredCandidate]]:
    """A finding on an added exception class with nothing of its own joins the finding on code
    that raises it.

    Such a class names an exception among its bases, and its body holds nothing but a docstring,
    `...`, or `pass`. A test that raises it tests what it inherits, and what it means is where
    code raises it: what for, with what message, and what the caller then sees. In the Action's
    field test on claim-ledger, `Refused(Exception)` and `LabelError(Exception)` each asked to be
    "characterized", beside findings on the functions that raise them, which said what to test.
    The class's evidence is appended to the finding of the first code that raises it, in the
    class's own file first, then in line order. Its own obligation goes with it. Such code adds a
    raise of the class, or is a callable the change adds that raises it. A class no finding raises
    stays, as does a review question.
    """
    exceptions: list[tuple[BehaviorChange, str]] = []
    for behavior in behaviors:
        first = behavior.evidence[0]
        change = changes.get(first.id)
        if (
            change is not None
            and change.bare_exception
            and change.kind == "symbol_added"
            and behavior.presentation is not Presentation.REVIEW_QUESTION
        ):
            exceptions.append((behavior, (first.symbol or "").rpartition(".")[2]))
    joined: dict[str, str] = {}
    for behavior, name in exceptions:
        path = behavior.evidence[0].path
        raisers = [
            other
            for other in behaviors
            if all(other is not item for item, _ in exceptions)
            and any(
                (change := changes.get(item.id)) is not None and _raises(change, name)
                for item in other.evidence
            )
        ]
        if raisers:
            target = min(
                raisers,
                key=lambda other: (
                    other.evidence[0].path != path,
                    other.evidence[0].path,
                    _first_line(other.evidence[0]),
                    other.evidence[0].symbol or "",
                ),
            )
            joined[behavior.id] = target.id
    return _join_findings(behaviors, obligations, reportable, joined, relink=False)


def _join_covered_names_to_reader(
    behaviors: list[BehaviorChange],
    obligations: list[TestObligation],
    reportable: list[_ScoredCandidate],
    contexts: Mapping[str, Context],
) -> tuple[list[BehaviorChange], list[TestObligation], list[_ScoredCandidate]]:
    """A finding on a module's top-level code whose every name is one the change adds, read only
    by code with a finding of its own, joins the first of those findings.

    That code changed to read the names, and its findings say what it does with them. In the
    Action's field test on claim-ledger, push c595bd1 added `EARLIER_SUFFIX`, which only the new
    `_taken` and `earlier` read, and its finding asked what they do "with the changed"
    `EARLIER_SUFFIX`, beside their own findings, which said what to test. The module finding's
    evidence is appended to the finding of the first code that reads one of its names, in its own
    file first, then in line order, and its obligation goes with it. A name given a value that
    lists cases, a tuple, list, set, or dict written out, keeps the finding: each item is a case
    its readers handle, which their findings do not list. So does a module finding with evidence
    besides that assignment, and a review question.
    """
    by_node: dict[tuple[str, str], list[BehaviorChange]] = defaultdict(list)
    for behavior in behaviors:
        first = behavior.evidence[0]
        by_node[(first.path, first.symbol or "<module>")].append(behavior)
    joining = {
        behavior.id
        for behavior in behaviors
        if (context := contexts.get(behavior.id)) is not None
        and context.covering
        and len(behavior.evidence) == 1
        and behavior.presentation is not Presentation.REVIEW_QUESTION
    }
    joined: dict[str, str] = {}
    for behavior in behaviors:
        if behavior.id not in joining:
            continue
        path = behavior.evidence[0].path
        # Top-level code of another module can read a name: a finding joining in turn takes none.
        readers = [
            other
            for node in contexts[behavior.id].covering
            for other in by_node.get(node, ())
            if other.id not in joining
        ]
        if readers:
            target = min(
                readers,
                key=lambda other: (
                    other.evidence[0].path != path,
                    other.evidence[0].path,
                    _first_line(other.evidence[0]),
                    other.evidence[0].symbol or "",
                ),
            )
            joined[behavior.id] = target.id
    return _join_findings(behaviors, obligations, reportable, joined, relink=False)


def _first_line(evidence: Evidence) -> int:
    """The first line of what the evidence shows, on its new side if it has one."""
    lines = evidence.new_lines or evidence.old_lines
    return lines.start if lines is not None else 0


def _summary_metrics(
    behaviors: list[BehaviorChange],
    obligations: list[TestObligation],
    *,
    scope_truncated: bool,
    failed_files: int,
) -> tuple[RiskLabel, int, float, dict[RiskLabel, int]]:
    if behaviors:
        highest = max(behaviors, key=lambda item: item.risk_score)
        overall_risk = highest.risk
        overall_score = highest.risk_score
        obligation_weights = Counter(
            behavior_id
            for obligation in obligations
            for behavior_id in obligation.behavior_change_ids
        )
        total_weight = sum(max(1, obligation_weights[item.id]) for item in behaviors)
        overall_confidence = round(
            sum(item.confidence * max(1, obligation_weights[item.id]) for item in behaviors)
            / total_weight,
            3,
        )
    else:
        overall_risk = RiskLabel.LOW
        overall_score = 0
        overall_confidence = 0.0 if scope_truncated or failed_files else 1.0
    risk_counts = {label: 0 for label in RiskLabel}
    for behavior in behaviors:
        risk_counts[behavior.risk] += 1
    return overall_risk, overall_score, overall_confidence, risk_counts


def _inspected(schemas: bool, settings: bool) -> str:
    """The limitation that says what was read: Python source, and the documents that were."""
    kinds = [
        "Python source",
        *(["API schemas"] if schemas else []),
        *(["configuration files"] if settings else []),
    ]
    if len(kinds) == 1:
        return "Only committed Python source at the resolved refs was inspected."
    listed = " and ".join(kinds) if len(kinds) == 2 else f"{kinds[0]}, {kinds[1]}, and {kinds[2]}"
    return f"Only committed {listed} at the resolved refs were inspected."


def _build_limitations(
    *,
    collection: DiffCollection,
    ast_result: AstAnalysis,
    schema_result: DocumentAnalysis,
    settings_result: DocumentAnalysis,
    config_files_named: bool,
    incomplete_exclusions: int,
    low_confidence_omitted: int,
    interpreted: InterpreterResult,
    fallback_mode: bool,
    partial_fallback: bool,
    deterministic: list[SemanticCandidate],
) -> list[str]:
    unread_settings = collection.excluded_counts.get("unreadable_config_file", 0)
    limitations = [
        "Candidate test mapping is static and does not prove runtime coverage.",
        _inspected(bool(schema_result.analyzed_paths), bool(settings_result.analyzed_paths)),
        "Repository code and tests were not imported, executed, built, installed, or modified.",
    ]
    rules: list[tuple[Callable[[], bool], str]] = [
        (
            lambda: (
                not collection.files
                and not schema_result.analyzed_paths
                and not settings_result.analyzed_paths
            ),
            "The bounded diff contained no included changed Python source, API schema, or "
            "configuration file."
            if config_files_named
            else "The bounded diff contained no included changed Python source or API schema.",
        ),
        (
            lambda: bool(collection.files) and not ast_result.deltas,
            "The included Python change contained no reportable behavior-bearing structural delta.",
        ),
        (
            lambda: bool(schema_result.analyzed_paths) and not schema_result.deltas,
            "The included API schema change contained no contract change; descriptions, examples, "
            "and `x-` extensions are not compared.",
        ),
        (
            lambda: bool(settings_result.analyzed_paths) and not settings_result.deltas,
            "The included configuration change set no value differently.",
        ),
        (
            lambda: bool(unread_settings),
            f"{unread_settings} configuration file(s) named by `paths.config_files` could not be "
            "read as bounded text.",
        ),
        (
            lambda: bool(low_confidence_omitted),
            f"{low_confidence_omitted} low-confidence finding(s) were not presented as facts.",
        ),
        (
            lambda: bool(ast_result.failed_files),
            f"{ast_result.failed_files} changed Python file(s) had incomplete parser context.",
        ),
        (
            lambda: bool(ast_result.resource_limited_files),
            f"{ast_result.resource_limited_files} changed Python file(s) exceeded immutable AST "
            "safety budgets.",
        ),
        (
            lambda: bool(incomplete_exclusions),
            f"{incomplete_exclusions} included Python file(s) could not be inspected within "
            "the immutable source-safety bounds.",
        ),
        (
            lambda: collection.truncated,
            "Only prioritized critical-path scope was analyzed due to resource limits.",
        ),
        (
            lambda: bool(
                interpreted.omitted_batches
                or interpreted.oversized_symbols
                or interpreted.truncated_evidence_symbols
            ),
            "Some optional model interpretation context was omitted or truncated.",
        ),
        (
            lambda: fallback_mode and bool(deterministic) and not interpreted.status.attempted,
            "No model interpreted the findings; each comes from a deterministic structural rule.",
        ),
        (
            lambda: fallback_mode and bool(deterministic) and interpreted.status.attempted,
            "LLM interpretation was unavailable; deterministic fallback was used.",
        ),
        (
            lambda: (not fallback_mode) and partial_fallback,
            "LLM interpretation was partial; deterministic fallback was retained for uncovered "
            "evidence.",
        ),
    ]
    for predicate, message in rules:
        if predicate():
            limitations.append(message)
    return limitations


def _coverage_summary(
    coverage: CoverageMap | None,
    reportable: list[_ScoredCandidate],
    state: _PipelineState,
    changed_lines: Mapping[str, frozenset[int]],
) -> CoverageSummary | None:
    """Report what the ingested coverage report actually matched.

    Unmatched files are surfaced as a warning rather than absorbed silently: a coverage report
    written against a different working directory would otherwise look exactly like a
    repository with no tests.
    """
    if coverage is None:
        return None
    lines_by_path: dict[str, set[int]] = defaultdict(set)
    for item in reportable:
        for path, lines in _finding_lines(item.candidate, changed_lines).items():
            lines_by_path[path] |= lines
    changed, covered, uncovered = summarize(coverage, lines_by_path)
    if coverage.unmatched_files:
        state.warnings.append(
            f"Coverage report matched {coverage.matched_files} changed file(s) and did not "
            f"match {coverage.unmatched_files}; unmatched files are reported as unknown, not "
            "as uncovered. Check that the report's paths share a suffix with the repository's."
        )
    return CoverageSummary(
        source=coverage.source,
        matched_files=coverage.matched_files,
        unmatched_files=coverage.unmatched_files,
        changed_lines=changed,
        covered_lines=covered,
        uncovered_lines=uncovered,
    )


def analyze(arguments: dict[str, Any], *, llm: LlmClient | None = None) -> dict[str, Any]:
    """Analyze committed changes to Python source, API schemas, and named configuration files,
    and return the requested transport dictionary."""
    request, repo, base_commit, head_commit, config, config_warnings = _bootstrap(arguments)
    state = _PipelineState(warnings=list(config_warnings))
    if base_commit == head_commit:
        # Accurate, so not an error, but zero risk at full confidence reads like a clean review
        # when the change was simply left uncommitted, which is the usual way to get here.
        state.warnings.append(
            "The base and head refs resolve to the same commit, so there was nothing to compare. "
            "Only committed changes are analyzed: commit the change and choose a base ref that "
            "predates it, such as the branch it will merge into."
        )
    coverage = _load_coverage(config, state)
    contexts = _load_coverage_data(config)
    baseline = _load_baseline(request, config)
    collection = collect_diff(repo, base_commit, head_commit, config)
    # From every changed path, whatever the analysis below includes: a changed test or script
    # selects the tests that import it.
    selection = select_tests(repo, base_commit, head_commit, collection.changed, config)
    _set_aside_test_modules(collection, config)
    state.warnings.extend(collection.warnings)
    ast_result = analyze_ast(
        [item.as_revision_pair() for item in collection.files],
        repository_files=_head_files(repo, head_commit),
    )
    state.warnings.extend(ast_result.warnings)
    # All documents share one deadline, and the configuration files, which were asked for, go first.
    deadline = Deadline(DOCUMENTS_TIMEOUT_SECONDS)
    settings_result = analyze_settings(
        [item.as_revision_pair() for item in collection.config_files], deadline
    )
    schema_result = analyze_schemas(
        [item.as_revision_pair() for item in collection.documents], deadline
    )
    state.warnings.extend(schema_result.warnings)
    state.warnings.extend(settings_result.warnings)
    deltas, changed_symbols, incomplete_exclusions = _collect_scope(
        collection, ast_result, schema_result, settings_result, config, state
    )
    deterministic = build_candidates(deltas, config)
    readme_excerpt = (
        _read_readme_excerpt(repo, head_commit, config)
        if deterministic and llm is not None and config.rules.max_llm_calls
        else None
    )
    interpreted = interpret_candidates(
        deterministic,
        llm,
        config,
        readme_excerpt=readme_excerpt,
    )
    state.warnings.extend(interpreted.warnings)
    state.record_omitted(
        "llm_batch_limit", interpreted.omitted_batches, scope=True, confidence=True
    )
    state.record_omitted(
        "model_input_symbol_limit",
        interpreted.oversized_symbols,
        scope=True,
        confidence=True,
    )
    state.record_omitted(
        "model_evidence_limit",
        interpreted.truncated_evidence_symbols,
        scope=True,
        confidence=True,
    )
    candidates = _deduplicate_candidates(interpreted.candidates)
    reportable, low_confidence_omitted = _filter_reportable(candidates, config, state)
    test_index = (
        build_test_index(repo, head_commit, config)
        if reportable and config.rules.max_candidate_tests_per_obligation
        else TestIndex(tests=[], incomplete=False, warnings=[])
    )
    # Tests are followed into the code they reach, and the findings of two Python symbols or more
    # are grouped by which reaches which, as are those of a symbol and of the top-level code
    # writing a variable it may read: either needs the graph. A synthetic symbol, `<module>` or
    # `<unparsed>`, is no code a call reaches.
    python = [item.candidate for item in reportable if item.candidate.path.endswith(".py")]
    symbols = {(item.path, item.symbol) for item in python if not item.symbol.startswith("<")}
    writing = {item.path for item in python if item.symbol == "<module>" and item.assigned_names}
    connectable = bool(symbols) and len(symbols) + len(writing) > 1
    call_graph = (
        build_call_graph(
            repo,
            head_commit,
            config,
            imports=(name for test in test_index.tests for name in test.imports),
            changed=(item.path for item in collection.files),
            layout=test_index.layout,
        )
        if test_index.tests or connectable
        else None
    )
    # The commits up to the base say which test files changed with which modules; only a
    # Python finding is mapped to tests through them.
    history = (
        read_history(repo, base_commit, config.rules.max_history_commits)
        if test_index.tests
        and config.rules.max_history_commits
        and any(item.candidate.path.endswith(".py") for item in reportable)
        else None
    )
    if history is not None and history.incomplete:
        state.warnings.append(
            "The commits up to the base could not be read whole; tests that changed with the "
            "code there may be missing."
        )
    changed_lines = _changed_head_lines(collection) if coverage is not None else {}
    own_tests = (
        changed_tests(repo, base_commit, head_commit, test_index, collection.changed, config)
        if test_index.tests
        else {}
    )
    mapped_by_index = map_candidate_tests(
        [item.candidate for item in reportable],
        test_index,
        config,
        call_graph,
        history,
        _executed_tests(coverage, contexts, reportable, test_index, changed_lines, state),
        own_tests,
    )
    # Mapping may reach a bound of its own, past those of reading the test files.
    state.warnings.extend(test_index.warnings)
    reportable = [
        replace(item, tests=mapped_by_index.get(index, [])) for index, item in enumerate(reportable)
    ]
    fallback_mode = not interpreted.status.available
    partial_fallback = bool(interpreted.status.failures or interpreted.omitted_batches)
    behaviors, tests_by_behavior, coverage_states = _materialize_behaviors(
        reportable,
        config,
        fallback_mode=fallback_mode,
        partial_fallback=partial_fallback,
        coverage=coverage,
        changed_lines=changed_lines,
    )
    changes = changes_by_evidence(deltas)
    finding_contexts = contexts_of(behaviors, changes, call_graph)
    # The calls in the tests are read only where a callable gained a parameter they may pass.
    tested = (
        tested_parameters(behaviors, changes, passed_in(test_index.tests, own_tests), call_graph)
        if any(change.optional_added for change in changes.values())
        else {}
    )
    obligations, omitted_obligations = generate_obligations(
        behaviors,
        tests_by_behavior,
        test_index.incomplete,
        config.rules,
        interpreted.suggestions,
        coverage_states,
        changes,
        finding_contexts,
        unrun_lines=_unrun_lines(coverage, behaviors, deltas, collection, ast_result.withheld),
        schema_changes=schema_changes_by_evidence(deltas),
        own_tests=own_tests,
        tested=tested,
    )
    coverage_summary = _coverage_summary(coverage, reportable, state, changed_lines)
    # The contexts name findings as numbered before any join.
    behaviors, obligations, reportable = _join_covered_names_to_reader(
        behaviors, obligations, reportable, finding_contexts
    )
    behaviors, obligations, reportable = _join_unknown_to_named(behaviors, obligations, reportable)
    behaviors, obligations, reportable = _join_declared_to_implementation(
        behaviors, obligations, reportable, changes
    )
    behaviors, obligations, reportable = _join_exception_to_raiser(
        behaviors, obligations, reportable, changes
    )
    if omitted_obligations:
        state.record_omitted("global_obligation_limit", omitted_obligations, scope=True)
        state.warnings.append(
            f"Omitted {omitted_obligations} lower-priority obligation(s) due to the global cap."
        )
    overall_risk, overall_score, overall_confidence, risk_counts = _summary_metrics(
        behaviors,
        obligations,
        scope_truncated=state.scope_truncated,
        failed_files=ast_result.failed_files,
    )
    change_groups = group_changes(
        behaviors,
        call_graph,
        {
            behavior.id: item.candidate.assigned_names
            for behavior, item in zip(behaviors, reportable, strict=True)
            # The names are of the module the finding's first evidence is about.
            if evidence_identity(behavior.evidence) == (item.candidate.path, "<module>")
        },
    )
    # The graph's budgets may cut short any question asked of it, down to the last one above.
    if call_graph is not None:
        state.warnings.extend(call_graph.warnings)
    limitations = _build_limitations(
        collection=collection,
        ast_result=ast_result,
        schema_result=schema_result,
        settings_result=settings_result,
        config_files_named=bool(config.paths.config_files),
        incomplete_exclusions=incomplete_exclusions,
        low_confidence_omitted=low_confidence_omitted,
        interpreted=interpreted,
        fallback_mode=fallback_mode,
        partial_fallback=partial_fallback,
        deterministic=deterministic,
    )
    analysis = AnalysisResult(
        analysis_id=f"sdw_{uuid4().hex}",
        repository=RepositoryIdentity(
            base_ref=request.base_ref,
            head_ref=request.head_ref,
            base_commit=base_commit,
            head_commit=head_commit,
        ),
        summary=Summary(
            changed_files=collection.changed_files_total,
            changed_symbols=changed_symbols,
            behavior_changes=len(behaviors),
            test_obligations=len(obligations),
            overall_risk=overall_risk,
            risk_score=overall_score,
            overall_confidence=overall_confidence,
            risk_counts=risk_counts,
            verdict=advisory_verdict(
                overall_risk,
                config.verdict,
                incomplete=state.scope_truncated or base_commit == head_commit,
            ),
        ),
        scope=ScopeMetadata(
            changed_files_total=collection.changed_files_total,
            analyzed_files=sorted(
                [
                    *(item.path for item in collection.files),
                    *schema_result.analyzed_paths,
                    *settings_result.analyzed_paths,
                ]
            ),
            excluded_counts=collection.excluded_counts,
            omitted=state.omitted,
            changed_lines=collection.changed_lines,
            changed_symbols=changed_symbols,
            truncated=state.scope_truncated,
        ),
        behavior_changes=behaviors,
        test_obligations=obligations,
        warnings=sorted(set(state.warnings)),
        limitations=limitations,
        coverage=coverage_summary,
        baseline=compare_with_baseline(baseline, behaviors) if baseline is not None else None,
        change_groups=change_groups,
        llm=interpreted.status if deterministic else LlmStatus(),
        deterministic_mode=fallback_mode or partial_fallback,
        test_selection=selection,
    )
    return render_transport(analysis, request.output_format)


def select(arguments: dict[str, Any]) -> dict[str, Any]:
    """The test files a committed change can affect, as the analysis selects them, without
    analyzing what the change does."""
    _, repo, base_commit, head_commit, config, _ = _bootstrap(arguments)
    changed = changed_files(repo, base_commit, head_commit)
    return select_tests(repo, base_commit, head_commit, changed, config).model_dump(mode="json")
