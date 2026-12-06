"""Orchestrate bounded AST extraction, matching, and structural delta emission."""

from __future__ import annotations

import time
from bisect import bisect_left, bisect_right
from collections import defaultdict
from collections.abc import Iterable
from collections.abc import Set as AbstractSet
from itertools import pairwise
from typing import Any

from ..models import LineRange
from ..source import SourceHunk, SourceRevisionPair
from . import limits
from .compare import changed_value_metadata, compare_symbol, first_party_names, own_call_names
from .extract import AstResourceLimit, extract_symbols
from .limits import AstBudget
from .match import match_cross_file_symbols, match_symbols
from .types import AstAnalysis, ReachedStep, StructuralDelta, SymbolSnapshot

CALLABLE_KINDS = frozenset({"function", "async_function", "method", "async_method"})


def attach_reached_steps(revision: Iterable[SymbolSnapshot]) -> None:
    """Set each callable's `reached_steps`: its own file operations and those of the functions it
    calls, in the order it calls them, `REACHED_STEPS_DEPTH` calls deep, among one revision's
    snapshots of the analyzed files.

    The field test's `atomic_write_json` moved an unreadable file aside through a new helper
    before it wrote a temporary file and put it in place of the original. A failure can come
    between any two of those three steps, and one of them was the helper's.

    A call is followed only to the one function it can name. A call on `self` or `cls` names its
    class's method, and any other call names the only function of that name. A declaration with
    nothing to run, such as a `Protocol`'s member, is no candidate. A cycle reaches nothing it has
    not reached already.
    """
    functions = [
        snapshot
        for snapshot in revision
        if snapshot.kind in CALLABLE_KINDS and not snapshot.declared_only
    ]
    by_name: dict[str, list[SymbolSnapshot]] = defaultdict(list)
    by_qualified: dict[str, list[SymbolSnapshot]] = defaultdict(list)
    for snapshot in functions:
        by_name[snapshot.qualified_name.rpartition(".")[2]].append(snapshot)
        by_qualified[snapshot.qualified_name].append(snapshot)

    def resolve(name: str, caller: SymbolSnapshot) -> SymbolSnapshot | None:
        receiver, _, called = name.rpartition(".")
        if receiver in {"self", "cls"}:
            owner = caller.qualified_name.rpartition(".")[0]
            found = by_qualified.get(f"{owner}.{called}", []) if owner else []
        else:
            found = by_name.get(called, [])
        return found[0] if len(found) == 1 else None

    reached: dict[tuple[int, int], tuple[tuple[ReachedStep, ...], tuple[str, ...]]] = {}

    def reach(
        snapshot: SymbolSnapshot, depth: int
    ) -> tuple[tuple[ReachedStep, ...], tuple[str, ...]]:
        key = (id(snapshot), depth)
        if key in reached:
            return reached[key]
        reached[key] = ((), ())
        own = {(name, line): kind for kind, name, line in snapshot.file_steps}
        steps: list[ReachedStep] = []
        sources: list[str] = []
        for text, line in snapshot.features.get("calls", ()):
            name = text.split("(", 1)[0]
            kind = own.get((name, line))
            if kind is not None:
                steps.append((kind, name, ""))
                sources.append(name)
                continue
            target = resolve(name, snapshot) if depth else None
            if target is not None and target is not snapshot:
                inner, _ = reach(target, depth - 1)
                steps.extend((step, called, target.qualified_name) for step, called, _ in inner)
                if inner:
                    sources.append(target.qualified_name)
        reached[key] = (tuple(steps), tuple(sources))
        return reached[key]

    for snapshot in functions:
        steps, sources = reach(snapshot, limits.REACHED_STEPS_DEPTH)
        snapshot.reached_steps = steps[: limits.MAX_REACHED_STEPS]
        snapshot.reached_steps_total = len(steps)
        snapshot.step_calls = sources


def _deadline_reached(deadline: float) -> bool:
    """Report whether the analysis budget is spent, inclusively of the deadline itself.

    The comparison must not be strict. ``time.monotonic()`` is only as fine as the platform
    clock — roughly 15.6ms on Windows before Python 3.13 — so two reads inside one tick return
    the same value, and a strict ``>`` would let an already-expired budget read as live. A zero
    or sub-tick timeout is exactly the case a caller uses to mean "do no further work".
    """
    return time.monotonic() >= deadline


def _hunk_line_range(hunk: SourceHunk | None, *, side: str) -> LineRange | None:
    if hunk is None:
        return None
    if side == "old":
        start = max(1, hunk.old_start)
        count = max(1, hunk.old_count)
    else:
        start = max(1, hunk.new_start)
        count = max(1, hunk.new_count)
    return LineRange(start=start, end=max(1, start + count - 1))


def _parse_incomplete_delta(
    path: str, changed: SourceRevisionPair, *, resource_limited: bool
) -> StructuralDelta:
    hunk = changed.hunks[0] if changed.hunks else None
    message = (
        "Committed Python structure exceeded a safety budget"
        if resource_limited
        else "Committed Python syntax could not be parsed"
    )
    return StructuralDelta(
        path=path,
        symbol="<unparsed>",
        kind="parse_incomplete",
        old=message,
        new=message,
        old_lines=_hunk_line_range(hunk, side="old"),
        new_lines=_hunk_line_range(hunk, side="new"),
        hunk_id=f"{path}#{hunk.id}" if hunk else None,
        parser_complete=False,
        metadata={
            "parse_failure": not resource_limited,
            "resource_limited": resource_limited,
        },
    )


def _parse_changed_file(
    changed: SourceRevisionPair,
    *,
    retained_source_bytes: int,
    extracted_symbols: int,
    deadline: float,
    budget: AstBudget,
) -> tuple[list[SymbolSnapshot], list[SymbolSnapshot], int, int]:
    sources = [source for source in (changed.old_text, changed.new_text) if source is not None]
    source_sizes = [len(source.encode("utf-8")) for source in sources]
    source_bytes = sum(source_sizes)
    if _deadline_reached(deadline):
        raise AstResourceLimit("AST analysis deadline exceeded")
    if any(size > budget.max_source_bytes_per_version for size in source_sizes):
        raise AstResourceLimit("AST source byte budget exceeded")
    if retained_source_bytes + source_bytes > budget.max_source_bytes_total:
        raise AstResourceLimit("aggregate AST source byte budget exceeded")
    old_symbols = (
        extract_symbols(changed.old_text, budget)
        if changed.old_text is not None and changed.has_old_side
        else []
    )
    new_symbols = extract_symbols(changed.new_text, budget) if changed.new_text is not None else []
    if extracted_symbols + len(old_symbols) + len(new_symbols) > budget.max_extracted_symbols_total:
        raise AstResourceLimit("aggregate symbol budget exceeded")
    return old_symbols, new_symbols, source_bytes, len(old_symbols) + len(new_symbols)


class _ChangedLines:
    """One revision of a file, split into lines once, with its changed lines and its definitions
    in order, from which each of its symbols takes the changed lines of its own code (`own`).

    Found afresh for each symbol, they cost a split of the whole file, a walk of every symbol in
    it and of every changed range, and, for its module, a walk of every definition for each
    changed line. 0.28.0's timing run caught that on a rename of 500 functions in one file: those
    501 walks took about 4% of its time.
    """

    def __init__(
        self, text: str | None, ranges: list[tuple[int, int]], symbols: list[SymbolSnapshot]
    ) -> None:
        self._lines = None if text is None else text.splitlines()
        self._ranges = ranges
        # Each range that holds a line, as its first and last lines. A diff's hunks come in order
        # and apart, and then those around a symbol are found by a search; others are all read.
        spans = [(first, first + count - 1) for first, count in ranges if count > 0]
        ordered = all(last < following for (_, last), (following, _) in pairwise(spans))
        self._spans = spans if ordered else None
        self._span_ends = [last for _, last in spans]
        # A definition's last line is never before its first, so those inside a span start in it.
        self._definitions = sorted(
            (item for item in symbols if item.kind != "module"), key=lambda item: item.start
        )
        self._starts = [item.start for item in self._definitions]

    def own(self, symbol: SymbolSnapshot) -> list[tuple[int, str]]:
        """The changed lines of a symbol's own code, each its number and its text: inside it,
        outside the symbols it holds.

        A module's own code is the whole file but its definitions, which are symbols of their own;
        its snapshot's line range counts statements, not lines. Blank and comment lines say
        nothing, and neither does its docstring, which runs nothing. In the Action's field test, a
        decorator factory's docstring changed beside the function nested in it, and the factory's
        obligation quoted the docstring as the code that changed: without it, the factory changed
        only as the nested function did.
        """
        if self._lines is None:
            return []
        lines = self._lines
        start, end = (1, len(lines)) if symbol.kind == "module" else (symbol.start, symbol.end)
        skipped = [
            (item.start, item.end)
            for item in self._definitions[
                bisect_left(self._starts, start) : bisect_right(self._starts, end)
            ]
            if item is not symbol and item.end <= end and (item.start, item.end) != (start, end)
        ]
        if symbol.docstring_lines is not None:
            skipped.append(symbol.docstring_lines)
        skipped.sort()
        # The skipped lines as disjoint runs, each its first line and its last.
        firsts: list[int] = []
        lasts: list[int] = []
        for low, high in skipped:
            if firsts and low <= lasts[-1]:
                lasts[-1] = max(lasts[-1], high)
            else:
                firsts.append(low)
                lasts.append(high)
        found: list[tuple[int, str]] = []
        for first, last in self._around(start, end):
            for number in range(max(first, start), min(last, end) + 1):
                run = bisect_right(firsts, number) - 1
                if (run >= 0 and number <= lasts[run]) or number > len(lines):
                    continue
                line = lines[number - 1].strip()
                if line and not line.startswith("#"):
                    found.append((number, line))
        return found

    def _around(self, start: int, end: int) -> list[tuple[int, int]]:
        """The changed ranges that can hold a line from `start` to `end`, in the diff's order."""
        if self._spans is None:
            return [(first, first + count - 1) for first, count in self._ranges]
        index = bisect_left(self._span_ends, start)
        around: list[tuple[int, int]] = []
        while index < len(self._spans) and self._spans[index][0] <= end:
            around.append(self._spans[index])
            index += 1
        return around


def _changed_lines(
    text: str | None,
    ranges: list[tuple[int, int]],
    symbol: SymbolSnapshot,
    symbols: list[SymbolSnapshot],
) -> list[tuple[int, str]]:
    """The changed lines of a symbol's own code (`_ChangedLines.own`), for one symbol."""
    return _ChangedLines(text, ranges, symbols).own(symbol)


# Each file's head side, by path, with the pair and the symbols it was built from.
_OwnLineIndexes = dict[str, tuple[SourceRevisionPair, list[SymbolSnapshot], _ChangedLines]]


def _record_own_lines(
    deltas: list[StructuralDelta],
    changed: SourceRevisionPair,
    new: SymbolSnapshot,
    new_symbols: list[SymbolSnapshot],
    indexes: _OwnLineIndexes,
) -> None:
    """Give each delta of a symbol the head-side lines of its own code that the diff changed.

    A finding's evidence span is its whole symbol: a function's holds the functions nested in it,
    whose lines are theirs, and a module's is the file. A coverage report says which of these
    lines no test ran, and the finding's obligation names those (`service._unrun_lines`). A file's
    head side is indexed once, by the first of its symbols with deltas, for all of them.
    """
    if not deltas:
        return
    entry = indexes.get(changed.path)
    if entry is None or entry[0] is not changed or entry[1] is not new_symbols:
        ranges = [(hunk.new_start, hunk.new_count) for hunk in changed.hunks]
        entry = (changed, new_symbols, _ChangedLines(changed.new_text, ranges, new_symbols))
        indexes[changed.path] = entry
    own = tuple(number for number, _ in entry[2].own(new))
    inputs = changed_inputs(new, frozenset(own))
    for delta in deltas:
        delta.own_lines = own
        if inputs:
            delta.metadata["inputs"] = inputs


def changed_inputs(symbol: SymbolSnapshot, own: AbstractSet[int]) -> list[list[Any]]:
    """What a symbol's changed code reads that calls for a discriminating input (see
    `extract.input_hints`), each its kind and what it reads, once: a hint any line of which the
    diff changed, as a condition added to a filter on a line of its own changes the filter. Its
    reads of the calendar clock count once there are two, whichever changed, as `['clock', what it
    calls first, how many]`."""
    found: list[list[Any]] = []
    seen: set[tuple[str, str]] = set()
    clocks = [text for kind, text, _, _ in symbol.inputs if kind == "clock"]
    for kind, text, first, last in symbol.inputs:
        changed = any(number in own for number in range(first, last + 1))
        if kind == "clock":
            if len(clocks) >= 2 and changed and ("clock", "") not in seen:
                seen.add(("clock", ""))
                found.append(["clock", clocks[0], len(clocks)])
        elif changed and (kind, text) not in seen:
            seen.add((kind, text))
            found.append([kind, text])
    return found


def _quote_unnamed_change(
    deltas: list[StructuralDelta],
    changed: SourceRevisionPair,
    old: SymbolSnapshot,
    new: SymbolSnapshot,
    old_symbols: list[SymbolSnapshot],
    new_symbols: list[SymbolSnapshot],
) -> None:
    """Give a change no rule names the lines that changed, which its obligation quotes.

    Its display text says only "body changed". The diff's hunks hold no context lines, so the
    lines they span inside the symbol are what changed.
    """
    for delta in deltas:
        if delta.kind != "unknown_structure":
            continue
        removed = _changed_lines(
            changed.old_text,
            [(hunk.old_start, hunk.old_count) for hunk in changed.hunks],
            old,
            old_symbols,
        )
        added = _changed_lines(
            changed.new_text,
            [(hunk.new_start, hunk.new_count) for hunk in changed.hunks],
            new,
            new_symbols,
        )
        delta.metadata.update(
            changed_value_metadata([line for _, line in removed], [line for _, line in added])
        )


def _drop_redundant_module_deltas(
    deltas: list[StructuralDelta], changed_symbol_keys: set[tuple[str, str]]
) -> tuple[list[StructuralDelta], set[tuple[str, str]]]:
    # A module snapshot is always recorded, but its generic add/remove/refactor evidence is
    # redundant when a more precise symbol in the same file already explains the hunk.
    detailed_paths: set[str] = set()
    for item in deltas:
        if item.symbol == "<module>":
            continue
        detailed_paths.add(item.path)
        for key in ("old_path", "new_path"):
            metadata_path = item.metadata.get(key)
            if isinstance(metadata_path, str):
                detailed_paths.add(metadata_path)
    filtered = [
        item
        for item in deltas
        if not (
            item.symbol == "<module>"
            and item.path in detailed_paths
            and item.kind in {"symbol_added", "symbol_removed", "structural_refactor"}
        )
    ]
    # Keyed off what actually survived, not off the path: only the three generic kinds above
    # are dropped, so a module that still carries a precise delta — a changed module-scope
    # condition, say — keeps contributing to the changed-symbol count.
    retained_module_paths = {item.path for item in filtered if item.symbol == "<module>"}
    filtered_keys = {
        key
        for key in changed_symbol_keys
        if key[1] != "<module>" or key[0] in retained_module_paths
    }
    return filtered, filtered_keys


def _record_incomplete_file(
    changed: SourceRevisionPair,
    *,
    resource_limited: bool,
    deltas: list[StructuralDelta],
    warnings: list[str],
    changed_symbol_keys: set[tuple[str, str]],
) -> None:
    """Account for one changed file that could not be analyzed to completion."""
    path = changed.path
    if resource_limited:
        warnings.append(
            f"Changed Python source {path!r} exceeded an immutable AST safety budget; "
            "analysis is incomplete."
        )
    else:
        warnings.append(f"Could not parse changed Python source {path!r}; analysis is incomplete.")
    deltas.append(_parse_incomplete_delta(path, changed, resource_limited=resource_limited))
    changed_symbol_keys.add((path, "<unparsed>"))


def analyze_ast(files: list[SourceRevisionPair], budget: AstBudget | None = None) -> AstAnalysis:
    effective_budget = budget or AstBudget.default()
    deltas: list[StructuralDelta] = []
    warnings: list[str] = []
    parsed_files = 0
    failed_files = 0
    resource_limited_files = 0
    retained_source_bytes = 0
    extracted_symbols = 0
    deadline = time.monotonic() + effective_budget.analysis_timeout_seconds
    changed_symbol_keys: set[tuple[str, str]] = set()
    parsed: list[tuple[SourceRevisionPair, list[SymbolSnapshot], list[SymbolSnapshot]]] = []
    for changed in files:
        path = changed.path
        try:
            old_symbols, new_symbols, source_bytes, symbol_count = _parse_changed_file(
                changed,
                retained_source_bytes=retained_source_bytes,
                extracted_symbols=extracted_symbols,
                deadline=deadline,
                budget=effective_budget,
            )
            retained_source_bytes += source_bytes
            extracted_symbols += symbol_count
        except (
            AstResourceLimit,
            MemoryError,
            RecursionError,
            SyntaxError,
            TypeError,
            ValueError,
        ) as exc:
            failed_files += 1
            resource_limited = isinstance(exc, (AstResourceLimit, MemoryError, RecursionError))
            if resource_limited:
                resource_limited_files += 1
            _record_incomplete_file(
                changed,
                resource_limited=resource_limited,
                deltas=deltas,
                warnings=warnings,
                changed_symbol_keys=changed_symbol_keys,
            )
            continue
        parsed.append((changed, old_symbols, new_symbols))

    # What a callable reaches through the functions it calls, among each revision's files.
    attach_reached_steps(snapshot for _, old_symbols, _ in parsed for snapshot in old_symbols)
    attach_reached_steps(snapshot for _, _, new_symbols in parsed for snapshot in new_symbols)

    removed: list[tuple[SymbolSnapshot, SourceRevisionPair]] = []
    added: list[tuple[SymbolSnapshot, SourceRevisionPair]] = []
    # Each file's head-side symbols, which tell a symbol's own lines from those it holds.
    new_symbols_by_path = {changed.path: new_symbols for changed, _, new_symbols in parsed}
    own_line_indexes: _OwnLineIndexes = {}
    own_calls_by_path: dict[str, frozenset[str]] = {}
    first_party_by_path: dict[str, frozenset[str]] = {}
    for changed, old_symbols, new_symbols in parsed:
        path = changed.path
        own_calls_by_path[path] = own_call_names(old_symbols, new_symbols)
        first_party_by_path[path] = first_party_names(path, old_symbols, new_symbols)
        # Matching and comparison are the other half of the cost, and symbol budgets alone do
        # not bound them in time. Without this the deadline covered only the parse phase.
        if _deadline_reached(deadline):
            failed_files += 1
            resource_limited_files += 1
            _record_incomplete_file(
                changed,
                resource_limited=True,
                deltas=deltas,
                warnings=warnings,
                changed_symbol_keys=changed_symbol_keys,
            )
            continue
        parsed_files += 1
        pairs, match_warnings = match_symbols(old_symbols, new_symbols)
        warnings.extend(match_warnings)
        for pair in pairs:
            if pair.old is None:
                if pair.new is not None:
                    added.append((pair.new, changed))
                continue
            if pair.new is None:
                removed.append((pair.old, changed))
                continue
            symbol_deltas = compare_symbol(
                path,
                pair.old,
                pair.new,
                changed.hunks,
                old_path=changed.old_path or path,
                new_path=changed.new_path or path,
                own_calls=own_calls_by_path[path],
                first_party=first_party_by_path[path],
            )
            _quote_unnamed_change(
                symbol_deltas, changed, pair.old, pair.new, old_symbols, new_symbols
            )
            _record_own_lines(symbol_deltas, changed, pair.new, new_symbols, own_line_indexes)
            if symbol_deltas:
                changed_symbol_keys.add((path, pair.new.qualified_name))
                deltas.extend(symbol_deltas)

    cross_pairs, removed, added, cross_warnings = match_cross_file_symbols(removed, added)
    warnings.extend(cross_warnings)
    for old, old_file, new, new_file in cross_pairs:
        path = new_file.path
        symbol_deltas = compare_symbol(
            path,
            old,
            new,
            new_file.hunks,
            old_path=old_file.old_path or old_file.path,
            new_path=new_file.new_path or new_file.path,
            old_hunks=old_file.hunks,
            new_hunks=new_file.hunks,
            # A moved symbol may call what either of its two modules defines.
            own_calls=own_calls_by_path.get(old_file.path, frozenset())
            | own_calls_by_path.get(new_file.path, frozenset()),
            first_party=first_party_by_path.get(old_file.path, frozenset())
            | first_party_by_path.get(new_file.path, frozenset()),
        )
        _record_own_lines(
            symbol_deltas,
            new_file,
            new,
            new_symbols_by_path.get(path, [new]),
            own_line_indexes,
        )
        if symbol_deltas:
            changed_symbol_keys.add((path, new.qualified_name))
            deltas.extend(symbol_deltas)
    for old, changed in removed:
        path = changed.old_path or changed.path
        symbol_deltas = compare_symbol(
            path,
            old,
            None,
            changed.hunks,
            old_path=path,
            new_path=changed.new_path or path,
        )
        if symbol_deltas:
            changed_symbol_keys.add((path, old.qualified_name))
            deltas.extend(symbol_deltas)
    for new, changed in added:
        path = changed.new_path or changed.path
        symbol_deltas = compare_symbol(
            path,
            None,
            new,
            changed.hunks,
            old_path=changed.old_path or path,
            new_path=path,
        )
        _record_own_lines(
            symbol_deltas,
            changed,
            new,
            new_symbols_by_path.get(changed.path, [new]),
            own_line_indexes,
        )
        if symbol_deltas:
            changed_symbol_keys.add((path, new.qualified_name))
            deltas.extend(symbol_deltas)

    deltas, changed_symbol_keys = _drop_redundant_module_deltas(deltas, changed_symbol_keys)
    return AstAnalysis(
        deltas=deltas,
        warnings=warnings,
        parsed_files=parsed_files,
        failed_files=failed_files,
        changed_symbols=len(changed_symbol_keys),
        resource_limited_files=resource_limited_files,
    )
