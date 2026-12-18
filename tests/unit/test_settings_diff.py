"""Configuration files a repository names: compared key by key, and classified by their keys."""

from __future__ import annotations

import json
import random
from typing import Any

import pytest

from semantic_diff_weaver.ast_diff import StructuralDelta
from semantic_diff_weaver.models import BehaviorCategory, RulesConfig
from semantic_diff_weaver.schema_diff import analyze_settings
from semantic_diff_weaver.schema_diff.deltas import (
    ABSENT,
    MAX_DOCUMENT_DELTAS,
    MAX_SHOWN_CHARS,
    MAX_SYMBOL_CHARS,
    Deltas,
)
from semantic_diff_weaver.schema_diff.load import DocumentError, load_document
from semantic_diff_weaver.schema_diff.settings import (
    MAX_KEY_DEPTH,
    MAX_KEY_NAMES,
    compare_settings,
    value_type,
)
from semantic_diff_weaver.schema_diff.withheld import MAX_READ_CHARS
from semantic_diff_weaver.semantic_candidates import classify_delta
from semantic_diff_weaver.source import SourceRevisionPair


def _changes(old: Any, new: Any) -> list[tuple[str, str, str | None, str | None]]:
    deltas, truncated = compare_settings("config/app.yaml", old, new)
    assert truncated is False
    return [(item.symbol, item.kind, item.old, item.new) for item in deltas]


def test_a_toml_document_loads_as_plain_data() -> None:
    assert load_document("settings.toml", "when = 2026-11-01\n[db]\nport = 5432\n") == {
        "when": "2026-11-01",
        "db": {"port": 5432},
    }
    for text in ("a = [", "a = 1\na = 2\n", "a = " + "[" * 50_000 + "]" * 50_000):
        with pytest.raises(DocumentError):
            load_document("settings.toml", text)


def test_values_are_compared_by_their_dotted_key_paths() -> None:
    old = {"http": {"max_retries": 3, "hosts": ["a", "b"]}, "debug": False, "legacy": "on"}
    new = {"http": {"max_retries": 5, "hosts": ["a", "b"]}, "debug": True, "cache": {"ttl": 30}}
    assert _changes(old, new) == [
        ("cache.ttl", "config_key_added", None, "cache.ttl: 30"),
        ("debug", "config_value_change", "debug: false", "debug: true"),
        ("http.max_retries", "config_value_change", "http.max_retries: 3", "http.max_retries: 5"),
        ("legacy", "config_key_removed", 'legacy: "on"', None),
    ]


def test_a_list_is_one_value_and_a_switch_is_not_a_count() -> None:
    assert _changes(
        {"hosts": ["a", "b"], "workers": 1}, {"hosts": ["b", "a"], "workers": True}
    ) == [
        ("hosts", "config_value_change", 'hosts: ["a", "b"]', 'hosts: ["b", "a"]'),
        ("workers", "config_value_change", "workers: 1", "workers: true"),
    ]
    deltas, _ = compare_settings("app.yaml", {"workers": 1}, {"workers": True})
    assert (deltas[0].metadata["old_type"], deltas[0].metadata["new_type"]) == ("number", "boolean")


@pytest.mark.parametrize(
    ("value", "kind"),
    [
        (True, "boolean"),
        (3, "number"),
        (0.5, "number"),
        ("x", "string"),
        ([1], "list"),
        ({"a": 1}, "mapping"),
        (None, "null"),
    ],
)
def test_a_value_is_typed_for_its_classification(value: Any, kind: str) -> None:
    assert value_type(value) == kind


def test_a_new_or_deleted_file_and_a_root_that_is_no_mapping() -> None:
    assert _changes(None, {"a": {"b": 1}}) == [("a.b", "config_key_added", None, "a.b: 1")]
    assert _changes({"a": 1}, None) == [("a", "config_key_removed", "a: 1", None)]
    assert _changes(["x"], ["y"]) == [
        ("<root>", "config_value_change", '<root>: ["x"]', '<root>: ["y"]')
    ]
    assert _changes({"a": {}}, {"a": {}}) == []


def test_keys_are_bounded_in_depth_and_deltas_in_number() -> None:
    deep_old: dict[str, Any] = {"leaf": 1}
    deep_new: dict[str, Any] = {"leaf": 2}
    for _ in range(MAX_KEY_DEPTH + 3):
        deep_old, deep_new = {"k": deep_old}, {"k": deep_new}
    ((symbol, kind, _, _),) = _changes(deep_old, deep_new)
    assert symbol.count(".") == MAX_KEY_DEPTH - 1 and kind == "config_value_change"
    many_old = {f"key{index}": index for index in range(MAX_DOCUMENT_DELTAS + 5)}
    deltas, truncated = compare_settings("app.yaml", many_old, {})
    assert len(deltas) == MAX_DOCUMENT_DELTAS and truncated is True


def test_two_nestings_of_one_path_set_one_place_where_the_last_read_wins() -> None:
    assert _changes({"a.b": {"c": 1}}, {"a": {"b.c": 1}}) == []
    assert _changes({"a.b": 1, "a": {"b": 2}}, {"a": {"b": 2}}) == []
    assert _changes({"a": {"b": 2}, "a.b": 1}, {"a": {"b": 2}}) == [
        ("a.b", "config_value_change", "a.b: 1", "a.b: 2")
    ]
    # Keys that are empty make no path until one that is not; after it, each is one more name.
    assert _changes({"": {"": {"x": 1}}, "y": {"": 1}}, {"x": 1, "y.": 1}) == []


def test_changes_come_in_the_order_of_their_dotted_paths() -> None:
    def document(value: int) -> dict[str, Any]:
        return {
            "log.file": value,
            "log": {"level": value},
            "log-level": value,
            "log0": value,
            "log.": value,
            "": {"": {"x": value}},
            ".": value,
        }

    symbols = [symbol for symbol, *_ in _changes(document(1), document(2))]
    # `log-level` sorts between `log` and `log.file`, as `-` does before `.`.
    assert symbols == [".", "log-level", "log.", "log.file", "log.level", "log0", "x"]
    assert symbols == sorted(symbols)


def test_a_path_is_written_as_far_as_what_is_read_of_one() -> None:
    key = "k" * (MAX_READ_CHARS + 100)
    ((delta,), _) = compare_settings("app.json", {key: {"a": 1}}, {key: {"a": 2}})
    assert delta.metadata["location"] == key[:MAX_READ_CHARS]
    assert delta.symbol == key[: MAX_SYMBOL_CHARS - 3] + "..."
    assert delta.old == delta.new == key[:MAX_SHOWN_CHARS]


def test_keys_past_their_budget_of_names_leave_the_file_unread() -> None:
    # Each dot of a key is one more name, and each revision's keys may hold `MAX_KEY_NAMES`.
    widest = "." * (MAX_KEY_NAMES - 1)
    assert [item.kind for item in compare_settings("app.json", {widest: 1}, {widest: 2})[0]] == [
        "config_value_change"
    ]
    with pytest.raises(DocumentError):
        compare_settings("app.json", {}, {widest + ".": 1})
    result = analyze_settings(
        [_pair("config/app.json", "{}", json.dumps({widest: 1, "a": {widest: 1}}))]
    )
    assert [item.kind for item in result.deltas] == ["config_parse_incomplete"]
    assert result.warnings == [
        "Could not parse the configuration file 'config/app.json' within its budgets."
    ]


def _flattened(value: Any, prefix: str, depth: int, leaves: dict[str, Any]) -> None:
    """Each value a document sets by its whole dotted key path, as the comparison found them before
    it set them in a tree of names."""
    if isinstance(value, dict) and value and depth < MAX_KEY_DEPTH:
        for key, item in value.items():
            _flattened(item, f"{prefix}.{key}" if prefix else key, depth + 1, leaves)
    else:
        leaves[prefix or "<root>"] = value


def _by_whole_paths(old: Any, new: Any) -> tuple[list[StructuralDelta], bool]:
    deltas = Deltas("config/app.yaml")
    before: dict[str, Any] = {}
    after: dict[str, Any] = {}
    if old is not None:
        _flattened(old, "", 0, before)
    if new is not None:
        _flattened(new, "", 0, after)
    for key in sorted(before.keys() | after.keys()):
        old_value, new_value = before.get(key, ABSENT), after.get(key, ABSENT)
        old_type, new_type = value_type(old_value), value_type(new_value)
        if old_type == new_type and old_value == new_value:
            continue
        if old_value is ABSENT:
            kind = "config_key_added"
        elif new_value is ABSENT:
            kind = "config_key_removed"
        else:
            kind = "config_value_change"
        deltas.add(
            key,
            kind,
            old_value,
            new_value,
            location=key,
            context="configuration",
            old_type=old_type,
            new_type=new_type,
        )
    return deltas.items, deltas.truncated


# Names that a dot divides, that are empty, that sort just before or after a dot, or that name the
# root, which two nestings of one path, and the order of paths, turn on.
NAMES = (
    "",
    ".",
    "..",
    "a",
    "b",
    "a.b",
    "a-b",
    "a.",
    ".a",
    "a0",
    "a/",
    "<root>",
    "a..b",
    "é",
    "b.c",
)
VALUES = (0, 1, True, None, "s", "", [], [1], {}, 1.5)


def _document(rng: random.Random, depth: int) -> Any:
    if depth >= 4 or (depth > 0 and rng.random() < 0.35):
        return rng.choice(VALUES)
    return {rng.choice(NAMES): _document(rng, depth + 1) for _ in range(rng.randint(0, 4))}


def _twins(rng: random.Random) -> dict[str, Any]:
    """Values set at paths of few names, each nested its own way: `a.b: {c: 1}` or
    `a: {b.c: 2}`, so that two nestings of one path, and which of them is read last, are common."""
    document: dict[str, Any] = {}
    for _ in range(rng.randint(1, 8)):
        names = [rng.choice(("a", "b", "")) for _ in range(rng.randint(1, 4))]
        cuts = sorted(rng.sample(range(1, len(names)), rng.randint(0, len(names) - 1)))
        keys = [
            ".".join(names[start:end])
            for start, end in zip([0, *cuts], [*cuts, len(names)], strict=True)
        ]
        mapping = document
        for key in keys[:-1]:
            if not isinstance(mapping.get(key), dict):
                mapping[key] = {}
            mapping = mapping[key]
        mapping[keys[-1]] = rng.choice(VALUES)
    return document


def _changed(rng: random.Random, value: Any) -> Any:
    if isinstance(value, dict):
        kept = {
            rng.choice(NAMES) if rng.random() < 0.1 else key: _changed(rng, item)
            for key, item in value.items()
            if rng.random() > 0.1
        }
        return kept | ({rng.choice(NAMES): rng.choice(VALUES)} if rng.random() < 0.2 else {})
    return rng.choice(VALUES) if rng.random() < 0.2 else value


def _deep(rng: random.Random) -> Any:
    value: Any = rng.choice(VALUES)
    for _ in range(rng.randint(MAX_KEY_DEPTH - 3, MAX_KEY_DEPTH + 3)):
        value = {rng.choice(NAMES): value, **({"z": 1} if rng.random() < 0.2 else {})}
    return value


def _documents(rng: random.Random, shape: int) -> tuple[Any, Any]:
    if shape == 0:
        old = _document(rng, 0)
        return old, _changed(rng, old)
    if shape == 1:
        return _document(rng, 0), _document(rng, 0)
    if shape == 2:
        old = _deep(rng)
        return old, _changed(rng, old)
    if shape == 3:
        return _twins(rng), _twins(rng)
    # Past the delta budget, which keeps the first in the order of their paths.
    old = {f"{rng.choice(NAMES)}{index}": {rng.choice(NAMES): index} for index in range(600)}
    return old, _changed(rng, old)


def test_the_tree_of_names_finds_what_whole_paths_found() -> None:
    rng = random.Random(20261218)  # noqa: S311 - draws documents, not secrets
    for case in range(250):
        # Past the delta budget only now and then: each delta costs the redaction of its text.
        old, new = _documents(rng, 4 if case % 50 == 0 else case % 4)
        for left, right in ((old, new), (new, old), (None, new), (old, None)):
            expected, expected_truncated = _by_whole_paths(left, right)
            found, truncated = compare_settings("config/app.yaml", left, right)
            assert [
                (item.symbol, item.kind, item.old, item.new, item.metadata) for item in found
            ] == [
                (item.symbol, item.kind, item.old, item.new, item.metadata) for item in expected
            ], (left, right)
            assert truncated is expected_truncated


def _pair(path: str, old: str | None, new: str | None) -> SourceRevisionPair:
    return SourceRevisionPair(
        path=path,
        old_path=path if old is not None else None,
        new_path=path if new is not None else None,
        old_text=old,
        new_text=new,
        hunks=(),
        has_old_side=old is not None,
    )


def test_each_named_file_is_compared_and_one_that_does_not_parse_is_a_finding() -> None:
    result = analyze_settings(
        [
            _pair("config/app.yaml", "a: 1\n", "a: 2\n"),
            _pair("settings.toml", "a = 1\n", "a = [\n"),
            _pair("config/new.json", None, '{"b": true}'),
            _pair("config/same.yaml", "a: 1\n", "a: 1  # unchanged\n"),
        ]
    )
    assert result.analyzed_paths == [
        "config/app.yaml",
        "settings.toml",
        "config/new.json",
        "config/same.yaml",
    ]
    assert [(item.path, item.symbol, item.kind) for item in result.deltas] == [
        ("config/app.yaml", "a", "config_value_change"),
        ("settings.toml", "<document>", "config_parse_incomplete"),
        ("config/new.json", "b", "config_key_added"),
    ]
    assert result.deltas[1].parser_complete is False
    assert (result.parse_incomplete, result.not_schema, result.changed_symbols) == (1, 0, 3)
    assert result.warnings == [
        "Could not parse the configuration file 'settings.toml' within its budgets."
    ]


def test_a_file_past_its_delta_budget_says_so() -> None:
    many = "".join(f"key{index}: {index}\n" for index in range(MAX_DOCUMENT_DELTAS + 1))
    result = analyze_settings([_pair("config/app.yaml", many, "{}\n")])
    assert result.truncated_documents == 1
    assert result.warnings == [
        "Only the first changes of the configuration file 'config/app.yaml' were compared."
    ]


@pytest.mark.parametrize(
    ("key", "kind", "types", "category", "rule"),
    [
        ("auth.admin_roles", "config_value_change", ("list", "list"), "AUTHORIZATION", "AUTH"),
        (
            "http.timeout_seconds",
            "config_value_change",
            ("number", "number"),
            "RETRY_TIMEOUT",
            "RETRY",
        ),
        ("worker.max_attempts", "config_key_added", (None, "number"), "RETRY_TIMEOUT", "RETRY"),
        ("pool.max_size", "config_value_change", ("number", "number"), "BOUNDARY", "BOUNDARY"),
        # A limit that is no number is no boundary to test below and above.
        ("pool.max_size", "config_value_change", ("string", "number"), "DEFAULT_BEHAVIOR", "VALUE"),
        (
            "upload.allowed_types",
            "config_value_change",
            ("list", "list"),
            "VALIDATION",
            "VALIDATION",
        ),
        ("debug", "config_value_change", ("boolean", "boolean"), "DEFAULT_BEHAVIOR", "FLAG"),
        ("features.checkout", "config_key_removed", ("string", None), "DEFAULT_BEHAVIOR", "FLAG"),
        (
            "billing.base_url",
            "config_value_change",
            ("string", "string"),
            "DEPENDENCY_INTERACTION",
            "DEPENDENCY",
        ),
        ("log_level", "config_value_change", ("string", "string"), "DEFAULT_BEHAVIOR", "VALUE"),
        ("log_level", "config_key_removed", ("string", None), "DEFAULT_BEHAVIOR", "VALUE"),
        ("log_level", "config_key_added", (None, "string"), "UNKNOWN", "VALUE"),
        ("<document>", "config_parse_incomplete", (None, None), "UNKNOWN", "PARSE-INCOMPLETE"),
    ],
)
def test_a_configuration_delta_is_classified_by_its_key_and_value(
    key: str,
    kind: str,
    types: tuple[str | None, str | None],
    category: str,
    rule: str,
) -> None:
    delta = StructuralDelta(
        path="config/app.yaml",
        symbol=key,
        kind=kind,
        old="a",
        new="b",
        old_lines=None,
        new_lines=None,
        hunk_id=None,
        metadata={"context": "configuration", "old_type": types[0], "new_type": types[1]},
    )
    found, summary, _, confidence, assumptions, rule_id = classify_delta(delta, RulesConfig())
    assert found is BehaviorCategory[category]
    assert rule_id == f"SDW-RULE-CONFIG-{rule}"
    assert 0.5 <= confidence <= 0.8 and assumptions
    if kind == "config_key_added" and rule != "VALUE":
        assert summary.endswith("was added.")


def test_a_key_that_was_added_is_less_certain_than_one_that_changed() -> None:
    def confidence(kind: str) -> float:
        delta = StructuralDelta(
            path="config/app.yaml",
            symbol="http.timeout",
            kind=kind,
            old=None,
            new="b",
            old_lines=None,
            new_lines=None,
            hunk_id=None,
            metadata={"context": "configuration", "old_type": None, "new_type": "number"},
        )
        return classify_delta(delta, RulesConfig())[3]

    assert confidence("config_key_added") < confidence("config_value_change")
