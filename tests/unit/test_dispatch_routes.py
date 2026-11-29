"""A return that calls through a table of callables written in place, whose routes alone changed,
is read as a route change: the finding keeps its category, and its obligation asks where each
changed key now leads.

The Action's field test on claim-ledger had `main` return `{'recording': recording, ...}
[args.command](args)`, and the change added the route `'misplaced': misplaced`. The finding said a
"visible return expression or shape" may have changed, and its obligation asked for the returned
value's "type, fields, and shape". That value is what the callable the key picks returns: what to
test is that `main` given the new command calls `misplaced`, and that every other command reaches
what it reached before.
"""

from __future__ import annotations

import ast

import pytest

from semantic_diff_weaver.ast_diff import limits
from semantic_diff_weaver.ast_diff.analyze import analyze_ast
from semantic_diff_weaver.ast_diff.extract import dispatch_table, extract_symbols
from semantic_diff_weaver.ast_diff.types import StructuralDelta
from semantic_diff_weaver.evidence_scenarios import (
    changes_by_evidence,
    describe_change,
    evidence_scenarios,
)
from semantic_diff_weaver.models import (
    BehaviorCategory,
    BehaviorChange,
    ObligationType,
    Origin,
    RiskLabel,
    ScoreExplanation,
)
from semantic_diff_weaver.semantic_candidates import build_candidates
from semantic_diff_weaver.service import analyze
from semantic_diff_weaver.source import SourceHunk, SourceRevisionPair
from semantic_diff_weaver.taxonomy import Scenario

WIDE_HUNK = SourceHunk(id="hunk-001", old_start=1, old_count=400, new_start=1, new_count=400)
HANDLERS = "def alpha(args):\n    return 0\n\n\ndef beta(args):\n    return 1\n\n\n"


def _main(returned: str, *, prefix: str = "def main(command, args):\n") -> str:
    return f"{HANDLERS}{prefix}    return {returned}\n"


def _deltas(old: str, new: str) -> list[StructuralDelta]:
    return analyze_ast(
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


def _returned(old: str, new: str) -> StructuralDelta:
    (delta,) = [item for item in _deltas(old, new) if item.kind == "return_change"]
    return delta


def _behavior(delta: StructuralDelta) -> BehaviorChange:
    (candidate,) = [
        item for item in build_candidates([delta]) if item.category is not BehaviorCategory.UNKNOWN
    ]
    return BehaviorChange(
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


def _scenario(old: str, new: str) -> Scenario:
    delta = _returned(old, new)
    (scenario,) = evidence_scenarios(_behavior(delta), changes_by_evidence([delta]))
    return scenario


def _table(source: str):
    statement = ast.parse(source).body[0]
    assert isinstance(statement, ast.Return)
    return dispatch_table(statement.value)


def test_extraction_records_the_table_a_returned_value_calls_through() -> None:
    assert _table("return {'a': run_a, 'b': pkg.run_b}[args.command](args, verbose=True)") == (
        "args.command",
        "args, verbose=True",
        "",
        False,
        (("'a'", "run_a"), ("'b'", "pkg.run_b")),
    )
    # A table read with `.get` falls back to its default, and an awaited call is recorded as one.
    assert _table("return {'a': run_a}.get(name, run_default)(request)") == (
        "name",
        "request",
        "run_default",
        False,
        (("'a'", "run_a"),),
    )
    assert _table("return await {'a': run_a}[name](request)") == (
        "name",
        "request",
        "",
        True,
        (("'a'", "run_a"),),
    )
    # A key written twice reaches the callable written last, as the dict holds it.
    assert _table("return {'a': run_a, 'a': run_b}[name]()") == (
        "name",
        "",
        "",
        False,
        (("'a'", "run_b"),),
    )


@pytest.mark.parametrize(
    "source",
    [
        # A returned value, a lookup of one, and a call of what a name holds.
        "return {'a': 1, 'b': 2}",
        "return {'a': run_a}[name]",
        "return handlers[name](args)",
        # A table whose routes are not all written, or read with `.get` and no default.
        "return {'a': run_a, **others}[name](args)",
        "return {'a': run_a}.get(name)(args)",
        "return {'a': run_a}.get(name, default=run_b)(args)",
        "return {'a': run_a}.pop(name, run_b)(args)",
        "return",
    ],
)
def test_extraction_records_no_table_for_any_other_value(source: str) -> None:
    assert _table(source) is None


def test_extraction_records_no_table_of_more_routes_than_its_bound() -> None:
    routes = ", ".join(f"'k{index}': run" for index in range(limits.MAX_DISPATCH_ROUTES + 1))
    assert _table(f"return {{{routes}}}[name](args)") is None


def test_a_snapshot_holds_each_table_by_the_text_of_the_value_returned() -> None:
    source = _main("{'alpha': alpha}[command](args)")
    (snapshot,) = [item for item in extract_symbols(source) if item.qualified_name == "main"]
    (text,) = [text for text, _ in snapshot.features["returns"]]
    assert snapshot.dispatches == {text: ("command", "args", "", False, (("'alpha'", "alpha"),))}


def test_a_route_the_table_gained_is_recorded_beside_the_routes_it_kept() -> None:
    delta = _returned(
        _main("{'alpha': alpha}[command](args)"),
        _main("{'alpha': alpha, 'beta': beta}[command](args)"),
    )
    metadata = delta.metadata
    assert metadata["route_key"] == "command"
    assert (metadata["route_arguments"], metadata["route_fallback"]) == ("args", "")
    assert metadata["route_awaited"] is False
    assert metadata["routes_added"] == [["'beta'", "beta"]]
    assert (metadata["routes_removed"], metadata["routes_moved"]) == ([], [])
    assert (
        metadata["routes_added_total"],
        metadata["routes_removed_total"],
        metadata["routes_moved_total"],
        metadata["routes_kept"],
    ) == (1, 0, 0, 1)


def test_routes_lost_and_sent_elsewhere_are_recorded_too() -> None:
    metadata = _returned(
        _main("{'alpha': alpha, 'beta': beta, 'gamma': alpha}[command](args)"),
        _main("{'alpha': beta, 'gamma': alpha}[command](args)"),
    ).metadata
    assert metadata["routes_moved"] == [["'alpha'", "alpha", "beta"]]
    assert metadata["routes_removed"] == [["'beta'", "beta"]]
    assert (metadata["routes_added"], metadata["routes_kept"]) == ([], 1)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        # What picks the route, the arguments, the fallback, or the await changed as well.
        ("{'alpha': alpha}[command](args)", "{'alpha': alpha, 'beta': beta}[name](args)"),
        ("{'alpha': alpha}[command](args)", "{'alpha': alpha, 'beta': beta}[command](args, 1)"),
        (
            "{'alpha': alpha}.get(command, beta)(args)",
            "{'alpha': alpha, 'b': beta}.get(command, alpha)(args)",
        ),
        # The same routes in another order send no input elsewhere.
        (
            "{'alpha': alpha, 'beta': beta}[command](args)",
            "{'beta': beta, 'alpha': alpha}[command](args)",
        ),
        # A returned dict gained a key: the value is the dict.
        ("{'count': 1, 'ok': True}", "{'count': 1, 'ok': True, 'extra': 1}"),
    ],
)
def test_a_return_that_changed_more_than_its_routes_is_no_route_change(old: str, new: str) -> None:
    assert "route_key" not in _returned(_main(old), _main(new)).metadata


def test_a_route_change_beside_another_changed_return_is_no_route_change() -> None:
    prefix = "def main(command, args):\n    if args:\n        return {}\n"
    old = _main("{'alpha': alpha}[command](args)", prefix=prefix.format(1))
    new = _main("{'alpha': alpha, 'beta': beta}[command](args)", prefix=prefix.format(2))
    assert "route_key" not in _returned(old, new).metadata


def test_an_awaited_change_is_no_route_change_of_a_call_not_awaited() -> None:
    old = _main("{'alpha': alpha}[command](args)", prefix="async def main(command, args):\n")
    new = _main(
        "await {'alpha': alpha, 'beta': beta}[command](args)",
        prefix="async def main(command, args):\n",
    )
    assert "route_key" not in _returned(old, new).metadata


@pytest.mark.parametrize(
    ("old", "new", "summary", "impact"),
    [
        (
            "{'alpha': alpha}[command](args)",
            "{'alpha': alpha, 'beta': beta}[command](args)",
            "A dispatch table gained a route.",
            "Input whose key picks it now reaches its callable; every other key should reach the "
            "callable it reached before.",
        ),
        (
            "{'alpha': alpha}[command](args)",
            "{'alpha': alpha, 'beta': beta, 'gamma': beta}[command](args)",
            "A dispatch table gained routes.",
            "Input whose key picks one now reaches its callable; every other key should reach the "
            "callable it reached before.",
        ),
        (
            "{'alpha': alpha, 'beta': beta}[command](args)",
            "{'alpha': beta, 'beta': beta}[command](args)",
            "A dispatch table's routes changed.",
            "Input whose key picks a changed route now reaches another callable, or none; every "
            "other key should reach the callable it reached before.",
        ),
        # With no route kept, there is no other key to speak of.
        (
            "{'alpha': alpha}[command](args)",
            "{'alpha': beta}[command](args)",
            "A dispatch table's routes changed.",
            "Input whose key picks a changed route now reaches another callable, or none.",
        ),
    ],
)
def test_a_route_change_keeps_the_category_and_the_confidence_of_a_return(
    old: str, new: str, summary: str, impact: str
) -> None:
    (candidate,) = build_candidates([_returned(_main(old), _main(new))])
    assert candidate.category is BehaviorCategory.OUTPUT_CONTRACT
    assert candidate.confidence_baseline == 0.88
    assert candidate.summary == summary
    assert candidate.observable_impact == impact
    assert candidate.rule_ids == ("SDW-RULE-ROUTE",)


def test_a_gained_route_asks_that_its_key_reach_its_callable() -> None:
    scenario = _scenario(
        _main("{'alpha': alpha}[command](args)"),
        _main("{'alpha': alpha, 'beta': beta}[command](args)"),
    )
    assert scenario.title == "Assert the route `main` takes for `'beta'`"
    assert scenario.given == (
        "`main` calls what its table holds for `command`, and the table now also routes `'beta'` "
        "to `beta`"
    )
    assert scenario.when == "`main` is called with input for which `command` is `'beta'`"
    assert scenario.then == (
        "It calls `beta(args)` and returns what that returns; every other key reaches the "
        "callable it reached before"
    )
    assert scenario.type is ObligationType.REGRESSION


def test_a_moved_route_names_both_callables() -> None:
    scenario = _scenario(
        _main("{'alpha': alpha, 'beta': beta}[command](args)"),
        _main("{'alpha': beta, 'beta': beta}[command](args)"),
    )
    assert scenario.given == (
        "`main` calls what its table holds for `command`, and the table now routes `'alpha'` to "
        "`beta` where it routed it to `alpha`"
    )
    assert scenario.then == (
        "It calls `beta(args)`, not `alpha(args)`, and returns what that returns; every other key "
        "reaches the callable it reached before"
    )


def test_a_lost_route_raises_or_falls_back() -> None:
    lost = _scenario(
        _main("{'alpha': alpha, 'beta': beta}[command](args)"),
        _main("{'alpha': alpha}[command](args)"),
    )
    assert lost.given == (
        "`main` calls what its table holds for `command`, and the table no longer routes `'beta'`"
    )
    assert lost.then == (
        "The table's lookup raises `KeyError`, where it called `beta(args)`; every other key "
        "reaches the callable it reached before"
    )
    fallback = _scenario(
        _main("{'alpha': alpha, 'beta': beta}.get(command, beta)(args)"),
        _main("{'beta': beta}.get(command, beta)(args)"),
    )
    assert fallback.given == (
        "`main` calls what its table holds for `command`, and the table no longer routes "
        "`'alpha'`; a key it does not hold falls back to `beta`"
    )
    assert fallback.then == (
        "It calls the fallback `beta(args)`, where it called `alpha(args)`; every other key "
        "reaches the callable it reached before"
    )


def test_several_changed_routes_are_asked_for_each_in_turn() -> None:
    scenario = _scenario(
        _main("{'alpha': alpha, 'beta': beta, 'delta': beta}[command](args)"),
        _main("{'alpha': alpha, 'gamma': beta, 'kappa': alpha}[command](args)"),
    )
    assert scenario.title == "Assert the route `main` takes for each changed key"
    assert scenario.given == (
        "`main` calls what its table holds for `command`, and the table now also routes `'gamma'` "
        "to `beta` and `'kappa'` to `alpha`, and no longer routes `'beta'` and `'delta'`"
    )
    assert scenario.when == (
        "`main` is called with input for which `command` is each of `'gamma'`, `'kappa'`, and 2 "
        "more"
    )
    assert scenario.then == (
        "Each it routes reaches the callable the table now holds for it, and each it no longer "
        "routes raises `KeyError` in the table's lookup; every other key reaches the callable it "
        "reached before"
    )


def test_routes_past_those_shown_are_counted() -> None:
    gained = _scenario(
        _main("{'alpha': alpha}[command](args)"),
        _main("{'alpha': alpha, 'b': beta, 'c': beta, 'd': beta}[command](args)"),
    )
    assert gained.given == (
        "`main` calls what its table holds for `command`, and the table now also routes `'b'` to "
        "`beta`, `'c'` to `beta`, and 1 more"
    )
    assert gained.then == (
        "Each reaches the callable the table now routes it to; every other key reaches the "
        "callable it reached before"
    )
    moved = _scenario(
        _main("{'a': alpha, 'b': alpha, 'c': alpha}[command](args)"),
        _main("{'a': beta, 'b': beta, 'c': beta}[command](args)"),
    )
    assert moved.given == (
        "`main` calls what its table holds for `command`, and the table now routes `'a'` to "
        "`beta` where it routed it to `alpha`, `'b'` to `beta` where it routed it to `alpha`, and "
        "1 more"
    )
    # No route was kept, so there is no other key to speak of.
    assert moved.then == "Each reaches the callable the table now routes it to"


def test_several_lost_routes_raise_or_fall_back_each() -> None:
    raised = _scenario(
        _main("{'a': alpha, 'b': alpha, 'c': alpha}[command](args)"),
        _main("{'a': alpha}[command](args)"),
    )
    assert raised.then == (
        "Each raises `KeyError` in the table's lookup; every other key reaches the callable it "
        "reached before"
    )
    fallen = _scenario(
        _main("{'a': alpha, 'b': alpha, 'c': alpha}.get(command, beta)(args)"),
        _main("{'a': alpha}.get(command, beta)(args)"),
    )
    assert fallen.then == (
        "Each falls back to `beta(args)`; every other key reaches the callable it reached before"
    )


def test_an_awaited_route_and_a_callable_written_in_place() -> None:
    scenario = _scenario(
        _main("await {'a': alpha}[name](request)", prefix="async def main(name, request):\n"),
        _main(
            "await {'a': alpha, 'b': lambda request: request}[name](request)",
            prefix="async def main(name, request):\n",
        ),
    )
    assert scenario.given.startswith("`main` awaits what its table holds for `name`")
    assert scenario.then.startswith(
        "It awaits `(lambda request: request)(request)` and returns what that returns"
    )


@pytest.mark.parametrize(
    "routes",
    [
        {"routes_added": [["'a'"]]},
        {"routes_added": "'a'"},
        {"routes_added": [["'a'", ""]]},
        {"routes_added": [], "routes_removed": [], "routes_moved": []},
        {"route_key": ""},
        {"route_arguments": None},
    ],
)
def test_route_metadata_out_of_shape_reads_as_a_changed_return(routes: dict) -> None:
    metadata = {
        "route_key": "name",
        "route_arguments": "args",
        "route_fallback": "",
        "routes_added": [["'a'", "run_a"]],
        "routes_removed": [],
        "routes_moved": [],
        **routes,
    }
    old, new = "{}[name](args)", "{'a': run_a}[name](args)"
    delta = StructuralDelta(
        path="m.py",
        symbol="main",
        kind="return_change",
        old=old,
        new=new,
        old_lines=None,
        new_lines=None,
        hunk_id=None,
        metadata={"removed": [old], "added": [new], **metadata},
    )
    change = describe_change(delta)
    assert change is not None
    assert change.routes is None
    behavior = _behavior(delta)
    (scenario,) = evidence_scenarios(behavior, {behavior.evidence[0].id: change})
    assert scenario.title == "Assert the consumer-visible contract of what `main` returns"


CLI_OLD = (
    "import sys\n\n\n"
    "def recording(args):\n    return 0\n\n\n"
    "def latency(args):\n    return 0\n\n\n"
    "def main(args):\n"
    "    try:\n"
    "        return {'recording': recording, 'latency': latency}[args.command](args)\n"
    "    except OSError as error:\n"
    "        print(error, file=sys.stderr)\n"
    "        return 2\n"
)
CLI_NEW = CLI_OLD.replace(
    "'latency': latency}", "'latency': latency,\n                'misplaced': misplaced}"
).replace(
    "def main(args):", "def misplaced(args):\n    return len(args.labels)\n\n\ndef main(args):"
)


def test_claim_ledger_main_gained_a_route_beside_the_command_it_reaches(repo_factory) -> None:
    """claim-ledger's push 22f0904: `main` gained the route `'misplaced'`, and `misplaced` is new.

    The route's finding keeps its own card: what `misplaced` returns is its own finding's test,
    and where `main` sends the command is this one's.
    """
    repo, base, head = repo_factory(
        {"tools/daily_use.py": CLI_OLD}, {"tools/daily_use.py": CLI_NEW}
    )
    envelope = analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "both"}
    )
    analysis = envelope["analysis"]
    by_symbol = {item["evidence"][0]["symbol"]: item for item in analysis["behavior_changes"]}
    assert set(by_symbol) == {"main", "misplaced"}
    route = by_symbol["main"]
    assert route["category"] == "output_contract_change"
    assert route["summary"] == "A dispatch table gained a route."
    assert [item["kind"] for item in route["evidence"]] == ["return_change"]
    (obligation,) = [
        item
        for item in analysis["test_obligations"]
        if item["behavior_change_ids"] == [route["id"]]
    ]
    assert obligation["title"] == "Assert the route `main` takes for `'misplaced'`"
    assert obligation["given"] == (
        "`main` calls what its table holds for `args.command`, and the table now also routes "
        "`'misplaced'` to `misplaced`"
    )
    assert obligation["when"] == (
        "`main` is called with input for which `args.command` is `'misplaced'`"
    )
    assert obligation["then"] == (
        "It calls `misplaced(args)` and returns what that returns; every other key reaches the "
        "callable it reached before"
    )
    # The new command's own finding is not joined to the route's, in the analysis or the brief.
    assert [item["kind"] for item in by_symbol["misplaced"]["evidence"]] == ["symbol_added"]
    section = envelope["markdown"].split("### Inferred behavior changes")[1].split("\n### ")[0]
    cards = [line for line in section.splitlines() if line.startswith("- **")]
    assert len(cards) == 2
    assert cards[0].startswith(
        f"- **Finding `{route['id']}` · output\\_contract\\_change · medium risk · 88% "
        "confidence:** A dispatch table gained a route"
    )
