"""Branch-level coverage for the AST extraction, matching, and comparison algorithms.

These paths are only reachable through unusual-but-real Python: async constructs, overload-like
duplicate definitions, cross-file moves, ambiguous near-ties, and the immutable safety budgets.
"""

from __future__ import annotations

import ast
from dataclasses import replace

import pytest

from semantic_diff_weaver.ast_diff import limits
from semantic_diff_weaver.ast_diff.analyze import _drop_redundant_module_deltas, analyze_ast
from semantic_diff_weaver.ast_diff.compare import (
    compare_symbol,
    make_structural_delta,
    optional_additions,
)
from semantic_diff_weaver.ast_diff.extract import (
    AstResourceLimit,
    body_without_docstring,
    default_map,
    extract_symbols,
    unparse_redacted,
)
from semantic_diff_weaver.ast_diff.limits import AstBudget, Deadline
from semantic_diff_weaver.ast_diff.match import (
    match_cross_file_symbols,
    match_symbols,
    symbol_similarity,
)
from semantic_diff_weaver.ast_diff.types import StructuralDelta
from semantic_diff_weaver.source import SourceHunk, SourceRevisionPair

WIDE_HUNK = SourceHunk(id="hunk-001", old_start=1, old_count=400, new_start=1, new_count=400)


def _budget(**overrides: object) -> AstBudget:
    base = AstBudget.default()
    fields = {
        "max_nodes_per_file": base.max_nodes_per_file,
        "max_depth": base.max_depth,
        "max_symbols_per_file": base.max_symbols_per_file,
        "max_source_bytes_per_version": base.max_source_bytes_per_version,
        "max_source_bytes_total": base.max_source_bytes_total,
        "max_extracted_symbols_total": base.max_extracted_symbols_total,
        "analysis_timeout_seconds": base.analysis_timeout_seconds,
    }
    fields.update(overrides)
    return AstBudget(**fields)  # type: ignore[arg-type]


def _pair(old: str | None, new: str | None, path: str = "m.py") -> SourceRevisionPair:
    return SourceRevisionPair(
        path=path,
        old_path=path if old is not None else None,
        new_path=path if new is not None else None,
        old_text=old,
        new_text=new,
        hunks=(WIDE_HUNK,),
    )


def _symbols(source: str) -> dict[str, object]:
    return {item.qualified_name: item for item in extract_symbols(source)}


def test_unparse_redacted_renders_a_missing_node_as_none() -> None:
    assert unparse_redacted(None) == "None"


def test_unparse_redacted_falls_back_to_the_node_type_when_unparsing_fails() -> None:
    # A Call with no func cannot be unparsed; the name must still be safe to report.
    assert unparse_redacted(ast.Call()) == "Call"


def test_body_without_docstring_drops_only_a_leading_string_expression() -> None:
    with_doc = ast.parse('"""doc."""\nx = 1\n').body
    without_doc = ast.parse("x = 1\n").body
    assert len(body_without_docstring(with_doc)) == 1
    assert len(body_without_docstring(without_doc)) == 1


def test_a_snapshot_records_the_lines_its_docstring_spans() -> None:
    source = (
        '"""The module."""\n'
        "X = 1\n"
        "class C:\n"
        '    """A class,\n'
        '    on two lines."""\n'
        "    def m(self):\n"
        "        return 1\n"
        "def f():\n"
        '    f"{X} is no docstring"\n'
        "    return X\n"
        "def g():\n"
        "    x = 'a string, not first'\n"
        "    return x\n"
    )
    symbols = _symbols(source)
    lines = {name: item.docstring_lines for name, item in symbols.items()}  # type: ignore[attr-defined]
    assert lines == {"<module>": (1, 1), "C": (4, 5), "C.m": None, "f": None, "g": None}


def test_node_budget_rejects_an_oversized_tree() -> None:
    with pytest.raises(AstResourceLimit):
        extract_symbols("x = 1\n" * 50, _budget(max_nodes_per_file=10))


def test_a_module_as_large_as_real_ones_is_read_by_default() -> None:
    """burgess keeps its engine in a module of 58,860 nodes, and redis-py its commands in one of
    52,362: a limit of 50,000 left both unread."""
    source = "".join(
        f"def f{index}(a, b):\n    return [a + b, a - b, a * b, a / b, a < b]\n"
        for index in range(1_600)
    )
    assert sum(1 for _ in ast.walk(ast.parse(source))) > 58_860
    assert len(extract_symbols(source)) == 1_601


def test_depth_budget_rejects_a_deeply_nested_expression() -> None:
    with pytest.raises(AstResourceLimit):
        extract_symbols("x = " + "[" * 30 + "]" * 30 + "\n", _budget(max_depth=5))


def test_symbol_budget_rejects_too_many_definitions() -> None:
    source = "".join(f"def f{index}():\n    pass\n" for index in range(10))
    with pytest.raises(AstResourceLimit):
        extract_symbols(source, _budget(max_symbols_per_file=3))


def test_aggregate_source_byte_budget_marks_the_file_incomplete() -> None:
    result = analyze_ast([_pair("x = 1\n", "x = 2\n")], _budget(max_source_bytes_total=1))
    assert result.resource_limited_files == 1


def test_aggregate_symbol_budget_marks_the_file_incomplete() -> None:
    source = "".join(f"def f{index}():\n    pass\n" for index in range(5))
    result = analyze_ast([_pair(source, source + "\n")], _budget(max_extracted_symbols_total=1))
    assert result.resource_limited_files == 1


def test_keyword_only_defaults_are_captured_and_bare_keyword_only_args_are_not() -> None:
    node = ast.parse("def f(*, a=1, b):\n    pass\n").body[0]
    assert isinstance(node, ast.FunctionDef)
    assert default_map(node) == {"a": "1"}


def test_async_and_annotated_constructs_are_extracted_as_features() -> None:
    source = (
        "async def run(flag: bool):\n"
        "    total: int = 0\n"
        "    total += 1\n"
        "    async with open('f') as handle:\n"
        "        async for item in handle:\n"
        "            assert item\n"
        "    value = 1 if flag else 2\n"
        "    return value\n"
    )
    symbol = _symbols(source)["run"]
    features = symbol.features  # type: ignore[attr-defined]
    assert symbol.kind == "async_function"  # type: ignore[attr-defined]
    assert features["contexts"] and features["loops"]
    assert len(features["conditions"]) >= 2
    assert features["assignments"]


def test_nested_definitions_do_not_leak_into_the_enclosing_symbol_body() -> None:
    source = "def outer():\n    def inner():\n        raise ValueError('inner')\n    return inner\n"
    symbols = _symbols(source)
    assert symbols["outer"].features["raises"] == ()  # type: ignore[attr-defined]
    assert symbols["outer.inner"].features["raises"]  # type: ignore[attr-defined]


def test_decorator_change_is_reported_independently_of_the_body() -> None:
    result = analyze_ast(
        [_pair("@cache\ndef f():\n    return 1\n", "@retry\ndef f():\n    return 1\n")]
    )
    assert "decorator_change" in {item.kind for item in result.deltas}


def test_comparing_two_absent_symbols_yields_no_delta() -> None:
    assert compare_symbol("m.py", None, None, (WIDE_HUNK,)) == []


def test_a_delta_without_either_side_is_labelled_unknown() -> None:
    delta = make_structural_delta("m.py", None, None, "m.py#hunk-001", "kind", None, None)
    assert delta.symbol == "<unknown>"


def test_symbols_of_different_kinds_never_correlate() -> None:
    function = _symbols("def shared():\n    return 1\n")["shared"]
    klass = _symbols("class shared:\n    value = 1\n")["shared"]
    assert symbol_similarity(function, klass) == 0.0  # type: ignore[arg-type]


def test_overload_like_duplicates_are_matched_by_source_order() -> None:
    old = extract_symbols("def f(a):\n    return 1\n\ndef f(a, b):\n    return 2\n")
    new = extract_symbols("def f(a):\n    return 1\n\ndef f(a, b):\n    return 3\n")
    pairs, _ = match_symbols(old, new)
    matched = [item for item in pairs if item.old and item.new and item.old.kind == "function"]
    assert len(matched) == 2


def test_a_changed_overload_count_is_warned_about_and_never_silently_dropped() -> None:
    old = extract_symbols("def f(a):\n    return 1\n\ndef f(a, b):\n    return 2\n")
    new = extract_symbols("def f(a):\n    return 1\n")
    pairs, warnings = match_symbols(old, new)
    assert any("Overload-like definition count changed" in item for item in warnings)
    assert any(item.old is not None and item.new is None for item in pairs)


def test_a_large_overload_group_degrades_to_conservative_source_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Past the exact-comparison cap the matcher must warn and fall back, never scan quadratically."""
    monkeypatch.setattr(limits, "MAX_EXACT_GROUP_COMPARISONS", 1)
    body = "".join("def f(a):\n    return 1\n" for _ in range(3))
    pairs, warnings = match_symbols(extract_symbols(body), extract_symbols(body))
    assert any("matched conservatively by source order" in item for item in warnings)
    assert sum(1 for item in pairs if item.old and item.new) >= 3


def test_cross_file_move_of_an_identical_symbol_is_correlated() -> None:
    source = "def moved(value):\n    if value > 3:\n        return value\n    return 0\n"
    result = analyze_ast([_pair(source, None, "a.py"), _pair(None, source, "b.py")])
    assert not any(
        item.kind == "symbol_removed" and item.symbol == "moved" for item in result.deltas
    )


def test_cross_file_matching_leaves_unrelated_symbols_unmatched() -> None:
    removed = [(item, _pair("x = 1\n", None, "a.py")) for item in extract_symbols("x = 1\n")]
    added = [(item, _pair(None, "y = 2\n", "b.py")) for item in extract_symbols("y = 2\n")]
    pairs, still_removed, still_added, _ = match_cross_file_symbols(removed, added)
    assert pairs == []
    assert still_removed and still_added


def test_a_changed_symbol_is_not_looked_for_in_other_files_past_the_deadline() -> None:
    """Only what was renamed and changed as it moved is compared with each of its kind."""
    old = "def moved(value):\n    if value > 3:\n        return value\n    return 0\n"
    new = old.replace("> 3", ">= 3").replace("moved", "renamed")
    removed = [(item, _pair(old, None, "a.py")) for item in extract_symbols(old)]
    added = [(item, _pair(None, new, "b.py")) for item in extract_symbols(new)]
    pairs, *_ = match_cross_file_symbols(removed, added)
    assert [(item.qualified_name, found.qualified_name) for item, _, found, _ in pairs] == [
        ("moved", "renamed")
    ]
    with pytest.raises(AstResourceLimit):
        match_cross_file_symbols(removed, added, deadline=Deadline(0.0))


def test_ambiguous_cross_file_move_is_flagged_rather_than_guessed() -> None:
    source = "def moved(value):\n    return value + 1\n"
    result = analyze_ast(
        [
            _pair(source, None, "a.py"),
            _pair(None, source, "b.py"),
            _pair(None, source, "c.py"),
        ]
    )
    assert any("Ambiguous cross-file" in item for item in result.warnings)


def test_a_module_keeps_its_symbol_count_when_a_precise_delta_survives() -> None:
    """The key set used to be filtered by path rather than by what actually survived.

    Only the three generic lifecycle kinds are dropped, so a module carrying a precise delta
    still contributes a changed symbol — filtering on `path in detailed_paths` discarded its
    key anyway and under-counted `summary.changed_symbols`.
    """
    deltas = [
        StructuralDelta(
            path="a.py",
            symbol="handler",
            kind="condition_change",
            old="x > 1",
            new="x > 2",
            old_lines=None,
            new_lines=None,
            hunk_id="a.py#hunk-001",
        ),
        StructuralDelta(
            path="a.py",
            symbol="<module>",
            kind="condition_change",
            old="FLAG",
            new="not FLAG",
            old_lines=None,
            new_lines=None,
            hunk_id="a.py#hunk-001",
        ),
    ]
    keys = {("a.py", "handler"), ("a.py", "<module>")}

    filtered, filtered_keys = _drop_redundant_module_deltas(deltas, keys)

    assert len(filtered) == 2
    assert filtered_keys == keys


def test_a_module_loses_its_symbol_count_when_only_generic_deltas_are_dropped() -> None:
    deltas = [
        StructuralDelta(
            path="a.py",
            symbol="handler",
            kind="signature_change",
            old="(a)",
            new="(a, b)",
            old_lines=None,
            new_lines=None,
            hunk_id="a.py#hunk-001",
        ),
        StructuralDelta(
            path="a.py",
            symbol="<module>",
            kind="structural_refactor",
            old="<module>",
            new="<module>",
            old_lines=None,
            new_lines=None,
            hunk_id="a.py#hunk-001",
        ),
    ]

    filtered, filtered_keys = _drop_redundant_module_deltas(
        deltas, {("a.py", "handler"), ("a.py", "<module>")}
    )

    assert [item.symbol for item in filtered] == ["handler"]
    assert filtered_keys == {("a.py", "handler")}


def _assignment_delta(old: str, new: str) -> StructuralDelta:
    (delta,) = [
        item
        for item in analyze_ast(
            [
                SourceRevisionPair(
                    path="m.py",
                    old_path="m.py",
                    new_path="m.py",
                    hunks=(WIDE_HUNK,),
                    old_text=old,
                    new_text=new,
                )
            ]
        ).deltas
        if item.kind == "assignment_change"
    ]
    return delta


def test_a_module_assignment_change_names_only_the_variables_that_changed() -> None:
    """The delta shows every module-level assignment; its metadata says which changed."""
    old = "REPO = '.'\nROOTS = ('a', 'b')\nDIGEST = 16\n"
    delta = _assignment_delta(old, old.replace("'b')", "'b', 'c')"))
    assert delta.symbol == "<module>"
    assert "DIGEST = 16" in (delta.new or "")
    assert delta.metadata["assigned_names"] == ["ROOTS"]
    renamed = _assignment_delta(old, old.replace("ROOTS", "CODE_ROOTS"))
    assert renamed.metadata["assigned_names"] == ["CODE_ROOTS", "ROOTS"]


def test_a_snapshot_without_assignment_targets_names_no_variable() -> None:
    old, new = (
        {item.qualified_name: item for item in extract_symbols(source)}["<module>"]
        for source in ("ROOTS = ('a',)\n", "ROOTS = ('a', 'b')\n")
    )
    (delta,) = compare_symbol("m.py", replace(old, assigned=()), new, (WIDE_HUNK,))
    assert delta.kind == "assignment_change"
    assert delta.metadata["assigned_names"] == []


def _deltas(old: str, new: str) -> dict[str, StructuralDelta]:
    deltas = analyze_ast(
        [
            SourceRevisionPair(
                path="m.py",
                old_path="m.py",
                new_path="m.py",
                hunks=(WIDE_HUNK,),
                old_text=old,
                new_text=new,
            )
        ]
    ).deltas
    return {item.kind: item for item in deltas}


def test_a_delta_records_which_values_it_changed_on_each_side() -> None:
    """The display text shows every value; the metadata says which ones changed."""
    deltas = _deltas(
        "def f(x):\n    if x.a:\n        g(1)\n    if x.b:\n        h()\n",
        "def f(x):\n    if x.a:\n        g(2)\n    if x.c:\n        h()\n",
    )
    condition = deltas["condition_change"].metadata
    assert (condition["removed"], condition["added"]) == (["x.b"], ["x.c"])
    assert (condition["removed_total"], condition["added_total"]) == (1, 1)
    call = deltas["call_change"].metadata
    assert (call["removed"], call["added"]) == (["g(1)"], ["g(2)"])


def test_the_values_a_delta_records_are_bounded_and_redacted() -> None:
    old = "".join(f"    call_{index}()\n" for index in range(limits.MAX_CHANGED_VALUES + 3))
    secret = "ghp_" + "a" * 36
    deltas = _deltas(
        f"def f():\n{old}    connect(token='x')\n",
        f"def f():\n    connect(token='{secret}')\n",
    )
    metadata = deltas["call_change"].metadata
    assert len(metadata["removed"]) == limits.MAX_CHANGED_VALUES
    assert metadata["removed_total"] == limits.MAX_CHANGED_VALUES + 4
    assert metadata["added"] == ["connect(token=[REDACTED])"]
    assert all(len(item) <= limits.MAX_CHANGED_VALUE_CHARS for item in metadata["removed"])


def test_a_decorator_delta_records_the_decorators_it_changed() -> None:
    deltas = _deltas("@a\n@b\ndef f():\n    pass\n", "@a\n@c\ndef f():\n    pass\n")
    metadata = deltas["decorator_change"].metadata
    assert (metadata["removed"], metadata["added"]) == (["b"], ["c"])


@pytest.mark.parametrize(
    ("old", "new", "kind"),
    [
        ("def f(x):\n    return x < 1\n", "def f(x):\n    return x <= 1\n", "function"),
        ("class C:\n    a = 1\n", "class C:\n    a = 2\n", "class"),
        ("A = 1\n", "A = 2\n", "module"),
    ],
)
def test_a_delta_names_the_kind_of_its_symbol(old: str, new: str, kind: str) -> None:
    assert {item.symbol_kind for item in _deltas(old, new).values()} == {kind}


def test_a_change_no_rule_names_records_the_lines_that_changed() -> None:
    """Its display text says only "body changed", so its metadata holds the lines instead."""
    old = "def f(x):\n    del x[0]  # drop\n    return x\n"
    new = "def f(x):\n    del x[1]  # drop\n\n    return x\n"
    hunks = (SourceHunk(id="hunk-001", old_start=2, old_count=1, new_start=2, new_count=2),)
    (delta,) = analyze_ast(
        [
            SourceRevisionPair(
                path="m.py",
                old_path="m.py",
                new_path="m.py",
                hunks=hunks,
                old_text=old,
                new_text=new,
            )
        ]
    ).deltas
    assert delta.kind == "unknown_structure"
    # A blank line says nothing, and is left out.
    assert (delta.metadata["removed"], delta.metadata["added"]) == (
        ["del x[0]  # drop"],
        ["del x[1]  # drop"],
    )


def test_a_module_s_unnamed_change_leaves_out_the_lines_of_its_definitions() -> None:
    old = "x = 1\nx\n\n\ndef a():\n    return 1\n"
    new = "x = 1\nx + 1\n# note\n\n\ndef a():\n    return 2\n"
    hunks = (
        SourceHunk(id="hunk-001", old_start=2, old_count=1, new_start=2, new_count=2),
        SourceHunk(id="hunk-002", old_start=6, old_count=1, new_start=7, new_count=1),
    )
    deltas = analyze_ast(
        [
            SourceRevisionPair(
                path="m.py",
                old_path="m.py",
                new_path="m.py",
                hunks=hunks,
                old_text=old,
                new_text=new,
            )
        ]
    ).deltas
    (module,) = [item for item in deltas if item.symbol == "<module>"]
    assert module.kind == "unknown_structure"
    # `return 2` is `a`'s own line, and the comment says nothing.
    assert (module.metadata["removed"], module.metadata["added"]) == (["x"], ["x + 1"])


@pytest.mark.parametrize(
    ("text", "kind", "expected"),
    [
        (None, "function", []),
        ("def f():\n    pass\n", "function", [(2, "pass")]),
    ],
)
def test_changed_lines_read_only_a_revision_that_exists(
    text: str | None, kind: str, expected: list[tuple[int, str]]
) -> None:
    from semantic_diff_weaver.ast_diff.analyze import _ChangedLines

    symbol = replace(
        {item.qualified_name: item for item in extract_symbols("def f():\n    pass\n")}["f"],
        kind=kind,
    )
    # Lines past the end of the text are ignored, as a hunk of a shorter revision would be.
    assert _ChangedLines(text, [(2, 5)], [symbol]).own(symbol) == expected


def _walk_own_lines(
    text: str, ranges: list[tuple[int, int]], symbol: object, symbols: list
) -> list[tuple[int, str]]:
    """The walk the index replaces: every symbol and every range again, for each symbol."""
    lines = text.splitlines()
    start, end = (1, len(lines)) if symbol.kind == "module" else (symbol.start, symbol.end)
    skipped = [
        (item.start, item.end)
        for item in symbols
        if item is not symbol
        and item.kind != "module"
        and start <= item.start
        and item.end <= end
        and (item.start, item.end) != (start, end)
    ]
    if symbol.docstring_lines is not None:
        skipped.append(symbol.docstring_lines)
    found = []
    for first, count in ranges:
        for number in range(max(first, start), min(first + count - 1, end) + 1):
            if any(low <= number <= high for low, high in skipped) or number > len(lines):
                continue
            line = lines[number - 1].strip()
            if line and not line.startswith("#"):
                found.append((number, line))
    return found


NESTED_DEFINITIONS = (
    '"""A module."""\n'
    "LIMIT = 1\n"
    "class Box:\n"
    '    """A box."""\n'
    "    size = 2\n"
    "    def open(self):\n"
    "        def inner():\n"
    "            return 3\n"
    "        # Why.\n"
    "        return inner()\n"
    "\n"
    "def free(x):\n"
    "    return x\n"
)


@pytest.mark.parametrize(
    "ranges",
    [
        [(1, 13)],
        # In order and apart, one of them empty, as a diff's hunks come.
        [(2, 1), (5, 2), (8, 0), (10, 4)],
        # Out of order, or overlapping: every range is read, in the order given.
        [(10, 4), (1, 3), (6, 3)],
        [(1, 6), (4, 6)],
        [(12, 5)],
    ],
)
def test_a_files_index_gives_each_symbol_the_lines_a_walk_of_every_symbol_gives(
    ranges: list[tuple[int, int]],
) -> None:
    from semantic_diff_weaver.ast_diff.analyze import _ChangedLines

    symbols = extract_symbols(NESTED_DEFINITIONS)
    index = _ChangedLines(NESTED_DEFINITIONS, ranges, symbols)
    for symbol in symbols:
        expected = _walk_own_lines(NESTED_DEFINITIONS, ranges, symbol, symbols)
        assert index.own(symbol) == expected, symbol.qualified_name


def test_a_files_head_side_is_indexed_once_for_the_symbols_of_one_revision() -> None:
    from semantic_diff_weaver.ast_diff.analyze import _record_own_lines

    text = "def a():\n    return 1\n\n\ndef b():\n    return 2\n"
    pair = SourceRevisionPair(
        path="m.py",
        old_path="m.py",
        new_path="m.py",
        hunks=(SourceHunk("hunk-001", 1, 6, 1, 6),),
        old_text="",
        new_text=text,
    )
    symbols = extract_symbols(text)
    by_name = {item.qualified_name: item for item in symbols}

    def delta() -> StructuralDelta:
        return make_structural_delta("m.py", None, None, "m.py#hunk-001", "kind", None, None)

    indexes: dict = {}
    _record_own_lines([], pair, by_name["a"], symbols, indexes)
    assert indexes == {}
    first, second = delta(), delta()
    _record_own_lines([first], pair, by_name["a"], symbols, indexes)
    built = indexes["m.py"][2]
    _record_own_lines([second], pair, by_name["b"], symbols, indexes)
    assert indexes["m.py"][2] is built
    assert (first.own_lines, second.own_lines) == ((1, 2), (5, 6))
    # Another revision of the path, or other symbols for it, is indexed anew.
    moved = replace(pair, new_text=text.replace("return 2", "return 3"))
    third = delta()
    _record_own_lines([third], moved, by_name["b"], symbols, indexes)
    assert indexes["m.py"][2] is not built
    rebuilt = indexes["m.py"][2]
    fourth = delta()
    _record_own_lines([fourth], moved, by_name["b"], [by_name["b"]], indexes)
    assert indexes["m.py"][2] is not rebuilt
    assert third.own_lines == fourth.own_lines == (5, 6)


@pytest.mark.parametrize(
    ("old", "new", "added"),
    [
        # meal-manager's pull request 55: a keyword-only parameter with a default.
        (
            "def f(name, *, backfilled=False): pass",
            "def f(name, *, backfilled=False, consumed=None): pass",
            ["consumed"],
        ),
        # Appended after the old positional parameters, and after extra positional arguments.
        ("def f(a, b=1): pass", "def f(a, b=1, c=2): pass", ["c"]),
        ("def f(a, *args): pass", "def f(a, *args, flag=False): pass", ["flag"]),
        # Extra arguments, which a caller may omit too.
        ("def f(a): pass", "def f(a, c=None, **options): pass", ["c", "options"]),
        # A default of an old parameter changed, appeared, or went: a changed default.
        ("def f(a, b=1): pass", "def f(a, b=2, c=3): pass", []),
        ("def f(a): pass", "def f(a=1): pass", []),
        ("def f(a, b=1): pass", "def f(a, b, c=1): pass", []),
        # A parameter every caller must now pass.
        ("def f(a): pass", "def f(a, b, c=1): pass", []),
        # Old calls would bind differently: inserted before an old positional parameter, taking
        # what extra positional arguments took, or an old parameter gone or of another kind.
        ("def f(a, b=2): pass", "def f(a, x=0, b=2): pass", []),
        ("def f(a, *args): pass", "def f(a, b=1, *args): pass", []),
        ("def f(a, b=2): pass", "def f(a, c=3): pass", []),
        ("def f(a, b=2): pass", "def f(a, *, b=2, c=3): pass", []),
    ],
)
def test_a_signature_gains_optional_parameters_only_when_old_calls_bind_as_they_did(
    old: str, new: str, added: list[str]
) -> None:
    (delta,) = [
        item
        for item in _deltas(
            old.replace(": pass", ":\n    pass\n"), new.replace(": pass", ":\n    pass\n")
        ).values()
        if item.kind == "signature_change"
    ]
    assert delta.metadata["optional_added"] == added


def test_a_snapshot_without_its_parameters_gains_none() -> None:
    old, new = (
        {item.qualified_name: item for item in extract_symbols(source)}["f"]
        for source in ("def f(a):\n    pass\n", "def f(a, b=1):\n    pass\n")
    )
    assert optional_additions(old, new) == ("b",)
    assert optional_additions(replace(old, parameter_kinds=None), new) == ()
    assert optional_additions(old, replace(new, parameter_kinds=None)) == ()
