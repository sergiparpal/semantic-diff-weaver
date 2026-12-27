"""Orchestrate bounded AST extraction, matching, and structural delta emission."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import defaultdict
from collections.abc import Iterable
from collections.abc import Set as AbstractSet
from contextlib import suppress
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Any

from ..models import LineRange
from ..source import SourceHunk, SourceRevisionPair
from ..textutil import shown_name
from . import limits
from .compare import (
    changed_value_metadata,
    compare_symbol,
    first_party_names,
    own_call_names,
    renamed_values,
)
from .extract import extract_symbols
from .limits import AstBudget, AstResourceLimit, Deadline, check_deadline
from .match import match_cross_file_symbols, match_symbols
from .types import AstAnalysis, ReachedStep, StructuralDelta, SymbolSnapshot
from .withheld import Span, Withheld, redacted_source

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

    reached: dict[tuple[int, int], tuple[tuple[ReachedStep, ...], int, tuple[str, ...]]] = {}

    def reach(
        snapshot: SymbolSnapshot, depth: int
    ) -> tuple[tuple[ReachedStep, ...], int, tuple[str, ...]]:
        """The first `MAX_REACHED_STEPS` steps, how many there are, and the calls they come from.

        The rest are only counted: a function that calls another a thousand times, which calls
        a third a thousand times, reaches as many steps as the product, and listing them took
        all the memory there was.
        """
        key = (id(snapshot), depth)
        if key in reached:
            return reached[key]
        reached[key] = ((), 0, ())
        own = {(name, line): kind for kind, name, line in snapshot.file_steps}
        steps: list[ReachedStep] = []
        total = 0
        sources: list[str] = []
        for text, line in snapshot.features.get("calls", ()):
            name = text.split("(", 1)[0]
            kind = own.get((name, line))
            if kind is not None:
                total += 1
                if len(steps) < limits.MAX_REACHED_STEPS:
                    steps.append((kind, name, ""))
                sources.append(name)
                continue
            target = resolve(name, snapshot) if depth else None
            if target is not None and target is not snapshot:
                inner, held, _ = reach(target, depth - 1)
                if held:
                    total += held
                    steps.extend(
                        (step, called, target.qualified_name)
                        for step, called, _ in inner[: limits.MAX_REACHED_STEPS - len(steps)]
                    )
                    sources.append(target.qualified_name)
        reached[key] = (tuple(steps), total, tuple(sources))
        return reached[key]

    for snapshot in functions:
        (
            snapshot.reached_steps,
            snapshot.reached_steps_total,
            snapshot.step_calls,
        ) = reach(snapshot, limits.REACHED_STEPS_DEPTH)


def _deadline_reached(deadline: Deadline) -> bool:
    """Whether the analysis's time is spent, asked between two files or two symbols that moved,
    came, or went, where what is left is reported rather than abandoned."""
    return deadline.reached()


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
    deadline: Deadline,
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
        extract_symbols(changed.old_text, budget, deadline=deadline)
        if changed.old_text is not None and changed.has_old_side
        else []
    )
    new_symbols = (
        extract_symbols(changed.new_text, budget, deadline=deadline)
        if changed.new_text is not None
        else []
    )
    if extracted_symbols + len(old_symbols) + len(new_symbols) > budget.max_extracted_symbols_total:
        raise AstResourceLimit("aggregate symbol budget exceeded")
    return old_symbols, new_symbols, source_bytes, len(old_symbols) + len(new_symbols)


def _withheld_in(symbols: Iterable[SymbolSnapshot]) -> tuple[Span, ...]:
    """Where the literals to withhold from a file's lines stand, as its module records them."""
    return next((item.withheld for item in symbols if item.kind == "module"), ())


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
        # The same lines as they are quoted, each by itself: a secret's name may be on another.
        self._shown = (
            redacted_source(text, withheld).splitlines()
            if text and (withheld := _withheld_in(symbols))
            else self._lines
        )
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
        if self._lines is None or self._shown is None:
            return []
        lines, shown = self._lines, self._shown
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
            number = max(first, start)
            stop = min(last, end, len(lines))
            while number <= stop:
                run = bisect_right(firsts, number) - 1
                if run >= 0 and number <= lasts[run]:
                    # Past a definition it holds at once: read line by line, the lines of the
                    # innermost of a hundred nested functions were read for each around it.
                    number = lasts[run] + 1
                    continue
                line = lines[number - 1].strip()
                if line and not line.startswith("#"):
                    text = shown[number - 1].strip()
                    found.append((number, line if text == line else Withheld(text, line)))
                number += 1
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


# One side of each file, by path, with the pair and the symbols it was built from.
_OwnLineIndexes = dict[str, tuple[SourceRevisionPair, list[SymbolSnapshot], _ChangedLines]]


def _indexed_lines(
    indexes: _OwnLineIndexes,
    changed: SourceRevisionPair,
    symbols: list[SymbolSnapshot],
    *,
    old_side: bool = False,
) -> _ChangedLines:
    """One side of a changed file, its head's unless `old_side`, indexed by the first of its
    symbols to need it for all of them."""
    entry = indexes.get(changed.path)
    if entry is None or entry[0] is not changed or entry[1] is not symbols:
        if old_side:
            ranges = [(hunk.old_start, hunk.old_count) for hunk in changed.hunks]
            lines = _ChangedLines(changed.old_text, ranges, symbols)
        else:
            ranges = [(hunk.new_start, hunk.new_count) for hunk in changed.hunks]
            lines = _ChangedLines(changed.new_text, ranges, symbols)
        entry = (changed, symbols, lines)
        indexes[changed.path] = entry
    return entry[2]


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
    lines no test ran, and the finding's obligation names those (`service._unrun_lines`).
    """
    if not deltas:
        return
    lines = _indexed_lines(indexes, changed, new_symbols)
    own = tuple(number for number, _ in lines.own(new))
    inputs = changed_inputs(new, frozenset(own))
    for delta in deltas:
        delta.own_lines = own
        if inputs:
            delta.metadata["inputs"] = inputs


def changed_inputs(symbol: SymbolSnapshot, own: AbstractSet[int]) -> list[list[Any]]:
    """What a symbol's changed code reads that calls for a discriminating input (see
    `extract.input_hints`), each its kind and what it reads, once: a hint any line of which the
    diff changed, as a part added to a key on a line of its own changes the key. Its reads of the
    calendar clock count once there are two, whichever changed, as `['clock', what it calls first,
    how many]`."""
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
    old_indexes: _OwnLineIndexes,
    indexes: _OwnLineIndexes,
) -> None:
    """Give a change no rule names the lines that changed, which its obligation quotes.

    Its display text says only "body changed". The diff's hunks hold no context lines, so the
    lines they span inside the symbol are what changed.
    """
    for delta in deltas:
        if delta.kind != "unknown_structure":
            continue
        removed = _indexed_lines(old_indexes, changed, old_symbols, old_side=True).own(old)
        added = _indexed_lines(indexes, changed, new_symbols).own(new)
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
            f"Changed Python source '{shown_name(path)}' exceeded an immutable AST safety budget; "
            "analysis is incomplete."
        )
    else:
        warnings.append(
            f"Could not parse changed Python source '{shown_name(path)}'; analysis is incomplete."
        )
    deltas.append(_parse_incomplete_delta(path, changed, resource_limited=resource_limited))
    changed_symbol_keys.add((path, "<unparsed>"))


@dataclass
class _FileComparison:
    """What comparing one file's two revisions found, kept only when it was compared whole."""

    deltas: list[StructuralDelta] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    changed_symbol_keys: set[tuple[str, str]] = field(default_factory=set)
    removed: list[tuple[SymbolSnapshot, SourceRevisionPair]] = field(default_factory=list)
    added: list[tuple[SymbolSnapshot, SourceRevisionPair]] = field(default_factory=list)


def _compare_file(
    changed: SourceRevisionPair,
    old_symbols: list[SymbolSnapshot],
    new_symbols: list[SymbolSnapshot],
    *,
    own_calls: frozenset[str],
    first_party: frozenset[str],
    indexes: _OwnLineIndexes,
    deadline: Deadline,
) -> _FileComparison:
    """Match one file's symbols and compare each pair, or raise an `AstResourceLimit` past
    `deadline`, checked between two symbols."""
    path = changed.path
    old_indexes: _OwnLineIndexes = {}
    found = _FileComparison()
    pairs, found.warnings = match_symbols(old_symbols, new_symbols, deadline=deadline)
    # A module's own top-level code is its last symbol (see `extract_symbols`).
    renamed = renamed_values(
        old_symbols[-1] if old_symbols and old_symbols[-1].kind == "module" else None,
        new_symbols[-1] if new_symbols and new_symbols[-1].kind == "module" else None,
    )
    for pair in pairs:
        check_deadline(deadline)
        if pair.old is None:
            if pair.new is not None:
                found.added.append((pair.new, changed))
            continue
        if pair.new is None:
            found.removed.append((pair.old, changed))
            continue
        symbol_deltas = compare_symbol(
            path,
            pair.old,
            pair.new,
            changed.hunks,
            old_path=changed.old_path or path,
            new_path=changed.new_path or path,
            own_calls=own_calls,
            first_party=first_party,
            renamed=renamed,
        )
        _quote_unnamed_change(
            symbol_deltas,
            changed,
            pair.old,
            pair.new,
            old_symbols,
            new_symbols,
            old_indexes,
            indexes,
        )
        _record_own_lines(symbol_deltas, changed, pair.new, new_symbols, indexes)
        if symbol_deltas:
            found.changed_symbol_keys.add((path, pair.new.qualified_name))
            found.deltas.extend(symbol_deltas)
    return found


def analyze_ast(
    files: list[SourceRevisionPair],
    budget: AstBudget | None = None,
    *,
    repository_files: Iterable[str] = (),
) -> AstAnalysis:
    """Compare every symbol of the changed files, within `budget`.

    The smallest files are read first, and compared first, so that what the budget does not reach
    is the largest module rather than every file after it. Reading leaves time to compare what it
    read (see `limits.AST_READING_SHARE`): with one deadline for both, four modules of 660 KB
    changed beside ten short files took it all, and none of the fourteen was compared.

    `repository_files`, the head revision's paths, show which modules a file imports are of its own
    package.
    """
    effective_budget = budget or AstBudget.default()
    present = {*repository_files, *(item.old_path for item in files if item.old_path)}
    deltas: list[StructuralDelta] = []
    warnings: list[str] = []
    parsed_files = 0
    failed_files = 0
    resource_limited_files = 0
    retained_source_bytes = 0
    extracted_symbols = 0
    allowed = effective_budget.analysis_timeout_seconds
    deadline = Deadline(allowed)
    reading = Deadline(allowed * limits.AST_READING_SHARE)
    changed_symbol_keys: set[tuple[str, str]] = set()
    by_size = sorted(
        range(len(files)),
        key=lambda index: len(files[index].old_text or "") + len(files[index].new_text or ""),
    )
    read: dict[int, tuple[list[SymbolSnapshot], list[SymbolSnapshot]]] = {}
    # The files that could not be read, and whether a budget is why.
    unread: dict[int, bool] = {}
    for index in by_size:
        try:
            old_symbols, new_symbols, source_bytes, symbol_count = _parse_changed_file(
                files[index],
                retained_source_bytes=retained_source_bytes,
                extracted_symbols=extracted_symbols,
                deadline=reading,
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
            unread[index] = isinstance(exc, (AstResourceLimit, MemoryError, RecursionError))
        else:
            read[index] = (old_symbols, new_symbols)
    # A step under way when the time to read ends can outlast it, and takes none of the time to
    # compare: what was read has its share from here.
    deadline.leave(allowed * (1 - limits.AST_READING_SHARE))
    for index, resource_limited in sorted(unread.items()):
        failed_files += 1
        resource_limited_files += resource_limited
        _record_incomplete_file(
            files[index],
            resource_limited=resource_limited,
            deltas=deltas,
            warnings=warnings,
            changed_symbol_keys=changed_symbol_keys,
        )

    # What a callable reaches through the functions it calls, among each revision's files.
    parsed = [(files[index], *symbols) for index, symbols in sorted(read.items())]
    attach_reached_steps(snapshot for _, old_symbols, _ in parsed for snapshot in old_symbols)
    attach_reached_steps(snapshot for _, _, new_symbols in parsed for snapshot in new_symbols)

    removed: list[tuple[SymbolSnapshot, SourceRevisionPair]] = []
    added: list[tuple[SymbolSnapshot, SourceRevisionPair]] = []
    # Each file's head-side symbols, which tell a symbol's own lines from those it holds.
    new_symbols_by_path = {changed.path: new_symbols for changed, _, new_symbols in parsed}
    own_line_indexes: _OwnLineIndexes = {}
    own_calls_by_path: dict[str, frozenset[str]] = {}
    first_party_by_path: dict[str, frozenset[str]] = {}
    comparisons: dict[int, _FileComparison] = {}
    for index in by_size:
        # Symbol budgets alone do not bound matching and comparison in time. Without this the
        # deadline covered only the reading.
        if index not in read or _deadline_reached(deadline):
            continue
        changed, (old_symbols, new_symbols) = files[index], read[index]
        path = changed.path
        own_calls_by_path[path] = own_call_names(old_symbols, new_symbols)
        first_party_by_path[path] = first_party_names(path, old_symbols, new_symbols, files=present)
        with suppress(AstResourceLimit):
            comparisons[index] = _compare_file(
                changed,
                old_symbols,
                new_symbols,
                own_calls=own_calls_by_path[path],
                first_party=first_party_by_path[path],
                indexes=own_line_indexes,
                deadline=deadline,
            )
    for index in sorted(read):
        changed, compared = files[index], comparisons.get(index)
        if compared is None:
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
        warnings.extend(compared.warnings)
        deltas.extend(compared.deltas)
        changed_symbol_keys |= compared.changed_symbol_keys
        removed.extend(compared.removed)
        added.extend(compared.added)

    moved: list[tuple[SymbolSnapshot, SourceRevisionPair, SymbolSnapshot, SourceRevisionPair]] = []
    with suppress(AstResourceLimit):
        moved, removed, added, cross_warnings = match_cross_file_symbols(
            removed, added, deadline=deadline
        )
        warnings.extend(cross_warnings)
    # The files with a symbol left when the time ends, which is not compared.
    unfinished: dict[str, SourceRevisionPair] = {}

    def out_of_time(changed: SourceRevisionPair) -> bool:
        if not _deadline_reached(deadline):
            return False
        unfinished.setdefault(changed.path, changed)
        return True

    for old, old_file, new, new_file in moved:
        if out_of_time(new_file):
            continue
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
        if out_of_time(changed):
            continue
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
        if out_of_time(changed):
            continue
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

    for changed in unfinished.values():
        parsed_files -= 1
        failed_files += 1
        resource_limited_files += 1
        _record_incomplete_file(
            changed,
            resource_limited=True,
            deltas=deltas,
            warnings=warnings,
            changed_symbol_keys=changed_symbol_keys,
        )

    deltas, changed_symbol_keys = _drop_redundant_module_deltas(deltas, changed_symbol_keys)
    return AstAnalysis(
        deltas=deltas,
        warnings=warnings,
        parsed_files=parsed_files,
        failed_files=failed_files,
        changed_symbols=len(changed_symbol_keys),
        resource_limited_files=resource_limited_files,
        withheld={
            changed.path: spans
            for changed, _, new_symbols in parsed
            if (spans := _withheld_in(new_symbols))
        },
    )
