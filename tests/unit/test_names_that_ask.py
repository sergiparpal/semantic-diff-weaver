"""A name that asks whether something is so names no effect.

claim-ledger's `judge` came to test `runs_commit(entry.record)`, which reads a recorded command and
returns a boolean, and its finding said that a persistent side effect changed, for the `commit` in
that name. The side-effect rule reads the words of a changed call, and `is_`, `has_`, or `should_`
before one of them, or a verb in the third person where the code reads the value as a truth, says that
nothing is done.
"""

from __future__ import annotations

import ast
import textwrap

import pytest

from semantic_diff_weaver.ast_diff.extract import FeatureVisitor
from semantic_diff_weaver.evidence_scenarios import INCLUDING, with_inputs_of
from semantic_diff_weaver.models import MAX_OBLIGATION_TEXT_CHARS
from semantic_diff_weaver.semantic_candidates import SIDE_EFFECT_TERMS, effect_text, rule_words
from semantic_diff_weaver.service import analyze


def _analysis(repo_factory, old: str, new: str) -> dict:
    repo, base, head = repo_factory(
        {"app.py": textwrap.dedent(old)}, {"app.py": textwrap.dedent(new)}
    )
    return analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}
    )


def _is_effect(result: dict) -> bool:
    categories = {behavior["category"] for behavior in result["behavior_changes"]}
    assert categories
    return "side_effect_change" in categories


BEFORE = "def judge(log, own):\n    return tuple(e for e in log if e not in own)\n"


@pytest.mark.parametrize(
    ("new", "effect"),
    [
        pytest.param(
            "def judge(log, own):\n"
            "    return tuple(e for e in log if e not in own and runs_commit(e))\n",
            False,
            id="a-verb-in-the-third-person-as-a-filter-s-operand",
        ),
        pytest.param(
            "def judge(log, own):\n    if any(rows.sends_mail(e) for e in log):\n"
            "        return ()\n    return tuple(e for e in log if e not in own)\n",
            False,
            id="one-that-any-reads",
        ),
        pytest.param(
            "async def judge(log, own):\n    if not await store.needs_save(log):\n"
            "        return ()\n    return tuple(e for e in log if e not in own)\n",
            False,
            id="one-awaited-and-negated",
        ),
        pytest.param(
            "def judge(log, own):\n    kept = has_commit(log)\n"
            "    return kept, tuple(e for e in log if e not in own)\n",
            False,
            id="a-word-that-asks-wherever-its-value-goes",
        ),
        pytest.param(
            "def judge(log, own):\n    keep(log, front=should_enqueue_at_front(own))\n"
            "    return tuple(e for e in log if e not in own)\n",
            False,
            id="a-word-that-asks-in-an-argument",
        ),
        pytest.param(
            "def judge(log, own):\n    if save(log):\n        return ()\n"
            "    return tuple(e for e in log if e not in own)\n",
            True,
            id="an-effect-whose-result-is-tested",
        ),
        pytest.param(
            "def judge(log, own):\n    if has_commit(log):\n        log.save()\n"
            "    return tuple(e for e in log if e not in own)\n",
            True,
            id="an-effect-beside-a-name-that-asks",
        ),
        pytest.param(
            "def judge(log, own):\n    events_publish(log)\n"
            "    return tuple(e for e in log if e not in own)\n",
            True,
            id="a-plural-before-an-effect",
        ),
        pytest.param(
            "def judge(log, own):\n    if events_publish(log):\n        events_publish(own)\n"
            "    return tuple(e for e in log if e not in own)\n",
            True,
            id="a-value-not-always-read-as-a-truth",
        ),
        pytest.param(
            "def judge(log, own):\n    if process_commit(log):\n        return ()\n"
            "    return tuple(e for e in log if e not in own)\n",
            True,
            id="a-verb-whose-own-letter-is-the-s",
        ),
    ],
)
def test_a_call_that_asks_is_no_side_effect(repo_factory, new: str, effect: bool) -> None:
    assert _is_effect(_analysis(repo_factory, BEFORE, new)) is effect


@pytest.mark.parametrize(
    ("header", "effect"),
    [
        ("def runs_commit(row) -> bool:", False),
        ("def runs_commit(row):", True),
        ("def is_commit(row):", False),
        ("def commit(row) -> bool:", True),
    ],
)
def test_a_symbol_that_asks_names_no_effect_by_its_own_name(
    repo_factory, header: str, effect: bool
) -> None:
    result = _analysis(
        repo_factory,
        f"{header}\n    return bool(words(row))\n",
        f"{header}\n    return bool(words(row, True))\n",
    )
    assert _is_effect(result) is effect


@pytest.mark.parametrize(
    ("name", "truths", "words"),
    [
        ("join.runs_commit", {"runs_commit"}, set()),
        ("join.runs_commit", set(), {"commit"}),
        ("self.isPublishable.publish", set(), {"publish"}),
        ("shouldSend", set(), set()),
        # `redis`, `status`, and `process` end in an `s` of their own, and `aws` is too short.
        ("redis_publish", {"redis_publish"}, {"publish"}),
        ("status_write", {"status_write"}, {"write"}),
        ("process_commit", {"process_commit"}, {"commit"}),
        ("aws_send", {"aws_send"}, {"send"}),
        # Text that is no name, as a string literal's, is read as it is.
        ("is-on/save", set(), {"save"}),
        ("", set(), set()),
        ("_", {"_"}, set()),
    ],
)
def test_the_side_effect_rule_reads_a_name_by_its_first_word(
    name: str, truths: set[str], words: set[str]
) -> None:
    assert rule_words(effect_text(name, truths)) & set(SIDE_EFFECT_TERMS) == words


def test_the_calls_whose_value_is_read_as_a_truth() -> None:
    source = """
    def f(rows):
        if a(): pass
        while b(): break
        assert c()
        x = d() if e() else g()
        y = [r for r in rows if h(r)]
        z = i() or not j()
        k(l() for r in rows)
        any(m(r) for r in rows)
        all([n(r) for r in rows])
        any(o(rows))
        -p()
        return q()
    """
    function = ast.parse(textwrap.dedent(source)).body[0]
    visitor = FeatureVisitor(function)
    visitor.visit(function)
    read = {probe.callee for probe in visitor.probes["calls"] if probe.as_truth}
    assert read == set("abcehijmn")


def test_an_obligation_names_no_call_that_asks_as_an_effect(repo_factory) -> None:
    """Beside a call that does save, one that asks is not said to leave anything."""
    result = _analysis(
        repo_factory,
        "def close(log):\n    return log.rows\n",
        "def close(log):\n    if log.is_saved() and runs_commit(log):\n        store.save(log)\n"
        "    return log.rows\n",
    )
    titles = [item["title"] for item in result["test_obligations"]]
    assert "Assert the effect of the new call to `store.save` in `close`" in titles


def test_a_folded_finding_takes_the_input_it_names_along(repo_factory) -> None:
    """`_misplacement` came to read a record's `turn_number` with `get`, and the case where it is
    missing was the test the user asked for. Its call finding says too little to stand alone, and
    joined the boundary's obligation without it."""
    old = """
    def misplaced(log, row, mine):
        return [note(e) for e in log if e.position < row]
    """
    new = """
    def misplaced(log, row, mine):
        return [
            note(e, True)
            for e in log
            if e.position <= row
            and join.runs_commit(e.record)
            and not isinstance(e.record.get("turn_number"), int)
        ]
    """
    result = _analysis(repo_factory, old, new)
    assert not _is_effect(result)
    case = "a case where `e.record.get('turn_number')` is missing or of another type"
    held = [item for item in result["test_obligations"] if case in item["when"]]
    assert held
    kinds = {
        behavior["id"]: {evidence["kind"] for evidence in behavior["evidence"]}
        for behavior in result["behavior_changes"]
    }
    assert any(
        len(item["behavior_change_ids"]) > 1
        and any("call_change" in kinds[member] for member in item["behavior_change_ids"])
        for item in held
    )


def _folded_obligations(result: dict) -> list[dict]:
    held = [item for item in result["test_obligations"] if len(item["behavior_change_ids"]) > 1]
    assert held
    return held


def test_an_input_does_not_join_a_call_that_omits_what_it_is_read_from(repo_factory) -> None:
    """burgess's `_summary_lines` gained `nodes` and counts those with a state. The obligation that
    omits `nodes` has no node, so it asks for none without a state."""
    old = """
    def summary(metrics):
        return header(metrics)
    """
    new = """
    def summary(metrics, nodes=None):
        return header(metrics, count(n for n in nodes or [] if n.get("state")))
    """
    held = _folded_obligations(_analysis(repo_factory, old, new))
    assert any("without `nodes`" in item["title"] for item in held)
    assert not any("n.get('state')" in item["when"] for item in held)


def test_an_input_does_not_join_another_symbol(repo_factory) -> None:
    """burgess's `kg_propose` came to call the new `_take_passage`, whose finding joins its own. A
    case on `item.get('notes')` is one that only `_take_passage` reads."""
    old = """
    def propose(items, strict):
        if strict:
            for item in items:
                clean(item)
        return items
    """
    new = """
    def propose(items, strict):
        if strict and items:
            for item in items:
                _take(item, strict)
        return items


    def _take(item, strict) -> None:
        if item.get("notes"):
            item["notes"] = str(item["notes"])
        if strict:
            clean(item)
    """
    held = _folded_obligations(_analysis(repo_factory, old, new))
    assert any("condition in `propose`" in item["title"] for item in held)
    assert not any("item.get('notes')" in item["when"] for item in held)


@pytest.mark.parametrize(
    ("when", "folded", "expected"),
    [
        ("`f` runs", f"`f` runs with each{INCLUDING}a case", f"`f` runs{INCLUDING}a case"),
        ("`f` runs", "`f` runs with each", "`f` runs"),
        (f"`f` runs{INCLUDING}one", f"`f` runs{INCLUDING}another", f"`f` runs{INCLUDING}one"),
        ("x" * MAX_OBLIGATION_TEXT_CHARS, f"y{INCLUDING}z", "x" * MAX_OBLIGATION_TEXT_CHARS),
    ],
)
def test_an_input_goes_along_where_none_is_named_and_it_fits(
    when: str, folded: str, expected: str
) -> None:
    assert with_inputs_of(when, folded) == expected
