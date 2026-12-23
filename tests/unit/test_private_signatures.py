"""A private callable's changed signature that every call to it followed.

In the Action's field test, each changed signature of a private callable whose callers changed
their calls to it in the same commit took the obligation "Check former contract behavior": a
caller makes the call the former signature allowed, and it still works or fails explicitly. No
code makes that call: claim-ledger's `_patterns`, `_judge`, and `_join` are internal, the same
commit updated each call, and making the old one would only show Python raising a `TypeError`.
The public `judge`, whose callers outside the repository may still make the old call, keeps its
obligation.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from semantic_diff_weaver import call_graph
from semantic_diff_weaver.ast_diff import analyze_ast, module_references
from semantic_diff_weaver.ast_diff.compare import compare_symbol, own_call_names
from semantic_diff_weaver.ast_diff.extract import extract_symbols
from semantic_diff_weaver.call_graph import CallGraph
from semantic_diff_weaver.config import WeaverConfig
from semantic_diff_weaver.evidence_scenarios import (
    changes_by_evidence,
    contexts_of,
    describe_change,
)
from semantic_diff_weaver.models import (
    BehaviorChange,
    Origin,
    Presentation,
    RiskLabel,
    ScoreExplanation,
)
from semantic_diff_weaver.obligations import generate_obligations
from semantic_diff_weaver.semantic_candidates import build_candidates
from semantic_diff_weaver.source import SourceHunk, SourceRevisionPair
from semantic_diff_weaver.source_layout import package_of, source_roots

if TYPE_CHECKING:
    from semantic_diff_weaver.models import TestObligation

WIDE_HUNK = SourceHunk(id="hunk-001", old_start=1, old_count=400, new_start=1, new_count=400)
PATH = "pkg/report.py"
FORMER = "Check former contract behavior of"

HELPER_BEFORE = "def _scale(value, factor):\n    return value * factor\n"
HELPER_AFTER = "def _scale(value, factor, *, unit):\n    return value * factor\n"
CALLER_BEFORE = "\n\ndef total(items):\n    return sum(_scale(item, 2) for item in items)\n"
CALLER_AFTER = (
    "\n\ndef total(items):\n    return sum(_scale(item, 2, unit='kg') for item in items)\n"
)
OTHER = "\n\ndef triple(item):\n    return _scale(item, 3)\n"


def _graph(sources: dict[str, str], *, incomplete: bool = False) -> CallGraph:
    roots = source_roots(sources)
    modules = {
        path: module_references(source, package_of(path, roots)) for path, source in sources.items()
    }
    return CallGraph(modules, incomplete=incomplete, roots=roots)


def _analysis(
    old: str, new: str, *, graph: bool = True, incomplete: bool = False
) -> tuple[list[BehaviorChange], list[TestObligation]]:
    deltas = analyze_ast(
        [
            SourceRevisionPair(
                path=PATH,
                old_path=PATH,
                new_path=PATH,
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
    calls = _graph({PATH: new}, incomplete=incomplete) if graph else None
    obligations, _ = generate_obligations(
        behaviors,
        {},
        False,
        WeaverConfig().rules,
        changes=changes,
        contexts=contexts_of(behaviors, changes, calls),
    )
    return behaviors, obligations


def _of(
    symbol: str, behaviors: list[BehaviorChange], obligations: list[TestObligation]
) -> list[str]:
    """The titles of the obligations of the findings on `symbol`."""
    ids = {item.id for item in behaviors if item.evidence[0].symbol == symbol}
    assert ids, f"no finding on {symbol}"
    return [item.title for item in obligations if ids & set(item.behavior_change_ids)]


def test_a_private_signature_every_call_followed_takes_its_caller_s_obligation() -> None:
    behaviors, obligations = _analysis(HELPER_BEFORE + CALLER_BEFORE, HELPER_AFTER + CALLER_AFTER)
    helper = _of("_scale", behaviors, obligations)
    assert not any(title.startswith(FORMER) for title in helper), helper
    # The code calling it says what the new call does, and the helper's finding shares that.
    assert helper and set(helper) <= set(_of("total", behaviors, obligations))


def test_a_caller_left_making_the_former_call_keeps_the_former_contract() -> None:
    # `triple` still calls `_scale(item, 3)`, which the new signature rejects.
    behaviors, obligations = _analysis(
        HELPER_BEFORE + CALLER_BEFORE + OTHER, HELPER_AFTER + CALLER_AFTER + OTHER
    )
    assert f"{FORMER} `_scale`" in _of("_scale", behaviors, obligations)


def test_a_public_signature_keeps_the_former_contract() -> None:
    """Code outside the repository may still make the call its former signature allowed."""
    old = (HELPER_BEFORE + CALLER_BEFORE).replace("_scale", "scale")
    new = (HELPER_AFTER + CALLER_AFTER).replace("_scale", "scale")
    behaviors, obligations = _analysis(old, new)
    assert f"{FORMER} `scale`" in _of("scale", behaviors, obligations)


def test_without_a_whole_call_graph_no_caller_is_ruled_out() -> None:
    old, new = HELPER_BEFORE + CALLER_BEFORE, HELPER_AFTER + CALLER_AFTER
    for behaviors, obligations in (
        _analysis(old, new, graph=False),
        _analysis(old, new, incomplete=True),
    ):
        assert f"{FORMER} `_scale`" in _of("_scale", behaviors, obligations)


def test_a_graph_whose_budget_ends_while_it_is_asked_rules_no_caller_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Which class a method's caller is in is asked of the graph, whose answers may end there: the
    caller of `_scale` in a class deriving from its own is then not among those it names."""
    old = (
        "class Report:\n"
        "    def _scale(self, value, factor):\n        return value * factor\n\n"
        "    def total(self, item):\n        return self._scale(item, 2)\n\n\n"
        "class Other(Report):\n"
        "    def triple(self, item):\n        return self._scale(item, 3)\n"
    )
    new = old.replace("factor):", "factor, *, unit):").replace(
        "self._scale(item, 2)", "self._scale(item, 2, unit='kg')"
    )
    everywhere = new.replace("self._scale(item, 3)", "self._scale(item, 3, unit='kg')")
    former = f"{FORMER} `Report._scale`"
    for budget in (call_graph.MAX_WALKED_SYMBOLS, 0):
        monkeypatch.setattr(call_graph, "MAX_WALKED_SYMBOLS", budget)
        assert former in _of("Report._scale", *_analysis(old, new))
        assert (former in _of("Report._scale", *_analysis(old, everywhere))) is (budget == 0)


def test_a_followed_signature_beside_another_change_is_written_from_that_change() -> None:
    """claim-ledger's `_judge` gained a parameter that its only caller `judge` passes, and a new
    branch on it: the branch says what to test."""
    old = (
        "def _judge(claim, entries):\n    return entries[0] if entries else None\n\n\n"
        "def judge(claims, entries):\n    return [_judge(claim, entries) for claim in claims]\n"
    )
    new = (
        "def _judge(claim, entries, turn):\n"
        "    if turn.earlier:\n        return None\n"
        "    return entries[0] if entries else None\n\n\n"
        "def judge(claims, entries, turn):\n"
        "    return [_judge(claim, entries, turn) for claim in claims]\n"
    )
    behaviors, obligations = _analysis(old, new)
    titles = _of("_judge", behaviors, obligations)
    assert not any(title.startswith(FORMER) for title in titles), titles
    assert "Exercise both outcomes of the changed condition in `_judge`" in titles


def test_a_changed_call_records_what_every_call_it_makes_anew_calls() -> None:
    # More calls changed than the metadata quotes: the private one is the fifth.
    old = "def f(x):\n    a(x)\n    b(x)\n    c(x)\n    d(x)\n    _helper(x)\n"
    new = "def f(x):\n    a(x, 1)\n    b(x, 1)\n    c(x, 1)\n    d(x, 1)\n    _helper(x, 1)\n"
    before, after = extract_symbols(old), extract_symbols(new)
    (delta,) = [
        item
        for item in compare_symbol(
            "m.py",
            next(item for item in before if item.qualified_name == "f"),
            next(item for item in after if item.qualified_name == "f"),
            (WIDE_HUNK,),
            own_calls=own_call_names(before, after),
        )
        if item.kind == "call_change"
    ]
    change = describe_change(delta)
    assert change is not None
    assert len(change.added) < change.added_total == 5
    assert change.called_anew == ("_helper", "a", "b", "c", "d")


@pytest.mark.parametrize("left", [False, True])
def test_a_caller_the_change_adds_follows_the_new_signature(left: bool) -> None:
    """claim-ledger's `_blocks` and `_footer` were called only from the `_render` the same commit
    added, whose every call is new. A caller left as it was still keeps the former contract."""
    other = OTHER if left else ""
    new_caller = (
        "\n\ndef _weigh(items):\n    return sum(_scale(item, 2, unit='kg') for item in items)\n"
        "\n\ndef total(items):\n    return _weigh(items)\n"
    )
    behaviors, obligations = _analysis(
        HELPER_BEFORE + CALLER_BEFORE + other, HELPER_AFTER + new_caller + other
    )
    helper = _of("_scale", behaviors, obligations)
    assert any(title.startswith(FORMER) for title in helper) is left, helper


def test_a_caller_that_also_changed_a_raise_follows_the_new_signature() -> None:
    """claim-ledger's `audit` passed `_stopped` a new argument and changed a raise, whose delta
    stands for its changed calls: what they call anew stays known on it."""
    caller_before = (
        "\n\ndef total(items):\n    if not items:\n        raise ValueError(items)\n"
        "    return sum(_scale(item, 2) for item in items)\n"
    )
    caller_after = caller_before.replace("ValueError", "LookupError").replace(
        "_scale(item, 2)", "_scale(item, 2, unit='kg')"
    )
    behaviors, obligations = _analysis(HELPER_BEFORE + caller_before, HELPER_AFTER + caller_after)
    helper = _of("_scale", behaviors, obligations)
    assert not any(title.startswith(FORMER) for title in helper), helper
    before, after = extract_symbols(caller_before), extract_symbols(caller_after)
    deltas = compare_symbol(
        "m.py",
        next(item for item in before if item.qualified_name == "total"),
        next(item for item in after if item.qualified_name == "total"),
        (WIDE_HUNK,),
        own_calls=own_call_names(before, after),
    )
    assert "call_change" not in {item.kind for item in deltas}
    (raised,) = [item for item in deltas if item.kind == "raise_change"]
    change = describe_change(raised)
    assert change is not None
    assert "_scale" in change.called_anew


@pytest.mark.parametrize("left", [False, True])
def test_a_private_callable_removed_with_its_only_caller_joins_what_replaced_them(
    left: bool,
) -> None:
    """claim-ledger's `_collapses` and `_counts` were called only from `_render`, which the same
    commit removed: nothing is left that depends on them, and the finding of the code that
    stopped calling `_render` speaks for all three. A caller left still depends on it."""
    other = "\n\ndef folded(turn):\n    return _collapses(turn)\n" if left else ""
    old = (
        "def _collapses(turn):\n    return len(turn) < 3\n"
        "\n\ndef _render(turn):\n    return 'short' if _collapses(turn) else 'long'\n"
        "\n\ndef render(turn):\n    return _render(turn)\n" + other
    )
    new = "\n\ndef render(turn):\n    return 'short' if len(turn) < 2 else 'long'\n" + other
    behaviors, obligations = _analysis(old, new)
    helper = _of("_collapses", behaviors, obligations)
    still = "Check what still depends on the removed `_collapses`"
    if left:
        assert still in helper, helper
        return
    assert still not in helper, helper
    assert helper and set(helper) <= set(_of("render", behaviors, obligations))
    # Without a whole call graph, no code left naming it can be ruled out.
    for behaviors, obligations in (
        _analysis(old, new, graph=False),
        _analysis(old, new, incomplete=True),
    ):
        assert still in _of("_collapses", behaviors, obligations)


@pytest.mark.parametrize(
    ("other", "named"),
    [
        ("def g(t):\n    return 1\n", False),
        ("from pkg import report\n\ndef g(t):\n    return report._collapses(t)\n", True),
        ("from pkg.report import _collapses\n", True),
        ("class D:\n    def g(self):\n        return self._collapses()\n", False),
    ],
)
def test_code_left_naming_a_removed_symbol_is_found_by_its_name(other: str, named: bool) -> None:
    """The removed symbol is in no graph: its own module's code naming it, as a name or an
    attribute, another module's reading it as an attribute or importing it, still depend on it.
    Another module's method of its own instance names its own class's member."""
    graph = _graph({PATH: "def render(turn):\n    return 1\n", "pkg/other.py": other})
    assert graph.mentions(PATH, "_collapses") is named
    # A module the graph never read may hold anything.
    assert graph.mentions("pkg/unread.py", "_collapses")
