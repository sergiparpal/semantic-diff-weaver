"""A function that renames a variable of its own, and the real change that can come beside it.

An outside review of 0.28.1 renamed `item` to `value` throughout a function that sums the positive
items of a list, and the analysis reported a changed boundary and a changed output contract, with
three obligations, where nothing a caller can see had changed. `docs/decisions.md` keeps the probe
under "False findings left for later (2026-12-01)". Nothing but introspection, or the message of an
`UnboundLocalError`, reads the name of a variable each call binds anew, so a body equal to the old
one once those names wear placeholders is a refactor, and features compared under the placeholders
leave a real change beside a rename standing alone.
"""

from __future__ import annotations

import ast
import re

import pytest

from semantic_diff_weaver.ast_diff.compare import (
    compare_symbol,
    only_locals_renamed,
    renamed_apart,
    renamed_locals,
)
from semantic_diff_weaver.ast_diff.extract import (
    LOCAL_PLACEHOLDER,
    extract_symbols,
    local_renaming,
)
from semantic_diff_weaver.ast_diff.types import StructuralDelta, SymbolSnapshot
from semantic_diff_weaver.models import BehaviorCategory, RulesConfig
from semantic_diff_weaver.semantic_candidates import classify_delta
from semantic_diff_weaver.source import SourceHunk

WIDE_HUNK = SourceHunk(id="hunk-001", old_start=1, old_count=400, new_start=1, new_count=400)

# The review's probe. Renaming its `item` changes every comparison, condition, loop, and
# assignment of the body, and nothing a caller can see.
SUM = """def sum_positive(items):
    total = 0
    for item in items:
        if item > 0:
            total += item
    return total
"""
# The same count with the boundary moved: a change the caller sees, since a zero now adds.
BOUNDARY = SUM.replace("item > 0", "item >= 0")


def _renamed(source: str) -> str:
    """The source with its `item` renamed, the parameter `items` left as it is."""
    return re.sub(r"\bitem\b", "value", source)


def _symbol(source: str, name: str) -> SymbolSnapshot:
    return {item.qualified_name: item for item in extract_symbols(source)}[name]


def _compare(old: str, new: str, name: str) -> list[StructuralDelta]:
    return compare_symbol("pkg/mod.py", _symbol(old, name), _symbol(new, name), (WIDE_HUNK,))


def _deltas(old: str, new: str, name: str = "sum_positive") -> list[str]:
    return [item.kind for item in _compare(old, new, name)]


def _rule(delta: StructuralDelta) -> tuple[BehaviorCategory, str]:
    category, _, _, _, _, rule = classify_delta(delta, RulesConfig())
    return category, rule


def _renaming(source: str) -> dict[str, str]:
    function = ast.parse(source).body[0]
    assert isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef))
    return local_renaming(function)


def test_the_names_a_body_binds_wear_placeholders_in_order_of_first_binding() -> None:
    assert _renaming(SUM) == {
        "total": f"{LOCAL_PLACEHOLDER}1",
        "item": f"{LOCAL_PLACEHOLDER}2",
    }


def test_a_parameter_keeps_its_name_since_a_caller_may_pass_it_by_name() -> None:
    assert _renaming("def strip(item):\n    item = item.strip()\n    return item\n") == {}


def test_a_name_that_outlives_the_call_keeps_it() -> None:
    declared = "def count():\n    global total\n    total = 0\n    return total\n"
    assert _renaming(declared) == {}
    captured = (
        "def counter():\n"
        "    total = 0\n"
        "\n"
        "    def add():\n"
        "        nonlocal total\n"
        "        total += 1\n"
        "\n"
        "    add()\n"
        "    return total\n"
    )
    assert "total" not in _renaming(captured)


def test_a_name_another_comparison_reads_keeps_it() -> None:
    """An import's binding, an `except ... as`, and a nested definition's name."""
    source = (
        "def load(text):\n"
        "    import json as loader\n"
        "\n"
        "    value = None\n"
        "    try:\n"
        "        value = loader.loads(text)\n"
        "    except ValueError as error:\n"
        "        return error\n"
        "\n"
        "    def given():\n"
        "        return value\n"
        "\n"
        "    return given()\n"
    )
    assert _renaming(source) == {"value": f"{LOCAL_PLACEHOLDER}1"}


def test_a_name_a_scope_inside_it_binds_keeps_it() -> None:
    """A rename would change which binding the body reads: the lambda's parameter shadows the
    variable around it, and `chosen(item)` passes the one the function bound."""
    source = (
        "def pick(rows):\n    item = 1\n    chosen = lambda item: item\n    return chosen(item)\n"
    )
    assert _renaming(source) == {"chosen": f"{LOCAL_PLACEHOLDER}1"}


def test_a_comprehension_binds_in_a_scope_of_its_own() -> None:
    """Left out however the running Python scopes a comprehension, so that the comparison reads
    the same on every version the project supports."""
    source = "def kept_rows(rows):\n    kept = [row for row in rows if row]\n    return kept\n"
    assert _renaming(source) == {"kept": f"{LOCAL_PLACEHOLDER}1"}


@pytest.mark.parametrize("builtin", ["eval", "exec", "locals", "vars"])
@pytest.mark.parametrize("spelling", ["{builtin}", "builtins.{builtin}"])
def test_a_body_that_reads_its_names_as_data_is_compared_as_written(
    builtin: str, spelling: str
) -> None:
    called = spelling.format(builtin=builtin)
    source = f"def show(text):\n    total = 0\n    return {called}(text)\n"
    assert _renaming(source) == {}


def test_a_match_statement_binds_names_this_renaming_would_leave_behind() -> None:
    source = (
        "def kind_of(row):\n"
        "    total = 0\n"
        "    match row:\n"
        "        case {'n': found}:\n"
        "            return found\n"
        "    return total\n"
    )
    assert _renaming(source) == {}


def test_a_body_that_spells_the_placeholder_is_compared_as_written() -> None:
    source = f"def odd():\n    {LOCAL_PLACEHOLDER}1 = 2\n    return {LOCAL_PLACEHOLDER}1\n"
    assert _renaming(source) == {}


def test_a_symbol_that_binds_nothing_anew_has_no_renaming() -> None:
    assert _renaming("def first(rows):\n    return rows[0]\n") == {}
    assert _symbol("LIMIT = 3\n", "<module>").local_renaming == {}
    assert _symbol("class Cart:\n    size = 3\n", "Cart").local_renaming == {}
    assert _symbol("def first(rows):\n    return rows[0]\n", "first").local_renaming == {}


def test_the_fingerprint_under_the_placeholders_sees_through_a_rename() -> None:
    old, new = _symbol(SUM, "sum_positive"), _symbol(_renamed(SUM), "sum_positive")
    assert old.fingerprint != new.fingerprint
    assert old.fingerprint_without_local_names == new.fingerprint_without_local_names
    assert only_locals_renamed(old, new)


def test_a_message_that_names_the_variable_is_no_rename_of_it() -> None:
    """The names are replaced where a `Name` wears its `id`, so prose keeps what it says."""
    source = (
        "def pick(rows):\n"
        "    item = rows[0]\n"
        "    if item is None:\n"
        '        raise ValueError("no item given")\n'
        "    return item\n"
    )
    old, new = _symbol(source, "pick"), _symbol(_renamed(source), "pick")
    assert old.fingerprint_without_local_names != new.fingerprint_without_local_names
    assert not only_locals_renamed(old, new)
    assert _deltas(source, _renamed(source), "pick") == ["raise_change"]


def test_a_renamed_variable_is_a_refactor_with_nothing_material() -> None:
    (delta,) = _compare(SUM, _renamed(SUM), "sum_positive")
    assert delta.kind == "structural_refactor"
    assert delta.metadata["materiality"] == 0.0
    assert delta.metadata["locals_renamed"] is True
    assert (delta.old, delta.new) == ("item", "value")
    assert _rule(delta) == (BehaviorCategory.REFACTOR, "SDW-RULE-REFACTOR-LOCALS")


def test_the_variables_the_two_bodies_name_differently_are_paired_in_order() -> None:
    old, new = _symbol(SUM, "sum_positive"), _symbol(_renamed(SUM), "sum_positive")
    assert renamed_locals(old, new) == (["item"], ["value"])


def test_a_renamed_parameter_is_a_signature_change() -> None:
    assert _deltas(SUM, SUM.replace("items", "rows")) == ["signature_change", "loop_change"]


def test_a_changed_decorator_is_no_rename() -> None:
    decorated = f"import functools\n\n\n@functools.cache\n{_renamed(SUM)}"
    assert _deltas(SUM, decorated) == ["decorator_change"]


def test_a_boundary_change_beside_a_rename_stands_alone() -> None:
    """What the caller sees changed is the comparison; the loop and the assignment around it are
    the same code under new names."""
    alone = _deltas(SUM, BOUNDARY)
    assert alone == ["comparison_change", "condition_change"]
    assert _deltas(SUM, _renamed(BOUNDARY)) == alone


def test_a_key_that_changed_with_the_rename_is_no_part_of_it() -> None:
    """`row['item']` become `entry['value']` reads another field of the record, which a test can
    see: the key is a value of its own, not a name the renaming replaces."""
    source = (
        "def count_valid(rows):\n"
        "    kept = 0\n"
        "    for row in rows:\n"
        '        if row["item"]:\n'
        "            kept += 1\n"
        "    return kept\n"
    )
    changed = re.sub(r"\brow\b", "entry", source).replace('"item"', '"value"')
    assert _deltas(source, changed, "count_valid") == ["condition_change"]


def test_a_change_that_binds_the_variables_in_another_order_is_compared_as_written() -> None:
    """Both bodies bind `first` and `second`, in the other order, so the two wear each other's
    placeholders: a condition that reads the same under them says nothing about what runs."""
    old = (
        "def pick(a, b):\n"
        "    first = a\n"
        "    second = b\n"
        "    if first > 0:\n"
        "        return second\n"
        "    return first\n"
    )
    new = (
        "def pick(a, b):\n"
        "    second = b\n"
        "    first = a\n"
        "    if second > 0:\n"
        "        return first\n"
        "    return second\n"
    )
    assert renamed_apart(_symbol(old, "pick"), _symbol(new, "pick"), "conditions") is False
    assert "condition_change" in _deltas(old, new, "pick")


def test_a_name_with_combining_marks_is_renamed_whole() -> None:
    """A name in Hindi or Thai holds vowel signs, which a regular expression's word characters
    leave out: a pattern ending at a word's edge never found one that ends with such a sign."""
    for name in (
        "\u0939\u093f\u0928\u094d\u0926\u0940",
        "\u0e0a\u0e37\u0e48\u0e2d",
        "gr\u00f6\u00dfe",
    ):
        assert name.isidentifier()
        for source in (SUM, BOUNDARY):
            renamed = re.sub(r"\bitem\b", name, source)
            assert _deltas(SUM, renamed) == _deltas(SUM, _renamed(source))


def test_a_body_that_renamed_nothing_is_compared_as_written() -> None:
    old, new = _symbol(SUM, "sum_positive"), _symbol(BOUNDARY, "sum_positive")
    assert old.local_renaming == new.local_renaming
    assert renamed_apart(old, new, "comparisons") is False
    assert not only_locals_renamed(old, new)


def test_every_statement_that_binds_a_name_is_read() -> None:
    """An assignment, a loop, a context manager, an assignment expression, and the targets they
    unpack."""
    source = (
        "async def collect(paths, rows):\n"
        "    first, *rest = rows\n"
        "    kept: int = 0\n"
        "    async for path in paths:\n"
        "        with open(path) as handle:\n"
        "            if (text := handle.read()) :\n"
        "                kept += len(text)\n"
        "    return first, rest, kept\n"
    )
    assert _renaming(source) == {
        "first": f"{LOCAL_PLACEHOLDER}1",
        "rest": f"{LOCAL_PLACEHOLDER}2",
        "kept": f"{LOCAL_PLACEHOLDER}3",
        "path": f"{LOCAL_PLACEHOLDER}4",
        "handle": f"{LOCAL_PLACEHOLDER}5",
        "text": f"{LOCAL_PLACEHOLDER}6",
    }


def test_a_parameter_of_any_kind_keeps_its_name() -> None:
    source = (
        "def call(first, /, second, *rest, named, **other):\n"
        "    first = second\n"
        "    return first, rest, named, other\n"
    )
    assert _renaming(source) == {}


def test_a_symbol_without_the_fingerprint_is_never_read_as_renamed() -> None:
    old, new = _symbol("LIMIT = 3\n", "<module>"), _symbol("LIMIT = 4\n", "<module>")
    assert old.fingerprint_without_local_names is None
    assert not only_locals_renamed(old, new)
    assert renamed_apart(old, new, "assignments") is False


def test_a_body_that_binds_nothing_is_compared_as_written() -> None:
    old = "def first(rows):\n    return rows[0]\n"
    new = "def first(rows):\n    return rows[1]\n"
    assert _symbol(old, "first").local_renaming == {}
    assert renamed_apart(_symbol(old, "first"), _symbol(new, "first"), "returns") is False
    assert _deltas(old, new, "first") == ["return_change"]


def test_every_name_a_nested_definition_binds_is_kept() -> None:
    """A definition nested in the function is walked apart, its imports and handlers included."""
    source = (
        "def outer(rows):\n"
        "    total = 0\n"
        "    found = None\n"
        "\n"
        "    def inner():\n"
        "        import json as total\n"
        "\n"
        "        try:\n"
        "            return total.loads(rows)\n"
        "        except ValueError as found:\n"
        "            return found\n"
        "\n"
        "    kept = [inner() for _ in rows if (seen := _)]\n"
        "    return total, found, kept, seen\n"
    )
    assert _renaming(source) == {"kept": f"{LOCAL_PLACEHOLDER}1"}


def test_a_nested_definition_keeps_every_name_it_stores() -> None:
    """Its loops, context managers, comprehensions, lambdas, and definitions of its own."""
    source = (
        "def outer(paths):\n"
        "    path = None\n"
        "    handle = None\n"
        "    row = None\n"
        "    key = None\n"
        "    label = None\n"
        "\n"
        "    async def inner():\n"
        "        for path in paths:\n"
        "            with open(path) as handle:\n"
        "                rows = [row for row in handle]\n"
        "                pick = lambda key: key\n"
        "\n"
        "                class label:\n"
        "                    pass\n"
        "\n"
        "                return rows, pick\n"
        "\n"
        "    total = 0\n"
        "    return inner, total, path, handle, row, key, label\n"
    )
    assert _renaming(source) == {"total": f"{LOCAL_PLACEHOLDER}1"}
