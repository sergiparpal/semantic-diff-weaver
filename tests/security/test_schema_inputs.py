"""API schemas are untrusted repository content: read under budgets, never constructed into
objects or followed anywhere they point, and redacted and escaped wherever they are shown."""

from __future__ import annotations

import json
import socket
import time
import tracemalloc
from pathlib import Path

import pytest

from semantic_diff_weaver.schema_diff import analyze_schemas
from semantic_diff_weaver.service import analyze
from semantic_diff_weaver.source import SourceRevisionPair
from tests.conftest import git

HEAD = "openapi: 3.0.3\ninfo: {title: Shop, version: '1'}\n"
SIMPLE = HEAD + "paths:\n  /orders:\n    get: {responses: {'200': {description: ok}}}\n"
META = "https://json-schema.org/draft/2020-12/schema"
METHODS = ("get", "put", "post", "delete", "options", "head", "patch", "trace")
# An integer of 4,817 decimal digits, in 4,002 characters: Python reads it, and writes none of more
# than 4,300.
HUGE = "0x" + "f" * 4_000
BACKSLASH = chr(92)


def _long_name(kind: str) -> str:
    """One property named with 400,000 characters above 5,000 of type `kind`: 549 KB of JSON."""
    inner = {f"p{index}": {"type": kind} for index in range(5_000)}
    return json.dumps({"$schema": META, "properties": {"k" * 400_000: {"properties": inner}}})


def _aliased_name(kind: str) -> str:
    """One name of 20,000 characters, which aliases set at each of 26 levels above 600 properties
    of type `kind`: 35 KB of YAML."""
    leaf = ", ".join(f"p{index}: {{type: {kind}}}" for index in range(600))
    lines = [
        f"$schema: {META}",
        f"x-name: &k {'k' * 20_000}",
        f"x-l0: &l0 {{properties: {{{leaf}}}}}",
    ]
    lines += [
        f"x-l{level}: &l{level} {{properties: {{*k : *l{level - 1}}}}}" for level in range(1, 26)
    ]
    return "\n".join([*lines, "properties: {*k : *l25}"]) + "\n"


def _aliased_parameter(required: bool) -> str:
    """A parameter whose `in` holds 20,000 characters, which aliases give each of the eight
    methods of 90 paths: 22 KB of YAML."""
    item = ", ".join(f"{method}: {{parameters: [*p]}}" for method in METHODS)
    lines = [
        HEAD + "x-in: &in " + "q" * 20_000,
        f"x-p: &p {{in: *in, name: id, required: {str(required).lower()}}}",
        f"x-item: &item {{{item}}}",
        "paths:",
        *(f"  /p{index}: *item" for index in range(90)),
    ]
    return "\n".join(lines) + "\n"


def _listed_parameters(route: str = "") -> str:
    """40 parameters whose `in` is a list that holds a string of 1,200 characters, which aliases
    give each of the eight methods of 20 paths, and a route: 3 KB of YAML."""
    parameters = ", ".join(f"{{in: [*s], name: n{index}}}" for index in range(40))
    item = ", ".join(f"{method}: *o" for method in METHODS)
    lines = [
        HEAD + "x-s: &s " + "q" * 1_200,
        f"x-o: &o {{parameters: [{parameters}]}}",
        f"x-item: &item {{{item}}}",
        "paths:",
        *(f"  /p{index}: *item" for index in range(20)),
    ]
    return "\n".join(lines) + f"\n{route}"


def _aliased_scopes(scheme: str) -> str:
    """A security requirement whose aliases repeat a scope of 10,000 characters 1,000 times, at
    three levels of ten: 10 KB of YAML."""
    lines = [
        HEAD + "paths: {}",
        "x-s: &s " + "s" * 10_000,
        f"x-l1: &l1 [{', '.join(['*s'] * 10)}]",
        f"x-l2: &l2 [{', '.join(['*l1'] * 10)}]",
        f"security: [{{{scheme}: [{', '.join(['*l2'] * 10)}]}}]",
    ]
    return "\n".join(lines) + "\n"


def _envelope(repo_factory, old: dict[str, str], new: dict[str, str]) -> dict:
    repo, base, head = repo_factory(old, new)
    envelope = analyze({"repo_path": str(repo), "base_ref": base, "head_ref": head})
    assert envelope["success"] is True
    return envelope


def _parse_incomplete(envelope: dict) -> bool:
    analysis = envelope["analysis"]
    return (
        [item["evidence"][0]["symbol"] for item in analysis["behavior_changes"]] == ["<document>"]
        and {"reason": "parse_incomplete_documents", "count": 1} in analysis["scope"]["omitted"]
        and analysis["summary"]["verdict"] != "pass"
    )


def _levels(count: int, first: str, above: str, line: str = "x-{0}: &{0} {1}") -> str:
    """A node under an anchor and `count` levels above it, each ten aliases of the one below."""
    nodes = [first] + [above.format(", ".join([f"*l{at}"] * 10)) for at in range(count)]
    return "\n".join(line.format(f"l{at}", node) for at, node in enumerate(nodes)) + "\n"


@pytest.mark.parametrize(
    "bomb",
    [
        _levels(8, "[lol, lol]", "[{}]"),
        _levels(6, "{k: 1}", "{{<<: [{}]}}"),
        "x-a: &a {" + ", ".join(["<<: *a"] * 20) + ", k: 1}\n",
        "x-a: !!pairs\n" + _levels(6, "[lol, lol]", "[{}]", "  - {0}: &{0} {1}"),
        "x-a: !!omap\n" + _levels(6, "[lol, lol]", "[{}]", "  - {0}: &{0} {1}"),
        _levels(3, "lol" * 10_000, "[{}]"),
    ],
    ids=["lists", "merge-keys", "merged-into-itself", "pairs", "omap", "long-string"],
)
def test_an_alias_bomb_is_a_schema_left_unread_not_a_hang(repo_factory, bomb: str) -> None:
    """Fewer aliases than their own budget allows, each level of which stands for ten times the one
    below. PyYAML up to 6.0.3 copies the pairs of a mapping at each merge key that names it, twice
    over at one that names the mapping it is in, and what `!!pairs` and `!!omap` hold was written
    whole, so two more levels, in a schema of 670 bytes, took over 1.6 GB before any budget counted
    a node. A long string takes no memory at each of its places, but comparing two revisions took
    time at each, and again at each level of a schema above them: a minute and a half for 1 MB."""
    envelope = _envelope(repo_factory, {"api.yaml": SIMPLE}, {"api.yaml": SIMPLE + bomb})
    assert _parse_incomplete(envelope)


@pytest.mark.parametrize(
    ("name", "text"),
    [
        (
            "api.json",
            '{"openapi": "3.0.3", "paths": {}, "x": ' + "[" * 100_000 + "]" * 100_000 + "}",
        ),
        ("api.yaml", HEAD + "paths: {}\nx: " + "[" * 10_000 + "]" * 10_000 + "\n"),
    ],
    ids=["json", "yaml"],
)
def test_deep_nesting_is_a_schema_left_unread_not_a_crash(
    repo_factory, name: str, text: str
) -> None:
    simple = json.dumps({"openapi": "3.0.3", "paths": {}}) if name.endswith(".json") else SIMPLE
    assert _parse_incomplete(_envelope(repo_factory, {name: simple}, {name: text}))


@pytest.mark.parametrize(
    "schema",
    [
        SIMPLE + f"components: {{schemas: {{Age: {{type: integer, default: {HUGE}}}}}}}\n",
        SIMPLE.replace("get: {", f"get: {{parameters: [{{in: query, name: {HUGE}}}], "),
        SIMPLE + "x-timeout: 1" + ":1" * 3_000 + "\n",
        SIMPLE + "x-timeout: 1" + ":1" * 200 + ".5\n",
        SIMPLE + "x-beta: !!bool maybe\n",
        SIMPLE + 'x-icon: "\\UFFFFFFFF"\n',
    ],
    ids=["value", "parameter-name", "base-60", "base-60-float", "bool-tag", "escape"],
)
def test_a_value_python_cannot_read_or_write_costs_the_schema_not_the_analysis(
    repo_factory, schema: str
) -> None:
    """The error it raises ended the analysis, with nothing said of the code changed beside it."""
    old, new = (
        "def allowed(age):\n    return age >= 18\n",
        "def allowed(age):\n    return age >= 8\n",
    )
    envelope = _envelope(
        repo_factory, {"api.yaml": SIMPLE, "shop.py": old}, {"api.yaml": schema, "shop.py": new}
    )
    analysis = envelope["analysis"]
    assert {item["evidence"][0]["symbol"] for item in analysis["behavior_changes"]} == {
        "<document>",
        "allowed",
    }
    assert {"reason": "parse_incomplete_documents", "count": 1} in analysis["scope"]["omitted"]
    assert "Could not parse the API schema 'api.yaml' within its budgets." in analysis["warnings"]


@pytest.mark.parametrize("name", ["api.json", "api.yaml"])
@pytest.mark.parametrize(
    "shape",
    [
        {"paths": {"/%s": {"get": {"responses": {"200": {"description": "ok"}}}}}},
        {"paths": {"/a": {"get": {"parameters": [{"in": "query", "name": "%s"}]}}}},
        {"components": {"schemas": {"Order": {"type": "string", "default": "%s"}}}},
        {"components": {"schemas": {"Order": {"type": "string", "enum": ["a", "%s"]}}}},
        {"components": {"schemas": {"Order": {"properties": {"%s": {"type": "string"}}}}}},
    ],
    ids=["path", "parameter", "default", "enum", "property"],
)
def test_half_a_surrogate_pair_is_shown_as_its_escape(repo_factory, shape: dict, name: str) -> None:
    """JSON and YAML can hold one as an escape, as an example cut in the middle of an emoji does,
    and UTF-8 writes none, so the analysis ended in an error that blamed the tool's arguments."""
    half = BACKSLASH + "ud83d"
    old, new = (
        json.dumps({"openapi": "3.0.3", **shape}).replace("%s", value)
        for value in ("sale", "sale" + half)
    )
    envelope = _envelope(repo_factory, {name: old}, {name: new})
    json.dumps(envelope, ensure_ascii=False).encode("utf-8")
    assert envelope["analysis"]["scope"]["omitted"] == []
    changes = envelope["analysis"]["behavior_changes"]
    shown = " ".join(item["new"] or "" for change in changes for item in change["evidence"])
    # A value is shown as JSON, where the backslash of the escape is two.
    assert "sale" + half in shown.replace(BACKSLASH * 2, BACKSLASH)


def test_a_python_tag_constructs_nothing(repo_factory, tmp_path: Path) -> None:
    marker = tmp_path / "constructed"
    tagged = SIMPLE + f"x-hook: !!python/object/apply:builtins.open [{str(marker)!r}, 'w']\n"
    envelope = _envelope(repo_factory, {"api.yaml": SIMPLE}, {"api.yaml": tagged})
    assert not marker.exists()
    assert _parse_incomplete(envelope)


SECRETS = {
    "token": "ghp_" + "Q" * 36,
    "key": "sk-" + "Z" * 32,
    "password": "hunter2-correct-horse",
    "bearer": "abcDEF123456789xyz",
}
CREDENTIALED = """openapi: 3.0.3
info: {{title: Shop, version: '1'}}
servers:
  - url: {server}
paths:
  /orders:
    get:
      parameters:
        - name: Authorization
          in: header
          schema: {{type: string, default: "{authorization}"}}
      responses: {{'200': {{description: ok}}}}
components:
  schemas:
    Settings:
      type: object
      example: {{token: "{github}"}}
      properties:
        token: {{type: string, default: "{github}"}}
        key: {{type: string, enum: ["{openai}"]}}
"""


def test_credentials_a_schema_holds_reach_no_output(repo_factory) -> None:
    old = CREDENTIALED.format(
        server=f"https://deploy:{SECRETS['password']}@api.example/v1",
        authorization=f"Bearer {SECRETS['bearer']}",
        github=SECRETS["token"],
        openai=SECRETS["key"],
    )
    new = CREDENTIALED.format(
        server="https://api.example/v2", authorization="none", github="none", openai="none"
    )
    envelope = _envelope(repo_factory, {"api.yaml": old}, {"api.yaml": new})
    kinds = {item["evidence"][0]["kind"] for item in envelope["analysis"]["behavior_changes"]}
    assert {"api_server_change", "schema_default_change", "schema_enum_change"} <= kinds
    shown = json.dumps(envelope)
    assert "[REDACTED]" in shown
    for secret in SECRETS.values():
        assert secret not in shown


def test_a_ref_that_names_a_url_is_never_fetched(repo_factory, monkeypatch) -> None:
    def refused(*args, **kwargs):
        raise AssertionError("an API schema made the analysis open a connection")

    monkeypatch.setattr(socket, "create_connection", refused)
    monkeypatch.setattr(socket, "getaddrinfo", refused)
    monkeypatch.setattr(socket.socket, "connect", refused)
    schema = HEAD + "paths: {}\ncomponents:\n  schemas:\n    Order: {$ref: '%s'}\n"
    envelope = _envelope(
        repo_factory,
        {"api.yaml": schema % "http://127.0.0.1:9/old.yaml#/Order"},
        {"api.yaml": schema % "https://attacker.invalid/new.yaml#/Order"},
    )
    (behavior,) = envelope["analysis"]["behavior_changes"]
    assert behavior["evidence"][0]["kind"] == "schema_ref_change"


def test_a_symlinked_document_is_not_read_and_costs_no_completeness(tmp_path: Path) -> None:
    outside = tmp_path / "secret.yaml"
    outside.write_text(SIMPLE + "x-secret: hunter2-correct-horse\n", encoding="utf-8")
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    (repo / "api.py").write_text("def allowed(x):\n    return x < 5\n", encoding="utf-8")
    link = repo / "openapi.yaml"
    try:
        link.symlink_to(Path("..") / "secret.yaml")
    except OSError:
        pytest.skip("symlink creation is unavailable")
    git(repo, "add", "--all")
    git(repo, "commit", "-q", "-m", "base")
    base = git(repo, "rev-parse", "HEAD")
    link.unlink()
    link.symlink_to(Path("..") / "repo" / ".." / "secret.yaml")
    git(repo, "add", "--all")
    git(repo, "commit", "-q", "-m", "head")
    envelope = analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": "HEAD", "output_format": "json"}
    )
    scope = envelope["scope"]
    assert scope["excluded_counts"] == {"unreadable_document": 1}
    assert scope["truncated"] is False and scope["analyzed_files"] == []
    assert envelope["summary"]["verdict"] == "pass"
    assert "hunter2" not in json.dumps(envelope)


def test_controls_and_markdown_in_a_route_are_shown_escaped(repo_factory) -> None:
    route = "/orders/\u001b[31m\u202e**bold**[link](javascript:alert)````"
    old = json.dumps(
        {"openapi": "3.0.3", "paths": {route: {"get": {"responses": {"200": {}}}}}}, indent=2
    )
    new = json.dumps({"openapi": "3.0.3", "paths": {}}, indent=2)
    envelope = _envelope(repo_factory, {"api.json": old}, {"api.json": new})
    (behavior,) = envelope["analysis"]["behavior_changes"]
    assert behavior["evidence"][0]["symbol"] == f"GET {route}"
    markdown = envelope["markdown"]
    assert "\u001b" not in markdown and "\u202e" not in markdown
    assert r"\u001b" in markdown and r"\u202e" in markdown
    # The symbol is a code span its own four backticks cannot close, and the evidence's fence
    # below stays whole: neither lets the route's Markdown out.
    shown = route.replace(chr(0x1B), r"\u001b").replace(chr(0x202E), r"\u202e")
    (line,) = (line for line in markdown.splitlines() if "Evidence `ev-" in line)
    assert line.endswith(f"— ````` GET {shown} `````")
    fences = [item.strip() for item in markdown.splitlines() if item.lstrip().startswith("````")]
    assert fences == ["````text", "````"]


# Their memory and their coverage traced, the two take about 15 seconds of CI's slowest leg when one
# process runs the tests, and four do. With other programs loading the machine too, the second came
# within a fifth of a second of the default 30 on 2026-12-19.
@pytest.mark.timeout(120)
@pytest.mark.parametrize("shape", ["long-name", "aliased-name"])
def test_a_long_name_above_many_properties_is_compared_in_memory_linear_in_the_schema(
    repo_factory, shape: str
) -> None:
    """Each change kept its whole place and the path of names down to it, so a property name of
    400,000 characters above 5,000 properties whose type changed, in a schema of 549 KB, took the
    analysis 407 MB, and a name of 20,000 characters that aliases set at 26 levels above 600
    properties, in one of 35 KB, took it 536 MB."""
    name, build = ("api.json", _long_name) if shape == "long-name" else ("api.yaml", _aliased_name)
    repo, base, head = repo_factory({name: build("string")}, {name: build("integer")})
    tracemalloc.start()
    try:
        envelope = analyze({"repo_path": str(repo), "base_ref": base, "head_ref": head})
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < 40_000_000
    analysis = envelope["analysis"]
    assert (
        f"Only the first changes of the API schema {name!r} were compared."
        in (analysis["warnings"])
    )
    # A test is asked to send the fields whose type changed, each named by the path down to it,
    # which opens with the long name as far as a quote goes.
    titles = [item["title"] for item in analysis["test_obligations"]]
    assert titles and all(f"`{'k' * 100}" in title for title in titles)


def _traced(repo_factory, old: str, new: str) -> tuple[dict, int]:
    """The analysis of one schema's change, and the most memory it took. The schemas are small,
    since PyYAML reads a long string a character at a time, which takes seconds once the memory and
    the coverage are traced."""
    repo, base, head = repo_factory({"api.yaml": old}, {"api.yaml": new})
    request = {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}
    tracemalloc.start()
    try:
        analysis = analyze(request)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert analysis["success"] is True
    return analysis, peak


def test_a_parameter_that_aliases_give_every_operation_is_keyed_in_memory_linear_in_the_schema(
    repo_factory,
) -> None:
    """Each operation keyed its parameters by the text of where each goes and its name, so a
    parameter whose `in` holds 20,000 characters, which aliases give the 720 operations of a schema
    of 22 KB, took the analysis 32 MB."""
    analysis, peak = _traced(repo_factory, _aliased_parameter(False), _aliased_parameter(True))
    assert peak < 10_000_000
    warning = "Only the first changes of the API schema 'api.yaml' were compared."
    assert warning in analysis["warnings"]
    # Each operation's parameter became required, and is named as far as a quote goes.
    evidence = [item["evidence"][0] for item in analysis["behavior_changes"]]
    assert evidence and all(item["kind"] == "api_parameter_required_change" for item in evidence)
    titles = [item["title"] for item in analysis["test_obligations"]]
    assert titles and all(f"`parameter {'q' * 100}" in title for title in titles)


def test_parameters_that_are_no_strings_are_keyed_in_memory_linear_in_the_schema(
    repo_factory,
) -> None:
    """What is no string is written as text, and one copy of it serves every operation that aliases
    give it. One for each, in a schema of 3 KB, took the analysis 20 MB."""
    added = "  /added: {get: {responses: {'200': {description: ok}}}}\n"
    analysis, peak = _traced(repo_factory, _listed_parameters(), _listed_parameters(added))
    assert peak < 10_000_000
    (behavior,) = analysis["behavior_changes"]
    assert behavior["evidence"][0]["kind"] == "api_operation_added"


def test_a_security_requirement_that_aliases_fill_is_shown_in_memory_linear_in_the_schema(
    repo_factory,
) -> None:
    """A value that holds names alone, as what an operation requires of its callers does, was
    written whole as JSON before it was cut to what is shown, so a security requirement whose
    aliases repeat a scope of 10,000 characters 1,000 times, in a schema of 10 KB, took the analysis
    20 MB."""
    analysis, peak = _traced(repo_factory, _aliased_scopes("basic"), _aliased_scopes("oauth"))
    assert peak < 10_000_000
    (behavior,) = analysis["behavior_changes"]
    evidence = behavior["evidence"][0]
    assert evidence["kind"] == "api_security_change"
    assert evidence["new"] == 'global security: [{"oauth": [[["' + "s" * 268


def test_what_aliases_repeat_is_written_as_text_once(repo_factory) -> None:
    """A key that is no string, and a value that JSON has no form for, are compared by their text,
    which was written at each of their places: 7,500 bytes that aliases set 750 times as both, in a
    schema of 10 KB, took the analysis 94 MB."""
    data = [
        f"x-data: &data !!binary {'A' * 10_000}",
        "x-l0: &l0 {*data : *data}",
        f"x-l1: &l1 [{', '.join(['*l0'] * 30)}]",
        f"x-l2: [{', '.join(['*l1'] * 25)}]",
    ]
    added = "  /added: {get: {responses: {'200': {description: ok}}}}\n"
    old = "\n".join([*data, SIMPLE])
    analysis, peak = _traced(repo_factory, old, old + added)
    assert peak < 10_000_000
    (behavior,) = analysis["behavior_changes"]
    assert behavior["evidence"][0]["kind"] == "api_operation_added"


def test_the_search_for_a_schema_marker_is_linear() -> None:
    """A document that does not parse is searched for the key a schema opens with. Blank lines
    by the hundred thousand once made that search quadratic: minutes, where it now takes
    milliseconds."""
    text = "\n" * 300_000 + "["
    pair = SourceRevisionPair(
        path="api.yaml",
        old_path="api.yaml",
        new_path="api.yaml",
        old_text="{}",
        new_text=text,
        hunks=(),
        has_old_side=True,
    )
    started = time.perf_counter()
    result = analyze_schemas([pair])
    assert time.perf_counter() - started < 5
    assert result.not_schema == 1
