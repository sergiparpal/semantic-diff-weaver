"""A module's new constant that only code with findings of its own reads joins the first of those
findings.

In the Action's field test on claim-ledger, push c595bd1 added `EARLIER_SUFFIX`, a string only the
new `_taken` and `earlier` read. Its finding asked what they do "with the changed"
`EARLIER_SUFFIX`, beside their own findings, which said what to test. A constant whose value lists
cases keeps its finding: push 22f0904's new `LABELS` tuple listed the labels a reading by hand may
give, each a case the code reading it handles, which the readers' findings do not list.
"""

from __future__ import annotations

import ast
from dataclasses import replace

import pytest

from semantic_diff_weaver.ast_diff.compare import _listed_names, compare_symbol, own_call_names
from semantic_diff_weaver.ast_diff.extract import extract_symbols, lists_cases
from semantic_diff_weaver.evidence_scenarios import Context
from semantic_diff_weaver.models import (
    BehaviorCategory,
    BehaviorChange,
    Evidence,
    Origin,
    Presentation,
    RiskLabel,
    ScoreExplanation,
)
from semantic_diff_weaver.service import _join_covered_names_to_reader, analyze
from semantic_diff_weaver.source import SourceHunk

WIDE_HUNK = SourceHunk(id="hunk-001", old_start=1, old_count=400, new_start=1, new_count=400)
# A module with top-level code already, as the field's were. A new constant whose value is a
# literal alone reads as a refactor; the field's were built from other names.
HEAD = "NAME = 'labels'\n"
BODY = "\n\ndef main():\n    return NAME\n"
MAIN = HEAD + BODY
READERS = (
    "def report(rows):\n"
    "    return [row[: -len(SUFFIX)] for row in rows if taken(row)]\n\n\n"
    "def taken(row):\n"
    "    return row.endswith(SUFFIX)\n"
)


def _analysis(repo_factory, old: dict[str, str], new: dict[str, str]) -> dict:
    repo, base, head = repo_factory(old, new)
    return analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}
    )


def _nodes(analysis: dict) -> list[tuple[str, str]]:
    return [
        (item["evidence"][0]["path"], item["evidence"][0]["symbol"])
        for item in analysis["behavior_changes"]
    ]


def _titles(analysis: dict) -> list[str]:
    return [item["title"] for item in analysis["test_obligations"]]


def _carrying(analysis: dict, path: str) -> list[dict]:
    """The findings that hold the module assignment of `path` as evidence."""
    return [
        finding
        for finding in analysis["behavior_changes"]
        if any(
            item["path"] == path and item["symbol"] == "<module>" for item in finding["evidence"]
        )
    ]


@pytest.mark.parametrize(
    ("source", "lists"),
    [
        ("('ok', 'plan')", True),
        ("['a']", True),
        ("{'fallback', 'earlier'}", True),
        ("{'a': 1}", True),
        ("frozenset({'a', 'b'})", True),
        ("tuple(['a'])", True),
        # Empty, it lists no case.
        ("()", False),
        ("{}", False),
        ("frozenset()", False),
        # A collection made of another value, or of keywords, is not written out.
        ("frozenset(names)", False),
        ("dict(a=1)", False),
        ("sorted({'b', 'a'})", False),
        # A single value.
        ("'; ' + NOTE", False),
        ("re.compile('[0-9]+')", False),
        ("object()", False),
        ("42", False),
    ],
)
def test_a_value_lists_cases_when_it_writes_out_a_collection_with_an_item(
    source: str, lists: bool
) -> None:
    assert lists_cases(ast.parse(source, mode="eval").body) is lists


def test_no_value_lists_no_case() -> None:
    assert lists_cases(None) is False


def _modules(old: str, new: str):
    before, after = extract_symbols(old), extract_symbols(new)
    module = "<module>"
    return (
        next(item for item in before if item.qualified_name == module),
        next(item for item in after if item.qualified_name == module),
        own_call_names(before, after),
    )


def _assignment_metadata(old: str, new: str) -> dict:
    before, after, own = _modules(old, new)
    (delta,) = [
        delta
        for delta in compare_symbol("m.py", before, after, (WIDE_HUNK,), own_calls=own)
        if delta.kind == "assignment_change"
    ]
    return delta.metadata


def test_the_names_a_changed_assignment_gives_a_value_listing_cases() -> None:
    metadata = _assignment_metadata(
        "T = ('a',)\nX = 1\n", "T = ('a',)\nX = 2\nLABELS = ('ok', 'plan')\nSUFFIX = 'x'\n"
    )
    # `T` lists cases too, but its assignment did not change.
    assert metadata["listed_names"] == ["LABELS"]
    assert "listed_names" not in _assignment_metadata("X = 1\n", "X = 2\n")


def test_a_snapshot_without_the_record_lists_no_name() -> None:
    before, after, _ = _modules("X = 1\n", "X = 1\nLABELS = ('ok',)\n")
    assert _listed_names(before, after) == ["LABELS"]
    assert _listed_names(before, replace(after, listing=())) == []
    assert _listed_names(replace(before, assigned=()), after) == []


def test_a_new_constant_only_new_code_with_findings_reads_joins_the_first_of_them(
    repo_factory,
) -> None:
    analysis = _analysis(
        repo_factory,
        {"labels.py": MAIN},
        {"labels.py": f"{HEAD}SUFFIX = '; ' + NAME\n{BODY}\n\n{READERS}"},
    )
    assert ("labels.py", "<module>") not in _nodes(analysis)
    (carrying,) = _carrying(analysis, "labels.py")
    # The first reader in line order takes it, after its own evidence.
    assert [(item["symbol"], item["kind"]) for item in carrying["evidence"]] == [
        ("report", "symbol_added"),
        ("<module>", "assignment_change"),
    ]
    # Its own obligation went with it: the readers' outcomes say what to test.
    assert not any(title.startswith("Clarify and characterize") for title in _titles(analysis))


def test_a_new_constant_that_lists_cases_keeps_its_finding(repo_factory) -> None:
    # As push 22f0904's `LABELS` beside `FLAGGED`: one name listing cases keeps the finding.
    new = (
        f"{HEAD}LABELS = ('ok', 'plan')\nSUFFIX = '; ' + NAME\n{BODY}\n\n{READERS}\n\n\n"
        "def accept(label):\n    return label in LABELS\n"
    )
    analysis = _analysis(repo_factory, {"labels.py": MAIN}, {"labels.py": new})
    assert ("labels.py", "<module>") in _nodes(analysis)
    assert any(
        title.startswith("Clarify and characterize what `accept`") and "`LABELS`" in title
        for title in _titles(analysis)
    )


def test_a_changed_constant_keeps_its_finding(repo_factory) -> None:
    old = "LIMIT = 1\n\n\ndef within(x):\n    return x < LIMIT\n"
    new = "LIMIT = 2\n\n\ndef within(x):\n    return x <= LIMIT\n"
    analysis = _analysis(repo_factory, {"limits.py": old}, {"limits.py": new})
    assert ("limits.py", "<module>") in _nodes(analysis)


def test_the_first_reader_in_the_constant_s_own_file_takes_it(repo_factory) -> None:
    labels_new = (
        f"{HEAD}SUFFIX = '; ' + NAME\n{BODY}\n\n\ndef strip(row):\n    return row[: -len(SUFFIX)]\n"
    )
    client_new = (
        f"from labels import SUFFIX\n\n\ndef tag(row):\n    return row + SUFFIX\n\n\n{MAIN}"
    )
    analysis = _analysis(
        repo_factory,
        {"a_client.py": MAIN, "labels.py": MAIN},
        {"a_client.py": client_new, "labels.py": labels_new},
    )
    assert ("labels.py", "<module>") not in _nodes(analysis)
    (carrying,) = _carrying(analysis, "labels.py")
    assert (carrying["evidence"][0]["path"], carrying["evidence"][0]["symbol"]) == (
        "labels.py",
        "strip",
    )


def _behavior(
    identifier: str,
    symbol: str,
    *,
    kind: str = "assignment_change",
    presentation: Presentation = Presentation.FINDING,
    evidence: int = 1,
) -> BehaviorChange:
    return BehaviorChange(
        id=identifier,
        category=BehaviorCategory.UNKNOWN,
        summary="An assigned value changed without enough local contract context.",
        observable_impact="Code that reads the value may now behave differently.",
        risk=RiskLabel.MEDIUM,
        risk_score=50,
        confidence=0.68,
        evidence=[
            Evidence(
                id=f"ev-{identifier[3:]}{index}",
                path="labels.py",
                symbol=symbol,
                kind=kind,
                new_lines={"start": 1, "end": 2},
            )
            for index in range(evidence)
        ],
        presentation=presentation,
        origin=Origin.DETERMINISTIC,
        score_explanation=ScoreExplanation(
            behavioral_impact=50,
            critical_path_weight=0,
            test_gap_weight=90,
            change_surface_weight=10,
        ),
    )


READER = Context(covered=("SUFFIX",), covering=(("labels.py", "taken"),))


@pytest.mark.parametrize(
    ("case", "module"),
    [
        (
            "a review question",
            _behavior("bc-001", "<module>", presentation=Presentation.REVIEW_QUESTION),
        ),
        ("evidence besides the assignment", _behavior("bc-001", "<module>", evidence=2)),
    ],
)
def test_a_module_finding_that_says_more_stays(case: str, module: BehaviorChange) -> None:
    behaviors = [module, _behavior("bc-002", "taken", kind="symbol_added")]
    kept, _, _ = _join_covered_names_to_reader(behaviors, [], [], {"bc-001": READER})
    assert [item.id for item in kept] == ["bc-001", "bc-002"], case


def test_a_module_finding_with_no_reader_left_to_take_it_stays() -> None:
    # Top-level code of one module reads the other's name, each finding joining in turn, and a
    # reader with no finding takes none.
    other = Evidence(id="ev-020", path="other.py", symbol="<module>", kind="assignment_change")
    behaviors = [
        _behavior("bc-001", "<module>"),
        _behavior("bc-002", "<module>").model_copy(update={"evidence": [other]}),
    ]
    contexts = {
        "bc-001": Context(covering=(("other.py", "<module>"), ("labels.py", "gone"))),
        "bc-002": Context(covering=(("labels.py", "<module>"),)),
    }
    kept, _, _ = _join_covered_names_to_reader(behaviors, [], [], contexts)
    assert [item.id for item in kept] == ["bc-001", "bc-002"]
