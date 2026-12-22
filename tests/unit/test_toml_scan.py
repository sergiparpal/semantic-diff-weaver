"""What `tomllib` would build of a TOML document, counted before it parses it."""

from __future__ import annotations

import tomllib
from typing import Any

import pytest

from semantic_diff_weaver.ast_diff.limits import Deadline
from semantic_diff_weaver.schema_diff import toml_scan
from semantic_diff_weaver.schema_diff.load import (
    MAX_DOCUMENT_DEPTH,
    MAX_DOCUMENT_NODES,
    DocumentError,
    load_document,
)
from semantic_diff_weaver.schema_diff.toml_scan import read_refusal, toml_refusal

BIG = 10**9


def _counted(value: Any, depth: int = 0) -> tuple[int, int]:
    """The nodes that the copy of `load.py` counts in a parsed value, and the depth of the deepest."""
    if isinstance(value, dict):
        children: Any = value.values()
    elif isinstance(value, list):
        children = value
    else:
        children = ()
    nodes, deepest = 1, depth
    for child in children:
        more, deeper = _counted(child, depth + 1)
        nodes, deepest = nodes + more, max(deepest, deeper)
    return nodes, deepest


DOCUMENTS = {
    "empty": "",
    "comments": "# a.b.c = 1\n\n   # [x.y]\n",
    "scalars": (
        "a = 1\nb = -2.5e3\nc = true\nd = 1979-05-27T07:32:00Z\ne = 07:32:00\nf = inf\n"
        'g = +1_000\nh = \'it.s\'\ni = "a \\"b\\" = [c]"\nj = 0x1F # [k.l] = 1\n'
    ),
    "arrays": "a = [ 1, [2, [3]], [], ]\nb = [\n  # one,\n  'x',\n\n  \"y\", # two\n]\n",
    "inline": "a = {b.c = 1, d = {e = [1, {f = 2}]}, g = {}}\nh={}\n",
    "dotted": "a.b.c = 1\na.b.d = 2\na . 'b' . \"e\" = 3\nx.y = [1, 2]\n",
    "parts of each kind": 'a. b ."c".d.e = 1\nx.\'y\'.z = 2\n1.5 = 3\n[f."g"  .h. i]\n',
    "headers": '[a.b]\nx = 1\n[a]\ny = 2\n[c . d . e]\nz.w = 3\n["c".f]\nv = 4\n',
    "same name": '[a]\nx = 1\n["\\u0061".b]\ny = 2\n[a.c]\n"\\u0074" = 3\n',
    "arrays of tables": (
        "[[a]]\nx = 1\n[[a]]\ny = 2\n[a.b]\nz = 3\n[[a.c]]\nw = 4\n[[a.c]]\n"
        "[[fruit]]\nname = 'apple'\n[[fruit.variety]]\nname = 'red'\n"
        "[[fruit]]\nname = 'banana'\n[[fruit.variety]]\nname = 'plantain'\n[fruit.physical]\n"
        "color = 'yellow'\n"
    ),
    "array below a table": "[a]\n[[a.b]]\n[[a.b]]\nc.d = 1\n[a.b.e]\nf = 1\n",
    "strings": (
        's = """\n[fake.header]\na.b.c = 1\n"""\n'
        "t = '''\n[[x.y]]\n'''\n"
        'u = """two "quotes"\\"\\\n  ""and more"""""\n'
        "v = '''it''''\n"
        'w = """ends with one\\""""\n'
        "[real]\nk = 1\n"
    ),
    "line breaks": "[a]\r\nb.c = 1\r\nd = '''\r\n[e]\r\n'''\r\n",
    "blanks": "  [ a . b ]  # c\n\t k \t= \t1\t\n",
    "no last line break": "a = 1 # one",
}


@pytest.mark.parametrize("text", DOCUMENTS.values(), ids=DOCUMENTS.keys())
def test_a_document_is_counted_as_the_copy_counts_what_tomllib_parses(text: str) -> None:
    nodes, deepest = _counted(tomllib.loads(text))
    assert read_refusal(text, deepest, nodes) is None
    assert read_refusal(text, deepest, nodes - 1) == "nodes"
    if deepest:
        assert read_refusal(text, deepest - 1, BIG) == "depth"
    assert toml_refusal(text, deepest, nodes) is None
    # Each node needs an `=`, a `[`, a `.`, or a comma, and the root none.
    assert nodes <= 1 + sum(text.count(char) for char in "=[.,")


TOML_1_1 = {
    # Line breaks, comments, and a comma after the last pair in an inline table.
    "inline table": ("a = {\n  b = 1, # one\n  c.d = 2,\n}\n", 5, 3),
    "escapes": ('"\\x61\\e" = 1\n["\\x61"]\nb = "\\e"\n', 4, 2),
}


@pytest.mark.parametrize(("text", "nodes", "deepest"), TOML_1_1.values(), ids=TOML_1_1.keys())
def test_toml_1_1_is_counted_too(text: str, nodes: int, deepest: int) -> None:
    assert read_refusal(text, deepest, nodes) is None
    assert read_refusal(text, deepest, nodes - 1) == "nodes"
    assert read_refusal(text, deepest - 1, BIG) == "depth"


def test_names_written_otherwise_reach_the_same_table() -> None:
    """Only the tables that a header or a dotted key makes are nodes, however often it is named."""
    text = '[a.b]\nx = 1\n["a"."b".c]\n[a.\'b\'.d]\n["\\u0061".b.e]\n'
    assert _counted(tomllib.loads(text)) == (7, 3)
    assert read_refusal(text, 3, 7) is None
    assert read_refusal(text, 3, 6) == "nodes"


SYNTAX = {
    "open string": 'a = "b\n',
    "open string at the end": 'a = "b',
    "open multi-line string": 'a = """b\n',
    "open literal multi-line string": "a = '''b\n",
    "open literal key": "'a = 1\n",
    "open header": "[a\n",
    "dot first": "[.a]\n",
    "two dots": "a..b = 1\n",
    "dot last": "a. = 1\n",
    "open array": "a = [ # one",
    "array without commas": 'a = ["b" "c"]\n',
    "inline table without commas": 'a = {b = "c" d = 1}\n',
    "open array header": "[[a]\n",
    "two keys": "a b = 1\n",
    "no equals": "a\n",
    "no value": "a =\n",
    "after a header": "[a] b\n",
    "empty key": "= 1\n",
    "bad character": "@ = 1\n",
    "unknown escape": '"\\q" = 1\n',
    "half of a pair": '"\\uD800" = 1\n',
    "past unicode": '"\\U00110000" = 1\n',
    "table as an array of tables": "[a]\n[[a]]\n",
}


@pytest.mark.parametrize("text", SYNTAX.values(), ids=SYNTAX.keys())
def test_what_tomllib_would_not_read_is_refused_as_such(text: str) -> None:
    """Where a string, a key, or a header does not end as TOML ends one. What a number, a date, or
    a boolean holds is not read, and `tomllib` refuses it after: `a = [1 2]` is not refused."""
    with pytest.raises(tomllib.TOMLDecodeError):
        tomllib.loads(text)
    assert read_refusal(text, MAX_DOCUMENT_DEPTH, MAX_DOCUMENT_NODES) == "syntax"


def test_a_key_or_a_header_is_refused_for_its_depth_as_its_parts_are_read() -> None:
    """Before the next part is read, however many follow: a key of 100,000 parts in 200 KB."""
    for text in (
        "a" + ".a" * 99_999 + " = 1\n",
        "[" + "a." * 99_999 + "a]\n",
        '"a".' * 99_999 + '"a" = 1\n',
    ):
        assert read_refusal(text, MAX_DOCUMENT_DEPTH, MAX_DOCUMENT_NODES) == "depth"
    # Below a header, a dotted key starts as deep as it.
    text = "[" + ".".join("a" * 32) + "]\n" + ".".join("b" * 32) + " = 1\n"
    assert read_refusal(text, 64, BIG) is None
    assert read_refusal("x = 1\n" + text, 63, BIG) == "depth"


def test_an_array_of_tables_is_two_levels_down() -> None:
    """The array, then its element."""
    text = "[[a]]\n[a.b]\nc = 1\n"
    assert tomllib.loads(text) == {"a": [{"b": {"c": 1}}]}
    assert read_refusal(text, 4, BIG) is None
    assert read_refusal(text, 3, BIG) == "depth"


def test_the_time_is_asked_at_each_header_and_key() -> None:
    assert read_refusal("a = 1\n", 64, 100, Deadline(0.0)) == "time"
    assert read_refusal("[a]\n", 64, 100, Deadline(0.0)) == "time"
    assert read_refusal("# a\n\n", 64, 100, Deadline(0.0)) is None


@pytest.fixture
def reads(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The documents that `toml_refusal` reads whole."""
    read: list[str] = []
    whole = toml_scan.read_refusal

    def recorded(text: str, *budgets: Any) -> toml_scan.Refusal | None:
        read.append(text)
        return whole(text, *budgets)

    monkeypatch.setattr(toml_scan, "read_refusal", recorded)
    return read


def test_two_counts_of_characters_let_most_documents_through_unread(reads: list[str]) -> None:
    lines = "a.b.c = 1\n" * 1_000
    assert toml_refusal(lines, 64, 200_000) is None
    # As many dots on a line as half the depth budget, a part more than half of it in a key.
    assert toml_refusal("a = '" + "." * 31 + "'\n", 64, 200_000) is None
    # However long the document is.
    assert toml_refusal("# " + "." * 31 + "x" * 2_000_000 + "\na.b = 1\n", 64, 200_000) is None
    assert reads == []
    assert toml_refusal("a = '" + "." * 32 + "'\n", 64, 200_000) is None
    assert toml_refusal(".".join("a" * 33) + " = 1\n", 64, 200_000) is None
    assert toml_refusal("[" + ".".join("a" * 33) + "]\n", 64, 200_000) is None
    assert len(reads) == 3


def test_a_document_of_as_many_such_characters_as_the_node_budget_is_read(
    reads: list[str],
) -> None:
    # Its root, the key, the array, and its three numbers.
    assert toml_refusal("a = [1,2,3]\n", 64, 5) is None
    assert reads == []
    assert toml_refusal("a = [1,2,3]\n", 64, 4) == "nodes"
    assert len(reads) == 1


@pytest.mark.parametrize(
    ("line", "found"),
    [
        ("." * 32, True),
        ("." * 31, False),
        ("a." * 32, True),
        (".a" * 31 + "\n" + "." * 31, False),
        ("x\n" + "a." * 40 + "\n", True),
        ("\n." + "\n" * 3 + "." * 31 + "\n" + "." * 32, True),
        ("", False),
    ],
    ids=["dots", "one-fewer", "parts", "two-lines", "later-line", "last-line", "none"],
)
def test_a_line_of_many_dots_is_found_on_one_line_alone(line: str, found: bool) -> None:
    assert toml_scan._dotted_line(line, 32) is found


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("a" + ".a" * 64 + " = 1\n", "depth"),
        ("a = [" + "1," * 200_000 + "]\n", "node"),
        ('a = "b\n' + "c." * 40 + "\n", "not JSON, TOML, or YAML"),
    ],
    ids=["depth", "nodes", "syntax"],
)
def test_a_refused_toml_document_is_left_unread(text: str, message: str) -> None:
    with pytest.raises(DocumentError, match=message):
        load_document("a.toml", text)
