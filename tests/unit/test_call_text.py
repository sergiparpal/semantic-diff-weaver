"""How a call's feature records it: every argument, and a mark and a digest where it is cut.

The feature recorded only the first five arguments of each kind, each cut at 100 characters
without a mark. In the Action's field test on claim-ledger's push 0c45914, `audit` came to call
`_join(entries, mine, extraction.claims, cfg, root, clock)`, and its obligation quoted
`_join(entries, mine, extraction.claims, cfg, root)`, a call the code does not make. A call whose
sixth argument alone changed read as the same call, so the change was left as "body changed".
"""

from __future__ import annotations

import ast
import re

from semantic_diff_weaver.ast_diff.analyze import analyze_ast
from semantic_diff_weaver.ast_diff.compare import _around_difference
from semantic_diff_weaver.ast_diff.extract import (
    CUT_DIGEST,
    VALUE_DIGEST_CHARS,
    call_text,
    extract_symbols,
)
from semantic_diff_weaver.ast_diff.limits import (
    MAX_CALL_ARGUMENT_CHARS,
    MAX_CALL_CHARS,
    MAX_CHANGED_CALL_CONTEXT_CHARS,
    MAX_CHANGED_VALUE_CHARS,
)
from semantic_diff_weaver.evidence_scenarios import changes_by_evidence, evidence_scenarios
from semantic_diff_weaver.models import (
    BehaviorCategory,
    BehaviorChange,
    Origin,
    RiskLabel,
    ScoreExplanation,
)
from semantic_diff_weaver.semantic_candidates import build_candidates
from semantic_diff_weaver.source import SourceHunk, SourceRevisionPair

WIDE_HUNK = SourceHunk(id="hunk-001", old_start=1, old_count=400, new_start=1, new_count=400)
HEX_DIGEST = re.compile(rf"#[0-9a-f]{{{VALUE_DIGEST_CHARS}}}")


def _call(source: str) -> ast.Call:
    node = ast.parse(source, mode="eval").body
    assert isinstance(node, ast.Call)
    return node


def _calls(source: str, name: str) -> list[str]:
    (symbol,) = [item for item in extract_symbols(source) if item.qualified_name == name]
    return [text for text, _ in symbol.features["calls"]]


def _behaviors(old: str, new: str) -> list[tuple[BehaviorChange, list[str]]]:
    """Each finding of the change from `old` to `new` in `m.py`, with the `given` of each of the
    scenarios its evidence writes."""
    deltas = analyze_ast(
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
    changes = changes_by_evidence(deltas)
    found = []
    for index, candidate in enumerate(build_candidates(deltas), start=1):
        behavior = BehaviorChange(
            id=f"bc-{index:03d}",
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
        found.append((behavior, [item.given for item in evidence_scenarios(behavior, changes)]))
    return found


def test_a_call_shows_every_argument() -> None:
    node = _call("_join(entries, mine, extraction.claims, cfg, root, clock)")
    assert call_text("_join", node) == "_join(entries, mine, extraction.claims, cfg, root, clock)"


def test_keywords_follow_the_positional_arguments_and_unpack_as_python_writes_them() -> None:
    node = _call("f(a, *rest, b=1, c=2, d=3, e=4, g=5, h=6, **options)")
    assert call_text("f", node) == "f(a, *rest, b=1, c=2, d=3, e=4, g=5, h=6, **options)"


def test_a_call_within_its_bounds_reads_as_written_with_no_digest() -> None:
    text = call_text("session.post", _call("session.post(url, data=body, timeout=5)"))
    assert text == "session.post(url, data=body, timeout=5)"
    assert not HEX_DIGEST.search(text)


def test_an_argument_cut_shows_where_and_the_call_ends_with_a_digest_of_all_of_it() -> None:
    long = "x" * (MAX_CALL_ARGUMENT_CHARS + 20)
    first, second, same = (
        call_text("log", _call(source))
        for source in (f"log('{long}a', y)", f"log('{long}b', y)", f"log('{long}a', y)")
    )
    shown, _, digest = first.rpartition(")#")
    assert shown == f"log('{long[: MAX_CALL_ARGUMENT_CHARS - 1]}…, y"
    assert len(digest) == VALUE_DIGEST_CHARS
    # The two read alike as far as shown, and the digest tells them apart.
    assert second != first
    assert second.startswith(f"{shown})#")
    assert same == first


def test_a_call_cut_whole_ends_with_the_mark_and_a_digest() -> None:
    arguments = ", ".join(f"argument_{index:03d}" for index in range(120))
    text = call_text("f", _call(f"f({arguments})"))
    shown, _, digest = text.rpartition("…#")
    assert len(shown) == MAX_CALL_CHARS
    assert len(digest) == VALUE_DIGEST_CHARS
    longer = call_text("f", _call(f"f({arguments}, extra)"))
    assert longer != text
    assert longer.startswith(f"{shown}…#")


def test_an_argument_is_redacted_before_it_is_shown_or_digested() -> None:
    token = "ghp_" + "a" * 36
    text = call_text("connect", _call(f"connect('{token}', {'b' * MAX_CALL_ARGUMENT_CHARS!r})"))
    assert token not in text
    assert "[REDACTED]" in text


def test_the_digest_is_found_only_where_a_cut_left_it() -> None:
    cut = call_text("log", _call(f"log('{'x' * (MAX_CALL_ARGUMENT_CHARS + 1)}')"))
    assert CUT_DIGEST.sub("", cut) == f"log('{'x' * (MAX_CALL_ARGUMENT_CHARS - 1)}…)"
    # Twelve hexadecimal digits a program writes, not after a cut, stay.
    assert CUT_DIGEST.sub("", "color('#0123456789ab')") == "color('#0123456789ab')"


def test_a_sixth_argument_that_alone_changed_is_a_changed_call_quoted_whole() -> None:
    old = "import logging\n\n\ndef f(x):\n    logging.info('%s', x, 1, 2, 3, 4)\n    return x\n"
    new = old.replace("3, 4)", "3, 9)")
    assert _calls(new, "f") == ["logging.info('%s', x, 1, 2, 3, 9)"]
    ((behavior, givens),) = _behaviors(old, new)
    assert behavior.category is BehaviorCategory.DEPENDENCY_INTERACTION
    assert givens[0] == (
        "`f` now calls `logging.info('%s', x, 1, 2, 3, 9)` where it called "
        "`logging.info('%s', x, 1, 2, 3, 4)`"
    )


def test_a_call_that_gained_an_argument_is_quoted_with_all_of_them() -> None:
    """claim-ledger's `audit` gained `mine` as the second argument of a six-argument call."""
    old = (
        "def _join(*arguments):\n    return arguments\n\n\n"
        "def audit(entries, mine, extraction, cfg, root, clock):\n"
        "    judged = _join(entries, extraction.claims, cfg, root, clock)\n"
        "    return len(judged)\n"
    )
    new = old.replace("_join(entries, extraction", "_join(entries, mine, extraction")
    found = [given for _, givens in _behaviors(old, new) for given in givens]
    assert any(
        "`audit` now calls `_join(entries, mine, extraction.claims, cfg, root, clock)` where it "
        "called `_join(entries, extraction.claims, cfg, root, clock)`" in given
        for given in found
    ), found


def test_a_long_call_changed_past_its_start_is_quoted_around_the_change() -> None:
    """django-axes's `setup(...)` changed `python_requires` past its long description, and its
    obligation said only that the call differs past the part shown."""
    description = "d" * 90
    old = (
        "from setuptools import setup\n\nsetup(\n    name='axes',\n"
        f"    description='{description}',\n    long_description='{description}',\n"
        "    url='https://example.invalid/axes',\n    python_requires='>=3.10',\n)\n"
    )
    new = old.replace(">=3.10", ">=3.11")
    givens = [given for _, givens in _behaviors(old, new) for given in givens]
    assert any(
        "now calls `…" in given
        and "python_requires='>=3.11')` where it called `…" in given
        and given.endswith("python_requires='>=3.10')`")
        for given in givens
    ), givens


def test_only_one_long_call_replaced_by_another_is_recorded_around_the_change() -> None:
    shared = "f(" + "a, " * 100
    before, after = f"{shared}1)", f"{shared}2)"
    removed, added = _around_difference([before], [after])
    context = MAX_CHANGED_CALL_CONTEXT_CHARS
    assert (removed, added) == ([f"…{before[-2 - context :]}"], [f"…{after[-2 - context :]}"])
    # One that only goes on past the other: from just before where the shorter one ends.
    longer = f"{before} + 1"
    start = len(before) - context
    assert _around_difference([before], [longer]) == (
        [f"…{before[start:]}"],
        [f"…{longer[start:]}"],
    )
    # Short enough to record whole, more than one on a side, or different within the context kept
    # before a difference: from the start, as before.
    assert _around_difference(["f(1)"], ["f(2)"]) == (["f(1)"], ["f(2)"])
    assert _around_difference([before, "g()"], [after]) == ([before, "g()"], [after])
    early = f"g({shared[2:]}1)"
    assert _around_difference([before], [early]) == ([before], [early])
    # Alike up to where both were cut: from the start, which names what is called.
    cut = "f(" + "a" * 300
    alike = ([f"{cut}…#{'1' * VALUE_DIGEST_CHARS}"], [f"{cut}…#{'2' * VALUE_DIGEST_CHARS}"])
    assert _around_difference(*alike) == alike


def test_a_long_call_is_redacted_before_it_is_cut_around_the_change() -> None:
    """Cut first, each kept the end of a secret that changed far from the name that tells it."""
    start = f"f('{'a' * MAX_CHANGED_VALUE_CHARS}', "
    shared = "b" * (MAX_CHANGED_CALL_CONTEXT_CHARS + 20)
    for secret in (f"password='{shared}%s'", f"getenv('PASSWORD', '{shared}%s')"):
        old, new = (start + secret % end for end in ("purple", "orange"))
        # They read alike once redacted: from the start, which names what is called.
        alike = ([f"{old}, 1)"], [f"{new}, 1)"])
        assert _around_difference(*alike) == alike
        removed, added = _around_difference([f"{old}, 1)"], [f"{new}, 2)"])
        assert all("[REDACTED]" in text and "bb" not in text for text in (*removed, *added))


def test_a_quote_of_a_call_cut_alike_on_both_sides_says_it_differs_past_the_part_shown() -> None:
    head = "x" * (MAX_CALL_ARGUMENT_CHARS + 20)
    old = f"import logging\n\n\ndef f():\n    logging.warning('{head}a')\n    return 1\n"
    new = old.replace("a')", "b')")
    ((_, givens),) = _behaviors(old, new)
    assert givens[0].endswith("(it differs from what it called only past the part shown)")
    assert not HEX_DIGEST.search(givens[0])
