"""The time that the documents of a change share: where one is stopped, and what is said of it."""

from __future__ import annotations

import json
from typing import Any

import pytest

from semantic_diff_weaver.ast_diff.limits import Deadline
from semantic_diff_weaver.schema_diff import analyze_schemas, analyze_settings
from semantic_diff_weaver.schema_diff.compare import compare_documents
from semantic_diff_weaver.schema_diff.load import DocumentError, load_document
from semantic_diff_weaver.schema_diff.settings import compare_settings
from semantic_diff_weaver.source import SourceRevisionPair
from tests.conftest import PassingTime


@pytest.fixture(autouse=True)
def ticking(passing_time: PassingTime, monkeypatch: pytest.MonkeyPatch) -> None:
    """A second passes each time the clock is read, so a deadline of ten seconds is spent the tenth
    time it is asked."""
    read = passing_time.monotonic

    def tick() -> float:
        passing_time.work(1.0)
        return read()

    monkeypatch.setattr(passing_time, "monotonic", tick)


def _pair(path: str, old: str, new: str) -> SourceRevisionPair:
    return SourceRevisionPair(
        path=path, old_path=path, new_path=path, old_text=old, new_text=new, hunks=()
    )


def _api(kind: str) -> dict[str, Any]:
    """An API schema with ten components, each of which is compared by itself."""
    schemas = {f"S{n}": {"type": kind} for n in range(10)}
    return {"openapi": "3.0.3", "paths": {}, "components": {"schemas": schemas}}


def test_a_yaml_document_is_stopped_at_the_node_where_the_time_ends() -> None:
    """It was asked of no document, and no budget of one bounds how long each node takes."""
    # Once before the document, and at its root, its key, its list, and the three items of it.
    text = "a: [1, 2, 3]\n"
    assert load_document("a.yaml", text, Deadline(8.0)) == {"a": [1, 2, 3]}
    for seconds in (0.0, 1.0, 4.0, 7.0):
        with pytest.raises(DocumentError, match="time limit"):
            load_document("a.yaml", text, Deadline(seconds))
    assert load_document("a.yaml", text) == {"a": [1, 2, 3]}


@pytest.mark.parametrize(("path", "text"), [("a.json", '{"a": 1}'), ("a.toml", "a = 1\n")])
def test_no_document_is_read_once_the_time_is_spent(path: str, text: str) -> None:
    assert load_document(path, text, Deadline(2.0)) == {"a": 1}
    with pytest.raises(DocumentError, match="time limit"):
        load_document(path, text, Deadline(1.0))


def test_a_toml_document_read_before_it_is_parsed_is_stopped_where_the_time_ends() -> None:
    """One that two counts of its characters do not tell apart is read before `tomllib` parses it,
    and the time is asked at each header and each key."""
    # Once before the document, and at its key `a`, its header, and its key `c`.
    text = "a = '" + "." * 40 + "'\n[b]\nc = 1\n"
    assert load_document("a.toml", text, Deadline(5.0)) == {"a": "." * 40, "b": {"c": 1}}
    for seconds in (1.0, 2.0, 3.0, 4.0):
        with pytest.raises(DocumentError, match="time limit"):
            load_document("a.toml", text, Deadline(seconds))


def test_a_comparison_is_stopped_where_the_time_ends() -> None:
    old, new = _api("string"), _api("integer")
    deltas, _ = compare_documents("a.yaml", old, new, "openapi", Deadline(11.0))
    assert len(deltas) == 10
    with pytest.raises(DocumentError, match="time limit"):
        compare_documents("a.yaml", old, new, "openapi", Deadline(10.0))
    before, after = ({f"k{n}": value for n in range(10)} for value in (0, 1))
    deltas, _ = compare_settings("a.yaml", before, after, Deadline(11.0))
    assert len(deltas) == 10
    with pytest.raises(DocumentError, match="time limit"):
        compare_settings("a.yaml", before, after, Deadline(10.0))


VALUES = _pair("values.yaml", "a: 1\n", "a: 2\n")
MARKED = _pair("api.yaml", "openapi: 3.0.3\npaths: {}\n", "openapi: 3.1.0\npaths: {}\n")
UNMARKED = _pair("api.json", json.dumps({"paths": {}, "openapi": "3.0.3"}), "{}")


def test_a_document_left_unread_is_said_to_be_so() -> None:
    """One whose text says that it is an API schema is a finding of its own, as one past any other
    budget is. Whether another is a schema cannot be told, so it is not counted as none."""
    result = analyze_schemas([VALUES, MARKED, UNMARKED], Deadline(0.0))
    assert (result.out_of_time, result.parse_incomplete, result.not_schema) == (2, 1, 0)
    assert result.analyzed_paths == ["api.yaml"]
    assert [item.kind for item in result.deltas] == ["document_parse_incomplete"]
    assert result.warnings == [
        "Could not parse the API schema 'api.yaml' within its budgets.",
        "2 changed YAML and JSON file(s) were not read, since the changed documents took more than "
        "120 seconds.",
    ]
    result = analyze_schemas([VALUES, MARKED, UNMARKED])
    assert (result.out_of_time, result.parse_incomplete, result.not_schema) == (0, 0, 1)


def test_the_documents_read_before_the_time_ends_are_compared() -> None:
    # The first takes four checks a side, and the second is stopped within its first.
    result = analyze_schemas([VALUES, MARKED], Deadline(11.0))
    assert (result.out_of_time, result.parse_incomplete, result.not_schema) == (0, 1, 1)


def test_a_schema_whose_comparison_is_stopped_is_left_unread_whole() -> None:
    """The changes found by then are some of them, and which depends on the machine."""
    old, new = (json.dumps(_api(kind)) for kind in ("string", "integer"))
    result = analyze_schemas([_pair("api.json", old, new)], Deadline(8.0))
    assert [item.kind for item in result.deltas] == ["document_parse_incomplete"]
    assert (result.out_of_time, result.parse_incomplete, result.not_schema) == (0, 1, 0)


def test_a_configuration_file_past_the_time_is_a_finding() -> None:
    """Its repository asked for it, so it is one whatever it holds and wherever it was stopped."""
    changed = _pair("app.json", json.dumps({"a": 1, "b": 1}), json.dumps({"a": 2, "b": 2}))
    # Read, and stopped as its second value is compared.
    for seconds in (0.0, 2.0, 4.0):
        result = analyze_settings([changed], Deadline(seconds))
        assert [item.kind for item in result.deltas] == ["config_parse_incomplete"]
        assert result.parse_incomplete == 1
    assert len(analyze_settings([changed], Deadline(5.0)).deltas) == 2
