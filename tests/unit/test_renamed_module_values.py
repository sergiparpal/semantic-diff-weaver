"""A module value renamed to the same value, and the code that reads it under its new name.

In a field analysis, `STAPLE = None` became `UNCOUNTED = None`, and every function that read the
name was changed to match. The analysis reported three output contract changes at those functions,
which the user called false positives: each reads the same value and returns what it returned. A
body equal to the old one once each module value it reads wears a placeholder of its value, where
the file renamed that value throughout, is a refactor. Two names of one value that both files still
mention are no rename, nor is a name bound twice, whose value is not one.
"""

from __future__ import annotations

import ast
import sys

import pytest

from semantic_diff_weaver.ast_diff.compare import (
    compare_symbol,
    only_values_renamed,
    renamed_values,
)
from semantic_diff_weaver.ast_diff.extract import extract_symbols, module_values
from semantic_diff_weaver.ast_diff.types import StructuralDelta, SymbolSnapshot
from semantic_diff_weaver.models import BehaviorCategory, RulesConfig
from semantic_diff_weaver.semantic_candidates import classify_delta
from semantic_diff_weaver.source import SourceHunk

WIDE_HUNK = SourceHunk(id="hunk-001", old_start=1, old_count=400, new_start=1, new_count=400)

# The field's shape: a sentinel and two functions that read it.
FRIDGE = '''STAPLE = None  # sentinel count meaning "pantry staple, never runs out"


def is_available(count) -> bool:
    """True when an ingredient can be used: staples always, others when > 0."""
    return count is STAPLE or count > 0


def consume_one(count):
    """Decrement one portion. Staples are untouched; counts never go negative."""
    if count is STAPLE:
        return STAPLE
    return max(0, count - 1)
'''
# The same module with the sentinel renamed, its comment and the docstrings reworded.
RENAMED = (
    FRIDGE.replace(
        '"pantry staple, never runs out"', "not counted, and it stays until the user says"
    )
    .replace("STAPLE", "UNCOUNTED")
    .replace("staples always, others when > 0", "not counted, or a count above 0")
)


def _symbols(source: str) -> dict[str, SymbolSnapshot]:
    return {item.qualified_name: item for item in extract_symbols(source)}


def _compare(old: str, new: str, name: str) -> list[StructuralDelta]:
    before, after = _symbols(old), _symbols(new)
    renamed = renamed_values(before["<module>"], after["<module>"])
    return compare_symbol("pkg/mod.py", before[name], after[name], (WIDE_HUNK,), renamed=renamed)


def _rule(delta: StructuralDelta) -> tuple[BehaviorCategory, str]:
    category, _, _, _, _, rule = classify_delta(delta, RulesConfig())
    return category, rule


def _renamed(old: str, new: str) -> dict[str, str]:
    return renamed_values(_symbols(old)["<module>"], _symbols(new)["<module>"])


@pytest.mark.parametrize("name", ["is_available", "consume_one"])
def test_a_reader_of_a_renamed_value_is_a_refactor(name: str) -> None:
    (delta,) = _compare(FRIDGE, RENAMED, name)

    assert delta.kind == "structural_refactor"
    assert (delta.old, delta.new) == ("STAPLE", "UNCOUNTED")
    assert delta.metadata["module_names_renamed"] is True
    assert delta.metadata["materiality"] == 0.0
    assert _rule(delta) == (BehaviorCategory.REFACTOR, "SDW-RULE-REFACTOR-MODULE-NAMES")


def test_the_module_that_renamed_its_value_keeps_its_change() -> None:
    # A public name that left the module may be imported elsewhere.
    deltas = _compare(FRIDGE, RENAMED, "<module>")

    assert deltas
    assert not any(item.metadata.get("module_names_renamed") for item in deltas)


def test_a_reader_that_also_changed_keeps_its_change() -> None:
    changed = RENAMED.replace("count > 0", "count >= 0")

    deltas = _compare(FRIDGE, changed, "is_available")

    assert "comparison_change" in {item.kind for item in deltas}
    assert not any(item.metadata.get("module_names_renamed") for item in deltas)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        pytest.param(FRIDGE, RENAMED.replace("UNCOUNTED = None", "UNCOUNTED = 0"), id="new-value"),
        pytest.param(
            FRIDGE,
            RENAMED + "\n\ndef old_name():\n    return STAPLE\n",
            id="old-name-still-read",
        ),
        pytest.param(
            FRIDGE + "\n\ndef shadow(UNCOUNTED):\n    return UNCOUNTED\n",
            RENAMED + "\n\ndef shadow(other):\n    return other\n",
            id="new-name-mentioned-before",
        ),
        pytest.param(
            FRIDGE + "\nSPARE = None\n",
            RENAMED.replace("UNCOUNTED = None", "UNCOUNTED = None\nEXTRA = None"),
            id="two-names-left-and-came",
        ),
        pytest.param(
            FRIDGE + "\n\ndef reset():\n    global STAPLE\n    STAPLE = 0\n",
            RENAMED + "\n\ndef reset():\n    global UNCOUNTED\n    UNCOUNTED = 0\n",
            id="bound-twice",
        ),
    ],
)
def test_no_rename_unless_one_name_left_and_one_came_for_one_value(old: str, new: str) -> None:
    deltas = _compare(old, new, "is_available")

    assert _renamed(old, new) == {}
    assert not any(item.metadata.get("module_names_renamed") for item in deltas)


def test_two_names_of_one_value_that_both_files_keep_are_no_rename() -> None:
    # Two settings that are both 0.05 may mean two different things.
    old = "SLACK = 0.05\nALPHA = 0.05\n\n\ndef margin(x):\n    return x + SLACK\n"
    new = "SLACK = 0.05\nALPHA = 0.05\n\n\ndef margin(x):\n    return x + ALPHA\n"

    deltas = _compare(old, new, "margin")

    assert _renamed(old, new) == {}
    assert not any(item.metadata.get("module_names_renamed") for item in deltas)
    before, after = _symbols(old)["margin"], _symbols(new)["margin"]
    # Equal under the placeholders, but neither name was renamed.
    assert before.fingerprint_without_value_names == after.fingerprint_without_value_names
    assert not only_values_renamed(before, after, {"SPARE": "SPARED"})


def test_a_class_that_reads_a_renamed_value_is_a_refactor() -> None:
    old = "LIMIT = 3\n\n\nclass Queue:\n    size = LIMIT\n"
    new = "MAX_ITEMS = 3\n\n\nclass Queue:\n    size = MAX_ITEMS\n"

    (delta,) = _compare(old, new, "Queue")

    assert _rule(delta) == (BehaviorCategory.REFACTOR, "SDW-RULE-REFACTOR-MODULE-NAMES")


def test_a_default_that_reads_a_renamed_value_is_compared_as_it_is() -> None:
    # A default is part of the signature, which shows the name a caller sees in help().
    old = "LIMIT = 3\n\n\ndef take(n=LIMIT):\n    return n + LIMIT\n"
    new = "MAX_ITEMS = 3\n\n\ndef take(n=MAX_ITEMS):\n    return n + MAX_ITEMS\n"

    deltas = _compare(old, new, "take")

    assert _renamed(old, new) == {"LIMIT": "MAX_ITEMS"}
    assert not any(item.metadata.get("module_names_renamed") for item in deltas)


def test_a_body_that_also_renames_its_locals_is_compared_as_it_is() -> None:
    old = "LIMIT = 3\n\n\ndef take(items):\n    total = LIMIT\n    return total\n"
    new = "MAX_ITEMS = 3\n\n\ndef take(items):\n    count = MAX_ITEMS\n    return count\n"

    deltas = _compare(old, new, "take")

    assert not any(item.metadata.get("module_names_renamed") for item in deltas)


def test_a_symbol_that_reads_no_module_value_has_no_placeholder_fingerprint() -> None:
    symbols = _symbols("LIMIT = 3\n\n\ndef twice(x):\n    return 2 * x\n")

    assert symbols["twice"].values_read == {}
    assert symbols["twice"].fingerprint_without_value_names is None
    assert symbols["<module>"].module_values.keys() == {"LIMIT"}
    assert symbols["<module>"].values_read == {}


def _values(source: str) -> set[str]:
    return set(module_values(ast.parse(source))[0])


@pytest.mark.parametrize(
    "binding",
    [
        pytest.param("X += 1", id="augmented"),
        pytest.param("del X", id="deleted"),
        pytest.param("for X in []:\n    pass", id="loop-target"),
        pytest.param("with open('f') as X:\n    pass", id="with-target"),
        pytest.param("if (X := 2):\n    pass", id="walrus"),
        pytest.param("def f(X):\n    return X", id="parameter"),
        pytest.param("import os as X", id="import"),
        pytest.param("def X():\n    pass", id="function"),
        pytest.param("class X:\n    pass", id="class"),
        pytest.param("try:\n    pass\nexcept OSError as X:\n    pass", id="caught"),
        pytest.param("def f():\n    global X", id="global"),
        pytest.param("match 1:\n    case X:\n        pass", id="capture"),
        pytest.param("match []:\n    case [*X]:\n        pass", id="star-capture"),
        pytest.param("match {}:\n    case {**X}:\n        pass", id="mapping-rest"),
        pytest.param("X = 2", id="assigned-again"),
    ],
)
def test_a_name_bound_twice_is_no_module_value(binding: str) -> None:
    assert _values(f"X = 1\nY = 1\n{binding}\n") == {"Y"}


@pytest.mark.skipif(sys.version_info < (3, 12), reason="type parameters came in Python 3.12")
def test_a_type_parameter_binds_its_name() -> None:
    assert _values("X = 1\nY = 1\ndef f[X](a: X) -> X:\n    return a\n") == {"Y"}


def test_a_mapping_pattern_without_a_rest_binds_nothing() -> None:
    assert _values("X = 1\nmatch {}:\n    case {'k': 1}:\n        pass\n") == {"X"}


def test_module_values_are_plain_top_level_bindings_of_any_value() -> None:
    source = (
        "A = None\nB: int = 2\nC = {'k': [1]}\n__version__ = '1'\nD = E = 3\n"
        "if True:\n    F = 4\nG: int\n"
    )

    values, mentioned = module_values(ast.parse(source))

    assert values.keys() == {"A", "B", "C"}
    assert {"A", "D", "E", "F", "G", "int"} <= mentioned
    assert module_values(ast.parse("import os\n")) == ({}, frozenset())
    assert module_values(ast.parse("X = 1\nX = 2\n")) == ({}, frozenset())


@pytest.mark.parametrize(
    "mention",
    [
        pytest.param("def UNCOUNTED():\n    pass", id="definition"),
        pytest.param("def f(UNCOUNTED=1):\n    pass", id="parameter"),
        pytest.param("x = object()\nx.UNCOUNTED", id="attribute"),
        pytest.param("print(UNCOUNTED=1)", id="keyword"),
        pytest.param("from UNCOUNTED import y", id="module-imported-from"),
        pytest.param("import y.UNCOUNTED", id="import"),
        pytest.param("import y as UNCOUNTED", id="import-alias"),
        pytest.param("match 1:\n    case int(UNCOUNTED=2):\n        pass", id="class-pattern"),
        pytest.param("__all__ = ['UNCOUNTED']", id="all"),
    ],
)
def test_a_name_the_old_file_mentioned_in_any_role_is_no_new_name(mention: str) -> None:
    old = FRIDGE + "\n" + mention + "\n"

    assert _renamed(old, RENAMED) == {}
    assert _renamed(FRIDGE, RENAMED) == {"STAPLE": "UNCOUNTED"}
