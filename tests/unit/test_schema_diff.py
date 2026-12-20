"""API schemas: bounded loading, what a document is, and what changed between two revisions."""

from __future__ import annotations

import json
import sys
from typing import Any

import pytest

from semantic_diff_weaver import config
from semantic_diff_weaver.ast_diff import StructuralDelta
from semantic_diff_weaver.evidence_scenarios import quote
from semantic_diff_weaver.models import BehaviorCategory, RulesConfig
from semantic_diff_weaver.schema_diff import analyze_schemas, compare, load
from semantic_diff_weaver.schema_diff.compare import (
    MAX_SCHEMA_DEPTH,
    compare_documents,
    document_kind,
)
from semantic_diff_weaver.schema_diff.deltas import (
    MAX_DOCUMENT_DELTAS,
    MAX_SHOWN_CHARS,
    MAX_SYMBOL_CHARS,
)
from semantic_diff_weaver.schema_diff.load import DocumentError, load_document
from semantic_diff_weaver.schema_diff.withheld import MAX_READ_CHARS
from semantic_diff_weaver.schema_scenarios import describe_schema_change
from semantic_diff_weaver.semantic_candidates import classify_delta
from semantic_diff_weaver.source import SourceRevisionPair


def _openapi(paths: dict[str, Any] | None = None, **root: Any) -> dict[str, Any]:
    return {
        "openapi": "3.0.3",
        "info": {"title": "Shop", "version": "1"},
        "paths": paths or {},
        **root,
    }


def _operation(**fields: Any) -> dict[str, Any]:
    return {"responses": {"200": {"description": "ok"}}, **fields}


def _kinds(old: Any, new: Any, kind: str = "openapi") -> list[tuple[str, str, str]]:
    deltas, truncated = compare_documents("api.yaml", old, new, kind)
    assert truncated is False
    return [(item.symbol, item.kind, item.metadata["location"]) for item in deltas]


def test_yaml_and_json_load_as_plain_data_with_string_keys() -> None:
    assert load_document("a.yaml", "responses:\n  200: {description: ok}\n") == {
        "responses": {"200": {"description": "ok"}}
    }
    assert load_document("a.json", '{"a": [1, true, null]}') == {"a": [1, True, None]}
    # A timestamp is compared by its text, not as an object.
    assert load_document("a.yml", "when: 2026-11-01\n") == {"when": "2026-11-01"}


@pytest.mark.parametrize(
    "text",
    [
        "a: [1, 2\n",
        "!!python/object/apply:os.system ['true']\n",
        "first: 1\n---\nsecond: 2\n",
        "a: &x [1]\n" + "".join(f"b{index}: [*x, *x]\n" for index in range(120)),
        "a: " + "[" * 70 + "]" * 70 + "\n",
        # A scalar that is not what its tag says, and a date of no calendar: PyYAML raises whatever
        # error the conversion does. A number in base 60, as `1:30:45`, can pass what a float holds.
        "a: !!bool maybe\n",
        "a: !!int ''\n",
        "a: !!timestamp noon\n",
        "a: 2026-13-01\n",
        "a: 1" + ":1" * 200 + ".5\n",
    ],
    ids=[
        "syntax",
        "python-tag",
        "two-documents",
        "aliases",
        "depth",
        "bool-tag",
        "int-tag",
        "timestamp-tag",
        "date",
        "base-60-float",
    ],
)
def test_a_document_that_does_not_read_within_its_budgets_is_an_error(text: str) -> None:
    with pytest.raises(DocumentError):
        load_document("a.yaml", text)


@pytest.mark.parametrize(
    ("text", "nodes", "depth"),
    [
        # The root, its two keys, a list of three nodes, and another that holds it twice.
        ("a: &a [1, 2]\nb: [*a, *a]\n", 13, 4),
        # An alias of a node that holds aliases stands for what they do.
        ("a: &a [1]\nb: &b [*a, *a]\nc: [*b]\n", 17, 5),
        ("a: &a {k: 1}\nb: {<<: [*a, *a]}\n", 15, 5),
        ("a: &a 1\nb: !!pairs [k: *a]\n", 8, 4),
        ("&a k: [*a, *a]\n", 5, 3),
    ],
    ids=["list", "nested", "merged", "pairs", "key"],
)
def test_an_alias_counts_as_all_the_nodes_it_stands_for(
    monkeypatch, text: str, nodes: int, depth: int
) -> None:
    """PyYAML up to 6.0.3 walks them again itself, at each alias that a merge key names."""
    loader = load._DocumentLoader
    monkeypatch.setattr(loader, "max_nodes", nodes)
    monkeypatch.setattr(loader, "max_depth", depth)
    load_document("a.yaml", text)
    monkeypatch.setattr(loader, "max_nodes", nodes - 1)
    with pytest.raises(DocumentError, match="event limit"):
        load_document("a.yaml", text)
    monkeypatch.setattr(loader, "max_nodes", nodes)
    monkeypatch.setattr(loader, "max_depth", depth - 1)
    with pytest.raises(DocumentError, match="depth limit"):
        load_document("a.yaml", text)


@pytest.mark.parametrize(
    ("text", "repeated"),
    [
        # Two aliases of five characters each.
        ("a: &a [ab, cde]\nb: [*a, *a]\n", 10),
        # An alias of a node that holds aliases repeats what they do.
        ("a: &a [abc]\nb: &b [*a, *a]\nc: [*b]\n", 12),
        ("a: &a {key: 1}\nb: {<<: [*a, *a]}\n", 8),
        ("&a key: [*a, *a]\n", 6),
        ('a: &a "\\U0001F680 x"\nb: *a\n', 3),
        ("a: [abc, def]\n", 0),
    ],
    ids=["list", "nested", "merged", "key", "escape", "no-alias"],
)
def test_an_alias_repeats_all_the_text_it_stands_for(monkeypatch, text: str, repeated: int) -> None:
    """Two revisions that each set one string of 900,000 characters at 160,000 places took three
    seconds to compare, and a minute and a half below 30 levels of `items`."""
    monkeypatch.setattr(config, "MAX_YAML_REPEATED_CHARS", repeated)
    load_document("a.yaml", text)
    if repeated:
        monkeypatch.setattr(config, "MAX_YAML_REPEATED_CHARS", repeated - 1)
        with pytest.raises(DocumentError, match="repeated text"):
            load_document("a.yaml", text)


@pytest.mark.parametrize("loader", [load._DocumentLoader, config.BoundedSafeLoader])
@pytest.mark.parametrize(
    "mapping", ["{{{}}}", "!!set {{{}}}", "{{<<: {{{}}}}}"], ids=["mapping", "set", "merged"]
)
def test_a_key_that_is_a_number_or_a_date_is_its_text(mapping: str, loader) -> None:
    """Python looks for a number in a mapping where its value alone says, so keys chosen to meet
    took time that grows with the square of their number: 30,000 integers of one hash, in 865 KB,
    took 4.5 seconds to read, and 87,380 of eight digits and different hashes, in 640 KB, took 7,
    where as many others take 2. Where it looks for a string changes with each process."""
    texts = {
        "2305843009213693951": "2305843009213693951",
        "-0x1fffffffffffffff": "-2305843009213693951",
        "+1_000": "1000",
        "0b101": "5",
        "017": "15",
        "1:30": "90",
        "1.0": "1.0",
        "6.0221e+23": "6.0221e+23",
        ".inf": "inf",
        "2026-11-01": "2026-11-01",
        "2026-11-01T10:00:00Z": "2026-11-01 10:00:00+00:00",
        "!!int '7'": "7",
    }
    keys = ", ".join(f"? {written} : 1" for written in texts)
    read = loader(f"a: {mapping.format(keys)}\n").get_single_data()["a"]
    assert list(read) == list(texts.values())


def test_a_key_is_its_text_and_a_value_stays_a_number() -> None:
    """The text of a key is the one that every key of a document is given, so an integer written
    twice is one key still, in its first place."""
    read = load_document("a.yaml", "{&a 16: 1, b: *a, 0x10: 2, c: [16, 1.0], '16': 3, *a : 4}\n")
    assert list(read.items()) == [("16", 4), ("b", 16), ("c", [16, 1.0])]
    assert load_document("a.yaml", "16\n") == 16
    # Python compares these as one, so the last one's value was the first one's.
    read = load_document("a.yaml", "{1: a, 1.0: b, true: c}\n")
    assert read == {"1": "a", "1.0": "b", "True": "c"}


@pytest.mark.parametrize(
    "key",
    ["0x" + "f" * 4_000, "1" + ":1" * 200 + ".5", "!!int x", "!!float x", "2026-13-01"],
    ids=["digits", "base-60-float", "int-tag", "float-tag", "date"],
)
def test_a_key_that_does_not_read_leaves_the_document_unread(key: str) -> None:
    with pytest.raises(DocumentError, match="reads within its budgets"):
        load_document("a.yaml", f"? {key}\n: 1\n")


@pytest.mark.parametrize(
    "text",
    ["&a [*a]\n", "a: &a {b: [*a]}\n", "a: &a {<<: *a}\n", "a: &a !!pairs [k: *a]\n"],
    ids=["list", "mapping", "merged", "pairs"],
)
def test_a_yaml_node_within_itself_has_no_end_to_read(text: str) -> None:
    with pytest.raises(DocumentError, match="within itself"):
        load_document("a.yaml", text)


def test_a_tagged_yaml_collection_reads_as_a_list() -> None:
    """PyYAML makes tuples and a Python set of them, whose text was compared instead: a set's in an
    order that changes with each process."""
    written = "a: !!omap [x: 1, y: 2]\nb: !!pairs [x: 1, x: 2]\nc: !!set {y, x, 2026-11-01}\n"
    assert load_document("a.yaml", written) == {
        "a": [{"x": 1}, {"y": 2}],
        "b": [{"x": 1}, {"x": 2}],
        "c": ["y", "x", "2026-11-01"],
    }


@pytest.mark.parametrize("path", ["a.json", "a.yaml"])
def test_a_surrogate_pair_is_its_character_and_a_half_alone_its_escape(path: str) -> None:
    """JSON's decoder joins a pair and PyYAML does not. Both read a half alone, which UTF-8 does
    not write."""
    high, low, rocket = chr(0xD83D), chr(0xDE80), chr(0x1F680)
    shown_high, shown_low = chr(92) + "ud83d", chr(92) + "ude80"
    strings = {
        rocket: rocket,
        f"a {high}": f"a {shown_high}",
        f"{low} b": f"{shown_low} b",
        f"{low}{high}": f"{shown_low}{shown_high}",
        f"{high}{rocket}{low}": f"{shown_high}{rocket}{shown_low}",
        f"{chr(0xE9)} {shown_high}": f"{chr(0xE9)} {shown_high}",
        chr(0xFEFF) + high: chr(0xFEFF) + shown_high,
    }
    # `json.dumps` writes each half as its escape, and so each pair as two.
    read = load_document(path, json.dumps({text: [text] for text in strings}))
    assert read == {shown: [shown] for shown in strings.values()}


def test_the_long_escape_of_half_a_surrogate_pair_is_found() -> None:
    long, short = (chr(92) + escape for escape in ("U0000DE80", "ude80"))
    assert load_document("a.yaml", f'a: "{long}"\n') == {"a": short}


def test_a_json_document_is_bounded_in_depth_and_nodes() -> None:
    with pytest.raises(DocumentError, match="depth"):
        load_document("a.json", "[" * 80 + "]" * 80)
    with pytest.raises(DocumentError, match="node"):
        load_document("a.json", json.dumps(list(range(200_001))))


@pytest.mark.parametrize(
    ("path", "text"),
    [
        ("a.yaml", "a: {:#x}\n"),
        ("a.yaml", "a: -{:#x}\n"),
        ("a.yaml", "a: 0{:o}\n"),
        ("a.yaml", "a: {:#b}\n"),
        ("a.toml", "a = {:#x}\n"),
        ("a.toml", "a = {:#o}\n"),
        ("a.toml", "a = {:#b}\n"),
    ],
    ids=[
        "yaml-hex",
        "yaml-negative",
        "yaml-octal",
        "yaml-binary",
        "toml-hex",
        "toml-octal",
        "toml-binary",
    ],
)
def test_an_integer_is_read_as_far_as_python_writes_one(path: str, text: str) -> None:
    """Python writes none of more than 4,300 decimal digits, and reads any in these notations."""
    longest = 10**4_300 - 1
    read = load_document(path, text.format(longest))["a"]
    assert abs(read) == longest and len(str(abs(read))) == 4_300
    with pytest.raises(DocumentError, match="integer digit limit"):
        load_document(path, text.format(longest + 1))


@pytest.mark.parametrize(("limit", "digits"), [(640, 640), (0, 4_300)], ids=["fewer", "none"])
def test_an_integer_is_read_as_far_as_this_process_writes_one(limit: int, digits: int) -> None:
    """`PYTHONINTMAXSTRDIGITS` sets another limit than Python's own, or none, which leaves the
    document's."""
    before = sys.get_int_max_str_digits()
    sys.set_int_max_str_digits(limit)
    try:
        longest = 10**digits - 1
        assert load_document("a.yaml", f"a: {longest:#x}\n") == {"a": longest}
        with pytest.raises(DocumentError, match="integer digit limit"):
            load_document("a.yaml", f"a: {longest + 1:#x}\n")
    finally:
        sys.set_int_max_str_digits(before)


def test_a_yaml_integer_is_refused_by_its_length_before_it_is_read() -> None:
    """One in base 60, as `1:30:45`, is read in time that grows with the square of its length."""
    with pytest.raises(DocumentError, match="integer length limit"):
        load_document("a.yaml", "a: 1" + ":1" * 10_000 + "\n")


@pytest.mark.parametrize(
    ("root", "kind"),
    [
        (_openapi(), "openapi"),
        ({"openapi": 3.1, "components": {}}, "openapi"),
        ({"swagger": "2.0", "paths": {}}, "swagger"),
        ({"$schema": "https://json-schema.org/draft/2020-12/schema"}, "json_schema"),
        ({"$schema": "http://json-schema.org/draft-07/schema#"}, "json_schema"),
        ({"$schema": "https://spec.openapis.org/oas/3.1/dialect/base"}, "json_schema"),
        # A configuration file names the schema that validates it, and is no schema itself.
        ({"$schema": "https://json.schemastore.org/tsconfig", "compilerOptions": {}}, None),
        ({"$schema": "https://docs.renovatebot.com/renovate-schema.json"}, None),
        ({"openapi": True}, None),
        ({"openapi": "3.0.0"}, None),
        ({"name": "shop", "version": "1.0.0"}, None),
        (["openapi"], None),
        (None, None),
    ],
)
def test_a_document_is_an_api_schema_only_as_its_root_says(root: Any, kind: str | None) -> None:
    assert document_kind(root) == kind


def test_operations_are_compared_by_method_and_route() -> None:
    old = _openapi({"/orders/{id}": {"get": _operation(), "delete": _operation()}})
    new = _openapi({"/orders/{id}": {"get": _operation()}, "/carts": {"post": _operation()}})
    assert _kinds(old, new) == [
        ("DELETE /orders/{id}", "api_operation_removed", "operation"),
        ("POST /carts", "api_operation_added", "operation"),
    ]


def test_parameters_are_compared_by_where_and_what_they_are() -> None:
    limit = {"name": "limit", "in": "query", "schema": {"type": "integer", "maximum": 50}}
    old = _openapi(
        {
            "/orders": {
                "parameters": [{"name": "tenant", "in": "header", "required": True}],
                "get": _operation(parameters=[limit, {"name": "sort", "in": "query"}]),
            }
        }
    )
    new = _openapi(
        {
            "/orders": {
                "parameters": [{"name": "tenant", "in": "header", "required": False}],
                "get": _operation(
                    parameters=[
                        {**limit, "schema": {"type": "integer", "maximum": 100}},
                        {"name": "page", "in": "query", "required": True},
                    ]
                ),
            }
        }
    )
    deltas, _ = compare_documents("api.yaml", old, new, "openapi")
    assert [(item.kind, item.metadata["location"]) for item in deltas] == [
        ("api_parameter_removed", "parameter query sort"),
        ("api_parameter_added", "parameter query page"),
        ("api_parameter_required_change", "parameter header tenant required"),
        ("schema_bound_change", "parameter query limit maximum"),
    ]
    assert deltas[1].metadata["required"] is True
    assert {item.symbol for item in deltas} == {"GET /orders"}
    assert {item.metadata["context"] for item in deltas} == {"request"}


def test_a_parameter_is_keyed_by_where_it_goes_and_its_name_as_the_document_holds_them() -> None:
    """The key holds the strings the document holds, and anything else as `f"{value}"` writes it,
    as far as a place is read: aliases can fill a list with far more text than a document holds,
    as one that repeats 1,000 times a string of 100,000 characters. It is a pair, so a parameter
    whose `in` holds a blank is not one whose name does, though their texts read alike."""
    aliased = ["s" * 100_000] * 1_000
    parameters = [
        {"name": "id"},
        {"in": "query", "name": 7},
        {"in": "query", "name": [1, "a"]},
        {"in": "query", "name": aliased},
        {"$ref": {"k": True}},
        {"in": "query a", "name": "b", "required": True},
        {"in": "query", "name": "a b"},
    ]
    old = _openapi({"/orders": {"get": _operation(parameters=parameters)}})
    new = _openapi({"/orders": {"get": _operation(parameters=parameters[-1:])}})
    deltas, _ = compare_documents("api.yaml", old, new, "openapi")
    assert [item.metadata["location"] for item in deltas] == [
        "parameter $ref {'k': True}",
        "parameter None id",
        "parameter query 7",
        f"parameter query ['{'s' * (MAX_READ_CHARS - 8)}",
        "parameter query [1, 'a']",
        "parameter query a b",
    ]
    assert {item.kind for item in deltas} == {"api_parameter_removed"}
    assert deltas[-1].metadata["required"] is True


def test_a_parameter_that_is_no_string_is_written_without_writing_a_string_of_it_whole() -> None:
    """Aliases can give every operation a parameter whose `in` is a list that holds one long
    string. Written whole for each, one of 900,000 characters took the comparison a minute."""

    class Whole(str):
        def __repr__(self) -> str:
            raise AssertionError("A string in a parameter's `in` was written whole.")

    long = Whole("s" * 100_000)
    for where, opening in (([long], "['"), ({long: 1}, "{'"), ({"k": [1, long]}, "{'k': [1, '")):
        old = _openapi({"/orders": {"get": _operation(parameters=[{"in": where, "name": "id"}])}})
        new = _openapi({"/orders": {"get": _operation()}})
        (removed,) = compare_documents("api.yaml", old, new, "openapi")[0]
        written = f"{opening}{'s' * (MAX_READ_CHARS - len(opening))}"
        assert removed.metadata["location"] == f"parameter {written}"


def test_a_swagger_parameter_holds_its_schema_inline() -> None:
    old = {
        "swagger": "2.0",
        "paths": {
            "/orders": {
                "get": _operation(
                    parameters=[
                        {
                            "name": "limit",
                            "in": "query",
                            "type": "integer",
                            "maximum": 50,
                            "description": "a",
                        }
                    ]
                )
            }
        },
    }
    new = {
        "swagger": "2.0",
        "paths": {
            "/orders": {
                "get": _operation(
                    parameters=[
                        {
                            "name": "limit",
                            "in": "query",
                            "type": "integer",
                            "maximum": 100,
                            "description": "b",
                        }
                    ]
                )
            }
        },
    }
    assert _kinds(old, new, "swagger") == [
        ("GET /orders", "schema_bound_change", "parameter query limit maximum")
    ]


def test_request_bodies_responses_and_media_types_are_compared() -> None:
    body = {"required": True, "content": {"application/json": {"schema": {"type": "object"}}}}
    old = _openapi(
        {
            "/orders": {
                "post": {
                    "requestBody": body,
                    "responses": {
                        "201": {
                            "description": "made",
                            "content": {"application/json": {"schema": {"type": "object"}}},
                        },
                        "409": {"description": "taken"},
                    },
                }
            }
        }
    )
    new = _openapi(
        {
            "/orders": {
                "post": {
                    "requestBody": {**body, "required": False, "content": {"application/xml": {}}},
                    "responses": {
                        "201": {
                            "description": "made",
                            "content": {"application/json": {"schema": {"type": "array"}}},
                        },
                        "422": {"description": "invalid"},
                    },
                }
            }
        }
    )
    assert _kinds(old, new) == [
        ("POST /orders", "api_request_body_required_change", "request body required"),
        ("POST /orders", "api_media_type_removed", "request body application/json"),
        ("POST /orders", "api_media_type_added", "request body application/xml"),
        ("POST /orders", "api_response_removed", "response 409"),
        ("POST /orders", "api_response_added", "response 422"),
        ("POST /orders", "schema_type_change", "response 201 application/json type"),
    ]


def test_a_request_body_that_appears_or_a_swagger_response_schema_is_compared() -> None:
    old = {
        "swagger": "2.0",
        "paths": {"/a": {"put": {"responses": {"200": {"description": "ok"}}}}},
    }
    new = {
        "swagger": "2.0",
        "paths": {
            "/a": {
                "put": {
                    "requestBody": {"content": {}},
                    "responses": {
                        "200": {
                            "description": "ok",
                            "schema": {"type": "string"},
                            "headers": {"X-Id": {}},
                        }
                    },
                }
            }
        },
    }
    assert _kinds(old, new, "swagger") == [
        ("PUT /a", "api_request_body_change", "request body"),
        ("PUT /a", "schema_added", "response 200"),
        ("PUT /a", "schema_keyword_change", "response 200 headers"),
    ]


def test_security_and_servers_are_compared_where_they_apply() -> None:
    old = _openapi(
        {"/orders": {"get": _operation()}},
        security=[{"oauth": []}],
        servers=[{"url": "/v1"}],
        components={"securitySchemes": {"oauth": {"type": "oauth2"}}},
    )
    new = _openapi(
        {"/orders": {"get": _operation(security=[])}},
        security=[{"apiKey": []}],
        servers=[{"url": "/v2"}],
        components={"securitySchemes": {"apiKey": {"type": "apiKey"}}},
    )
    assert _kinds(old, new) == [
        ("GET /orders", "api_security_change", "security"),
        ("<security>", "api_security_change", "global security"),
        ("<security>", "api_security_change", "security scheme apiKey"),
        ("<security>", "api_security_change", "security scheme oauth"),
        ("<servers>", "api_server_change", "servers"),
    ]


def test_schema_keywords_are_compared_one_by_one_through_nested_properties() -> None:
    order = {
        "type": "object",
        "required": ["id"],
        "properties": {
            "id": {"type": "string", "pattern": "^o-"},
            "status": {"type": "string", "enum": ["open", "closed"], "default": "open"},
            "lines": {
                "type": "array",
                "items": {"type": "object", "properties": {"sku": {"maxLength": 8}}},
            },
            "note": {"type": "string"},
            "tags": {"type": "object", "additionalProperties": {"type": "string"}},
        },
    }
    changed = json.loads(json.dumps(order))
    changed["required"] = ["id", "status"]
    changed["properties"]["id"]["pattern"] = "^ord-"
    changed["properties"]["status"]["enum"] = ["open", "closed", "void"]
    changed["properties"]["status"]["default"] = "closed"
    changed["properties"]["lines"]["items"]["properties"]["sku"]["maxLength"] = 12
    del changed["properties"]["note"]
    changed["properties"]["total"] = {"type": "number"}
    changed["properties"]["tags"]["additionalProperties"] = {"type": "integer"}
    old = _openapi(components={"schemas": {"Order": order}})
    new = _openapi(components={"schemas": {"Order": changed}})
    deltas, _ = compare_documents("api.yaml", old, new, "openapi")
    assert [(item.kind, item.metadata["location"]) for item in deltas] == [
        ("schema_required_change", "required"),
        ("schema_property_removed", "note"),
        ("schema_property_added", "total"),
        ("schema_pattern_change", "id pattern"),
        ("schema_bound_change", "lines[].sku maxLength"),
        ("schema_enum_change", "status enum"),
        ("schema_default_change", "status default"),
        ("schema_type_change", "tags.* type"),
    ]
    assert deltas[0].metadata["became_required"] == ["status"]
    assert deltas[0].metadata["became_optional"] == []
    assert {item.symbol for item in deltas} == {"Order"}
    assert {item.metadata["context"] for item in deltas} == {"component"}


def test_words_for_people_and_extensions_change_nothing() -> None:
    old = _openapi(
        {
            "/orders": {
                "get": _operation(summary="List", description="All", tags=["a"], operationId="x")
            }
        },
        components={
            "schemas": {
                "Order": {"type": "object", "title": "An order", "example": {}, "x-db": "t"}
            }
        },
    )
    new = _openapi(
        {
            "/orders": {
                "get": _operation(summary="Show", description="Every", tags=["b"], operationId="y")
            }
        },
        components={
            "schemas": {
                "Order": {"type": "object", "title": "One order", "example": {"a": 1}, "x-db": "u"}
            }
        },
    )
    assert _kinds(old, new) == []


def test_refs_unknown_keywords_and_whole_schemas_are_compared_as_text() -> None:
    old = _openapi(
        components={
            "schemas": {
                "Order": {"$ref": "#/components/schemas/V1", "nullable": False},
                "Gone": {"type": "string"},
                "Flag": True,
            }
        }
    )
    new = _openapi(
        components={
            "schemas": {
                "Order": {"$ref": "#/components/schemas/V2", "nullable": True},
                "Fresh": {"type": "string"},
                "Flag": False,
            }
        }
    )
    assert _kinds(old, new) == [
        ("Flag", "schema_keyword_change", "schema"),
        ("Fresh", "schema_added", "schema"),
        ("Gone", "schema_removed", "schema"),
        ("Order", "schema_ref_change", "$ref"),
        ("Order", "schema_keyword_change", "nullable"),
    ]


def test_parts_of_a_document_that_are_not_what_they_should_be_are_compared_as_values() -> None:
    old = _openapi(
        {
            "/orders": {
                "get": _operation(
                    parameters=["junk", {"name": "a", "in": "query"}],
                    responses={
                        "200": {"description": "ok"},
                        "404": {"$ref": "#/components/responses/Missing"},
                    },
                )
            },
            "/stale": None,
        },
        components={"schemas": {"Tags": {"additionalProperties": False}}},
    )
    new = _openapi(
        {
            "/orders": {
                "get": _operation(
                    parameters=[{"name": "a", "in": "query"}, 7],
                    responses={
                        "200": "ok",
                        "404": {"$ref": "#/components/responses/Gone"},
                    },
                )
            },
            "/stale": "gone",
        },
        components={"schemas": {"Tags": {"additionalProperties": {"type": "string"}}}},
    )
    assert _kinds(old, new) == [
        ("GET /orders", "schema_keyword_change", "response 200"),
        ("GET /orders", "schema_ref_change", "response 404 $ref"),
        ("Tags", "schema_keyword_change", "additionalProperties"),
    ]


def test_a_json_schema_is_compared_by_its_root_and_definitions() -> None:
    old = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "properties": {"age": {"minimum": 0}},
        "$defs": {"Name": {"type": "string", "maxLength": 20}},
    }
    new = {
        **old,
        "properties": {"age": {"minimum": 18}},
        "$defs": {"Name": {"type": "string", "maxLength": 40}},
    }
    deltas, _ = compare_documents("schema.json", old, new, "json_schema")
    assert [(item.symbol, item.kind, item.metadata["location"]) for item in deltas] == [
        ("<root>", "schema_bound_change", "age minimum"),
        ("Name", "schema_bound_change", "maxLength"),
    ]
    assert {item.metadata["context"] for item in deltas} == {"schema"}


def test_a_new_json_schema_is_its_root_and_definitions_added() -> None:
    new = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "$defs": {"Name": {"type": "string"}},
    }
    assert _kinds(None, new, "json_schema") == [
        ("<root>", "schema_added", "schema"),
        ("Name", "schema_added", "schema"),
    ]


def test_a_new_document_is_everything_added() -> None:
    new = _openapi(
        {"/orders": {"get": _operation()}}, components={"schemas": {"Order": {"type": "object"}}}
    )
    assert _kinds(None, new) == [
        ("GET /orders", "api_operation_added", "operation"),
        ("Order", "schema_added", "schema"),
    ]


def test_deltas_are_bounded_per_document_and_by_schema_depth() -> None:
    old = _openapi(
        {f"/r{index}": {"get": _operation()} for index in range(MAX_DOCUMENT_DELTAS + 5)}
    )
    deltas, truncated = compare_documents("api.yaml", old, _openapi(), "openapi")
    assert len(deltas) == MAX_DOCUMENT_DELTAS and truncated is True
    deep_old: dict[str, Any] = {"type": "string"}
    deep_new: dict[str, Any] = {"type": "integer"}
    for _ in range(MAX_SCHEMA_DEPTH + 3):
        deep_old = {"properties": {"a": deep_old}}
        deep_new = {"properties": {"a": deep_new}}
    found = _kinds(
        _openapi(components={"schemas": {"D": deep_old}}),
        _openapi(components={"schemas": {"D": deep_new}}),
    )
    assert [kind for _, kind, _ in found] == ["schema_keyword_change"]


def test_what_a_delta_shows_and_names_is_bounded() -> None:
    route = "/" + "a" * (MAX_SYMBOL_CHARS * 2)
    secret = "ghp_" + "A" * 40
    old = _openapi(
        {route: {"get": _operation()}},
        components={"schemas": {"Big": {"default": [secret, *(["x" * 50] * 2000)]}}},
    )
    new = _openapi(components={"schemas": {"Big": {"default": []}}})
    deltas, _ = compare_documents("api.yaml", old, new, "openapi")
    removed, changed = deltas
    assert len(removed.symbol) == MAX_SYMBOL_CHARS and removed.symbol.endswith("...")
    assert removed.symbol.startswith("GET /aaa")
    assert changed.old is not None and len(changed.old) <= MAX_SHOWN_CHARS
    assert secret not in changed.old and "[REDACTED]" in changed.old


# Names past what is read of a place: one long, one that opens with more blanks than that, as a
# place that ends with a keyword strips, and one that opens with fewer.
LONG, BLANK_LED, HALF_BLANK = "k" * 3_000, " " * 2_000 + "password", " " * 300 + "n" * 3_000


def _hostile_json_schemas() -> tuple[dict[str, Any], dict[str, Any]]:
    def side(new: bool) -> dict[str, Any]:
        kind = "integer" if new else "string"
        parent = {"a": {"type": kind}, ("added" if new else "gone"): {"type": "string"}}
        return {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            # An unknown keyword where nothing comes before it in the place, which it then opens.
            " " * 2_000 + "password": "hunter2-new" if new else "hunter2-old",
            "properties": {
                LONG: {"properties": {**parent, "deep": {"properties": {LONG: {"type": kind}}}}},
                BLANK_LED: {
                    "type": "string",
                    "default": "hunter2-new" if new else "hunter2-old",
                    "properties": {"x": {"type": kind}},
                },
                HALF_BLANK: {"type": kind},
                "short": {"z" * 3_000: 2 if new else 1},
                **({LONG + "2": {"type": "string"}} if new else {}),
            },
            "definitions": {"D": {"items": {"properties": {LONG: {"type": kind}}}}},
        }

    return side(False), side(True)


def _hostile_openapi() -> tuple[dict[str, Any], dict[str, Any]]:
    def side(new: bool) -> dict[str, Any]:
        kind = "integer" if new else "string"
        parameters = [{"in": "query", "name": LONG, "schema": {"type": kind}}]
        parameters.append({"in": "query", "name": LONG + ("new" if new else "old")})
        body = {"content": {LONG + "/json": {"schema": {"properties": {LONG: {"type": kind}}}}}}
        body["content"][LONG + ("/new" if new else "/old")] = {}
        responses: dict[str, Any] = {
            LONG: {"description": "ok", "content": {"a/b": {"schema": {"type": kind}}}},
            LONG + "x": "new" if new else "old",
            LONG + ("n" if new else "o"): {"description": "gone"},
        }
        operation = {"parameters": parameters, "requestBody": body, "responses": responses}
        return _openapi(
            {"/orders": {"post": operation}},
            components={
                "securitySchemes": {LONG: {"type": "apiKey", "name": kind}},
                "schemas": {"Order": {"properties": {LONG: {"properties": {"x": {"type": kind}}}}}},
            },
        )

    return side(False), side(True)


def _read(delta: StructuralDelta) -> tuple[Any, ...]:
    """What the evidence and a scenario read of a delta: its texts and metadata, and its place,
    path, and keyword as a quote shows them."""
    placed = {"location", "pointer", "keyword"}
    metadata = {key: value for key, value in delta.metadata.items() if key not in placed}
    read = (delta.symbol, delta.kind, delta.old, delta.new, metadata)
    change = describe_schema_change(delta)
    assert change is not None
    named = (change.place, change.within, change.pointer, change.keyword)
    return (*read, change.old, change.new, *(quote(text) for text in named))


@pytest.mark.parametrize(
    ("kind", "sides"),
    [("json_schema", _hostile_json_schemas()), ("openapi", _hostile_openapi())],
    ids=["json-schema", "openapi"],
)
def test_a_place_is_written_as_far_as_what_is_read_of_one(
    monkeypatch: pytest.MonkeyPatch, kind: str, sides: tuple[Any, Any]
) -> None:
    """A long name was written whole into the place of each delta below it, and into the path down
    to each property, so the memory they took grew with the name's length times the changes.
    Written as far as a place is read, the names give each delta the same texts and withheld
    values, and each scenario the same quoted place, field, and keyword, as with no bound."""

    def longest(deltas: list[StructuralDelta]) -> int:
        placed = ("location", "pointer", "keyword")
        return max(len(delta.metadata.get(key, "")) for delta in deltas for key in placed)

    for old, new in (sides, sides[::-1]):
        cut, _ = compare_documents("api.json", old, new, kind)
        with monkeypatch.context() as unbounded:
            unbounded.setattr(compare, "MAX_READ_CHARS", 10**9)
            whole, _ = compare_documents("api.json", old, new, kind)
        assert [_read(delta) for delta in cut] == [_read(delta) for delta in whole]
        # At most two long names a place, each as far as a place is read, and the words between.
        assert longest(cut) <= 3 * MAX_READ_CHARS < 2 * len(LONG) <= longest(whole)
        assert not any(
            "hunter2" in (text or "") for delta in cut for text in (delta.old, delta.new)
        )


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


def test_only_documents_one_revision_calls_a_schema_are_compared() -> None:
    schema = "openapi: 3.0.0\npaths:\n  /a:\n    get: {responses: {'200': {description: ok}}}\n"
    result = analyze_schemas(
        [
            _pair("package.json", '{"version": "1"}', '{"version": "2"}'),
            _pair("api.yaml", schema, None),
            _pair("new.yaml", None, schema),
            _pair("ci.yml", "jobs: [", "jobs: []"),
            _pair(
                "renovate.json",
                '{"$schema": "https://docs.renovatebot.com/renovate-schema.json", "a": [',
                '{"$schema": "https://docs.renovatebot.com/renovate-schema.json", "a": []}',
            ),
        ]
    )
    assert (result.not_schema, result.parse_incomplete) == (3, 0)
    assert result.analyzed_paths == ["api.yaml", "new.yaml"]
    assert [(item.path, item.kind) for item in result.deltas] == [
        ("api.yaml", "api_operation_removed"),
        ("new.yaml", "api_operation_added"),
    ]
    assert result.changed_symbols == 2


def test_a_schema_that_no_longer_parses_is_a_finding_not_a_silence() -> None:
    result = analyze_schemas(
        [_pair("api.yaml", "openapi: 3.0.0\npaths: {}\n", "openapi: 3.0.0\npaths: {\n")]
    )
    assert result.parse_incomplete == 1 and result.not_schema == 0
    (delta,) = result.deltas
    assert (delta.symbol, delta.kind, delta.parser_complete) == (
        "<document>",
        "document_parse_incomplete",
        False,
    )
    assert result.warnings == ["Could not parse the API schema 'api.yaml' within its budgets."]


@pytest.mark.parametrize(
    "text",
    [
        '{"openapi":"3.1.0","paths":{',
        '{\n  "swagger": "2.0",\n  "paths": [\n',
        '{\n  "$schema": "http://json-schema.org/draft-07/schema#",\n  "type": [\n',
    ],
)
def test_a_json_schema_that_does_not_parse_is_told_by_its_opening_key(text: str) -> None:
    result = analyze_schemas([_pair("api.json", "{}", text)])
    assert (result.parse_incomplete, result.not_schema) == (1, 0)


def test_a_document_past_its_delta_budget_says_so() -> None:
    many = json.dumps(
        _openapi({f"/r{index}": {"get": _operation()} for index in range(MAX_DOCUMENT_DELTAS + 1)})
    )
    result = analyze_schemas([_pair("api.json", many, json.dumps(_openapi()))])
    assert result.truncated_documents == 1
    assert result.warnings == ["Only the first changes of the API schema 'api.json' were compared."]


@pytest.mark.parametrize(
    ("kind", "context", "metadata", "category"),
    [
        ("api_operation_removed", "response", {}, BehaviorCategory.OUTPUT_CONTRACT),
        ("api_operation_added", "response", {}, BehaviorCategory.UNKNOWN),
        ("api_parameter_added", "request", {"required": True}, BehaviorCategory.VALIDATION),
        ("api_parameter_added", "request", {"required": False}, BehaviorCategory.DEFAULT_BEHAVIOR),
        ("api_parameter_removed", "request", {}, BehaviorCategory.VALIDATION),
        ("api_parameter_required_change", "request", {}, BehaviorCategory.VALIDATION),
        ("api_request_body_change", "request", {}, BehaviorCategory.VALIDATION),
        ("api_request_body_required_change", "request", {}, BehaviorCategory.VALIDATION),
        ("api_response_added", "response", {}, BehaviorCategory.OUTPUT_CONTRACT),
        ("api_response_removed", "response", {}, BehaviorCategory.OUTPUT_CONTRACT),
        ("api_media_type_added", "request", {}, BehaviorCategory.VALIDATION),
        ("api_media_type_removed", "response", {}, BehaviorCategory.OUTPUT_CONTRACT),
        ("api_security_change", "request", {}, BehaviorCategory.AUTHORIZATION),
        ("api_server_change", "response", {}, BehaviorCategory.OUTPUT_CONTRACT),
        ("schema_property_removed", "request", {}, BehaviorCategory.VALIDATION),
        ("schema_property_removed", "component", {}, BehaviorCategory.OUTPUT_CONTRACT),
        ("schema_property_added", "schema", {}, BehaviorCategory.VALIDATION),
        ("schema_property_added", "response", {}, BehaviorCategory.OUTPUT_CONTRACT),
        ("schema_required_change", "component", {}, BehaviorCategory.VALIDATION),
        ("schema_enum_change", "request", {}, BehaviorCategory.VALIDATION),
        ("schema_enum_change", "response", {}, BehaviorCategory.OUTPUT_CONTRACT),
        ("schema_type_change", "schema", {}, BehaviorCategory.VALIDATION),
        ("schema_type_change", "component", {}, BehaviorCategory.OUTPUT_CONTRACT),
        ("schema_bound_change", "response", {}, BehaviorCategory.BOUNDARY),
        ("schema_pattern_change", "request", {}, BehaviorCategory.VALIDATION),
        ("schema_default_change", "request", {}, BehaviorCategory.DEFAULT_BEHAVIOR),
        ("schema_ref_change", "request", {}, BehaviorCategory.VALIDATION),
        ("schema_ref_change", "response", {}, BehaviorCategory.OUTPUT_CONTRACT),
        ("schema_removed", "schema", {}, BehaviorCategory.VALIDATION),
        ("schema_removed", "component", {}, BehaviorCategory.OUTPUT_CONTRACT),
        ("schema_added", "request", {}, BehaviorCategory.VALIDATION),
        ("schema_added", "response", {}, BehaviorCategory.OUTPUT_CONTRACT),
        ("schema_added", "component", {}, BehaviorCategory.UNKNOWN),
        ("schema_keyword_change", "component", {}, BehaviorCategory.UNKNOWN),
        ("document_parse_incomplete", "", {}, BehaviorCategory.UNKNOWN),
    ],
)
def test_a_schema_delta_is_classified_by_its_kind_and_where_it_is(
    kind: str, context: str, metadata: dict[str, Any], category: BehaviorCategory
) -> None:
    delta = StructuralDelta(
        path="api.yaml",
        symbol="GET /orders",
        kind=kind,
        old="a",
        new="b",
        old_lines=None,
        new_lines=None,
        hunk_id=None,
        metadata={"context": context, **metadata},
    )
    found, _, _, confidence, assumptions, rule = classify_delta(delta, RulesConfig())
    assert found is category
    assert 0.45 <= confidence <= 0.9 and assumptions and rule.startswith("SDW-RULE-")
