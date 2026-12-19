"""An API schema finding's obligations quote what its evidence changed: the field, the value on
each side, and the side of the wire the change is on. A finding no such delta describes keeps its
category's scenarios."""

from __future__ import annotations

import pytest

from semantic_diff_weaver.ast_diff.types import StructuralDelta
from semantic_diff_weaver.models import (
    BehaviorCategory,
    BehaviorChange,
    Evidence,
    Origin,
    RiskLabel,
    RulesConfig,
    ScoreExplanation,
)
from semantic_diff_weaver.obligations import generate_obligations
from semantic_diff_weaver.schema_diff import analyze_schemas
from semantic_diff_weaver.schema_diff.deltas import MAX_SHOWN_CHARS
from semantic_diff_weaver.schema_scenarios import (
    SCENARIO_KINDS,
    SchemaChange,
    describe_schema_change,
    schema_changes_by_evidence,
    schema_scenarios,
)
from semantic_diff_weaver.semantic_candidates import SemanticCandidate, build_candidates
from semantic_diff_weaver.source import SourceRevisionPair
from semantic_diff_weaver.taxonomy import CATEGORY_PROFILES, Scenario
from semantic_diff_weaver.textutil import split_code_spans

API = 'openapi: 3.0.3\ninfo: {{title: Shop, version: "1"}}\n{body}'
POST = """paths:
  /orders:
    post:
      requestBody:
        required: {required}
        content:
          {media}:
            schema:
{schema}
      responses:
        "201": {{description: Created}}
"""
GET = """paths:
  /orders/{{id}}:
    get:
{parameters}      responses:
{responses}
"""
RESPONSE = """        "200":
          description: The order
          content:
            application/json:
              schema:
{schema}
"""
COMPONENTS = """components:
  schemas:
{schemas}
"""
JSON_SCHEMA = """{{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
{body}
}}
"""


def _indent(text: str, spaces: int) -> str:
    return "\n".join(f"{' ' * spaces}{line}" for line in text.strip().splitlines())


def post(schema: str, *, required: str = "true", media: str = "application/json") -> str:
    """A document whose only operation takes `schema` as its request body."""
    return API.format(body=POST.format(required=required, media=media, schema=_indent(schema, 14)))


def get(responses: str, parameters: str = "") -> str:
    """A document whose only operation returns `responses`."""
    return API.format(body=GET.format(responses=responses, parameters=parameters))


def returning(schema: str) -> str:
    """A document whose only operation returns `schema` as its 200."""
    return get(RESPONSE.format(schema=_indent(schema, 16)))


def component(schema: str, *, name: str = "Order") -> str:
    """A document whose request body references the reusable schema `schema`."""
    body = POST.format(
        required="true",
        media="application/json",
        schema=_indent(f'$ref: "#/components/schemas/{name}"', 14),
    )
    return API.format(body=body + COMPONENTS.format(schemas=_indent(f"{name}:\n{schema}", 4)))


def standalone(schema: str) -> str:
    return JSON_SCHEMA.format(body=_indent(schema, 2))


def _behavior(candidate: SemanticCandidate, index: int = 1) -> BehaviorChange:
    return BehaviorChange(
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


def _deltas(old: str, new: str, path: str = "openapi.yaml") -> list[StructuralDelta]:
    return analyze_schemas(
        [SourceRevisionPair(path=path, old_path=path, new_path=path, old_text=old, new_text=new)]
    ).deltas


def _findings(
    old: str, new: str, path: str = "openapi.yaml"
) -> tuple[list[BehaviorChange], dict[str, SchemaChange]]:
    deltas = _deltas(old, new, path)
    candidates = build_candidates(deltas)
    return (
        [_behavior(candidate, index) for index, candidate in enumerate(candidates, start=1)],
        schema_changes_by_evidence(deltas),
    )


def _scenarios(old: str, new: str, path: str = "openapi.yaml") -> tuple[Scenario, ...]:
    """The scenarios of the one finding the pair makes."""
    behaviors, changes = _findings(old, new, path)
    assert len(behaviors) == 1, [item.evidence[0].symbol for item in behaviors]
    return schema_scenarios(behaviors[0], changes)


def _only(old: str, new: str, path: str = "openapi.yaml") -> Scenario:
    scenarios = _scenarios(old, new, path)
    assert len(scenarios) == 1, [item.title for item in scenarios]
    return scenarios[0]


ENUM_BODY = "type: object\nproperties:\n  status: {{type: string, enum: {values}}}"


def _enum(values: str) -> str:
    return ENUM_BODY.format(values=values)


def test_an_enum_that_lost_a_value_asks_for_a_request_that_carries_it() -> None:
    scenario = _only(post(_enum('["pending", "shipped"]')), post(_enum('["shipped"]')))
    assert scenario.title == 'Verify `POST /orders` no longer accepts `"pending"` at `status`'
    assert scenario.given == (
        'In `POST /orders`, `status` no longer accepts `"pending"`: its `enum` now reads '
        '`["shipped"]` where it read `["pending", "shipped"]`'
    )
    assert scenario.when == 'A request to `POST /orders` carries `status` as `"pending"`'
    assert scenario.then == "It is rejected, and the error the operation reports is asserted"


def test_an_enum_that_gained_and_lost_values_asks_for_each() -> None:
    lost, gained = _scenarios(
        post(_enum('["pending", "shipped"]')), post(_enum('["shipped", "void"]'))
    )
    assert lost.when == 'A request to `POST /orders` carries `status` as `"pending"`'
    assert gained.when == 'A request to `POST /orders` carries `status` as `"void"`'
    assert gained.then == (
        "It is accepted, and what the operation does with the new value is asserted"
    )
    # The second scenario of one finding follows the first.
    assert gained.relevance < lost.relevance


def test_an_enum_in_a_response_asks_what_the_client_does_without_the_value() -> None:
    scenario = _only(returning(_enum('["pending", "shipped"]')), returning(_enum('["shipped"]')))
    assert scenario.title == ('Verify `GET /orders/{id}` no longer returns `"pending"` at `status`')
    assert scenario.when == 'A response of `GET /orders/{id}` carries `status` as `"pending"`'
    assert scenario.then == (
        "The value no longer arrives, and what the client does without it is asserted"
    )


def test_a_standalone_schema_s_scenario_names_the_validator() -> None:
    scenario = _only(
        standalone(f'"type": "object",\n{_enum_json(["pending", "shipped"])}'),
        standalone(f'"type": "object",\n{_enum_json(["shipped"])}'),
        "schema.json",
    )
    assert scenario.when == (
        'A document validated against `schema.json` carries `status` as `"pending"`'
    )
    assert scenario.then == "It is rejected, and the error the validator reports is asserted"


def _enum_json(values: list[str]) -> str:
    quoted = ", ".join(f'"{value}"' for value in values)
    return f'"properties": {{"status": {{"type": "string", "enum": [{quoted}]}}}}'


def test_a_component_s_scenario_says_its_uses_are_unread_and_speaks_for_both_sides() -> None:
    scenario = _only(
        component(_indent(_enum('["pending", "shipped"]'), 2)),
        component(_indent(_enum('["shipped"]'), 2)),
    )
    assert scenario.given.endswith(
        "Which operations use `Order`, and on which side, is unread: a reference is compared "
        "as text and never resolved"
    )
    assert scenario.when == (
        'A request or response of an operation that uses `Order` carries `status` as `"pending"`'
    )
    assert scenario.then == (
        "It is rejected, and the error the operation reports is asserted, where the operations "
        "using `Order` validate it; the value no longer arrives, and what the client does "
        "without it is asserted, where they return it"
    )


def test_an_enum_neither_side_of_which_parses_falls_back_to_the_lists() -> None:
    long = ", ".join(f'"{index:0>60}"' for index in range(8))
    scenario = _only(post(_enum(f"[{long}]")), post(_enum(f'[{long}, "last"]')))
    assert scenario.title == "Verify the values `POST /orders` accepts at `status`"
    assert scenario.when == (
        "A request to `POST /orders` carries `status` as a value the two lists differ by"
    )
    assert scenario.then == "It is accepted or rejected as the new list says"
    # Both sides are shown only so far, and they differ past it, as black's own schema does.
    assert scenario.given.endswith("which differs from what it read only past the part shown")


def test_the_values_a_scenario_names_are_bounded_and_counted() -> None:
    before = ", ".join(f'"value-{index}"' for index in range(12))
    scenario = _scenarios(post(_enum(f"[{before}]")), post(_enum('["kept"]')))[0]
    assert '`"value-0"`, `"value-1"`, and 10 more' in scenario.given


@pytest.mark.parametrize(
    ("old", "new", "title", "when", "then"),
    [
        pytest.param(
            "type: object\nrequired: [status]\nproperties:\n  status: {type: string}",
            "type: object\nrequired: [status, note]\nproperties:\n"
            "  status: {type: string}\n  note: {type: string}",
            "Verify `POST /orders` now requires `note`",
            "A request to `POST /orders` omits `note`",
            "It is rejected, and the error names the property it lacks",
            id="required gained",
        ),
        pytest.param(
            "type: object\nproperties:\n  count: {type: integer}",
            "type: object\nproperties:\n  count: {type: string}",
            'Verify `count` of the former type `"integer"` in `POST /orders`',
            'A request to `POST /orders` carries `count` as a value of the former type `"integer"`',
            "It is rejected, where the former type passed",
            id="type changed",
        ),
        pytest.param(
            "type: object\nproperties:\n  note: {type: string, maxLength: 200}",
            "type: object\nproperties:\n  note: {type: string, maxLength: 100}",
            "Exercise `note` exactly at the new `maxLength`, `100`",
            "A request to `POST /orders` carries `note` exactly at `100`",
            "Whether the value at the bound is accepted is asserted, inclusive or exclusive",
            id="bound changed",
        ),
        pytest.param(
            'type: object\nproperties:\n  code: {type: string, pattern: "^[a-z]+$"}',
            'type: object\nproperties:\n  code: {type: string, pattern: "^[a-z][0-9]$"}',
            'Verify `code` against the former `pattern` `"^[a-z]+$"` in `POST /orders`',
            'A request to `POST /orders` carries `code` as a value `"^[a-z]+$"` accepted and '
            '`"^[a-z][0-9]$"` does not',
            "It is rejected, where it passed before",
            id="pattern changed",
        ),
        pytest.param(
            'type: object\nproperties:\n  size: {type: string, default: "small"}',
            'type: object\nproperties:\n  size: {type: string, default: "large"}',
            "Verify what `POST /orders` does when `size` is omitted",
            "A request to `POST /orders` omits `size`",
            'The outcome is the one the default `"large"` gives, not `"small"`',
            id="default changed",
        ),
        pytest.param(
            "type: object\nproperties:\n  status: {type: string}",
            "type: object\nproperties:\n  status: {type: string}\n  note: {type: string}",
            "Verify `POST /orders` without the added `note`",
            "A request to `POST /orders` omits `note`, as every client written before it does",
            "It is accepted, and the outcome is the one it gave before the property existed",
            id="optional property added",
        ),
        pytest.param(
            "type: object\nproperties:\n  status: {type: string}\n  note: {type: string}",
            "type: object\nproperties:\n  status: {type: string}",
            "Verify `POST /orders` without `note`",
            "A request to `POST /orders` still carries `note`, as clients written before do",
            "Whether it is rejected or ignored is asserted, not left to chance",
            id="property removed",
        ),
        pytest.param(
            "type: object\nproperties:\n  status: {type: string}\nuniqueItems: false",
            "type: object\nproperties:\n  status: {type: string}\nuniqueItems: true",
            "Clarify what the changed `uniqueItems` of `request body application/json` does in "
            "`POST /orders`",
            "A request to `POST /orders` meets `request body application/json`",
            "What the keyword accepts or rejects is clarified and characterized",
            id="keyword no rule names",
        ),
        pytest.param(
            '$ref: "#/components/schemas/Order"',
            '$ref: "#/components/schemas/OrderV2"',
            "Characterize the schema `request body application/json` now follows in `POST /orders`",
            "A request to `POST /orders` is one the former schema fit",
            "It is accepted or rejected as the new schema says, and the difference the change "
            "makes is characterized",
            id="reference changed",
        ),
    ],
)
def test_each_keyword_change_asks_for_the_test_its_values_name(
    old: str, new: str, title: str, when: str, then: str
) -> None:
    scenario = _scenarios(post(old), post(new))[0]
    assert scenario.title == title
    assert scenario.when == when
    assert scenario.then == then


def test_a_property_that_became_optional_asks_for_a_request_without_it() -> None:
    scenario = _scenarios(
        post(
            "type: object\nrequired: [status, note]\nproperties:\n"
            "  status: {type: string}\n  note: {type: string}"
        ),
        post(
            "type: object\nrequired: [status]\nproperties:\n"
            "  status: {type: string}\n  note: {type: string}"
        ),
    )[0]
    assert scenario.title == "Verify `POST /orders` no longer requires `note`"
    assert scenario.then == (
        "It is accepted, and what the operation does without the property is asserted"
    )


def test_a_nested_property_names_the_path_down_to_it_and_where_it_sits() -> None:
    scenario = _scenarios(
        post("type: object\nproperties:\n  address: {type: object, properties: {}}"),
        post(
            "type: object\nproperties:\n"
            "  address: {type: object, properties: {city: {type: string}}}"
        ),
    )[0]
    assert scenario.given == (
        "In `POST /orders`, `request body application/json: address` gained `address.city`"
    )


def test_a_required_property_added_asks_for_the_request_that_omits_it() -> None:
    scenarios = _scenarios(
        post("type: object\nrequired: [status]\nproperties:\n  status: {type: string}"),
        post(
            "type: object\nrequired: [status, note]\nproperties:\n"
            "  status: {type: string}\n  note: {type: string}"
        ),
    )
    assert [item.title for item in scenarios] == ["Verify `POST /orders` now requires `note`"]


def test_a_property_added_to_a_response_asks_that_a_client_reads_it() -> None:
    scenario = _only(
        returning("type: object\nproperties:\n  status: {type: string}"),
        returning("type: object\nproperties:\n  status: {type: string}\n  note: {type: string}"),
    )
    assert scenario.title == "Verify `GET /orders/{id}` now returns `note`"
    assert scenario.when == "A client reads a response of `GET /orders/{id}`"
    assert scenario.then == "`note` is there, shaped as the schema declares it"


def test_a_component_removed_says_what_is_left_where_it_was() -> None:
    scenario = _only(
        component("  type: object\n  properties:\n    status: {type: string}"),
        API.format(
            body=POST.format(
                required="true",
                media="application/json",
                schema=_indent('$ref: "#/components/schemas/Order"', 14),
            )
        ),
    )
    assert scenario.title == "Verify what is left where `Order` was"
    assert scenario.given.startswith("`Order` is gone; it was `{")


def test_a_schema_added_where_there_was_none_asks_what_it_now_rejects() -> None:
    scenario = _only(
        API.format(
            body=POST.format(
                required="true",
                media="application/json",
                schema=_indent('$ref: "#/components/schemas/Order"', 14),
            )
        ),
        component("  type: object\n  required: [status]"),
    )
    assert scenario.title == "Verify the schema `Order` now declares"
    assert scenario.when == (
        "A request or response of an operation that uses `Order` carries a value the new schema "
        "does not fit"
    )


@pytest.mark.parametrize(
    ("old", "new", "title", "when"),
    [
        pytest.param(
            "",
            "      parameters:\n"
            "        - {name: tenant, in: query, required: true, schema: {type: string}}\n",
            "Verify `GET /orders/{id}` now requires `parameter query tenant`",
            "A request to `GET /orders/{id}` omits it",
            id="required parameter added",
        ),
        pytest.param(
            "      parameters:\n        - {name: page, in: query, schema: {type: integer}}\n",
            "",
            "Verify `GET /orders/{id}` without `parameter query page`",
            "A request to `GET /orders/{id}` still passes it, as clients written before do",
            id="parameter removed",
        ),
        pytest.param(
            "      parameters:\n"
            "        - {name: page, in: query, required: true, schema: {type: integer}}\n",
            "      parameters:\n        - {name: page, in: query, schema: {type: integer}}\n",
            "Verify `GET /orders/{id}` when `parameter query page` is omitted",
            "A request to `GET /orders/{id}` omits it",
            id="parameter no longer required",
        ),
    ],
)
def test_each_parameter_change_asks_for_a_request_at_the_operation(
    old: str, new: str, title: str, when: str
) -> None:
    responses = '        "200": {description: Ok}\n'
    scenario = _scenarios(get(responses, old), get(responses, new))[0]
    assert scenario.title == title
    assert scenario.when == when


def test_a_response_added_beside_one_removed_asks_for_both() -> None:
    added, removed = _scenarios(
        get('        "200": {description: Ok}\n        "404": {description: Gone}\n'),
        get('        "200": {description: Ok}\n        "409": {description: Conflict}\n'),
    )
    assert added.title == "Verify a client of `GET /orders/{id}` handles `response 409`"
    assert removed.title == ("Verify what `GET /orders/{id}` answers in place of `response 404`")
    assert removed.relevance < added.relevance


def test_an_operation_removed_asks_what_answers_a_client_that_still_calls_it() -> None:
    behaviors, changes = _findings(get('        "200": {description: Ok}\n'), post("type: object"))
    titles = {
        item.evidence[0].symbol: schema_scenarios(item, changes)[0].title for item in behaviors
    }
    assert titles["GET /orders/{id}"] == (
        "Verify what answers a client that still calls `GET /orders/{id}`"
    )
    assert titles["POST /orders"] == "Verify the added operation `POST /orders`"


def test_a_media_type_added_beside_one_removed_asks_for_both_forms() -> None:
    body = "type: object\nproperties:\n  status: {type: string}"
    added, removed = _scenarios(
        post(body, media="application/json"), post(body, media="application/xml")
    )
    assert added.title == "Verify `POST /orders` with `request body application/xml`"
    assert removed.title == "Verify `POST /orders` without `request body application/json`"


def test_a_request_body_that_is_no_longer_required_asks_for_one_without_it() -> None:
    body = "type: object\nproperties:\n  status: {type: string}"
    scenario = _only(post(body, required="true"), post(body, required="false"))
    assert scenario.given == "`POST /orders` no longer needs a request body"
    assert scenario.then == (
        "It is accepted, and what the operation does without a body is asserted"
    )


def test_the_document_s_own_security_asks_for_a_request_it_does_not_name() -> None:
    paths = POST.format(
        required="true", media="application/json", schema=_indent("type: object", 14)
    )
    scenario = _only(
        API.format(body="security: [{apiKey: []}]\n" + paths),
        API.format(body='security: [{oauth2: ["write"]}]\n' + paths),
    )
    assert scenario.title == "Verify who `openapi.yaml` now admits and who it denies"
    assert scenario.when == "A request carries the former credentials, and another none"


def test_a_changed_server_asks_that_clients_reach_the_new_address() -> None:
    paths = POST.format(
        required="true", media="application/json", schema=_indent("type: object", 14)
    )
    scenario = _only(
        API.format(body='servers: [{url: "https://old.example"}]\n' + paths),
        API.format(body='servers: [{url: "https://new.example"}]\n' + paths),
    )
    assert scenario.when == "A client built from the document calls an operation"
    assert "reaches the API at the new address" in scenario.then


def test_every_scenario_quotes_only_what_the_evidence_holds() -> None:
    """Each code span of a scenario is a fragment of the delta, its place, or a document key."""
    old = post(
        "type: object\nrequired: [status]\nproperties:\n"
        '  status: {type: string, enum: ["pending", "shipped"], maxLength: 20}'
    )
    new = post(
        "type: object\nrequired: [status, note]\nproperties:\n"
        '  status: {type: string, enum: ["shipped"], maxLength: 10}\n  note: {type: string}'
    )
    behaviors, changes = _findings(old, new)
    spans = {
        part
        for behavior in behaviors
        for scenario in schema_scenarios(behavior, changes)
        for text in (scenario.title, scenario.given, scenario.when, scenario.then)
        for part, code in split_code_spans(text)
        if code
    }
    allowed = {"POST /orders", "request body application/json", "status", "note", "enum"}
    quoted = {
        part
        for behavior in behaviors
        for item in behavior.evidence
        for text in (item.old or "", item.new or "")
        for part in (text, text.partition(": ")[2])
    }
    for span in spans:
        assert span in allowed or any(span in text for text in quoted), span


def test_a_delta_of_a_kind_no_scenario_is_written_from_keeps_its_category_s() -> None:
    delta = StructuralDelta(
        path="settings.yaml",
        symbol="database.port",
        kind="config_value_change",
        old="database.port: 5432",
        new="database.port: 6432",
        old_lines=None,
        new_lines=None,
        hunk_id=None,
        metadata={"location": "database.port", "context": "config"},
    )
    assert describe_schema_change(delta) is None
    assert schema_changes_by_evidence([delta]) == {}
    assert "config_value_change" not in SCENARIO_KINDS


def test_a_document_that_could_not_be_parsed_keeps_its_category_s_scenarios() -> None:
    behaviors, changes = _findings("openapi: 3.0.3\npaths: {a: [1\n", "openapi: 3.0.3\npaths: {}\n")
    assert changes == {}
    assert schema_scenarios(behaviors[0], changes) == ()
    obligations, _ = generate_obligations(
        behaviors, {}, False, RulesConfig(), schema_changes=changes
    )
    category = CATEGORY_PROFILES[behaviors[0].category].scenarios
    assert [item.title for item in obligations] == [item.title for item in category]


def test_the_obligations_of_a_schema_finding_are_written_from_its_evidence() -> None:
    behaviors, changes = _findings(
        post(_enum('["pending", "shipped"]')), post(_enum('["shipped"]'))
    )
    obligations, _ = generate_obligations(
        behaviors, {}, False, RulesConfig(), schema_changes=changes
    )
    assert [item.title for item in obligations] == [
        'Verify `POST /orders` no longer accepts `"pending"` at `status`'
    ]
    assert obligations[0].behavior_change_ids == ["bc-001"]
    assert obligations[0].coverage_status.value == "no_candidate_found"


def test_a_value_longer_than_a_delta_shows_is_not_parsed_for_its_values() -> None:
    change = describe_schema_change(
        StructuralDelta(
            path="openapi.yaml",
            symbol="Order",
            kind="schema_enum_change",
            old=f"status enum: [{'x' * (MAX_SHOWN_CHARS + 10)}]",
            new="status enum: []",
            old_lines=None,
            new_lines=None,
            hunk_id=None,
            metadata={"location": "status enum", "context": "component", "keyword": "enum"},
        )
    )
    assert change is not None
    assert (change.gained, change.lost) == ((), ())
    assert change.place == "status"


def test_a_finding_without_evidence_of_a_written_kind_has_no_scenario() -> None:
    behaviors, _ = _findings(post(_enum('["pending", "shipped"]')), post(_enum('["shipped"]')))
    assert schema_scenarios(behaviors[0], {}) == ()


def test_every_kind_the_comparison_makes_but_a_parse_failure_is_written_for() -> None:
    """The kinds a document's comparison can make, as `test_schema_diff` lists them, each have a
    scenario; a document that could not be parsed is the one kind that keeps its category's."""
    kinds = {
        delta.kind
        for old, new in (
            (post(_enum('["a"]')), post(_enum('["b"]'))),
            (post("type: object"), post("type: string")),
            (post("type: object\nrequired: [a]"), post("type: object\nrequired: [b]")),
            (post("type: object\nminProperties: 1"), post("type: object\nminProperties: 2")),
            (post('type: string\nformat: "date"'), post('type: string\nformat: "date-time"')),
            (post('type: string\ndefault: "a"'), post('type: string\ndefault: "b"')),
            (
                post("type: object\nproperties: {a: {type: string}}"),
                post("type: object\nproperties: {b: {type: string}}"),
            ),
            (post('$ref: "#/components/schemas/A"'), post('$ref: "#/components/schemas/B"')),
            (component("  description: x"), component("  type: object")),
            (
                component("  type: object"),
                API.format(
                    body=GET.format(responses='        "200": {description: Ok}\n', parameters="")
                ),
            ),
            (post("type: object\nuniqueItems: false"), post("type: object\nuniqueItems: true")),
            (
                get('        "200": {description: Ok}\n'),
                get(
                    '        "200": {description: Ok}\n',
                    "      parameters:\n        - {name: a, in: query, schema: {type: string}}\n",
                ),
            ),
            (
                get(
                    '        "200": {description: Ok}\n',
                    "      parameters:\n"
                    "        - {name: a, in: query, required: true, schema: {type: string}}\n",
                ),
                get(
                    '        "200": {description: Ok}\n',
                    "      parameters:\n        - {name: a, in: query, schema: {type: string}}\n",
                ),
            ),
            (post("type: object", required="true"), post("type: object", required="false")),
            (
                get('        "200": {description: Ok}\n'),
                get('        "200": {description: Ok}\n        "404": {description: Gone}\n'),
            ),
            (get('        "200": {description: Ok}\n'), post("type: object")),
            (
                post("type: object", media="application/json"),
                post("type: object", media="application/xml"),
            ),
            (
                API.format(body="security: [{a: []}]\npaths: {}\n"),
                API.format(body="security: [{b: []}]\npaths: {}\n"),
            ),
            (
                API.format(body='servers: [{url: "https://a.example"}]\npaths: {}\n'),
                API.format(body='servers: [{url: "https://b.example"}]\npaths: {}\n'),
            ),
        )
        for delta in _deltas(old, new)
    }
    assert kinds, "the pairs must make deltas"
    assert kinds <= SCENARIO_KINDS, sorted(kinds - SCENARIO_KINDS)
    # A request body added or removed as a whole, which no pair above makes without also
    # changing its content.
    assert "api_request_body_change" in SCENARIO_KINDS


def test_a_keyword_a_schema_lost_is_said_to_be_gone() -> None:
    at, past = _scenarios(
        post("type: object\nproperties:\n  note: {type: string, maxLength: 200}"),
        post("type: object\nproperties:\n  note: {type: string}"),
    )
    assert at.given == ("In `POST /orders`, the `maxLength` of `note` is gone; it read `200`")
    assert at.when == "A request to `POST /orders` carries `note` exactly at the new bound"
    assert past.when == "A request to `POST /orders` carries `note` just past the new bound"


def _manual(
    kind: str, symbol: str = "POST /orders", **fields: object
) -> tuple[BehaviorChange, dict[str, SchemaChange]]:
    """A finding on one delta built here, for a guard no document reaches."""
    change = SchemaChange(kind=kind, **fields)  # type: ignore[arg-type]
    candidate = SemanticCandidate(
        path="openapi.yaml",
        symbol=symbol,
        category=BehaviorCategory.VALIDATION,
        summary="Changed.",
        observable_impact="Something differs.",
        evidence=(
            Evidence(
                id="ev-001",
                path="openapi.yaml",
                symbol=symbol,
                kind=kind,
                old=f"{change.location}: [1]",
                new=f"{change.location}: [2]",
            ),
        ),
        confidence_baseline=0.5,
    )
    return _behavior(candidate), {"ev-001": change}


def test_a_required_delta_without_its_lists_asks_which_properties_it_requires() -> None:
    """The lists come from the delta's own metadata; without them the sides stand for them."""
    behavior, changes = _manual(
        "schema_required_change",
        location="request body application/json required",
        context="request",
        keyword="required",
        old="[1]",
        new="[2]",
    )
    (scenario,) = schema_scenarios(behavior, changes)
    assert scenario.title == "Verify which properties `POST /orders` requires"
    assert scenario.given == (
        "In `POST /orders`, the properties `request body application/json` requires now read "
        "`[2]` where they read `[1]`"
    )
    assert scenario.when == ("A request to `POST /orders` omits a property the two lists differ by")


def test_a_type_a_schema_lost_asks_for_the_type_it_declares() -> None:
    scenario = _scenarios(
        post("type: object\nproperties:\n  note: {type: string, maxLength: 5}"),
        post("type: object\nproperties:\n  note: {maxLength: 5}"),
    )[0]
    assert scenario.title == "Verify the type of `note` in `POST /orders`"
    assert scenario.then == (
        "A value of the declared type is accepted, and one of another type rejected"
    )


def test_a_default_a_schema_gained_asks_only_what_omitting_the_field_gives() -> None:
    scenario = _only(
        post("type: object\nproperties:\n  size: {type: string}"),
        post('type: object\nproperties:\n  size: {type: string, default: "large"}'),
    )
    assert scenario.when == "A request to `POST /orders` omits `size`"
    assert scenario.then == 'The outcome is the one the default `"large"` gives, not `∅`'


def test_a_property_a_schema_already_required_asks_for_the_request_without_it() -> None:
    """A document that requires a property it does not define, then defines it: the property is
    added where `required` does not change, which is the one way a required property is added."""
    scenario = _only(
        post("type: object\nrequired: [note]\nproperties:\n  status: {type: string}"),
        post(
            "type: object\nrequired: [note]\nproperties:\n"
            "  status: {type: string}\n  note: {type: string}"
        ),
    )
    assert scenario.title == "Verify `POST /orders` now requires `note`"
    assert scenario.given.endswith("gained `note`, which a request must carry")
    assert scenario.then == "It is rejected, and the error names the property it lacks"


def test_an_optional_parameter_added_asks_both_with_and_without_it() -> None:
    responses = '        "200": {description: Ok}\n'
    omitted, passed = _scenarios(
        get(responses),
        get(
            responses,
            "      parameters:\n        - {name: page, in: query, schema: {type: integer}}\n",
        ),
    )
    assert omitted.title == "Verify `GET /orders/{id}` without the added `parameter query page`"
    assert omitted.then == (
        "The outcome is the one the operation gave before the parameter existed"
    )
    assert passed.when == "A request to `GET /orders/{id}` passes it"
    assert passed.relevance < omitted.relevance


def test_a_request_body_the_operation_gained_asks_for_the_body_clients_sent() -> None:
    without = """paths:
  /orders:
    post:
      responses:
        "201": {description: Created}
"""
    scenario = _only(
        API.format(body=without), post("type: object\nproperties:\n  status: {type: string}")
    )
    assert scenario.title == "Verify the request body of `POST /orders`"
    assert scenario.when == ("A request to `POST /orders` carries the body clients sent before")


def test_a_property_whose_place_does_not_end_with_its_name_keeps_its_place() -> None:
    """`within` reads the location, which `compare` writes; a delta that does not follow that
    shape keeps the place rather than cutting it."""
    change = SchemaChange(
        kind="schema_property_added",
        location="request body application/json: outer",
        context="request",
        pointer="other.inner",
    )
    assert change.within == "request body application/json: outer"


def test_an_enum_that_only_gained_a_value_asks_for_the_request_that_carries_it() -> None:
    scenario = _only(post(_enum('["shipped"]')), post(_enum('["shipped", "void"]')))
    assert scenario.title == 'Verify `POST /orders` now accepts `"void"` at `status`'
    assert scenario.when == 'A request to `POST /orders` carries `status` as `"void"`'
    assert (
        scenario.relevance == CATEGORY_PROFILES[BehaviorCategory.VALIDATION].scenarios[0].relevance
    )


def _password(keyword: str) -> str:
    """A request body whose `password` has this keyword."""
    return post(f"type: object\nproperties:\n  password: {{type: string, {keyword}}}")


def _told(scenarios: tuple[Scenario, ...]) -> list[str]:
    return [
        " / ".join((item.title, item.given, item.when, item.then, item.type.value))
        for item in scenarios
    ]


ONLY_REDACTED = "which differs from what it read only in what is redacted"


def test_a_secret_default_that_changes_keeps_both_its_obligations() -> None:
    """Both sides read alike, so no quote tells the one from the other: the words do."""
    omitted, explicit = _scenarios(
        _password("default: purple tiger"), _password("default: orange falcon")
    )
    given = f'In `POST /orders`, the default of `password` reads `"[REDACTED]"`, {ONLY_REDACTED}'
    assert omitted.title == "Verify what `POST /orders` does when `password` is omitted"
    assert omitted.given == explicit.given == given
    assert omitted.then == "The outcome is the one the new default gives, not the former default"
    assert explicit.title == "Verify `POST /orders` with `password` as the former default"
    assert explicit.when == (
        "A request to `POST /orders` carries `password` as the former default, what omitting it "
        "gave before"
    )


def test_a_secret_default_that_comes_or_goes_is_told_by_its_side() -> None:
    (gained,) = _scenarios(_password("minLength: 8"), _password("minLength: 8, default: falcon"))
    assert gained.given.endswith('reads `"[REDACTED]"`, where there was none')
    assert gained.then == "The outcome is the one the new default gives, not `∅`"
    omitted, explicit = _scenarios(
        _password("minLength: 8, default: falcon"), _password("minLength: 8")
    )
    assert omitted.then == "The outcome is the one the default `∅` gives, not the former default"
    assert explicit.title == "Verify `POST /orders` with `password` as the former default"


def test_a_default_that_holds_a_secret_is_quoted_without_it() -> None:
    """Told apart by what it shows beside the secret, and by the words where that reads alike."""
    login = (
        "type: object\nproperties:\n  login: {{type: object, default: {{by: {}, password: {}}}}}"
    )
    tiger, owl, falcon = (
        post(login.format(*given)) for given in (("me", "tiger"), ("me", "owl"), ("you", "falcon"))
    )
    (omitted, explicit), (alike, _) = _scenarios(owl, falcon), _scenarios(tiger, owl)
    assert omitted.then == (
        'The outcome is the one the default `{"by": "you", "password": [REDACTED]}` gives, not '
        '`{"by": "me", "password": [REDACTED]}`'
    )
    assert explicit.title.endswith('as the former default `{"by": "me", "password": [REDACTED]}`')
    assert alike.then == "The outcome is the one the new default gives, not the former default"


def test_a_secret_default_in_a_response_is_not_quoted_to_its_client() -> None:
    schema = "type: object\nproperties:\n  access_token: {{type: string, default: {}}}"
    omitted, _ = _scenarios(returning(schema.format("tiger")), returning(schema.format("falcon")))
    assert omitted.then == (
        "The client reads the new default where the schema promised the former default"
    )


@pytest.mark.parametrize(
    ("old", "new", "said"),
    [
        (
            "[purple]",
            "[purple, orange, falcon]",
            ["now accepts the 2 redacted values it gained"],
        ),
        (
            "[purple, tiger, owl]",
            "[orange]",
            [
                "no longer accepts the 3 redacted values it lost",
                "now accepts the redacted value it gained",
            ],
        ),
        # What tells nothing is named as it was, and the secrets beside it are counted.
        ("[purple, null]", "[purple]", ["no longer accepts `null`"]),
        ("[purple]", "[purple, null, orange, falcon]", ["now accepts `null` and 2 more"]),
        ("[a]", "[a, b, c, d, e, f, g, h, i, j, null]", ["now accepts `null` and 9 more"]),
    ],
    ids=["gained", "both", "null", "null and others", "many others and null"],
)
def test_the_values_a_secret_enum_gains_and_loses_are_counted(
    old: str, new: str, said: list[str]
) -> None:
    """Values withheld from both sides read alike, so the delta tells which each side lacks."""
    scenarios = _scenarios(_password(f"enum: {old}"), _password(f"enum: {new}"))
    for scenario, words in zip(scenarios, said, strict=True):
        assert scenario.title == f"Verify `POST /orders` {words} at `password`"
        assert scenario.given.startswith(f"In `POST /orders`, `password` {words}: its `enum`")
        assert scenario.when.startswith("A request to `POST /orders` carries `password` as ")
    assert not any(
        word in told
        for told in _told(scenarios)
        for word in ("purple", "tiger", "owl", "orange", "falcon")
    )


def test_a_secret_enum_whose_lists_read_alike_says_where_they_differ() -> None:
    lost, gained = _scenarios(_password("enum: [purple]"), _password("enum: [orange]"))
    assert lost.type.value == "negative" and gained.type.value == "positive"
    assert lost.given.endswith(f': its `enum` reads `["[REDACTED]"]`, {ONLY_REDACTED}')


@pytest.mark.parametrize("length", [6, 60, 600])
def test_a_secret_s_length_chooses_no_obligation(length: int) -> None:
    """A list too long to be shown is not read for its values, so how the obligations of one are
    written would tell whether its secrets fit."""
    secrets = [f"{index:0>{length}}" for index in range(6)]
    old, new = (
        _password(f"enum: {str(secrets[first : first + 4]).replace(chr(39), chr(34))}")
        for first in (0, 2)
    )
    lost, gained = _scenarios(old, new)
    assert "no longer accepts the 2 redacted values it lost" in lost.title
    assert "now accepts the 2 redacted values it gained" in gained.title


def test_an_enum_of_examples_that_read_alike_redacted_keeps_both_its_obligations() -> None:
    """Each value is a string that gives a secret its name, and shows everything but the secret."""
    old, new = (
        post(_enum(f'''['{{"user": "owl", "password": "{secret}"}}', "kept"]'''))
        for secret in ("purple tiger", "orange falcon")
    )
    lost, gained = _scenarios(old, new)
    example = r'`"{\"user\": \"owl\", \"password\": [REDACTED]}"`'
    assert lost.title == f"Verify `POST /orders` no longer accepts {example} at `status`"
    assert gained.title == f"Verify `POST /orders` now accepts {example} at `status`"
    assert lost.given.endswith(f", {ONLY_REDACTED}") and gained.given.endswith(ONLY_REDACTED)


def test_an_enum_whose_marks_leave_it_no_room_keeps_both_its_obligations() -> None:
    """Its list is shown as far as 300 characters, and a mark takes more of them than its secret."""
    listed = ", ".join(f"""'{{"pass":"{index % 10}"}}'""" for index in range(11))
    old, new = (post(_enum(f"[{listed}, {value}]")) for value in ("owl", "falcon"))
    (delta,) = _deltas(old, new)
    assert delta.old is not None and len(delta.old) == MAX_SHOWN_CHARS and "owl" not in delta.old
    lost, gained = _scenarios(old, new)
    assert lost.title == 'Verify `POST /orders` no longer accepts `"owl"` at `status`'
    assert gained.title == 'Verify `POST /orders` now accepts `"falcon"` at `status`'


def test_a_secret_enum_of_more_values_than_fit_stands_for_them() -> None:
    values = ", ".join(f'"key {index}"' for index in range(101))
    scenario = _only(_password(f'enum: ["old", {values}]'), _password(f'enum: ["new", {values}]'))
    assert scenario.title == "Verify the values `POST /orders` accepts at `password`"
    assert scenario.given.endswith("only in what is redacted or past the part shown")


def test_a_secret_constant_that_changes_is_still_a_finding() -> None:
    scenario = _scenarios(_password("const: purple tiger"), _password("const: orange falcon"))[0]
    assert scenario.given == (
        "In `POST /orders`, the `const` of `request body application/json: password` reads "
        f'`"[REDACTED]"`, {ONLY_REDACTED}, and no rule names what it changes'
    )


def test_a_server_or_a_scheme_that_reads_alike_is_not_said_to_be_another() -> None:
    """The patterns redact a credential in an address or in a scheme's words on both sides."""
    servers = 'servers: [{{url: "https://shop:{}@api.shop.example"}}]\npaths: {{}}'
    scenario = _only(
        API.format(body=servers.format("tiger")), API.format(body=servers.format("falcon"))
    )
    assert scenario.given.startswith("In `openapi.yaml`, where the API is served from reads `")
    assert scenario.given.endswith(ONLY_REDACTED)
    schemes = (
        'components: {{securitySchemes: {{key: {{type: http, description: "api_key={}"}}}}}}\n'
        "paths: {{}}"
    )
    scenario = _only(
        API.format(body=schemes.format("tiger")), API.format(body=schemes.format("falcon"))
    )
    assert scenario.given.startswith(
        "In `openapi.yaml`, what `security scheme key` requires reads `"
    )
    assert scenario.given.endswith(ONLY_REDACTED)
