"""Category probes: the category rules read code, not the text of string literals.

The display text of a delta keeps string literals verbatim and is redacted and cut, and the
rules used to read it: `WeaverError(..., 'Retry with a narrower diff')` was a retry change, a
`'<'` inside a literal was a comparison, and redaction could erase `==` from `token == expected`.
Probes are computed from the AST instead, where a literal is still distinguishable from code.
"""

from __future__ import annotations

import ast
import textwrap
from dataclasses import replace

import pytest

from semantic_diff_weaver.ast_diff import StructuralDelta, extract_symbols, limits
from semantic_diff_weaver.ast_diff.compare import (
    first_party_names,
    is_internal_call,
    join_probes,
    own_call_names,
    root_package,
)
from semantic_diff_weaver.ast_diff.extract import call_probe, category_probe
from semantic_diff_weaver.ast_diff.types import CategoryProbe, SymbolSnapshot
from semantic_diff_weaver.models import BehaviorCategory, LineRange, RulesConfig
from semantic_diff_weaver.semantic_candidates import classify_delta
from semantic_diff_weaver.service import analyze


def _probe(source: str) -> CategoryProbe:
    return category_probe(ast.parse(source, mode="eval").body)


def _words(source: str) -> set[str]:
    return set(_probe(source).words.split())


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        pytest.param("log_message('Please retry later')", {"log_message"}, id="prose-literal"),
        pytest.param(
            "headers.get('Authorization')",
            {"headers", "get", "Authorization"},
            id="identifier-like-literal",
        ),
        pytest.param(
            "log_line(f'Retrying {job_id} of {total}')",
            {"log_line", "job_id", "total"},
            id="f-string-prose-parts",
        ),
        pytest.param(
            "config.get(f'retry_{name}')", {"config", "get", "retry_", "name"}, id="f-string-key"
        ),
        pytest.param(
            "client.call(timeout=5, **extra)",
            {"client", "call", "timeout", "extra"},
            id="keyword-names",
        ),
        pytest.param(
            "sorted(items, key=lambda entry: entry.weight)",
            {"sorted", "items", "key", "entry", "weight"},
            id="lambda-parameters",
        ),
        pytest.param("limit(3, b'raw bytes', None)", {"limit"}, id="non-string-constants"),
    ],
)
def test_a_probe_keeps_code_and_key_like_literals_and_drops_prose(
    source: str, expected: set[str]
) -> None:
    assert _words(source) == expected


def test_a_probe_is_redacted_and_bounded() -> None:
    secret = "ghp_" + "a" * 36
    assert secret not in _probe(f"connect(key='{secret}')").words
    long_call = "run(" + ", ".join(f"argument_{index}" for index in range(500)) + ")"
    assert len(_probe(long_call).words) <= limits.MAX_PROBE_CHARS_PER_FEATURE


def test_a_missing_node_contributes_nothing() -> None:
    probe = category_probe(None, ast.parse("name", mode="eval").body)
    assert probe == CategoryProbe(words="name", compares=False)


@pytest.mark.parametrize(
    ("source", "compares"),
    [
        pytest.param("attempts < 3", True, id="ordering"),
        pytest.param("total >= limit", True, id="ordering-or-equal"),
        pytest.param("0 <= index < size", True, id="chained-ordering"),
        pytest.param("count == 0", True, id="equality-with-a-number"),
        pytest.param("offset != -1", True, id="inequality-with-a-signed-number"),
        pytest.param("index == len(items)", True, id="equality-with-a-length"),
        pytest.param("token == 0", True, id="equality-of-a-sensitive-name"),
        pytest.param("first == second == 0", True, id="chained-equality-with-a-number"),
        pytest.param("check(size > 3)", True, id="nested-comparison"),
        pytest.param("state == expected", False, id="equality-between-values"),
        pytest.param("method == 'GET'", False, id="equality-with-a-string"),
        pytest.param("kind != token.STAR", False, id="inequality-with-a-constant-name"),
        pytest.param("flag == True", False, id="equality-with-a-bool"),
        pytest.param("'<' in text", False, id="operator-inside-a-literal"),
        pytest.param("'a != b' in text", False, id="operators-inside-a-literal"),
        pytest.param("mask & (1 << bit)", False, id="shift-is-not-a-comparison"),
        pytest.param("name in allowed_names", False, id="membership"),
        pytest.param("owner is None", False, id="identity"),
    ],
)
def test_a_probe_reads_comparisons_from_operators_not_characters(
    source: str, compares: bool
) -> None:
    """A boundary has a just-below, an exact, and a just-above case to test.

    An ordering does, and so does an equality with a number or a length. An equality between
    other values picks one case out of many, as `method == 'GET'` does, and orders nothing.
    """
    assert _probe(source).compares is compares


def _calls(source: str) -> SymbolSnapshot:
    return {item.qualified_name: item for item in extract_symbols(source)}["run"]


def test_snapshots_record_one_probe_per_probed_value() -> None:
    snapshot = _calls("def run(x):\n    if x < 5:\n        notify(x, 'Retry soon')\n")
    for feature in limits.PROBED_FEATURES:
        assert len(snapshot.probes[feature]) == len(snapshot.features[feature])
    assert snapshot.probes["calls"] == (
        CategoryProbe(words="notify x", compares=False, callee="notify"),
    )
    assert snapshot.probes["conditions"] == (CategoryProbe(words="x", compares=True),)


@pytest.mark.parametrize(
    "body",
    [
        pytest.param("    if value > limit:\n        return 1\n    return 0\n", id="if"),
        pytest.param("    return 1 if value > limit else 0\n", id="if-expression"),
        pytest.param("    assert value > limit, 'value must exceed the limit'\n", id="assert"),
        pytest.param("    while value > limit:\n        value -= 1\n", id="while"),
    ],
)
def test_every_condition_site_records_its_probe(body: str) -> None:
    """`if`, conditional expressions, `assert`, and `while` each record a condition.

    Each must record its probe beside it. Values and probes are paired by position, so a site
    that recorded only the value would turn any analysis changing such a condition into an
    `internal_error` — the whole analysis, not just that symbol.
    """
    snapshot = _calls(f"def run(value, limit):\n{body}")
    assert [text for text, _ in snapshot.features["conditions"]] == ["value > limit"]
    assert snapshot.probes["conditions"] == (CategoryProbe(words="value limit", compares=True),)


@pytest.mark.parametrize(
    ("body", "words"),
    [
        pytest.param("    order.status = compute(value)\n", {"order", "status"}, id="attribute"),
        pytest.param("    total: int = value\n", {"total"}, id="annotated"),
        pytest.param("    total += value\n", {"total"}, id="augmented"),
        pytest.param("    first = second = value\n", {"first", "second"}, id="chained"),
        pytest.param("    head, *tail = value\n", {"head", "tail"}, id="unpacked"),
        pytest.param("    cache[key] = value\n", {"cache", "key"}, id="subscript"),
    ],
)
def test_every_assignment_site_records_a_probe_of_its_targets(body: str, words: set[str]) -> None:
    """Assignments record their probe beside their value, read from what they assign to.

    Values and probes are paired by position, like conditions, so a site recording only the
    value would turn any analysis changing such an assignment into an `internal_error`.
    """
    snapshot = _calls(f"def run(order, cache, key, value):\n{body}")
    assert len(snapshot.probes["assignments"]) == len(snapshot.features["assignments"])
    (probe,) = snapshot.probes["assignments"]
    assert set(probe.words.split()) == words


def test_an_assignment_probe_leaves_out_the_value() -> None:
    """`get_state()` reads state and `'Invalid state'` is prose: neither is written to state."""
    snapshot = _calls("def run():\n    total = get_state('Invalid state')\n")
    assert snapshot.probes["assignments"] == (CategoryProbe(words="total", compares=False),)


def test_a_snapshot_without_probes_falls_back_to_display_text() -> None:
    snapshot = _calls("def run():\n    step()\n")
    assert join_probes(replace(snapshot, probes={}), snapshot, "calls") is None
    assert join_probes(snapshot, replace(snapshot, probes={}), "calls") is None


def test_a_probe_covers_only_the_values_the_display_text_shows() -> None:
    """Reaching past the display window found new keywords in calls the text never showed.

    On this repository's own history that turned `service.analyze`, whose display text stops
    long before its `RepositoryIdentity(...)` call, into an authorization change.
    """
    steps = "\n".join(f"    step_{index:02d}(argument_value_{index:02d})" for index in range(60))
    late = join_probes(
        _calls(f"def run():\n{steps}\n    authorize_user()\n"),
        _calls(f"def run():\n{steps}\n    authorize_admin()\n"),
        "calls",
    )
    assert late is not None
    assert "authorize" not in late.words
    early = join_probes(
        _calls(f"def run():\n    authorize_user()\n{steps}\n"),
        _calls(f"def run():\n    authorize_admin()\n{steps}\n"),
        "calls",
    )
    assert early is not None
    assert early.words.split() == ["authorize_user", "authorize_admin"]


def test_a_late_comparison_outside_the_display_text_does_not_count() -> None:
    """The same window applies to comparisons: a condition the text never showed is not read."""
    checks = "\n".join(
        f"    if flag_{index:02d}(argument_value_{index:02d}):\n        pass" for index in range(80)
    )
    snapshot = _calls(f"def run():\n{checks}\n    if late_value > 3:\n        pass\n")
    display = "; ".join(text for text, _ in snapshot.features["conditions"][:-1])
    assert len(display) > limits.MAX_DELTA_TEXT_CHARS
    probe = join_probes(snapshot, snapshot, "conditions")
    assert probe is not None
    assert "late_value" not in probe.words
    assert probe.compares is False
    early = _calls("def run():\n    if value > 3:\n        pass\n")
    joined = join_probes(early, snapshot, "conditions")
    assert joined is not None
    assert joined.compares is True


def test_a_long_old_side_cannot_crowd_out_the_new_side() -> None:
    old = replace(
        _calls("def run():\n    total = 1\n"),
        probes={"assignments": (CategoryProbe("word " * 2_000, compares=False),)},
    )
    new = replace(
        _calls("def run():\n    total = 2\n"),
        probes={"assignments": (CategoryProbe("new_side_marker", compares=False),)},
    )
    probe = join_probes(old, new, "assignments")
    assert probe is not None
    assert probe.words.endswith("new_side_marker")
    assert len(probe.words) <= limits.MAX_PROBE_CHARS_PER_SIDE + len(" new_side_marker")


def _call_delta(probe: CategoryProbe | None) -> StructuralDelta:
    return StructuralDelta(
        path="src/report.py",
        symbol="report",
        kind="call_change",
        old="log_message('Please retry later')",
        new="log_message('Please try again later')",
        old_lines=LineRange(start=1, end=2),
        new_lines=LineRange(start=1, end=2),
        hunk_id="src/report.py#hunk-001",
        probe=probe,
    )


def test_the_classifier_reads_the_probe_and_falls_back_to_the_display_text() -> None:
    rules = RulesConfig()
    assert classify_delta(_call_delta(None), rules)[0] is BehaviorCategory.RETRY_TIMEOUT
    probe = CategoryProbe(words="log_message log_message", compares=False)
    assert classify_delta(_call_delta(probe), rules)[0] is BehaviorCategory.DEPENDENCY_INTERACTION


def _categories(repo_factory, old: str, new: str) -> set[str]:
    repo, base, head = repo_factory({"app.py": old}, {"app.py": new})
    result = analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}
    )
    return {item["category"] for item in result["behavior_changes"]}


@pytest.mark.parametrize(
    ("old", "new", "expected", "absent"),
    [
        pytest.param(
            "def report(path):\n    return log_message(path, 'Please retry later')\n",
            "def report(path):\n    return log_message(path, 'Please try again later')\n",
            "dependency_interaction_change",
            "retry_timeout_change",
            id="reworded-message-is-not-a-retry-change",
        ),
        pytest.param(
            "def tick(job_id):\n    log_line(f'Retry job {job_id}')\n",
            "def tick(job_id):\n    log_line(f'Retry job {job_id} soon')\n",
            "dependency_interaction_change",
            "retry_timeout_change",
            id="f-string-message-is-not-a-retry-change",
        ),
        pytest.param(
            "def check(kinds):\n    assert 'boundary' in kinds('def run(limit=2): pass')\n",
            "def check(kinds):\n    assert 'boundary' in kinds('def run(limit=3): pass')\n",
            # The membership test's unknown finding joins the changed call's.
            "dependency_interaction_change",
            "retry_timeout_change",
            id="code-quoted-in-a-test-string-is-not-code",
        ),
        pytest.param(
            "def check(kinds):\n    assert 'boundary' in kinds('def run(limit=2): pass')\n",
            "def check(kinds):\n    assert 'boundary' in kinds('def run(limit=3): pass')\n",
            # A membership test, which the comparison rule called a boundary until 2026-10-31.
            "dependency_interaction_change",
            "boundary_change",
            id="a-membership-test-is-no-boundary",
        ),
        pytest.param(
            "def window(config):\n    return config.get('retry_limit', 3)\n",
            "def window(config):\n    return config.get('retry_limit', 5)\n",
            "retry_timeout_change",
            None,
            id="a-key-like-literal-still-counts",
        ),
        pytest.param(
            "def guard(request):\n    if request.headers.get('Authorization'):\n"
            "        return True\n    return False\n",
            "def guard(request):\n    if request.headers.get('X-Authorization'):\n"
            "        return True\n    return False\n",
            "authorization_change",
            None,
            id="a-header-name-still-counts",
        ),
    ],
)
def test_classification_reads_code_not_prose(
    repo_factory, old: str, new: str, expected: str, absent: str | None
) -> None:
    categories = _categories(repo_factory, old, new)
    assert expected in categories
    if absent is not None:
        assert absent not in categories


@pytest.mark.parametrize(
    ("old", "new", "expected", "absent"),
    [
        pytest.param(
            "ROOTS = ('core', 'tools')\n",
            "ROOTS = ('core', 'tools', 'reports')\n",
            "unknown_semantic_change",
            "state_transition_change",
            id="a-module-constant-is-not-state",
        ),
        pytest.param(
            "def width(text):\n    margin = 2\n    return len(text) + margin\n",
            "def width(text):\n    margin = 4\n    return len(text) + margin\n",
            "output_contract_change",
            "state_transition_change",
            id="a-local-variable-is-not-state",
        ),
        pytest.param(
            "def explain(code):\n    message = 'Invalid state transition'\n    return message\n",
            "def explain(code):\n    message = 'Invalid transition'\n    return message\n",
            "output_contract_change",
            "state_transition_change",
            id="prose-in-the-value-is-not-state",
        ),
        pytest.param(
            "def pick(items):\n    chooser = RandomState(1)\n    return chooser.choice(items)\n",
            "def pick(items):\n    chooser = RandomState(2)\n    return chooser.choice(items)\n",
            "output_contract_change",
            "state_transition_change",
            id="a-value-naming-state-is-not-state",
        ),
        pytest.param(
            "def close(order):\n    order.status = 'closing'\n",
            "def close(order):\n    order.status = 'closed'\n",
            "state_transition_change",
            "unknown_semantic_change",
            id="an-attribute-named-for-state",
        ),
        pytest.param(
            "def advance_state(machine):\n    step = 1\n    return machine.run(step)\n",
            "def advance_state(machine):\n    step = 2\n    return machine.run(step)\n",
            "state_transition_change",
            "unknown_semantic_change",
            id="a-symbol-named-for-state",
        ),
        pytest.param(
            "def close(order):\n    order.status = 'open'\n    count = 1\n    return count\n",
            "def close(order):\n    order.status = 'open'\n    count = 2\n    return count\n",
            "output_contract_change",
            "state_transition_change",
            id="an-unchanged-state-assignment-beside-the-change",
        ),
    ],
)
def test_an_assignment_is_a_state_change_only_when_named_for_state(
    repo_factory, old: str, new: str, expected: str, absent: str
) -> None:
    """A changed assignment used to be a state transition whatever it assigned.

    A module constant gaining an entry, `CODE_ROOTS` in a real project, became the top
    obligations to test an allowed, an invalid, and a repeated transition. A local value that
    feeds what its function returns is an output contract change (`SDW-RULE-OUTPUT-FLOW`).
    """
    categories = _categories(repo_factory, old, new)
    assert expected in categories
    assert absent not in categories


def _condition_evidence(repo_factory, old: str, new: str) -> tuple[str, dict]:
    """The category of the condition change, and its evidence, for a one-file change."""
    repo, base, head = repo_factory({"app.py": old}, {"app.py": new})
    result = analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}
    )
    matches = [
        (behavior["category"], evidence)
        for behavior in result["behavior_changes"]
        for evidence in behavior["evidence"]
        if evidence["kind"] == "condition_change"
    ]
    assert len(matches) == 1
    return matches[0]


@pytest.mark.parametrize(
    ("old_test", "new_test", "expected"),
    [
        pytest.param(
            "'<' in text", "'<=' in text", "output_contract_change", id="literal-operator"
        ),
        pytest.param(
            "mask & (1 << bit)", "mask & (1 << (bit + 1))", "output_contract_change", id="shift"
        ),
        pytest.param("retries < 3", "retries <= 3", "retry_timeout_change", id="real-comparison"),
    ],
)
def test_the_condition_rule_reads_comparisons_from_operators(
    repo_factory, old_test: str, new_test: str, expected: str
) -> None:
    template = "def check(text, mask, bit, retries):\n    if {}:\n        return 1\n    return 0\n"
    category, _ = _condition_evidence(
        repo_factory, template.format(old_test), template.format(new_test)
    )
    assert category == expected


def test_a_comparison_of_a_sensitive_name_is_shown_and_counts(repo_factory) -> None:
    """`token == 0` was displayed as `token =[REDACTED] 0`, with no `==` left to find."""
    template = "def check(token):\n    if {}:\n        return 1\n    return 0\n"
    category, evidence = _condition_evidence(
        repo_factory, template.format("token == 0"), template.format("token == 1")
    )
    assert (evidence["old"], evidence["new"]) == ("token == 0", "token == 1")
    assert category == "boundary_change"


@pytest.mark.parametrize(
    ("old_test", "new_test", "expected"),
    [
        pytest.param(
            "token == expected",
            "token == expected.strip()",
            "output_contract_change",
            id="equality-between-values",
        ),
        pytest.param(
            "request.method == 'GET'",
            "request.method != 'GET'",
            "output_contract_change",
            id="equality-with-a-string",
        ),
        pytest.param(
            "user.role == 'admin'",
            "user.role != 'admin'",
            "authorization_change",
            id="an-equality-guard-is-read-for-its-names",
        ),
        pytest.param("count == 0", "count == 1", "boundary_change", id="equality-with-a-number"),
    ],
)
def test_an_equality_is_a_boundary_only_against_a_number(
    repo_factory, old_test: str, new_test: str, expected: str
) -> None:
    """Every `==` and `!=` used to be a boundary, whatever it compared.

    `user.role == 'admin'` was a boundary at impact 64, not an authorization guard at 92: the
    boundary check ran before the rules that read names, and the obligations it produced asked
    for values just below and just above `'admin'`. The redaction regression above was pinned
    on `token == expected`, a comparison of two values.
    """
    template = (
        "def check(token, expected, request, user, count):\n"
        "    if {}:\n        return 1\n    return 0\n"
    )
    category, _ = _condition_evidence(
        repo_factory, template.format(old_test), template.format(new_test)
    )
    assert category == expected


def _findings(repo_factory, old: str, new: str) -> list[dict]:
    repo, base, head = repo_factory({"app.py": old}, {"app.py": new})
    result = analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}
    )
    return result["behavior_changes"]


@pytest.mark.parametrize(
    ("old", "new"),
    [
        pytest.param(
            "def close(parent):\n    if parent is None:\n        return 1\n    return 0\n",
            "def close(parent):\n    if parent is not None:\n        return 1\n    return 0\n",
            id="identity",
        ),
        pytest.param(
            "def is_star(ch):\n    return ch.type == STAR or ch.type == DOUBLESTAR\n",
            "def is_star(ch):\n    return ch.type in STARS\n",
            id="equality-rewritten-as-membership",
        ),
        pytest.param(
            "def pick(items, parent):\n    if len(items) > 3:\n        return 2\n"
            "    if parent is None:\n        return 1\n    return 0\n",
            "def pick(items, parent):\n    if len(items) > 3:\n        return 2\n"
            "    if parent is not None:\n        return 1\n    return 0\n",
            id="an-unchanged-boundary-beside-the-change",
        ),
        pytest.param(
            "def ask(row, recorder):\n    if row['valid']:\n        return 2\n"
            "    if recorder:\n        return 1\n    return 0\n",
            "def ask(row, recorder):\n    if row['valid']:\n        return 2\n"
            "    if recorder is not None:\n        return 1\n    return 0\n",
            id="an-unchanged-guard-word-beside-the-change",
        ),
    ],
)
def test_conditions_and_comparisons_are_read_from_what_changed(
    repo_factory, old: str, new: str
) -> None:
    """Every changed comparison used to be a boundary, `is None` and `in STARS` included.

    The condition rule had read operators since 2026-10-05; the comparison rule never did, so a
    changed `if parent is None` was an unknown condition and a boundary comparison at once. Now
    both are read alike and join one finding. Both also read only the values that changed: an
    unchanged `len(items) > 3` made the change beside it a boundary, and an unchanged
    `row['valid']` would make it a validation guard.
    """
    findings = _findings(repo_factory, old, new)
    # Each guards what its function returns, so it changes that (`SDW-RULE-OUTPUT-FLOW`).
    assert [item["category"] for item in findings] == ["output_contract_change"]
    kinds = {evidence["kind"] for evidence in findings[0]["evidence"]}
    assert "comparison_change" in kinds


def test_a_changed_ordering_is_still_a_boundary(repo_factory) -> None:
    findings = _findings(
        repo_factory,
        "def pick(size):\n    if size > 3:\n        return 1\n    return 0\n",
        "def pick(size):\n    if size >= 3:\n        return 1\n    return 0\n",
    )
    assert [item["category"] for item in findings] == ["boundary_change"]
    assert {evidence["kind"] for evidence in findings[0]["evidence"]} == {
        "comparison_change",
        "condition_change",
    }


def test_a_delta_compares_a_boundary_only_where_it_changed() -> None:
    """An unchanged `len(items) > 3` made a changed `parent is None` beside it a boundary.

    The words of a comparison or condition delta are those of the values it changed too; a call
    delta's are still those of every call it shows, as the display-window test above pins.
    """
    before = _calls(
        "def run(items, parent):\n    if len(items) > 3 or parent is None:\n        pass\n"
    )
    unchanged_boundary = _calls(
        "def run(items, parent):\n    if len(items) > 3:\n        pass\n"
        "    if parent is None:\n        pass\n"
    )
    changed_identity = _calls(
        "def run(items, parent):\n    if len(items) > 3:\n        pass\n"
        "    if parent is not None:\n        pass\n"
    )
    for feature in ("comparisons", "conditions"):
        probe = join_probes(unchanged_boundary, changed_identity, feature)
        assert probe is not None
        assert probe.compares is False
        assert probe.words.split() == ["parent", "parent"]
    rewritten = join_probes(before, unchanged_boundary, "conditions")
    assert rewritten is not None
    assert rewritten.compares is True


@pytest.mark.parametrize(
    ("source", "words"),
    [
        pytest.param(
            "def run(items):\n    for item in items:\n        pass\n", {"item", "items"}, id="for"
        ),
        pytest.param(
            "async def run(items):\n    async for item in items:\n        pass\n",
            {"item", "items"},
            id="async-for",
        ),
        pytest.param(
            "def run(value):\n    while value > 0:\n        value -= 1\n", {"value"}, id="while"
        ),
    ],
)
def test_every_loop_site_records_its_probe(source: str, words: set[str]) -> None:
    """Loops record a probe now that the loop rule reads retry words, paired by position."""
    snapshot = _calls(source)
    assert len(snapshot.probes["loops"]) == len(snapshot.features["loops"]) == 1
    assert set(snapshot.probes["loops"][0].words.split()) == words


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        pytest.param(
            "def total(order):\n    result = 0\n    for line in order.lines:\n"
            "        result += line.amount\n    return result\n",
            "def total(order):\n    result = 0\n    for line in order.paid_lines:\n"
            "        result += line.amount\n    return result\n",
            "output_contract_change",
            id="a-loop-over-a-collection",
        ),
        pytest.param(
            "def read(lines):\n    for line in 'please retry later'.split():\n        pass\n",
            "def read(lines):\n    for line in 'please try again'.split():\n        pass\n",
            "unknown_semantic_change",
            id="prose-in-what-it-iterates",
        ),
        pytest.param(
            "def fit(text, limit):\n    while len(text) > limit:\n        text = text[:-1]\n"
            "    return text\n",
            "def fit(text, limit):\n    while len(text) >= limit:\n        text = text[:-1]\n"
            "    return text\n",
            "output_contract_change",
            id="a-loop-bounded-by-a-limit",
        ),
        pytest.param(
            "def wait(client, deadline):\n    while time.monotonic() < deadline:\n"
            "        client.poll()\n",
            "def wait(client, deadline):\n    while time.monotonic() <= deadline:\n"
            "        client.poll()\n",
            "retry_timeout_change",
            id="a-loop-until-a-deadline",
        ),
        pytest.param(
            "def fetch(client, retries):\n    for attempt in range(retries):\n"
            "        client.get(attempt)\n",
            "def fetch(client, retries):\n    for attempt in range(retries + 1):\n"
            "        client.get(attempt)\n",
            "retry_timeout_change",
            id="a-loop-over-attempts",
        ),
    ],
)
def test_a_changed_loop_is_a_retry_only_when_its_names_say_so(
    repo_factory, old: str, new: str, expected: str
) -> None:
    """Every changed loop used to be a `retry_timeout_change`.

    That made a `for` over a command's parameters and a `while i > 0` that dropped words until
    a text fit into retries, with obligations to recover before a retry limit and to stop on a
    terminal failure.
    """
    repo, base, head = repo_factory({"app.py": old}, {"app.py": new})
    result = analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}
    )
    loops = [
        behavior["category"]
        for behavior in result["behavior_changes"]
        for evidence in behavior["evidence"]
        if evidence["kind"] == "loop_change"
    ]
    assert loops == [expected]


@pytest.mark.parametrize(
    ("old", "new", "retry"),
    [
        pytest.param(
            "class Turn:\n    judged = ()\n",
            "class Turn:\n    judged = ()\n    attempts = ()\n",
            False,
            id="a-field-that-keeps-attempts",
        ),
        pytest.param(
            "def audit(attempts, e):\n    return e.position\n",
            "def audit(attempts, e):\n    if attempts[0].position < e.position:\n"
            "        return None\n    return e.position\n",
            False,
            id="a-comparison-of-what-attempts-hold",
        ),
        pytest.param(
            "def footer(turn, shown, attempts):\n    return _controls(turn, shown)\n",
            "def footer(turn, shown, attempts):\n    return _controls(turn, shown, attempts)\n",
            False,
            id="attempts-passed-along",
        ),
        pytest.param(
            "def fetch(client):\n    attempts = 2\n    return client.get(attempts)\n",
            "def fetch(client):\n    retry_attempts = 3\n    return client.get(retry_attempts)\n",
            True,
            id="attempts-a-retry-names",
        ),
        pytest.param(
            "def stop(attempts, timeout):\n    return attempts > 3\n",
            "def stop(attempts, timeout):\n    return attempts > 3 or timeout > 9\n",
            True,
            id="attempts-beside-a-timeout",
        ),
        pytest.param(
            "def fetch(client):\n    for attempt in range(2):\n        client.get()\n",
            "def fetch(client):\n    for attempt in range(3):\n        client.get()\n",
            True,
            id="a-loop-over-attempts-alone",
        ),
    ],
)
def test_an_attempt_alone_names_no_retry(repo_factory, old: str, new: str, retry: bool) -> None:
    """claim-ledger's `attempts` hold the checks a turn ran and the requests a measure sent, and
    each change that kept, compared, or passed them on was a retry or timeout change with no retry,
    wait, or timeout in its code. A loop over attempts still repeats a try."""
    repo, base, head = repo_factory({"app.py": old}, {"app.py": new})
    result = analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}
    )
    categories = {behavior["category"] for behavior in result["behavior_changes"]}
    assert categories
    assert ("retry_timeout_change" in categories) is retry


@pytest.mark.parametrize(
    ("old", "new", "retry"),
    [
        pytest.param(
            "def measure(call, text, deadline, cfg):\n    return call(text, deadline=deadline)\n",
            "def measure(call, text, deadline, cfg):\n"
            "    return call(text, deadline=deadline, cfg=cfg)\n",
            False,
            id="a-deadline-passed-along",
        ),
        pytest.param(
            "def build(run, cmd):\n    return run(cmd, timeout=5)\n",
            "def build(run, cmd):\n    return run(cmd, timeout=10)\n",
            True,
            id="a-timeout-that-changes",
        ),
        pytest.param(
            "def build(run, cmd):\n    return run(cmd)\n",
            "def build(run, cmd):\n    return run(cmd, timeout=5)\n",
            True,
            id="a-timeout-added",
        ),
        pytest.param(
            "def build(run, cmd, timeout):\n    return run(cmd, timeout=timeout)\n",
            "def build(run, cmd, timeout):\n    return run([cmd], timeout=timeout, check=True)\n",
            False,
            id="a-timeout-passed-along-beside-other-changes",
        ),
        pytest.param(
            "def measure(start, call, text, deadline):\n"
            "    return start(text, deadline=deadline)\n",
            "def measure(start, call, text, deadline):\n    return call(text, deadline=deadline)\n",
            True,
            id="a-deadline-passed-to-another-callee",
        ),
        pytest.param(
            "import subprocess\n\n\ndef report(exc):\n    return str(exc)\n",
            "import subprocess\n\n\ndef report(exc):\n"
            "    if isinstance(exc, subprocess.TimeoutExpired):\n"
            "        return 'late'\n    return str(exc)\n",
            False,
            id="a-timeout-told-apart-by-its-type",
        ),
        pytest.param(
            "def report(kind):\n    return kind.__name__\n",
            "def report(kind):\n    if issubclass(kind, TimeoutError):\n"
            "        return 'late'\n    return kind.__name__\n",
            False,
            id="a-subclass-of-a-timeout",
        ),
        pytest.param(
            "def late(exc, waited, timeout):\n    return False\n",
            "def late(exc, waited, timeout):\n"
            "    if isinstance(exc, TimeoutError) and waited > timeout:\n"
            "        return True\n    return False\n",
            True,
            id="a-type-test-beside-a-timeout",
        ),
        pytest.param(
            "def late(timeout):\n    return 1\n",
            "def late(timeout):\n    if timeout is None:\n        return 0\n    return 1\n",
            True,
            id="a-guard-on-a-timeout",
        ),
    ],
)
def test_a_retry_word_passed_along_or_tested_names_no_retry(
    repo_factory, old: str, new: str, retry: bool
) -> None:
    """In the user's repositories, `measure(text, deadline=deadline)` became a retry or timeout
    change when another argument was added, and `isinstance(exc, subprocess.TimeoutExpired)` did
    when a handler began to tell a timeout from other failures. Neither changes a retry, a wait,
    or when a deadline runs out. A timeout that a call gains or changes still does."""
    repo, base, head = repo_factory({"app.py": old}, {"app.py": new})
    result = analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}
    )
    categories = {behavior["category"] for behavior in result["behavior_changes"]}
    assert categories
    assert ("retry_timeout_change" in categories) is retry


def test_a_keyword_passed_along_still_names_what_other_rules_read(repo_factory) -> None:
    """Only the retry rules set a keyword argument passed along aside."""
    repo, base, head = repo_factory(
        {"app.py": "def fetch(client, url, auth):\n    return client.get(url, auth=auth)\n"},
        {"app.py": "def fetch(client, url, auth):\n    return client.get([url], auth=auth)\n"},
    )
    result = analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}
    )
    assert {behavior["category"] for behavior in result["behavior_changes"]} == {
        "authorization_change"
    }


def _keyword_digests(source: str) -> list[str]:
    call = ast.parse(source).body[0].value  # type: ignore[attr-defined]
    return [digest for digest, _ in call_probe(call).keywords]


def test_a_keyword_digest_tells_every_tree_apart() -> None:
    """Two keyword arguments share a digest only when their trees are the same, however written."""
    assert _keyword_digests("f(timeout=a.b)") == _keyword_digests("f( timeout = a . b )")
    assert _keyword_digests("f(timeout=5)") != _keyword_digests("f(timeout=10)")
    assert _keyword_digests("f(timeout=5)") != _keyword_digests("f(timeout='5')")
    assert _keyword_digests("f(x={**a, 'b': c})") != _keyword_digests("f(x={'b': a, **c})")
    assert _keyword_digests("f(x=a(b, c))") != _keyword_digests("f(x=a(b)(c))")


def test_a_call_probe_sets_aside_only_what_a_retry_rule_skips() -> None:
    source = "isinstance(error, TimeoutExpired)"
    probe = call_probe(ast.parse(source).body[0].value)  # type: ignore[attr-defined]
    assert probe.words == "isinstance error TimeoutExpired"
    assert probe.retry_words == "isinstance error"
    assert probe.callee == "isinstance"
    source = "run(cmd, timeout=limit)"
    keyword = call_probe(ast.parse(source).body[0].value)  # type: ignore[attr-defined]
    assert keyword.words == "run cmd timeout limit"
    assert keyword.retry_words == "run cmd"
    assert [words for _, words in keyword.keywords] == ["timeout limit"]


OWN_CODE = """\
import requests
from .events import notify


def _starts_statement(leaf):
    def _first(node):
        return node

    return _first(leaf)


class Helper:
    def get_help_spec(self):
        return self.callback()

    @classmethod
    def build(cls):
        return cls()
"""


@pytest.mark.parametrize(
    ("name", "internal"),
    [
        pytest.param("self.get_help_spec", True, id="own-method"),
        pytest.param("cls.build", True, id="own-classmethod"),
        pytest.param("Helper.build", True, id="method-through-its-class"),
        pytest.param("_starts_statement", True, id="module-function"),
        pytest.param("_first", True, id="nested-function"),
        pytest.param("Helper", True, id="module-class"),
        pytest.param("len", True, id="pure-builtin"),
        pytest.param("open", False, id="builtin-that-reaches-out"),
        pytest.param("self.callback", False, id="attribute-holding-a-callable"),
        pytest.param("self.client.fetch", False, id="what-self-holds"),
        pytest.param("requests.get", False, id="imported-module"),
        pytest.param("notify", False, id="imported-name"),
        pytest.param("<dynamic>.fetch", False, id="dynamic-receiver"),
    ],
)
def test_a_call_is_internal_only_when_it_reaches_its_own_module(name: str, internal: bool) -> None:
    assert is_internal_call(name, own_call_names(extract_symbols(OWN_CODE))) is internal


def test_a_call_reaches_its_own_module_by_a_name_either_revision_defines() -> None:
    """A call to a helper the change adds, or to one it removes, is still the module's own."""
    old = extract_symbols("def _old():\n    return 1\n")
    new = extract_symbols("class Worker:\n    def _new(self):\n        return 2\n")
    assert own_call_names(old, new) == {"_old", "Worker", "Worker._new", "self._new", "cls._new"}


PACKAGE_CODE = """\
import requests
import shop.money
from . import events
from .events import notify
from shop.tax import rate as tax_rate
from vendor.shop import price

try:
    from shop.fast import parse
except ImportError:
    from slowparse import parse


def checkout(cart):
    from .audit import record
    return record(cart)
"""


@pytest.mark.parametrize(
    ("path", "root"),
    [
        pytest.param("src/requests/models.py", "requests", id="under-src"),
        pytest.param("lib/shop/cart.py", "shop", id="under-lib"),
        pytest.param("httpx/_client.py", "httpx", id="at-the-root"),
        pytest.param("setup.py", None, id="outside-a-package"),
        pytest.param("src/setup.py", None, id="outside-a-package-under-src"),
    ],
)
def test_a_file_belongs_to_the_top_level_package_its_path_names(
    path: str, root: str | None
) -> None:
    assert root_package(path) == root


@pytest.mark.parametrize(
    ("path", "names"),
    [
        pytest.param(
            "src/shop/cart.py",
            {"events", "notify", "record", "shop", "tax_rate"},
            id="relative-or-of-its-package",
        ),
        pytest.param(
            "cart.py", {"events", "notify", "record"}, id="relative-only-outside-a-package"
        ),
    ],
)
def test_a_package_s_own_code_is_what_its_imports_bind_to_it(path: str, names: set[str]) -> None:
    """`parse` comes from the package or from another one, which no static reading can tell."""
    assert first_party_names(path, extract_symbols(PACKAGE_CODE)) == names


ENGINE_CODE = """
import json
from engine import ledger
from engine.gate import check
from engine.waves import run as run_waves
from toolkit.gate import parse


def answer(request):
    return check(request)
"""


def test_a_package_kept_below_another_directory_is_its_modules_own() -> None:
    """burgess keeps `kg_engine` in `scripts`, where a module's calls into the package's other
    modules read as dependency interactions. A name of the package no file shows could be what a
    directory named after an installed package imports from it."""
    files = {
        "scripts/engine/gate.py",
        "scripts/engine/ledger/__init__.py",
        "scripts/toolkit/gate.py",
    }
    symbols = extract_symbols(ENGINE_CODE)
    path = "scripts/engine/server.py"
    assert first_party_names(path, symbols, files=files) == {"check", "ledger"}
    assert first_party_names(path, symbols, files={*files, "scripts/__init__.py"}) == set()
    assert first_party_names(path, symbols) == set()


@pytest.mark.parametrize(
    ("name", "internal"),
    [
        pytest.param("events.publish", True, id="a-module-of-its-package"),
        pytest.param("notify", True, id="a-name-of-its-package"),
        pytest.param("shop.money.total", True, id="its-package-by-its-name"),
        pytest.param("tax_rate", True, id="renamed"),
        pytest.param("requests.get", False, id="another-package"),
        pytest.param("price", False, id="another-package-s-name"),
        pytest.param("parse", False, id="either-package"),
    ],
)
def test_a_call_into_its_own_package_is_internal(name: str, internal: bool) -> None:
    """black's `is_yield(node)` and `last_leaf(node)`, imported from `black.nodes`, are black's own
    logic: changed calls to them read as dependency interactions in black#5646 and black#5647."""
    first_party = first_party_names("src/shop/cart.py", extract_symbols(PACKAGE_CODE))
    assert is_internal_call(name, frozenset(), first_party) is internal


MODULE = "import sys\nimport warnings\n\nimport requests\n\n\ndef _clean(text):\n    return text.strip()\n\n\n"
# The methods the cases call: a call reaches its own module only through what one of its classes
# defines.
WORKER = (
    "class Worker:\n"
    "    def _old(self, x):\n        return x\n\n"
    "    def _new(self, x):\n        return x\n\n"
    "    def run(self, x):\n"
)


@pytest.mark.parametrize(
    ("old_body", "new_body", "expected"),
    [
        pytest.param(
            "    return self._old(x)\n",
            "    return self._new(x)\n",
            "output_contract_change",
            id="own-method",
        ),
        pytest.param(
            "    self._old(x)\n    return x\n",
            "    self._new(x)\n    return x\n",
            "unknown_semantic_change",
            id="own-method-whose-result-goes-nowhere",
        ),
        pytest.param(
            "    return x.strip()\n",
            "    return _clean(x)\n",
            "dependency_interaction_change",
            id="a-string-method-is-still-a-call-on-an-object",
        ),
        pytest.param(
            "    return _clean(x)\n",
            "    return _clean(x, 10)\n",
            "output_contract_change",
            id="module-function",
        ),
        pytest.param(
            "    return len(x)\n", "    return sum(x)\n", "output_contract_change", id="builtin"
        ),
        pytest.param(
            "    return self.client.fetch(x)\n",
            "    return self.client.fetch(x, strict=True)\n",
            "dependency_interaction_change",
            id="what-self-holds",
        ),
        pytest.param(
            "    return self.callback(x)\n",
            "    return self.callback(x, strict=True)\n",
            "dependency_interaction_change",
            id="an-attribute-holding-a-callable",
        ),
        pytest.param(
            "    return self._old(x)\n",
            "    return self._new(requests.get(x))\n",
            "dependency_interaction_change",
            id="an-external-call-among-them",
        ),
        pytest.param(
            "    return x\n",
            "    warnings.warn('deprecated', DeprecationWarning)\n    return x\n",
            "side_effect_change",
            id="a-warning",
        ),
        pytest.param(
            "    return x\n",
            "    print(x, file=sys.stderr)\n    return x\n",
            "side_effect_change",
            id="a-printed-line",
        ),
        pytest.param(
            "    self.save()\n    return self._old(x)\n",
            "    self.save()\n    return self._new(x)\n",
            "output_contract_change",
            id="an-unchanged-side-effect-beside-the-change",
        ),
    ],
)
def test_the_call_rule_tells_the_module_s_own_code_from_a_dependency(
    repo_factory, old_body: str, new_body: str, expected: str
) -> None:
    """Every call no keyword explained was a dependency interaction, `self.get_help_spec()` too.

    Its obligations ask how the code handles a dependency's failures and unexpected responses,
    which a method of its own instance does not have.
    """
    old = f"{MODULE}{WORKER}{textwrap.indent(old_body, '    ')}"
    new = f"{MODULE}{WORKER}{textwrap.indent(new_body, '    ')}"
    calls = [
        item["category"]
        for item in _findings(repo_factory, old, new)
        for evidence in item["evidence"]
        if evidence["kind"] == "call_change"
    ]
    assert calls == [expected]


def test_an_internal_call_joins_its_condition_without_a_second_assumption(
    repo_factory,
) -> None:
    """Each distinct assumption costs a finding confidence, and a third one took six findings of
    a truncated range on adaptive-policy-compilation below the reporting threshold."""
    old = f"{WORKER}        if x is None:\n            return self._old(x)\n"
    new = f"{WORKER}        if x is not None:\n            return self._new(x)\n"
    # Both feed what `run` returns, so both are the output contract's (`SDW-RULE-OUTPUT-FLOW`).
    [finding] = [
        item
        for item in _findings(repo_factory, old, new)
        if item["category"] == "output_contract_change"
    ]
    assert {"call_change", "condition_change"} <= {item["kind"] for item in finding["evidence"]}
    assert finding["assumptions"] == [
        "Which inputs reach the changed line is unavailable to static analysis."
    ]


@pytest.mark.parametrize(
    ("destination", "expected"),
    [
        pytest.param(
            "def _new(x):\n    return x\n", "output_contract_change", id="defined-where-it-moved"
        ),
        pytest.param(
            "from vendor.helpers import _new\n",
            "dependency_interaction_change",
            id="imported-there",
        ),
        pytest.param(
            "from .helpers import _new\n", "output_contract_change", id="imported-from-its-package"
        ),
    ],
)
def test_a_moved_symbol_reaches_what_either_of_its_modules_defines(
    repo_factory, destination: str, expected: str
) -> None:
    """`run` moves from `a.py` to `b.py` and calls `_new` instead of `_old`: `a.py` defines the
    old callee and `b.py` the new one, so neither module's names alone cover both."""
    helpers = "def _old(x):\n    return x\n"
    run = "def run(x):\n    value = x + 1\n    total = value * 2\n    return {}(total)\n"
    repo, base, head = repo_factory(
        {"a.py": f"{helpers}\n\n{run.format('_old')}", "b.py": destination},
        {"a.py": helpers, "b.py": f"{destination}\n\n{run.format('_new')}"},
    )
    result = analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}
    )
    calls = [
        (item["category"], evidence["path"], evidence["symbol"])
        for item in result["behavior_changes"]
        for evidence in item["evidence"]
        if evidence["kind"] == "call_change"
    ]
    assert calls == [(expected, "b.py", "run")]
