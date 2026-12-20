"""What changed between two revisions of an API schema, as structural deltas.

An OpenAPI 3 or Swagger 2 document is compared operation by operation — its parameters, request
body, responses, and the security it requires — then by its global security, its servers, and its
reusable schemas; a JSON Schema by its root schema and its definitions. Within a schema, the
keywords that decide what is accepted or returned are compared one by one: properties, `required`,
`enum`, `type`, the numeric and length bounds, `pattern` and `format`, `default`, and `$ref`,
which is compared as text and never resolved. Words for people — descriptions, titles, examples —
and `x-` extensions change no behavior, so nothing reads them.

Each delta names where in the document it is, and whether that place is part of a request, a
response, a reusable component, or a standalone JSON Schema: one change means different things
there, so the classification reads it. A delta within a schema also names the path of keys down
to what changed, `status` or `address.city`, which is the field a test sends or reads (see
`schema_scenarios`).

A key may be as long as the document, and a place repeats the keys above it, so each key is written
into a place as far as a place is read (`withheld.MAX_READ_CHARS`), and the path down to a property
is cut as it is built, to the start of its parent's path and of its own name, which say where the
property sits and which it is. A place then holds a few such cuts however long the names above it,
where each change once kept them whole. An alias may also repeat a parameter in every operation,
so a parameter is matched across revisions by where it goes and its name as the pair of strings
the document holds, which no operation copies.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

from ..ast_diff import StructuralDelta
from ..ast_diff.limits import Deadline
from .deltas import ABSENT, Deltas
from .load import JsonValue
from .withheld import MAX_READ_CHARS

HTTP_METHODS = ("get", "put", "post", "delete", "options", "head", "patch", "trace")
# Words for people and for tooling: none changes what an API accepts or returns.
DOCUMENTATION_KEYWORDS = frozenset(
    {
        "$comment",
        "deprecated",
        "description",
        "example",
        "examples",
        "externalDocs",
        "operationId",
        "summary",
        "tags",
        "title",
    }
)
BOUND_KEYWORDS = (
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "minLength",
    "maxLength",
    "minItems",
    "maxItems",
    "minProperties",
    "maxProperties",
    "multipleOf",
)
PATTERN_KEYWORDS = ("pattern", "format")
# Compared by rules of their own; every other keyword of a schema is compared as a whole.
COMPARED_KEYWORDS = frozenset(
    {
        "$ref",
        "type",
        "enum",
        "default",
        "required",
        "properties",
        "items",
        "additionalProperties",
        *BOUND_KEYWORDS,
        *PATTERN_KEYWORDS,
    }
)
# What a Swagger 2 parameter carries beside the schema keywords it holds inline.
PARAMETER_FIELDS = frozenset(
    {
        "allowEmptyValue",
        "allowReserved",
        "content",
        "explode",
        "in",
        "name",
        "required",
        "schema",
        "style",
    }
)
# Where an API is served from: a change moves every operation for its clients.
SERVER_FIELDS = ("servers", "host", "basePath", "schemes")
# The meta-schemas a JSON Schema names as its `$schema`. A configuration file names there the
# schema it is validated by instead, `https://json.schemastore.org/tsconfig`, and is no schema.
META_SCHEMA_RE = re.compile(
    r"https?://(?:json-schema\.org/|spec\.openapis\.org/oas/3\.\d+/dialect/)"
)
MAX_SCHEMA_DEPTH = 32


def document_kind(root: JsonValue) -> str | None:
    """`openapi`, `swagger`, or `json_schema` for a document its root says is one; else None."""
    if not isinstance(root, dict):
        return None
    if str(root.get("openapi", "")).startswith("3") and any(
        key in root for key in ("paths", "components", "webhooks")
    ):
        return "openapi"
    if str(root.get("swagger", "")).startswith("2") and any(
        key in root for key in ("paths", "definitions")
    ):
        return "swagger"
    schema = root.get("$schema")
    if isinstance(schema, str) and META_SCHEMA_RE.match(schema):
        return "json_schema"
    return None


def _mapping(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _names(value: Any) -> frozenset[str]:
    return (
        frozenset(item for item in value if isinstance(item, str))
        if isinstance(value, list)
        else frozenset()
    )


def _location(prefix: str, pointer: str, keyword: str = "") -> str:
    place = f"{prefix}: {pointer}" if prefix and pointer else prefix or pointer
    return f"{place} {keyword}".strip() if keyword else place or "schema"


def _cut(key: str) -> str:
    """A key as a place names it: as far as what is read of a place, past which no name, quote,
    or redaction reads."""
    return key[:MAX_READ_CHARS]


def _opening(text: str) -> str:
    """A key, or a path of keys, where it opens a place: cut as `_cut` cuts it, and as far again
    past the blanks it opens with, which `_location` strips from a place that ends with a keyword.
    The place then reads what it read of the whole."""
    if len(text) <= MAX_READ_CHARS:
        return text
    blanks = len(text) - len(text.lstrip())
    return text[:MAX_READ_CHARS] + text[max(blanks, MAX_READ_CHARS) : blanks + MAX_READ_CHARS]


def _child(pointer: str, name: str, *, opening: bool) -> str:
    """The path of keys down to a property, as far as what is read of one: the start of its
    parent's, and of its own name, which a property's place ends with. Its first name opens the
    place where nothing comes before the path in it."""
    if pointer:
        return f"{_opening(pointer)}.{_cut(name)}"
    return _opening(name) if opening else _cut(name)


def _compare_schema(
    symbol: str,
    old: Any,
    new: Any,
    *,
    prefix: str,
    pointer: str,
    context: str,
    deltas: Deltas,
    depth: int = 0,
) -> None:
    deltas.check_time()
    if old == new:
        return
    location = _location(prefix, pointer)
    if old is ABSENT:
        deltas.add(
            symbol, "schema_added", ABSENT, new, location=location, context=context, pointer=pointer
        )
        return
    if new is ABSENT:
        deltas.add(
            symbol,
            "schema_removed",
            old,
            ABSENT,
            location=location,
            context=context,
            pointer=pointer,
        )
        return
    if depth > MAX_SCHEMA_DEPTH or not isinstance(old, dict) or not isinstance(new, dict):
        # A boolean JSON Schema, a malformed one, or one nested past the bound, as a whole.
        deltas.add(
            symbol,
            "schema_keyword_change",
            old,
            new,
            location=location,
            context=context,
            keyword="schema",
            pointer=pointer,
        )
        return

    # The path opens the place where no prefix comes before it, and a keyword does where no path
    # does either.
    opening = not prefix

    def keyword_delta(keyword: str, kind: str) -> None:
        before, after = old.get(keyword, ABSENT), new.get(keyword, ABSENT)
        if before != after:
            written = _opening(keyword) if opening and not pointer else _cut(keyword)
            deltas.add(
                symbol,
                kind,
                before,
                after,
                location=_location(prefix, pointer, written),
                context=context,
                keyword=written,
                pointer=pointer,
            )

    keyword_delta("$ref", "schema_ref_change")
    keyword_delta("type", "schema_type_change")
    keyword_delta("enum", "schema_enum_change")
    keyword_delta("default", "schema_default_change")
    for keyword in BOUND_KEYWORDS:
        keyword_delta(keyword, "schema_bound_change")
    for keyword in PATTERN_KEYWORDS:
        keyword_delta(keyword, "schema_pattern_change")
    old_required, new_required = _names(old.get("required")), _names(new.get("required"))
    if old_required != new_required:
        deltas.add(
            symbol,
            "schema_required_change",
            sorted(old_required),
            sorted(new_required),
            location=_location(prefix, pointer, "required"),
            context=context,
            keyword="required",
            pointer=pointer,
            became_required=sorted(new_required - old_required),
            became_optional=sorted(old_required - new_required),
        )
    old_properties, new_properties = (
        _mapping(old.get("properties")),
        _mapping(new.get("properties")),
    )
    for name in sorted(old_properties.keys() - new_properties.keys()):
        child = _child(pointer, name, opening=opening)
        deltas.add(
            symbol,
            "schema_property_removed",
            old_properties[name],
            ABSENT,
            location=_location(prefix, child),
            context=context,
            pointer=child,
            required=name in old_required,
        )
    for name in sorted(new_properties.keys() - old_properties.keys()):
        child = _child(pointer, name, opening=opening)
        deltas.add(
            symbol,
            "schema_property_added",
            ABSENT,
            new_properties[name],
            location=_location(prefix, child),
            context=context,
            pointer=child,
            required=name in new_required,
        )
    for name in sorted(old_properties.keys() & new_properties.keys()):
        _compare_schema(
            symbol,
            old_properties[name],
            new_properties[name],
            prefix=prefix,
            pointer=_child(pointer, name, opening=opening),
            context=context,
            deltas=deltas,
            depth=depth + 1,
        )
    for keyword, nested in (
        ("items", f"{_opening(pointer)}[]"),
        ("additionalProperties", _child(pointer, "*", opening=opening)),
    ):
        before, after = old.get(keyword, ABSENT), new.get(keyword, ABSENT)
        if before == after:
            continue
        if isinstance(before, dict) and isinstance(after, dict):
            _compare_schema(
                symbol,
                before,
                after,
                prefix=prefix,
                pointer=nested,
                context=context,
                deltas=deltas,
                depth=depth + 1,
            )
        else:
            keyword_delta(keyword, "schema_keyword_change")
    for keyword in sorted((old.keys() | new.keys()) - COMPARED_KEYWORDS - DOCUMENTATION_KEYWORDS):
        if not keyword.startswith("x-"):
            keyword_delta(keyword, "schema_keyword_change")


def _compare_named(
    old: dict[str, Any], new: dict[str, Any], *, context: str, deltas: Deltas
) -> None:
    """Schemas a document names, compared by name: each name is the symbol of its deltas."""
    for name in sorted(old.keys() | new.keys()):
        _compare_schema(
            name,
            old.get(name, ABSENT),
            new.get(name, ABSENT),
            prefix="",
            pointer="",
            context=context,
            deltas=deltas,
        )


def _compare_ref(
    symbol: str,
    old: dict[str, Any],
    new: dict[str, Any],
    *,
    location: str,
    context: str,
    deltas: Deltas,
) -> None:
    before, after = old.get("$ref", ABSENT), new.get("$ref", ABSENT)
    if before != after:
        deltas.add(
            symbol,
            "schema_ref_change",
            before,
            after,
            location=f"{location} $ref",
            context=context,
            keyword="$ref",
        )


def _compare_content(
    symbol: str, old: Any, new: Any, *, prefix: str, context: str, deltas: Deltas
) -> None:
    """An OpenAPI 3 `content` map: media types added or removed, and each one's schema."""
    old_media, new_media = _mapping(old), _mapping(new)
    for media in sorted(old_media.keys() - new_media.keys()):
        deltas.add(
            symbol,
            "api_media_type_removed",
            old_media[media],
            ABSENT,
            location=f"{prefix} {_cut(media)}",
            context=context,
        )
    for media in sorted(new_media.keys() - old_media.keys()):
        deltas.add(
            symbol,
            "api_media_type_added",
            ABSENT,
            new_media[media],
            location=f"{prefix} {_cut(media)}",
            context=context,
        )
    for media in sorted(old_media.keys() & new_media.keys()):
        before, after = _mapping(old_media[media]), _mapping(new_media[media])
        _compare_schema(
            symbol,
            before.get("schema", ABSENT),
            after.get("schema", ABSENT),
            prefix=f"{prefix} {_cut(media)}",
            pointer="",
            context=context,
            deltas=deltas,
        )


def _reprs(value: Any) -> Iterator[str]:
    """`repr(value)`, a part at a time, each string in it as far as a place is read: aliases can
    give one long string to every operation, and writing it whole for each takes a minute."""
    if isinstance(value, dict):
        yield "{"
        for index, (key, item) in enumerate(value.items()):
            yield f"{', ' if index else ''}{_cut(key)!r}: "
            yield from _reprs(item)
        yield "}"
    elif isinstance(value, list):
        yield "["
        for index, item in enumerate(value):
            if index:
                yield ", "
            yield from _reprs(item)
        yield "]"
    else:
        yield repr(_cut(value) if isinstance(value, str) else value)


def _text(value: Any, texts: dict[str, str]) -> str:
    """A parameter's `in`, `name`, or `$ref` that is no string, as `f"{value}"` writes it, as far
    as a place is read, since aliases can fill a list or a mapping with far more text than the
    document holds. `texts` keeps each text once, for every operation whose parameters hold it."""
    text = ""
    for part in _reprs(value):
        text += part[: MAX_READ_CHARS - len(text)]
        if len(text) == MAX_READ_CHARS:
            break
    return texts.setdefault(text, text)


# Where a parameter goes and its name, `("query", "limit")`, or `("$ref", …)` for the `$ref` that
# stands for one.
ParameterKey = tuple[str, str]


def _parameters(value: Any, texts: dict[str, str]) -> dict[ParameterKey, dict[str, Any]]:
    """Parameters by where and what they are. The key holds the document's own strings, which an
    alias may repeat in every operation without repeating their text, so a key copies none."""
    parameters: dict[ParameterKey, dict[str, Any]] = {}
    for item in value if isinstance(value, list) else []:
        if not isinstance(item, dict):
            continue
        where, what = (
            ("$ref", item["$ref"]) if "$ref" in item else (item.get("in"), item.get("name"))
        )
        # A string is kept as the document's own, and anything else is written as text.
        if not isinstance(where, str):
            where = _text(where, texts)
        if not isinstance(what, str):
            what = _text(what, texts)
        parameters[where, what] = item
    return parameters


def _parameter_place(key: ParameterKey) -> str:
    """Where a parameter is, `parameter query limit`, as far as a place is read."""
    where, what = key
    return f"parameter {_cut(f'{_cut(where)} {_cut(what)}')}"


def _parameter_schema(parameter: dict[str, Any]) -> Any:
    """An OpenAPI 3 parameter's `schema`, or the keywords a Swagger 2 one holds inline."""
    if "schema" in parameter:
        return parameter["schema"]
    inline = {
        key: value
        for key, value in parameter.items()
        if key not in PARAMETER_FIELDS and key not in DOCUMENTATION_KEYWORDS
    }
    return inline or ABSENT


def _operations(root: Any) -> dict[str, dict[str, Any]]:
    """Each operation by its method and route, `GET /orders/{id}`, with its parameters merged
    over those its path declares for every method."""
    operations: dict[str, dict[str, Any]] = {}
    texts: dict[str, str] = {}
    for route, item in _mapping(_mapping(root).get("paths")).items():
        if not isinstance(item, dict):
            continue
        shared = _parameters(item.get("parameters"), texts)
        for method in HTTP_METHODS:
            operation = item.get(method)
            if isinstance(operation, dict):
                operations[f"{method.upper()} {route}"] = {
                    **operation,
                    "parameters": {**shared, **_parameters(operation.get("parameters"), texts)},
                }
    return operations


def _compare_parameters(
    symbol: str,
    old: dict[ParameterKey, dict[str, Any]],
    new: dict[ParameterKey, dict[str, Any]],
    deltas: Deltas,
) -> None:
    for key in sorted(old.keys() - new.keys()):
        deltas.add(
            symbol,
            "api_parameter_removed",
            old[key],
            ABSENT,
            location=_parameter_place(key),
            context="request",
            required=old[key].get("required") is True,
        )
    for key in sorted(new.keys() - old.keys()):
        deltas.add(
            symbol,
            "api_parameter_added",
            ABSENT,
            new[key],
            location=_parameter_place(key),
            context="request",
            required=new[key].get("required") is True,
        )
    for key in sorted(old.keys() & new.keys()):
        before, after = old[key], new[key]
        place = _parameter_place(key)
        if (before.get("required") is True) != (after.get("required") is True):
            deltas.add(
                symbol,
                "api_parameter_required_change",
                before.get("required", False),
                after.get("required", False),
                location=f"{place} required",
                context="request",
                keyword="required",
                required=after.get("required") is True,
            )
        _compare_schema(
            symbol,
            _parameter_schema(before),
            _parameter_schema(after),
            prefix=place,
            pointer="",
            context="request",
            deltas=deltas,
        )
        _compare_content(
            symbol,
            before.get("content"),
            after.get("content"),
            prefix=place,
            context="request",
            deltas=deltas,
        )


def _compare_request_body(symbol: str, old: Any, new: Any, deltas: Deltas) -> None:
    if old == new:
        return
    if not isinstance(old, dict) or not isinstance(new, dict):
        deltas.add(
            symbol, "api_request_body_change", old, new, location="request body", context="request"
        )
        return
    if (old.get("required") is True) != (new.get("required") is True):
        deltas.add(
            symbol,
            "api_request_body_required_change",
            old.get("required", False),
            new.get("required", False),
            location="request body required",
            context="request",
            keyword="required",
        )
    _compare_ref(symbol, old, new, location="request body", context="request", deltas=deltas)
    _compare_content(
        symbol,
        old.get("content"),
        new.get("content"),
        prefix="request body",
        context="request",
        deltas=deltas,
    )


def _compare_responses(symbol: str, old: Any, new: Any, deltas: Deltas) -> None:
    old_responses, new_responses = _mapping(old), _mapping(new)
    for status in sorted(old_responses.keys() - new_responses.keys()):
        deltas.add(
            symbol,
            "api_response_removed",
            old_responses[status],
            ABSENT,
            location=f"response {_cut(status)}",
            context="response",
        )
    for status in sorted(new_responses.keys() - old_responses.keys()):
        deltas.add(
            symbol,
            "api_response_added",
            ABSENT,
            new_responses[status],
            location=f"response {_cut(status)}",
            context="response",
        )
    for status in sorted(old_responses.keys() & new_responses.keys()):
        before, after = old_responses[status], new_responses[status]
        if before == after:
            continue
        prefix = f"response {_cut(status)}"
        if not isinstance(before, dict) or not isinstance(after, dict):
            deltas.add(
                symbol,
                "schema_keyword_change",
                before,
                after,
                location=prefix,
                context="response",
                keyword="response",
            )
            continue
        _compare_ref(symbol, before, after, location=prefix, context="response", deltas=deltas)
        _compare_content(
            symbol,
            before.get("content"),
            after.get("content"),
            prefix=prefix,
            context="response",
            deltas=deltas,
        )
        # Swagger 2 gives a response its schema directly.
        _compare_schema(
            symbol,
            before.get("schema", ABSENT),
            after.get("schema", ABSENT),
            prefix=prefix,
            pointer="",
            context="response",
            deltas=deltas,
        )
        if before.get("headers", ABSENT) != after.get("headers", ABSENT):
            deltas.add(
                symbol,
                "schema_keyword_change",
                before.get("headers", ABSENT),
                after.get("headers", ABSENT),
                location=f"{prefix} headers",
                context="response",
                keyword="headers",
            )


def _compare_operation(
    symbol: str, old: dict[str, Any], new: dict[str, Any], deltas: Deltas
) -> None:
    _compare_parameters(symbol, old["parameters"], new["parameters"], deltas)
    _compare_request_body(
        symbol, old.get("requestBody", ABSENT), new.get("requestBody", ABSENT), deltas
    )
    _compare_responses(symbol, old.get("responses"), new.get("responses"), deltas)
    before, after = old.get("security", ABSENT), new.get("security", ABSENT)
    if before != after:
        deltas.add(
            symbol, "api_security_change", before, after, location="security", context="request"
        )


def _security_schemes(root: Any, kind: str) -> dict[str, Any]:
    if kind == "openapi":
        return _mapping(_mapping(_mapping(root).get("components")).get("securitySchemes"))
    return _mapping(_mapping(root).get("securityDefinitions"))


def _compare_document_level(old: Any, new: Any, kind: str, deltas: Deltas) -> None:
    """What applies to every operation: the security required by default, the schemes it names,
    and where the API is served from."""
    before, after = _mapping(old).get("security", ABSENT), _mapping(new).get("security", ABSENT)
    if before != after:
        deltas.add(
            "<security>",
            "api_security_change",
            before,
            after,
            location="global security",
            context="request",
        )
    old_schemes, new_schemes = _security_schemes(old, kind), _security_schemes(new, kind)
    for name in sorted(old_schemes.keys() | new_schemes.keys()):
        before, after = old_schemes.get(name, ABSENT), new_schemes.get(name, ABSENT)
        if before != after:
            deltas.add(
                "<security>",
                "api_security_change",
                before,
                after,
                location=f"security scheme {_cut(name)}",
                context="request",
            )
    for name in SERVER_FIELDS:
        before, after = _mapping(old).get(name, ABSENT), _mapping(new).get(name, ABSENT)
        if before != after:
            deltas.add(
                "<servers>", "api_server_change", before, after, location=name, context="response"
            )


def _components(root: Any, kind: str) -> dict[str, Any]:
    if kind == "openapi":
        return _mapping(_mapping(_mapping(root).get("components")).get("schemas"))
    return _mapping(_mapping(root).get("definitions"))


def _json_schemas(root: Any) -> dict[str, Any]:
    """A JSON Schema's root, as `<root>`, and each schema it defines under `$defs` or
    `definitions`, by name."""
    if not isinstance(root, dict):
        return {}
    schemas: dict[str, Any] = {
        "<root>": {key: value for key, value in root.items() if key not in {"$defs", "definitions"}}
    }
    for key in ("definitions", "$defs"):
        schemas.update(_mapping(root.get(key)))
    return schemas


def compare_documents(
    path: str,
    old: JsonValue | None,
    new: JsonValue | None,
    kind: str,
    deadline: Deadline | None = None,
) -> tuple[list[StructuralDelta], bool]:
    """The deltas between two revisions of one API schema, and whether their budget ran out.

    A side that is None — absent, or not a document of this kind — is compared as empty, so
    everything on the other side is added or removed. Past the deadline it raises DocumentError.
    """
    deltas = Deltas(path, deadline)
    if kind == "json_schema":
        _compare_named(_json_schemas(old), _json_schemas(new), context="schema", deltas=deltas)
        return deltas.items, deltas.truncated
    old_operations, new_operations = _operations(old), _operations(new)
    for symbol in sorted(old_operations.keys() | new_operations.keys()):
        before, after = old_operations.get(symbol), new_operations.get(symbol)
        if after is None:
            deltas.add(
                symbol,
                "api_operation_removed",
                symbol,
                ABSENT,
                location="operation",
                context="response",
            )
        elif before is None:
            deltas.add(
                symbol,
                "api_operation_added",
                ABSENT,
                symbol,
                location="operation",
                context="response",
            )
        elif before != after:
            _compare_operation(symbol, before, after, deltas)
    _compare_document_level(old, new, kind, deltas)
    _compare_named(
        _components(old, kind), _components(new, kind), context="component", deltas=deltas
    )
    return deltas.items, deltas.truncated
