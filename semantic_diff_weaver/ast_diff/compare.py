"""Emit structural deltas between matched symbol snapshots."""

from __future__ import annotations

import builtins
import re
import sys
from collections import Counter
from collections.abc import Callable, Hashable, Iterable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import replace
from pathlib import PurePosixPath
from typing import Any, TypeVar

from ..models import LineRange
from ..path_policy import redact_text
from ..source import SourceHunk
from ..source_layout import SOURCE_ROOTS, in_own_package
from .extract import CUT_DIGEST
from .limits import (
    FEATURE_DELTA_KINDS,
    MAX_CHANGED_CALL_CONTEXT_CHARS,
    MAX_CHANGED_VALUE_CHARS,
    MAX_CHANGED_VALUES,
    MAX_DELTA_TEXT_CHARS,
    MAX_EXPLAINED_PAIRS,
    MAX_PROBE_CHARS_PER_SIDE,
)
from .match import symbol_similarity
from .types import CategoryProbe, StructuralDelta, SymbolSnapshot, at_risk_midway
from .withheld import REDACTED, Withheld, compared

# What a module-level name shadows when the module binds it.
BUILTIN_NAMES = frozenset(dir(builtins))

ORDER_SENSITIVE_KINDS = {
    "call_order_change",
    "comparison_change",
    "condition_change",
    "condition_order_change",
    "raise_change",
    "return_change",
    "assignment_change",
    "loop_change",
}


def is_reordering(old_order: Sequence[str], new_order: Sequence[str]) -> bool:
    """Report whether two statement sequences are a permutation of one another.

    ``statement_order`` entries embed unparsed expression content, not just sequence
    identity, so plain inequality also fires on a pure content edit. Ordering means the
    same statements occur in a different sequence, which is exactly a permutation — the
    same test ``_append_call_delta`` already applies to call names.
    """
    return old_order != new_order and Counter(old_order) == Counter(new_order)


def ranges_overlap(start: int, end: int, hunk_start: int, hunk_count: int) -> bool:
    if hunk_count == 0:
        return start <= hunk_start <= end + 1
    return start <= hunk_start + hunk_count - 1 and hunk_start <= end


def matching_hunk(
    old: SymbolSnapshot | None,
    new: SymbolSnapshot | None,
    *,
    old_hunks: Sequence[SourceHunk],
    new_hunks: Sequence[SourceHunk],
    old_path: str,
    new_path: str,
) -> str | None:
    for hunk in new_hunks:
        if new and ranges_overlap(new.start, new.end, hunk.new_start, hunk.new_count):
            return f"{new_path}#{hunk.id}"
    for hunk in old_hunks:
        if old and ranges_overlap(old.start, old.end, hunk.old_start, hunk.old_count):
            return f"{old_path}#{hunk.id}"
    return None


def join_feature_values(values: Iterable[tuple[str, int]]) -> str | None:
    material = [text for text, _ in values]
    return redact_text("; ".join(material), max_chars=MAX_DELTA_TEXT_CHARS) if material else None


def _values_in_display_window(
    snapshot: SymbolSnapshot, feature: str
) -> list[tuple[str, CategoryProbe]]:
    """The values a delta's display text shows, each with its probe.

    The display text joins every value with "; " and stops at `MAX_DELTA_TEXT_CHARS`, so a long
    symbol shows — and has always been classified by — only its first values. Covering the same
    values keeps what a probe changes about classification to prose literals and nothing else;
    a denser probe that reached further was finding new keywords in calls the text never showed.
    """
    kept: list[tuple[str, CategoryProbe]] = []
    offset = 0
    pairs = zip(snapshot.features[feature], snapshot.probes[feature], strict=True)
    for (text, _), probe in pairs:
        if offset >= MAX_DELTA_TEXT_CHARS:
            break
        kept.append((text, probe))
        offset += len(text) + len("; ")
    return kept


def _changed_probes(
    shown: list[tuple[str, CategoryProbe]], other: SymbolSnapshot, feature: str
) -> list[CategoryProbe]:
    """The probes of the shown values the other side does not hold as many times."""
    remaining = Counter(feature_texts(other, feature))
    changed: list[CategoryProbe] = []
    for text, probe in shown:
        if remaining[text]:
            remaining[text] -= 1
        else:
            changed.append(probe)
    return changed


def join_probes(old: SymbolSnapshot, new: SymbolSnapshot, feature: str) -> CategoryProbe | None:
    """Both sides' category probes for `feature`, or None when either side recorded none.

    None sends the category rules back to the display text, which is what a feature without
    probes — or a snapshot built by hand — has always been classified by. Each side's words are
    bounded on their own, so a long old side can never crowd out the new one.

    Both the words and whether the delta compares a boundary are read from the values it
    changed, never from every value it shows: an unchanged `len(items) > 3` made every condition
    changed beside it, a `parent is None` among them, a boundary, and an unchanged
    `order.status = ...` made a changed `count = ...` a state transition.

    The words a retry rule reads also leave out a changed call's keyword arguments that a changed
    call to the same callee on the other side passes as they are: `measure(text, deadline=deadline)`
    becoming `measure(text, deadline=deadline, cfg=cfg)` changes what the call passes, not its
    deadline.
    """
    if feature not in old.probes or feature not in new.probes:
        return None
    old_shown, new_shown = (_values_in_display_window(snapshot, feature) for snapshot in (old, new))
    sides = (_changed_probes(old_shown, new, feature), _changed_probes(new_shown, old, feature))
    words = " ".join(
        " ".join(probe.words for probe in side)[:MAX_PROBE_CHARS_PER_SIDE] for side in sides
    )
    old_retry, new_retry = (
        _retry_side(side, _keywords_by_callee(other))[:MAX_PROBE_CHARS_PER_SIDE]
        for side, other in (sides, sides[::-1])
    )
    retry_words = f"{old_retry} {new_retry}"
    return CategoryProbe(
        words=words,
        compares=any(probe.compares for side in sides for probe in side),
        retry_words=None if retry_words == words else retry_words,
        truths=_truths(old, new) if feature == "calls" else frozenset(),
    )


def _last_name(name: str) -> str:
    return name.rpartition(".")[2]


def _truths(old: SymbolSnapshot, new: SymbolSnapshot) -> frozenset[str]:
    """The last names of the calls whose value the symbol only ever reads as a truth, before and
    after, and the symbol's own when it is annotated `-> bool` (see `CategoryProbe.truths`).

    Every call counts, and not only those that changed: a call that changed holds the words of the
    calls inside it, which may be as they were.
    """
    calls = [probe for side in (old, new) for probe in side.probes["calls"]]
    truths = {_last_name(probe.callee) for probe in calls if probe.as_truth}
    if truths:
        truths -= {_last_name(probe.callee) for probe in calls if not probe.as_truth}
    if new.signature.endswith(" -> bool"):
        truths.add(_last_name(new.qualified_name))
    return frozenset(truths)


def _keywords_by_callee(probes: list[CategoryProbe]) -> dict[str, set[str]]:
    """The digests of the keyword arguments each callee's changed calls pass."""
    passed: dict[str, set[str]] = {}
    for probe in probes:
        if probe.keywords:
            passed.setdefault(probe.callee, set()).update(digest for digest, _ in probe.keywords)
    return passed


def _retry_side(probes: list[CategoryProbe], passed: Mapping[str, AbstractSet[str]]) -> str:
    """The words a retry rule reads in one side's changed values: a call's keyword arguments only
    when no changed call to the same callee on the other side, whose digests `passed` holds, passes
    them as they are."""
    parts: list[str] = []
    for probe in probes:
        parts.append(probe.words if probe.retry_words is None else probe.retry_words)
        kept = passed.get(probe.callee, frozenset())
        parts.extend(words for digest, words in probe.keywords if digest not in kept)
    return " ".join(parts)


def compares_now(old: SymbolSnapshot, new: SymbolSnapshot, feature: str) -> bool | None:
    """Whether a value of `feature` the new side changed compares a boundary, or None when either
    side recorded no probe.

    The delta's probe reads both sides, so an ordering the change replaced made the delta compare a
    boundary although the new side compares none: claim-ledger's `_patterns` came to test
    `decided.position not in {…}` where it tested `decided_in < row['turn_number']`, and its
    obligations asked for inputs just below and just above a membership.
    """
    if feature not in old.probes or feature not in new.probes:
        return None
    new_shown = _values_in_display_window(new, feature)
    return any(probe.compares for probe in _changed_probes(new_shown, old, feature))


def line_ranges(
    old: SymbolSnapshot | None, new: SymbolSnapshot | None
) -> tuple[LineRange | None, LineRange | None]:
    old_range = LineRange(start=old.start, end=old.end) if old else None
    new_range = LineRange(start=new.start, end=new.end) if new else None
    return old_range, new_range


def make_structural_delta(
    path: str,
    old: SymbolSnapshot | None,
    new: SymbolSnapshot | None,
    hunk_id: str | None,
    kind: str,
    old_value: str | None,
    new_value: str | None,
    *,
    probe: CategoryProbe | None = None,
    **metadata: Any,
) -> StructuralDelta:
    old_lines, new_lines = line_ranges(old, new)
    if new is not None:
        symbol_name = new.qualified_name
    elif old is not None:
        symbol_name = old.qualified_name
    else:
        symbol_name = "<unknown>"
    # What the symbol is now, or was if it is gone: a method that only declares what its class's
    # implementations define, and the bases of a method's class, by which one implements another.
    current = new if new is not None else old
    if current is not None and current.declared_only:
        metadata["declared_only"] = True
    if current is not None and current.owner_bases:
        metadata["owner_bases"] = list(current.owner_bases)
    # And an exception class with nothing of its own, whose meaning is where code raises it.
    if current is not None and current.bare_exception:
        metadata["bare_exception"] = True
    return StructuralDelta(
        path=path,
        symbol=symbol_name,
        kind=kind,
        old=redact_text(old_value, max_chars=MAX_DELTA_TEXT_CHARS) if old_value else None,
        new=redact_text(new_value, max_chars=MAX_DELTA_TEXT_CHARS) if new_value else None,
        old_lines=old_lines,
        new_lines=new_lines,
        hunk_id=hunk_id,
        metadata=metadata,
        probe=probe,
        symbol_kind=new.kind if new is not None else old.kind if old is not None else None,
    )


def feature_texts(snapshot: SymbolSnapshot, feature: str) -> list[str]:
    return [text for text, _ in snapshot.features[feature]]


# A word of a feature's text, whole: a variable's name where the code spells it, with the marks
# `\w` leaves out, the vowel signs of a name in Hindi, and without the ellipsis a cut ends with.
# Each is looked up among the names renamed: a pattern of every name tries each at every word.
_WORD = re.compile(r"(?:\w|[^\x00-\x7f…])+")


# A string literal a feature's text holds, which the renaming leaves as it is: prose that spells a
# variable's name does not read it, and a key that spells one is a value of its own, so two texts
# whose literals differ differ under the placeholders too.
_QUOTED_TEXT = re.compile(r"'(?:[^'\\]|\\.)*'" + r'|"(?:[^"\\]|\\.)*"')


def _under_placeholders(snapshot: SymbolSnapshot, feature: str) -> list[str]:
    """A feature's values with the variables the body binds replaced by their placeholders,
    outside the string literals the values hold (see `extract.local_renaming`)."""
    renaming = snapshot.local_renaming

    def renamed(text: str) -> str:
        return _WORD.sub(lambda match: renaming.get(match.group(0), match.group(0)), text)

    def under(text: str) -> str:
        parts: list[str] = []
        read = 0
        for quoted in _QUOTED_TEXT.finditer(text):
            parts.append(renamed(text[read : quoted.start()]))
            parts.append(quoted.group(0))
            read = quoted.end()
        parts.append(renamed(text[read:]))
        return "".join(parts)

    # Compared, and never shown: two texts that differ in what was withheld from them differ.
    return [under(compared(text)) for text in feature_texts(snapshot, feature)]


def renamed_apart(old: SymbolSnapshot, new: SymbolSnapshot, feature: str) -> bool:
    """Whether a feature's values differ in nothing but the names the two bodies give their own
    variables: `total += item` beside `total += value`, where `item` became `value`.

    Each side is read under its own placeholders, so that a real change beside a rename stands
    alone: `item > 0` become `value >= 0` leaves the comparison changed, and the loop and the
    assignment around it as they were.

    Every variable both bodies bind must wear the same placeholder, which is to say that they
    agree on the order the two bodies bind them in. Where a change bound a variable before the
    others, or moved an assignment, one body's `item` and the other's wear different placeholders,
    and a value that then reads the same under them says nothing about what the code does: the
    values are compared as they are written.
    """
    if not old.local_renaming or not new.local_renaming:
        return False
    if old.local_renaming == new.local_renaming:
        return False
    if any(
        placeholder != new.local_renaming[name]
        for name, placeholder in old.local_renaming.items()
        if name in new.local_renaming
    ):
        return False
    return _under_placeholders(old, feature) == _under_placeholders(new, feature)


def suppress_redundant_deltas(deltas: list[StructuralDelta]) -> list[StructuralDelta]:
    """Drop overlapping feature deltas that are explained by a more specific kind.

    Raise changes already imply the underlying call site moved. Pure call-shaped returns
    are also redundant once a call_change is present, and returns of a changed comparison once
    the comparison_change is (see `_maybe_drop_return_when_comparison_explained`).
    """
    result = list(deltas)
    result_kinds = {item.kind for item in result}
    if "raise_change" in result_kinds and "call_change" in result_kinds:
        # What the dropped calls call anew stays known, on the raise: a private callable whose
        # signature changed was followed by its callers when each calls it anew, and claim-ledger's
        # `audit`, which passed `_stopped` a deadline and changed a raise, read as not calling it.
        called_anew = sorted(
            {
                name
                for item in result
                if item.kind == "call_change"
                for name in item.metadata.get("called_anew", ())
            }
        )
        result = [item for item in result if item.kind != "call_change"]
        if called_anew:
            for item in result:
                if item.kind == "raise_change":
                    item.metadata["called_anew"] = called_anew
    return result


def _changed_sides(
    old_values: Iterable[str], new_values: Iterable[str]
) -> tuple[list[str], list[str]]:
    """The values the old side holds more times than the new one, and those the new side does."""
    old_side, new_side = Counter(old_values), Counter(new_values)
    return list((old_side - new_side).elements()), list((new_side - old_side).elements())


def _changed_values(old: SymbolSnapshot, new: SymbolSnapshot, feature: str) -> list[str]:
    """The values of `feature` that one side holds more times than the other, from both sides."""
    removed, added = _changed_sides(feature_texts(old, feature), feature_texts(new, feature))
    return [*removed, *added]


def _around_difference(removed: list[str], added: list[str]) -> tuple[list[str], list[str]]:
    """One call a delta replaced by another, each from shortly before where the two first differ
    when either is too long to record whole, so that their obligation quotes what changed.

    Recorded from its start, each showed only what the two share: django-axes's `setup(...)`
    changed `python_requires` past its long description, and its obligation said only that the
    call differs past the part shown.

    Each is redacted before it is cut: a secret that starts before the cut would keep its end, and
    lose the name that tells it.
    """
    if len(removed) != 1 or len(added) != 1:
        return removed, added
    before, after = (redact_text(text, max_chars=sys.maxsize) for text in (*removed, *added))
    if max(len(before), len(after)) <= MAX_CHANGED_VALUE_CHARS:
        return removed, added
    if CUT_DIGEST.sub("", before) == CUT_DIGEST.sub("", after):
        # They differ only past where both were cut: from its start, each shows what it calls.
        return removed, added
    shared = 0
    for one, other in zip(before, after, strict=False):
        if one != other:
            break
        shared += 1
    start = shared - MAX_CHANGED_CALL_CONTEXT_CHARS
    if start <= 0:
        return removed, added
    return [f"…{before[start:]}"], [f"…{after[start:]}"]


def _withheld_alike(
    old: SymbolSnapshot, new: SymbolSnapshot
) -> tuple[SymbolSnapshot, SymbolSnapshot]:
    """Both sides, with what is withheld from one value withheld from every other that is the same
    code: `self.key = Secret('…')` become `self.token = Secret('…')` makes the call it made, though
    only the new name tells that the call is given a secret."""
    withheld = [
        text
        for side in (old, new)
        for values in side.features.values()
        for text, _ in values
        if isinstance(text, Withheld)
    ]
    if not withheld:
        return old, new
    # Of those that are the same code, the last shows the least of it.
    withheld.sort(key=lambda text: text.count(REDACTED))
    shown = {text.compared: text for text in withheld}

    def alike(side: SymbolSnapshot) -> SymbolSnapshot:
        features = {
            feature: tuple((shown.get(compared(text), text), line) for text, line in values)
            for feature, values in side.features.items()
        }
        return replace(side, features=features)

    return alike(old), alike(new)


def _differ_only_redacted(removed: Sequence[str], added: Sequence[str]) -> bool:
    """Whether the values replaced others that read as they do once redacted: what differs is a
    secret, or part of what was redacted with one."""
    if Counter(map(compared, removed)) == Counter(map(compared, added)):
        return False
    before, after = (Counter(map(str, values)) for values in (removed, added))
    if before != after and len(removed) == len(added) <= MAX_CHANGED_VALUES:
        # A changed line is recorded with what only the patterns redact, so a few are redacted here.
        before, after = (
            Counter(redact_text(value, max_chars=sys.maxsize) for value in values)
            for values in (removed, added)
        )
    return before == after


def changed_value_metadata(removed: Sequence[str], added: Sequence[str]) -> dict[str, Any]:
    """Which of the values a delta shows it changed, for its metadata.

    The display texts join every value of each side, and stop at `MAX_DELTA_TEXT_CHARS`, so they
    cannot say which values differ. The obligations of the finding quote these instead: the
    condition a branch now tests, the call whose arguments changed. Each value is redacted again,
    as the display text is. Where both sides then read alike, it says so.
    """
    return {
        **({"redacted_only": True} if _differ_only_redacted(removed, added) else {}),
        "removed": [
            redact_text(value, max_chars=MAX_CHANGED_VALUE_CHARS)
            for value in removed[:MAX_CHANGED_VALUES]
        ],
        "added": [
            redact_text(value, max_chars=MAX_CHANGED_VALUE_CHARS)
            for value in added[:MAX_CHANGED_VALUES]
        ],
        "removed_total": len(removed),
        "added_total": len(added),
    }


def _on_both_sides(
    metadata: Mapping[str, Any],
    removed: Sequence[str],
    added: Sequence[str],
    old_values: Iterable[str],
    new_values: Iterable[str],
) -> dict[str, list[str]]:
    """The changed values that `metadata` shows and both sides hold, one of them more times: those
    added that the old side held already, and those removed that the new side still holds.

    `return False` written in one more branch is no value the function did not return. Two values
    can read alike once cut or redacted: one that also stands for a value of one side alone is
    left out, as that value is new, or gone.
    """

    def held(values: Sequence[str], shown: Sequence[str], other: frozenset[str]) -> list[str]:
        pairs = list(zip(values, shown, strict=False))  # Only the first few are shown.
        alone = {text for value, text in pairs if value not in other}
        return list(
            dict.fromkeys(text for value, text in pairs if value in other and text not in alone)
        )

    before = held(added, metadata["added"], frozenset(old_values))
    after = held(removed, metadata["removed"], frozenset(new_values))
    return {
        **({"held_before": before} if before else {}),
        **({"held_after": after} if after else {}),
    }


def _maybe_drop_return_when_comparison_explained(
    result: list[StructuralDelta], old: SymbolSnapshot, new: SymbolSnapshot
) -> list[StructuralDelta]:
    """Drop a return change whose changed values each show a changed comparison.

    `return x < 5` to `return x <= 5` changes a comparison and a return value, and the comparison
    says what changed. Any changed comparison used to drop its symbol's return change, so when
    `Argument.get_help_record` lost both an `if self.help is None` and the `return None` under
    it, the one change a caller sees went unreported.
    """
    result_kinds = {item.kind for item in result}
    if "return_change" not in result_kinds or "comparison_change" not in result_kinds:
        return result
    # A comparison's value is its expression followed by its operators, `x < 5 [Lt]`.
    comparisons = [text.rsplit(" [", 1)[0] for text in _changed_values(old, new, "comparisons")]
    returns = _changed_values(old, new, "returns")
    if len(returns) * len(comparisons) > MAX_EXPLAINED_PAIRS:
        # More than a function someone wrote holds: the return change stays.
        return result
    if returns and all(any(item in value for item in comparisons) for value in returns):
        return [item for item in result if item.kind != "return_change"]
    return result


# Builtins that compute in-process and reach nothing outside it: a changed `len()` or
# `isinstance()` is the symbol's own logic, not an interaction with a dependency. `open`, `print`,
# `input`, `exec`, `eval`, `compile`, `__import__`, and `breakpoint` reach out, and are left out.
PURE_BUILTINS = frozenset(
    {
        "abs", "all", "any", "ascii", "bin", "bool", "bytearray", "bytes", "callable", "chr",
        "complex", "delattr", "dict", "dir", "divmod", "enumerate", "filter", "float", "format",
        "frozenset", "getattr", "hasattr", "hash", "hex", "id", "int", "isinstance", "issubclass",
        "iter", "len", "list", "map", "max", "min", "next", "object", "oct", "ord", "pow", "range",
        "repr", "reversed", "round", "set", "setattr", "slice", "sorted", "str", "sum", "super",
        "tuple", "type", "vars", "zip",
    }
)  # fmt: skip


def own_call_names(*revisions: Sequence[SymbolSnapshot]) -> frozenset[str]:
    """The names a call reaches a module's own code by, in either revision.

    A function or class the module defines is called by its name, and a method one of its classes
    defines by `self.<method>`, `cls.<method>`, or `<Class>.<method>`. A method inherited from
    another module's class is not among them, and neither is an attribute that holds a callable:
    `self.callback()` calls whatever was stored there.
    """
    names: set[str] = set()
    for symbols in revisions:
        for item in symbols:
            if item.kind in {"method", "async_method"}:
                method = item.qualified_name.rsplit(".", 1)[1]
                names.update((item.qualified_name, f"self.{method}", f"cls.{method}"))
            elif item.kind != "module":
                names.add(item.qualified_name.rsplit(".", 1)[-1])
    return frozenset(names)


def root_package(path: str) -> str | None:
    """The top-level package a file belongs to, read from its path without a `src` or `lib`
    directory: `requests` for `src/requests/models.py`, and none for a file outside a directory.
    """
    parts = PurePosixPath(path).parts
    if parts and parts[0] in SOURCE_ROOTS:
        parts = parts[1:]
    return parts[0] if len(parts) > 1 else None


def first_party_names(
    path: str, *revisions: Sequence[SymbolSnapshot], files: AbstractSet[str] = frozenset()
) -> frozenset[str]:
    """The names a module's imports bind to code of its own package, in either revision.

    An import is of the package's own code when it is relative, `from . import _types`, or names
    the top-level package the file belongs to, `from black.nodes import is_yield` in
    `src/black/linegen.py`. Where the repository keeps that package deeper, `files`, its files,
    show the module the import names beside this one: `from kg_engine.gate import check` in
    `scripts/kg_engine/server.py`. A name some import binds to other code is not one of them.
    """
    root = root_package(path)
    targets: dict[str, set[str]] = {}
    for symbols in revisions:
        for item in symbols:
            for name, imported in item.imported.items():
                targets.setdefault(name, set()).update(imported)
    return frozenset(
        name
        for name, imported in targets.items()
        if all(
            target.startswith(".")
            or (root is not None and target.split(".", 1)[0] == root)
            or in_own_package(path, target, files)
            for target in imported
        )
    )


def is_internal_call(
    name: str, own_calls: frozenset[str], first_party: frozenset[str] = frozenset()
) -> bool:
    """Whether a call reaches only the caller's own code: its module's, a pure builtin, or what
    an import of its own package binds.

    `self.client.fetch` calls whatever `self` holds, which may be anything, and a name the module
    imports from another package is that package's code.
    """
    return name in own_calls or name in PURE_BUILTINS or name.split(".", 1)[0] in first_party


def is_builtin_call(
    name: str, own_calls: frozenset[str], first_party: frozenset[str] = frozenset()
) -> bool:
    """Whether a call reaches a pure builtin that the module neither defines nor binds by an
    import of its own package: `round(x)` is Python's, unless the module defines its own `round`.
    """
    return (
        name in PURE_BUILTINS and name not in own_calls and name.split(".", 1)[0] not in first_party
    )


def _internal_builtins(
    changed: Sequence[str], own_calls: frozenset[str], first_party: frozenset[str]
) -> dict[str, str]:
    """Whether the changed calls of an internal call change are all Python's builtins, `all`, or
    only some of them, `some`; nothing when none is. Its obligation then says the call is built
    into Python rather than its own project's code: `round(delta.days / 365)` is not."""
    builtins = sum(is_builtin_call(name, own_calls, first_party) for name in changed)
    if not builtins:
        return {}
    return {"internal_builtins": "all" if builtins == len(changed) else "some"}


def _append_call_delta(
    result: list[StructuralDelta],
    path: str,
    old: SymbolSnapshot,
    new: SymbolSnapshot,
    hunk_id: str | None,
    own_calls: frozenset[str],
    first_party: frozenset[str],
) -> None:
    old_names = feature_texts(old, "calls")
    new_names = feature_texts(new, "calls")
    if old_names == new_names:
        return
    if renamed_apart(old, new, "calls"):
        # The same calls, passing the same variables under new names.
        return
    removed, added = _changed_sides(old_names, new_names)
    kind = "call_change" if removed or added else "call_order_change"
    changed = sorted({item.split("(", 1)[0] for item in (*removed, *added)})
    flow = {"reaches_output": True} if changes_output(old, new, "calls") else {}
    internal = bool(changed) and all(
        is_internal_call(name, own_calls, first_party) for name in changed
    )
    builtins = _internal_builtins(changed, own_calls, first_party) if internal else {}
    metadata = changed_value_metadata(*_around_difference(removed, added))
    metadata.update(_on_both_sides(metadata, removed, added, old_names, new_names))
    result.append(
        make_structural_delta(
            path,
            old,
            new,
            hunk_id,
            kind,
            "; ".join(old_names),
            "; ".join(new_names),
            probe=join_probes(old, new, "calls"),
            old_calls=[item.split("(", 1)[0] for item in old_names],
            new_calls=[item.split("(", 1)[0] for item in new_names],
            # What each call the new side makes anew calls, of however many: a private callable
            # whose signature changed was followed by its callers when each calls it anew.
            called_anew=sorted({item.split("(", 1)[0] for item in added}),
            # Every call that changed reaches only this package's own code: the call rule tells
            # it from a dependency by this alone.
            internal_calls=internal,
            **builtins,
            **metadata,
            **flow,
        )
    )


def _maybe_drop_return_when_call_explained(
    result: list[StructuralDelta], old: SymbolSnapshot, new: SymbolSnapshot
) -> list[StructuralDelta]:
    result_kinds = {item.kind for item in result}
    if "return_change" not in result_kinds or "call_change" not in result_kinds:
        return result
    return_values = [
        text.lstrip() for text in (*feature_texts(old, "returns"), *feature_texts(new, "returns"))
    ]
    if return_values and all(
        "(" in value and not value.startswith(("{", "[", "(")) for value in return_values
    ):
        return [item for item in result if item.kind != "return_change"]
    return result


# The literals a falsy value can become and stay falsy: `return rule_added` under
# `if not rule_added`, which can only hand back a falsy value, and `return False` agree.
FALSY_LITERALS = frozenset({"False", "None", "0", "''", '""', "()", "[]", "{}"})
# What a call calls, as written before its arguments: a name or an attribute chain, awaited or not.
_CALLEE = re.compile(r"(?:await )?[A-Za-z_][\w.]*")


def _callee(value: str) -> str | None:
    """The callee a returned value calls, `await client.fetch_token` for `await
    client.fetch_token(url, **kwargs)`, or None for a value that is not a single call."""
    head, parenthesis, _ = value.strip().partition("(")
    return head if parenthesis and _CALLEE.fullmatch(head) else None


def _whole_value(name: str, snapshot: SymbolSnapshot) -> str | None:
    """What a local variable an exit returns holds, when the callable's own code assigns it once,
    whole, and never changes it in place: `client.fetch_token(url, **params)` for `token`."""
    for local, assignments, count, _, changes in snapshot.definitions:
        if local == name:
            if count == 1 and len(assignments) == 1 and not changes:
                how, value, _ = assignments[0]
                return value if how == "value" else None
            return None
    return None


def _returns_call_directly(old: SymbolSnapshot, removed: list[str], added: list[str]) -> bool:
    """Whether each removed return value is a local that held a call's result, and an added one
    now returns a call of the same callee directly: `token = await client.fetch_token(url,
    **params)` and `return token` became `return await client.fetch_token(url, **kwargs)`. What
    the call is passed is the call's own change."""
    remaining = Counter(_callee(item) for item in added)
    for name in removed:
        value = _whole_value(name, old) if name.isidentifier() else None
        callee = _callee(value) if value is not None else None
        if callee is None or not remaining[callee]:
            return False
        remaining[callee] -= 1
    return True


def _returns_falsy_as_literal(old: SymbolSnapshot, removed: list[str], added: list[str]) -> bool:
    """Whether each removed return value is a name returned right under `if not <it>`, a falsy
    value, and each added one a falsy literal: `if not rule_added: return rule_added` and
    `return False`."""
    guarded = {
        value
        for kind, value, conditions in old.exits
        if kind == "return"
        and value.isidentifier()
        and conditions
        and conditions[-1] == ("if", f"not {value}")
    }
    return all(item in guarded for item in removed) and all(
        item in FALSY_LITERALS for item in added
    )


def _maybe_drop_return_when_value_kept(
    result: list[StructuralDelta], old: SymbolSnapshot, new: SymbolSnapshot
) -> list[StructuralDelta]:
    """Drop a return change whose returned values did not change, beside the symbol's other
    changes, which say what did.

    pycasbin#398 checks for a duplicate rule before it writes, where `rule_added =
    self.model.add_policy(...)` and `if not rule_added: return rule_added` became `if
    self.model.has_policy(...): return False`; authlib#1026 passes the configured parameters when
    it builds the client, where `return token` became `return await client.fetch_token(url,
    **kwargs)`. A blind review judged noise each return contract their return changes asked for:
    what changed is the order of the writes and the call's arguments, and the other deltas carry
    them. A return change that is its symbol's only change stays.
    """
    if len(result) < 2 or not any(item.kind == "return_change" for item in result):
        return result
    removed, added = _changed_sides(feature_texts(old, "returns"), feature_texts(new, "returns"))
    if not removed or len(removed) != len(added):
        return result
    if _returns_call_directly(old, removed, added) or _returns_falsy_as_literal(
        old, removed, added
    ):
        return [item for item in result if item.kind != "return_change"]
    return result


_Written = TypeVar("_Written", bound=Hashable)


def _changed_writes(
    old: SymbolSnapshot,
    new: SymbolSnapshot,
    record: Callable[[SymbolSnapshot], tuple[_Written, ...]],
) -> list[_Written]:
    """What a per-assignment record, such as `assigned`, holds for each assignment that differs
    between the two sides.

    A module's assignment delta shows every module-level assignment, so only this tells which
    changed: `CODE_ROOTS` when that tuple alone gained an entry. A snapshot built without the
    record holds none.
    """
    sides: list[Counter[tuple[str, _Written]]] = []
    for snapshot in (old, new):
        values = snapshot.features["assignments"]
        written = record(snapshot)
        if len(written) != len(values):
            return []
        sides.append(Counter(zip((text for text, _ in values), written, strict=True)))
    old_side, new_side = sides
    changed = (old_side - new_side) + (new_side - old_side)
    return [value for _, value in changed]


def _changed_names(
    old: SymbolSnapshot,
    new: SymbolSnapshot,
    record: Callable[[SymbolSnapshot], tuple[frozenset[str], ...]],
) -> list[str]:
    return sorted({name for names in _changed_writes(old, new, record) for name in names})


def _changed_assignment_targets(old: SymbolSnapshot, new: SymbolSnapshot) -> list[str]:
    """The variables written by the assignments that differ between the two sides."""
    return _changed_names(old, new, lambda snapshot: snapshot.assigned)


def _listed_names(old: SymbolSnapshot, new: SymbolSnapshot) -> list[str]:
    """The variables that the new side's changed assignments give a value listing cases (see
    `extract.lists_cases`). None for a snapshot built without that record."""
    values = new.features["assignments"]
    if not len(values) == len(new.assigned) == len(new.listing):
        return []
    if len(old.features["assignments"]) != len(old.assigned):
        return []
    remaining = Counter(
        zip((text for text, _ in old.features["assignments"]), old.assigned, strict=True)
    )
    listed: set[str] = set()
    for (text, _), written, listing in zip(values, new.assigned, new.listing, strict=True):
        if remaining[(text, written)]:
            remaining[(text, written)] -= 1
        elif listing:
            listed.update(written)
    return sorted(listed)


def _gained_items(old: SymbolSnapshot, new: SymbolSnapshot) -> list[list[Any]]:
    """For each variable that a changed assignment of the new side gives a value listing cases
    (see `extract.listed_items`), the items no assignment of the old side gave it: at most
    `MAX_CHANGED_VALUES` of them, how many, and whether the old side wrote the variable at all.
    A name of Python's own, as `__all__` or `__slots__`, has none. None for a snapshot built
    without that record."""
    values = new.features["assignments"]
    if not len(values) == len(new.assigned) == len(new.items):
        return []
    if not len(old.features["assignments"]) == len(old.assigned) == len(old.items):
        return []
    before: dict[str, set[str]] = {}
    for written, items in zip(old.assigned, old.items, strict=True):
        for name in written:
            before.setdefault(name, set()).update(items)
    remaining = Counter(
        zip((text for text, _ in old.features["assignments"]), old.assigned, strict=True)
    )
    found: list[list[Any]] = []
    for (text, _), written, items in zip(values, new.assigned, new.items, strict=True):
        if remaining[(text, written)]:
            remaining[(text, written)] -= 1
            continue
        for name in sorted(written):
            if name.startswith("__") and name.endswith("__"):
                # Python's own names: `__all__` has its scenario, `__slots__` lists no case.
                continue
            gained = [item for item in dict.fromkeys(items) if item not in before.get(name, ())]
            if gained:
                found.append([name, gained[:MAX_CHANGED_VALUES], len(gained), name in before])
    return found


def _changed_assignments(
    snapshot: SymbolSnapshot, other: SymbolSnapshot
) -> list[tuple[frozenset[str], tuple[str, tuple[str, ...]]]]:
    """The assignments of `snapshot` that `other` does not hold as many times: the variables each
    writes, and what the schemas in its value describe (see `extract.described_value`). None for a
    snapshot built without those records."""
    values = snapshot.features["assignments"]
    if not len(values) == len(snapshot.assigned) == len(snapshot.descriptions):
        return []
    if len(other.features["assignments"]) != len(other.assigned):
        return []
    remaining = Counter(
        zip((text for text, _ in other.features["assignments"]), other.assigned, strict=True)
    )
    changed = []
    for (text, _), written, described in zip(
        values, snapshot.assigned, snapshot.descriptions, strict=True
    ):
        if remaining[(text, written)]:
            remaining[(text, written)] -= 1
        else:
            changed.append((written, described))
    return changed


def _described_by_name(
    assignments: Iterable[tuple[frozenset[str], tuple[str, tuple[str, ...]]]],
) -> dict[str, list[tuple[str, tuple[str, ...]]]]:
    """What the schemas in each assignment describe, by each variable the assignment writes."""
    found: dict[str, list[tuple[str, tuple[str, ...]]]] = {}
    for written, described in assignments:
        for name in written:
            found.setdefault(name, []).append(described)
    return found


def _redescribed_names(
    old: SymbolSnapshot, new: SymbolSnapshot
) -> tuple[list[str], list[list[str]]]:
    """The variables whose one changed assignment on each side differs only in the `description`
    texts of the schemas its value holds, and those texts that changed, each as `[before, after]`,
    one side empty for a description added or removed.

    A module that adds a constant beside a tool's redescribed schema is no redescribed body (see
    `is_redescribed`), while the schema's assignment still differs only in what it describes.
    """
    removed = _described_by_name(_changed_assignments(old, new))
    added = _described_by_name(_changed_assignments(new, old))
    names: list[str] = []
    texts: list[list[str]] = []
    for name in sorted(removed):
        before, after = removed[name], added.get(name, [])
        if len(before) != 1 or len(after) != 1 or not before[0][0]:
            continue
        if before[0][0] != after[0][0]:
            continue
        names.append(name)
        gone = list((Counter(before[0][1]) - Counter(after[0][1])).elements())
        came = list((Counter(after[0][1]) - Counter(before[0][1])).elements())
        for index in range(max(len(gone), len(came))):
            texts.append(
                [
                    gone[index] if index < len(gone) else "",
                    came[index] if index < len(came) else "",
                ]
            )
    return names, texts


def _keyed_assignments(
    snapshot: SymbolSnapshot, other: SymbolSnapshot
) -> dict[str, dict[tuple[str, ...], str] | None]:
    """By target as written, the keys of each dict literal that an assignment of `snapshot`, one
    `other` does not hold as many times, assigns: None for a target more than one such assignment
    writes, and nothing for a snapshot built without the keys."""
    values = snapshot.features["assignments"]
    if len(snapshot.keys) != len(values):
        return {}
    remaining = Counter(text for text, _ in other.features["assignments"])
    found: dict[str, dict[tuple[str, ...], str] | None] = {}
    for (text, _), keys in zip(values, snapshot.keys, strict=True):
        if remaining[text]:
            remaining[text] -= 1
            continue
        target = text.split(" = ", 1)[0]
        if not keys or "," in target:
            continue
        found[target] = None if target in found else dict(keys)
    return found


def _new_roots(
    paths: Iterable[tuple[str, ...]], other: Iterable[tuple[str, ...]]
) -> list[list[str]]:
    """Each path of `paths`, cut back to the shortest part of it that no path of `other` begins
    with: a dict that came or went whole is named once, not by each key it holds."""
    known = {path[:length] for path in other for length in range(1, len(path) + 1)}
    roots: dict[tuple[str, ...], None] = {}
    for path in paths:
        length = next(
            (size for size in range(1, len(path) + 1) if path[:size] not in known), len(path)
        )
        roots.setdefault(path[:length])
    return [list(path) for path in roots]


def _rekeyed_values(old: SymbolSnapshot, new: SymbolSnapshot) -> list[list[Any]]:
    """Each target whose one changed assignment on each side assigns a dict literal: the target,
    and the keys the dict gained, lost, and holds another value for, each as its path of keys, at
    most `MAX_CHANGED_VALUES` of each, with how many. A dict that gained or lost a dict whole is
    named by that dict's key alone.

    A quote of such a value says what it holds as far as recorded, which need not reach what
    changed in it: claim-ledger's `VERDICT_TABLE` gained three keys, and its obligation quoted
    the value cut where the two sides first differ.
    """
    before, after = _keyed_assignments(old, new), _keyed_assignments(new, old)
    found: list[list[Any]] = []
    for target in sorted(set(before) & set(after)):
        old_keys, new_keys = before[target], after[target]
        if old_keys is None or new_keys is None:
            continue
        gained = _new_roots((path for path in new_keys if path not in old_keys), old_keys)
        lost = _new_roots((path for path in old_keys if path not in new_keys), new_keys)
        changed = [
            list(path) for path, digest in new_keys.items() if old_keys.get(path, digest) != digest
        ]
        if gained or lost or changed:
            found.append(
                [
                    target,
                    gained[:MAX_CHANGED_VALUES],
                    len(gained),
                    lost[:MAX_CHANGED_VALUES],
                    len(lost),
                    changed[:MAX_CHANGED_VALUES],
                    len(changed),
                ]
            )
    return found


# What stands between an assignment's targets and its value, as `extract` writes it: `x = 1`, and
# `x Add= 1` for `x += 1`.
_ASSIGNS = re.compile(r" \w*= ")


def _declared_values(removed: Sequence[str], added: Sequence[str]) -> dict[str, Any]:
    """The changed assignments a delta shows that are annotations without a value, `b: int`, as it
    shows them, and whether no changed assignment gives a value where one now stands.

    Read from each text whole: cut, an assignment with long targets shows no value either.
    """

    def declared(text: str) -> bool:
        return _ASSIGNS.search(text) is None

    shown = [
        redact_text(text, max_chars=MAX_CHANGED_VALUE_CHARS)
        for text in (*removed[:MAX_CHANGED_VALUES], *added[:MAX_CHANGED_VALUES])
        if declared(text)
    ]
    if not shown:
        return {}
    return {
        "declared_values": list(dict.fromkeys(shown)),
        **({"no_value_added": True} if all(map(declared, added or removed)) else {}),
    }


def _assignment_metadata(old: SymbolSnapshot, new: SymbolSnapshot) -> dict[str, Any]:
    """What the changed assignments write, for the category rules: the variables, the last name
    each target writes, and whether any sets an attribute or an item of `self` or `cls`. And, for
    the obligations of a module's: the variables whose values were only redescribed, those no
    assignment of the old side wrote, and the names `__all__` gained or lost."""
    metadata: dict[str, Any] = {
        "assigned_names": _changed_assignment_targets(old, new),
        "stored_names": _changed_names(old, new, lambda snapshot: snapshot.stored),
    }
    if all(len(snapshot.local) == len(snapshot.features["assignments"]) for snapshot in (old, new)):
        # The names the changed assignments bind in the function's own scope, which its next
        # call binds anew: no state a later call finds.
        metadata["local_names"] = _changed_names(old, new, lambda snapshot: snapshot.local)
    if any(_changed_writes(old, new, lambda snapshot: snapshot.on_instance)):
        metadata["writes_instance"] = True
    described, texts = _redescribed_names(old, new)
    if described:
        metadata["described_names"] = described
        metadata["described_texts"] = texts[:MAX_CHANGED_VALUES]
        metadata["described_total"] = len(texts)
    written_before = {name for names in old.assigned for name in names}
    added_names = [name for name in metadata["assigned_names"] if name not in written_before]
    if added_names:
        metadata["added_names"] = added_names
    listed = _listed_names(old, new)
    if listed:
        metadata["listed_names"] = listed
    gained = _gained_items(old, new)
    if gained:
        metadata["gained_items"] = gained
    rekeyed = _rekeyed_values(old, new)
    if rekeyed:
        metadata["rekeyed"] = rekeyed[:MAX_CHANGED_VALUES]
    if old.exports != new.exports:
        for side, names in (
            ("added", sorted(set(new.exports) - set(old.exports))),
            ("removed", sorted(set(old.exports) - set(new.exports))),
        ):
            metadata[f"exports_{side}"] = names[:MAX_CHANGED_VALUES]
            metadata[f"exports_{side}_total"] = len(names)
    return metadata


def _changed_lines(snapshot: SymbolSnapshot, other: SymbolSnapshot, feature: str) -> list[int]:
    """The lines of the values of `feature` that `snapshot` holds more times than `other`."""
    remaining = Counter(feature_texts(other, feature))
    lines: list[int] = []
    for text, line in snapshot.features[feature]:
        if remaining[text]:
            remaining[text] -= 1
        else:
            lines.append(line)
    return lines


def returns_plain(new: SymbolSnapshot, added: Sequence[str]) -> bool:
    """Whether what a callable returns where its return changed is surely `None`, a boolean, or a
    number: each value the change added is, or, where it only removed some, each it still returns.
    Its obligation then asks for no fields and no shape, which such a value has not."""
    values = added or feature_texts(new, "returns")
    return bool(values) and all(value in new.plain_returns for value in values)


def route_changes(old: SymbolSnapshot, new: SymbolSnapshot) -> dict[str, Any]:
    """What a changed return changed in the table of callables written in place that it calls
    through, when the table is all it changed, for its delta's metadata; empty otherwise.

    Such a value is what the callable its key picks returns, so the table says only which callable
    that is: claim-ledger's `main` returned `{'recording': recording, ...}[args.command](args)` and
    gained the route `'misplaced': misplaced`, and its obligation asked for the returned value's
    type, fields, and shape. One returned value changed on each side, each calls through such a
    table (see `extract.dispatch_table`), and what picks the route, the arguments, the fallback,
    and the await are the same. The metadata names the routes the table gained, lost, and sent to
    another callable, at most `MAX_CHANGED_VALUES` of each, and how many; how many it kept; and
    what picks the route, the arguments, the fallback, and whether the call is awaited.
    """
    removed, added = _changed_sides(feature_texts(old, "returns"), feature_texts(new, "returns"))
    if len(removed) != 1 or len(added) != 1:
        return {}
    before, after = old.dispatches.get(removed[0]), new.dispatches.get(added[0])
    if before is None or after is None or before[:4] != after[:4]:
        return {}
    old_routes, new_routes = dict(before[4]), dict(after[4])
    gained = [[key, target] for key, target in new_routes.items() if key not in old_routes]
    lost = [[key, target] for key, target in old_routes.items() if key not in new_routes]
    moved = [
        [key, old_routes[key], target]
        for key, target in new_routes.items()
        if key in old_routes and old_routes[key] != target
    ]
    if not (gained or lost or moved):
        # The same routes in another order, or a key written twice: no input reaches another
        # callable.
        return {}
    picked_by, arguments, fallback, awaited, _ = after
    kept = sum(1 for key, target in new_routes.items() if old_routes.get(key) == target)
    return {
        "route_key": picked_by,
        "route_arguments": arguments,
        "route_fallback": fallback,
        "route_awaited": awaited,
        "routes_added": gained[:MAX_CHANGED_VALUES],
        "routes_removed": lost[:MAX_CHANGED_VALUES],
        "routes_moved": moved[:MAX_CHANGED_VALUES],
        "routes_added_total": len(gained),
        "routes_removed_total": len(lost),
        "routes_moved_total": len(moved),
        "routes_kept": kept,
    }


def changes_output(old: SymbolSnapshot, new: SymbolSnapshot, feature: str) -> bool:
    """Whether a value of `feature` that one side holds and the other does not sits on a line
    that feeds what that side's function returns or yields (see `extract.output_lines`)."""
    return any(line in old.output_lines for line in _changed_lines(old, new, feature)) or any(
        line in new.output_lines for line in _changed_lines(new, old, feature)
    )


def _append_feature_deltas(
    result: list[StructuralDelta],
    path: str,
    old: SymbolSnapshot,
    new: SymbolSnapshot,
    hunk_id: str | None,
) -> None:
    for feature, kind in FEATURE_DELTA_KINDS:
        old_values = feature_texts(old, feature)
        new_values = feature_texts(new, feature)
        if old_values == new_values:
            continue
        if renamed_apart(old, new, feature):
            # Only what the body calls its own variables differs here.
            continue
        removed, added = _changed_sides(old_values, new_values)
        effective_kind = (
            "condition_order_change" if feature == "conditions" and not (removed or added) else kind
        )
        metadata = changed_value_metadata(removed, added)
        metadata.update(_on_both_sides(metadata, removed, added, old_values, new_values))
        if feature == "assignments":
            metadata.update(_assignment_metadata(old, new))
            metadata.update(_declared_values(removed, added))
        if feature == "returns":
            metadata.update(route_changes(old, new))
            if returns_plain(new, added):
                metadata["returns_plain"] = True
            if old.returns_nothing and new.returns_nothing:
                metadata["returns_nothing"] = True
            if _only_ends(old, new, (*removed, *added)):
                metadata["only_ends"] = True
        if (
            feature in {"comparisons", "conditions"}
            and (now := compares_now(old, new, feature)) is not None
        ):
            metadata["compares_now"] = now
        if changes_output(old, new, feature):
            metadata["reaches_output"] = True
        result.append(
            make_structural_delta(
                path,
                old,
                new,
                hunk_id,
                effective_kind,
                join_feature_values(old.features[feature]),
                join_feature_values(new.features[feature]),
                probe=join_probes(old, new, feature),
                **metadata,
            )
        )


# What makes a generator something other than an iterator to its caller: the code after a `with`
# block or a test runs what follows its `yield`.
_NOT_ITERATED = frozenset({"contextmanager", "asynccontextmanager", "fixture"})


def _only_ends(old: SymbolSnapshot, new: SymbolSnapshot, values: Sequence[str]) -> bool:
    """Whether the `values` a change adds to or removes from what a generator returns are all
    `None`, which ends its iteration and gives its caller nothing. There are none where the same
    values only changed places."""
    return (
        bool(values)
        and old.yields
        and new.yields
        and all(value == "None" for value in values)
        and not any(item.rsplit(".", 1)[-1] in _NOT_ITERATED for item in new.decorators)
    )


def is_reworded(old: SymbolSnapshot, new: SymbolSnapshot) -> bool:
    """Whether two bodies differ in nothing but the wording of the exception messages they raise.

    httpx's "an sync iterator" became "a sync iterator": the same exception, raised from the same
    place, with the same values in its message. A message that now interpolates a value it did
    not, as `f"Unknown scheme {url.scheme!r}"` for "Unknown scheme", is a change of what it says.
    """
    return (
        old.fingerprint != new.fingerprint
        and old.fingerprint_without_messages is not None
        and old.fingerprint_without_messages == new.fingerprint_without_messages
    )


def only_locals_renamed(old: SymbolSnapshot, new: SymbolSnapshot) -> bool:
    """Whether two bodies differ in nothing but the names they give the variables they bind.

    `item` renamed to `value` throughout a function spells its every comparison, condition, loop,
    and assignment anew, and changes nothing a caller can see: nothing but introspection, or the
    message of an `UnboundLocalError`, reads such a name (see `extract.local_renaming`). A renamed
    parameter is a signature change, since a caller may pass it by name, and is no rename of this
    kind; neither is one beside a changed decorator, which reads the body it wraps.
    """
    return (
        old.fingerprint != new.fingerprint
        and old.signature == new.signature
        and old.default_map == new.default_map
        and old.decorators == new.decorators
        and old.fingerprint_without_local_names is not None
        and old.fingerprint_without_local_names == new.fingerprint_without_local_names
    )


def renamed_values(old: SymbolSnapshot | None, new: SymbolSnapshot | None) -> dict[str, str]:
    """The module values a changed file renamed, each old name to its new one, from the file's
    two module snapshots (see `extract.module_values`).

    A name the old file binds once that the new file never mentions, and a name the new file binds
    once that the old file never mentioned, in any role, bound to the same code, are one value
    renamed, when no other name that left the file or came into it holds that code:
    `STAPLE = None` become `UNCOUNTED = None`. Two names of one value that both files still
    mention may mean two different things, as two settings that are both 0.05 do, and are no
    rename.
    """
    if old is None or new is None or not old.module_values or not new.module_values:
        return {}
    left: dict[str, list[str]] = {}
    came: dict[str, list[str]] = {}
    for name, value in old.module_values.items():
        if name not in new.module_mentions:
            left.setdefault(value, []).append(name)
    for name, value in new.module_values.items():
        if name not in old.module_mentions:
            came.setdefault(value, []).append(name)
    return {
        left[value][0]: names[0]
        for value, names in came.items()
        if len(names) == 1 and len(left.get(value, ())) == 1
    }


def only_values_renamed(
    old: SymbolSnapshot, new: SymbolSnapshot, renamed: Mapping[str, str]
) -> bool:
    """Whether a function's or a class's two bodies differ in nothing but the names of module
    values their module renamed (see `renamed_values`).

    `return count is STAPLE` become `return count is UNCOUNTED`, where `STAPLE = None` became
    `UNCOUNTED = None` and no code of the file names `STAPLE` any longer, reads the same value
    and returns what it returned. The bodies must be equal once each module value they read wears
    a placeholder of its value, their signatures, defaults, and decorators equal, and the values
    each reads the same but for those renamed, of which they read at least one. A body that also
    changed in any other way, or that renamed its own variables too, is compared as it is.
    """
    if (
        not renamed
        or old.fingerprint == new.fingerprint
        or old.fingerprint_without_value_names is None
        or old.fingerprint_without_value_names != new.fingerprint_without_value_names
        or old.signature != new.signature
        or old.default_map != new.default_map
        or old.decorators != new.decorators
    ):
        return False
    read = {renamed.get(name, name) for name in old.values_read}
    return read == new.values_read.keys() and any(name in renamed for name in old.values_read)


def renamed_locals(old: SymbolSnapshot, new: SymbolSnapshot) -> tuple[list[str], list[str]]:
    """The variables the two bodies name differently, as each side spells them, paired in the
    order the old body binds them."""
    after = {placeholder: name for name, placeholder in new.local_renaming.items()}
    pairs = [
        (before, after[placeholder])
        for before, placeholder in old.local_renaming.items()
        if placeholder in after and after[placeholder] != before
    ]
    return [before for before, _ in pairs], [renamed for _, renamed in pairs]


def is_redescribed(old: SymbolSnapshot, new: SymbolSnapshot) -> bool:
    """Whether two bodies differ in nothing but the `description` texts of the schemas they hold.

    A tool's description that comes to say what else its call clears, or to ask for a yes before
    it runs, changes what an agent given the tool tells the user and when it calls it. The schema
    validates what it validated before, and the tool's handler is handed the same arguments.
    """
    return (
        old.fingerprint != new.fingerprint
        and old.fingerprint_without_descriptions is not None
        and old.fingerprint_without_descriptions == new.fingerprint_without_descriptions
    )


def _changed_raises(snapshot: SymbolSnapshot, other: SymbolSnapshot) -> str | None:
    """The raises of `snapshot` that `other` does not hold as many times, as a delta shows them."""
    changed = Counter(feature_texts(snapshot, "raises")) - Counter(feature_texts(other, "raises"))
    return "; ".join(changed.elements()) or None


def only_imports_changed(path: str, old: SymbolSnapshot, new: SymbolSnapshot) -> bool:
    """Whether a module's own code differs only in imports, each in step with the code using it.

    Every other statement must be the same. A name it newly imports must be read in the new file,
    and, where the old file read it too, as a builtin, a global, or an import, have been imported
    there from the same place, as an import moved out of an `if TYPE_CHECKING:` block was: a
    local variable of the same name is not a read. A name it stops importing must be mentioned
    nowhere in the new file, and a package's `__init__.py` must keep each public one, which
    importers of the package may read. A name imported from somewhere else, `json` from
    `orjson`, changes what the code calls.
    """
    if (
        old.fingerprint_without_imports is None
        or old.fingerprint_without_imports != new.fingerprint_without_imports
    ):
        return False
    package = PurePosixPath(path).name == "__init__.py"
    for name in old.imports.keys() | new.imports.keys():
        before, after = old.imports.get(name), new.imports.get(name)
        if before == after:
            continue
        if before is not None and after is not None:
            return False
        if after is not None:
            if name not in new.reads:
                # Imported for what loading it does, or to export it.
                return False
            if name in old.reads and old.imported.get(name) != frozenset(after):
                return False
        elif name in new.names or (package and not name.startswith("_")):
            return False
    return True


def only_parameter_typing_changed(old: SymbolSnapshot, new: SymbolSnapshot) -> bool:
    """Whether a callable differs only in its parameters' annotations, which nothing reads.

    Callers pass the same arguments under the same name, the body is the same once its docstring
    is set aside, the decorators, type parameters, return annotation, and type comment are the
    same, nothing on either side reads the annotations (see `extract.annotations_unread`), and
    each annotation that changed runs nothing on either side (see `extract.parameter_typing`). A
    changed return annotation is a declared result, an output contract.
    """
    if not (
        old.qualified_name == new.qualified_name
        and old.parameters is not None
        and old.parameters == new.parameters
        and old.default_map == new.default_map
        and old.signature != new.signature
        and old.fingerprint == new.fingerprint
        and old.decorators == new.decorators
        and old.typing_beyond_parameters == new.typing_beyond_parameters
        and old.annotations_unread
        and new.annotations_unread
    ):
        return False
    before = {name: (digest, inert) for name, digest, inert in old.parameter_typing}
    after = {name: (digest, inert) for name, digest, inert in new.parameter_typing}
    unannotated = ("", True)
    for name in before.keys() | after.keys():
        old_digest, old_inert = before.get(name, unannotated)
        new_digest, new_inert = after.get(name, unannotated)
        if old_digest != new_digest and not (old_inert and new_inert):
            return False
    return True


def only_typing_changed(old: SymbolSnapshot, new: SymbolSnapshot) -> bool:
    """Whether a module's or a plain class's own code differs only in what a type checker reads.

    Its statements are the same once annotations that run nothing are set aside, and a module's
    type variables that only annotations read (see `extract.without_typing`). A type variable may
    be added or redefined but not dropped, since another module may import it, and a renamed class
    is renamed for whoever names it.
    """
    return (
        old.qualified_name == new.qualified_name
        and old.fingerprint != new.fingerprint
        and old.signature == new.signature
        and old.decorators == new.decorators
        and old.fingerprint_without_typing is not None
        and old.fingerprint_without_typing == new.fingerprint_without_typing
        and old.type_variables <= new.type_variables
    )


def only_version_changed(old: SymbolSnapshot, new: SymbolSnapshot) -> bool:
    """Whether a module's own code differs only in the text of its `__version__` string."""
    return (
        old.fingerprint != new.fingerprint
        and old.fingerprint_without_version is not None
        and old.fingerprint_without_version == new.fingerprint_without_version
    )


def only_constants_changed(old: SymbolSnapshot, new: SymbolSnapshot) -> bool:
    """Whether a module's own code differs only in constants added to it, or private ones removed
    from it (see `extract.module_constants`).

    What reads them is a symbol of its own, and carries any change. A constant whose value
    changed, or a public one removed, which code importing the module may read, is a change of
    the module itself. So is a name added that the old file mentioned, or that names a builtin:
    code that has not changed read something else by it, and now reads the constant. And so is
    a private name removed that the new file still mentions: the code reading it now fails.
    """
    if (
        old.fingerprint == new.fingerprint
        or old.fingerprint_without_constants is None
        or new.fingerprint_without_constants is None
        or old.fingerprint_without_constants != new.fingerprint_without_constants
    ):
        return False
    shared = old.constants.keys() & new.constants.keys()
    if any(old.constants[name] != new.constants[name] for name in shared):
        return False
    added = new.constants.keys() - old.constants.keys()
    removed = old.constants.keys() - new.constants.keys()
    return (
        all(name.startswith("_") for name in removed)
        and not added & (old.names | BUILTIN_NAMES)
        and not removed & new.names
    )


_POSITIONAL_KINDS = frozenset({"positional_only", "positional"})
_VARIADIC_KINDS = frozenset({"var_positional", "var_keyword"})


def optional_additions(old: SymbolSnapshot, new: SymbolSnapshot) -> tuple[str, ...]:
    """The parameters a signature gained, when a caller may omit every one and calls made before
    still bind as they did; empty otherwise.

    Each added parameter has a default or gathers extra arguments. No parameter is removed or
    changes kind, positional ones are only appended, and none while the old signature gathered
    extra positional arguments, which the new one would now take. No old parameter's default
    changes, appears, or goes: that is a changed default. A side that does not record its
    parameters gains none.
    """
    if old.parameter_kinds is None or new.parameter_kinds is None:
        return ()
    before, after = dict(old.parameter_kinds), dict(new.parameter_kinds)
    added = [(name, kind) for name, kind in new.parameter_kinds if name not in before]
    old_positional = [name for name, kind in old.parameter_kinds if kind in _POSITIONAL_KINDS]
    new_positional = [name for name, kind in new.parameter_kinds if kind in _POSITIONAL_KINDS]
    keeps_binding = (
        all(after.get(name) == kind for name, kind in old.parameter_kinds)
        and new_positional[: len(old_positional)] == old_positional
        and not (
            "var_positional" in before.values()
            and any(kind in _POSITIONAL_KINDS for _, kind in added)
        )
    )
    omittable = all(kind in _VARIADIC_KINDS or name in new.default_map for name, kind in added)
    same_defaults = all(old.default_map.get(name) == new.default_map.get(name) for name in before)
    if not (added and keeps_binding and omittable and same_defaults):
        return ()
    return tuple(name for name, _ in added)


def _call_positions(new: SymbolSnapshot, names: Sequence[str]) -> list[int]:
    """The position a caller passes each parameter at, past the receiver a method is called on,
    or -1 for one that only a keyword passes."""
    positional = [name for name, kind in new.parameter_kinds or () if kind in _POSITIONAL_KINDS]
    if new.kind in {"method", "async_method"} and "staticmethod" not in new.decorators:
        positional = positional[1:]
    return [positional.index(name) if name in positional else -1 for name in names]


def _refactor_without_behavior(
    path: str,
    old: SymbolSnapshot,
    new: SymbolSnapshot,
    hunk_id: str | None,
    renamed: Mapping[str, str],
) -> StructuralDelta | None:
    """The one delta of a symbol whose change only a type checker or a release reads, that only
    adds constants or removes private ones, or that only renames the variables it binds or the
    module values it reads, or None."""
    if only_parameter_typing_changed(old, new):
        return make_structural_delta(
            path,
            old,
            new,
            hunk_id,
            "structural_refactor",
            old.signature,
            new.signature,
            materiality=0.0,
            parameter_annotations=True,
        )
    if only_typing_changed(old, new):
        return make_structural_delta(
            path,
            old,
            new,
            hunk_id,
            "structural_refactor",
            old.qualified_name,
            new.qualified_name,
            materiality=0.0,
            typing_only=True,
        )
    if only_version_changed(old, new):
        return make_structural_delta(
            path,
            old,
            new,
            hunk_id,
            "structural_refactor",
            f"__version__ = {old.version!r}",
            f"__version__ = {new.version!r}",
            materiality=0.0,
            version_only=True,
        )
    if only_constants_changed(old, new):
        return make_structural_delta(
            path,
            old,
            new,
            hunk_id,
            "structural_refactor",
            ", ".join(sorted(old.constants.keys() - new.constants.keys())) or None,
            ", ".join(sorted(new.constants.keys() - old.constants.keys())) or None,
            materiality=0.0,
            constants_only=True,
        )
    if only_locals_renamed(old, new):
        before, after = renamed_locals(old, new)
        return make_structural_delta(
            path,
            old,
            new,
            hunk_id,
            "structural_refactor",
            ", ".join(before) or None,
            ", ".join(after) or None,
            materiality=0.0,
            locals_renamed=True,
        )
    if only_values_renamed(old, new, renamed):
        before = sorted(name for name in old.values_read if name in renamed)
        return make_structural_delta(
            path,
            old,
            new,
            hunk_id,
            "structural_refactor",
            ", ".join(before),
            ", ".join(renamed[name] for name in before),
            materiality=0.0,
            module_names_renamed=True,
        )
    return None


def _bindings(snapshot: SymbolSnapshot, other: SymbolSnapshot) -> str | None:
    """The imports of `snapshot` that bind a name `other` does not import, as `name = target`."""
    return (
        "; ".join(
            f"{name} = {target}"
            for name in sorted(snapshot.imports.keys() - other.imports.keys())
            for target in snapshot.imports[name]
        )
        or None
    )


def _delta_without_features(
    path: str,
    old: SymbolSnapshot,
    new: SymbolSnapshot,
    hunk_id: str | None,
    *,
    reworded: bool,
) -> StructuralDelta:
    """The one delta of a changed symbol whose signature, decorators, and features all match.

    A rename, or a body that is the same once formatting is set aside, is a refactor as material
    as the two symbols are different. A body that differs only in a message's wording, or a
    module whose imports alone changed in step with the code using them, is one with nothing
    material. Any other body is a change that cannot be named.
    """
    if old.qualified_name != new.qualified_name or old.fingerprint == new.fingerprint:
        return make_structural_delta(
            path,
            old,
            new,
            hunk_id,
            "structural_refactor",
            old.qualified_name,
            new.qualified_name,
            materiality=round(max(0.0, 1.0 - symbol_similarity(old, new)), 3),
        )
    if reworded:
        return make_structural_delta(
            path,
            old,
            new,
            hunk_id,
            "structural_refactor",
            _changed_raises(old, new) or old.qualified_name,
            _changed_raises(new, old) or new.qualified_name,
            materiality=0.0,
            reworded=True,
        )
    if old.kind == "module" and only_imports_changed(path, old, new):
        return make_structural_delta(
            path,
            old,
            new,
            hunk_id,
            "structural_refactor",
            _bindings(old, new) or old.qualified_name,
            _bindings(new, old) or new.qualified_name,
            materiality=0.0,
            imports_only=True,
        )
    return make_structural_delta(
        path, old, new, hunk_id, "unknown_structure", "body changed", "body changed"
    )


def _named(text: str) -> str:
    return redact_text(text, max_chars=MAX_CHANGED_VALUE_CHARS)


def note_partial_failures(
    result: Sequence[StructuralDelta], old: SymbolSnapshot, new: SymbolSnapshot
) -> None:
    """Note on a changed callable's deltas the failures partway through it that its tests should
    cause, so their obligations can name the steps.

    - A handler that undoes something and then raises goes on its symbol's raise and handler
      deltas, unless a handler of the old side made the same calls, a failure of them reported
      alike. pyjwt's `fetch_data` came to catch `http.client.HTTPException` too, and its
      obligation said that the `e.close()` it had made before was new.
    - A sequence of file steps goes on its symbol's call deltas when its own code changed where
      the steps come from, and a failure partway can leave a file replaced or a copy lost. A step
      gained, lost, or moved counts, and so does a call to a function that takes some. A call
      whose arguments alone changed does not: the field test's `persist` passed a new flag to an
      atomic write, and listing that write's steps there said nothing its change did.
    """
    before = {(work, reported) for _, _, work, reported, _ in old.handled_failures}
    touched = [
        [
            _named(caught),
            [_named(name) for name in guarded],
            [_named(name) for name in work],
            reported,
            _named(raised),
        ]
        for caught, guarded, work, reported, raised in new.handled_failures
        if (work, reported) not in before
    ]
    noted = at_risk_midway(new.reached_steps) and new.step_calls != old.step_calls
    for item in result:
        if touched and item.kind in {"raise_change", "exception_handler_change"}:
            item.metadata["handled_failures"] = touched
        if noted and item.kind == "call_change":
            item.metadata["file_steps"] = [
                [kind, _named(name), _named(through)] for kind, name, through in new.reached_steps
            ]
            item.metadata["file_steps_total"] = new.reached_steps_total


def compare_symbol(
    path: str,
    old: SymbolSnapshot | None,
    new: SymbolSnapshot | None,
    hunks: Sequence[SourceHunk],
    *,
    old_path: str | None = None,
    new_path: str | None = None,
    old_hunks: Sequence[SourceHunk] | None = None,
    new_hunks: Sequence[SourceHunk] | None = None,
    own_calls: frozenset[str] = frozenset(),
    first_party: frozenset[str] = frozenset(),
    renamed: Mapping[str, str] | None = None,
) -> list[StructuralDelta]:
    """The deltas of one symbol's change, its two snapshots in hand. `renamed` holds the module
    values its file renamed (see `renamed_values`), each old name to the new one."""
    effective_old_path = old_path or path
    effective_new_path = new_path or path
    hunk_id = matching_hunk(
        old,
        new,
        old_hunks=old_hunks if old_hunks is not None else hunks,
        new_hunks=new_hunks if new_hunks is not None else hunks,
        old_path=effective_old_path,
        new_path=effective_new_path,
    )
    if hunk_id is None:
        return []
    if old is None:
        if new is None:
            return []
        if new.kind == "module" and new.docstring_only:
            # Top-level code that is only a docstring runs nothing when the module is imported,
            # like an empty `__init__.py`, whose diff has no hunk to report. Its definitions
            # are symbols of their own, and a removed module still breaks what imported it.
            return []
        # What its code returns and raises, and on which path: what a test of it asserts.
        exits: dict[str, Any] = (
            {
                "exits": [
                    [kind, value, [list(condition) for condition in conditions]]
                    for kind, value, conditions in new.exits
                ],
                "exits_total": new.exits_total,
                # And what the local variables those values read are assigned.
                "definitions": [
                    [
                        name,
                        [
                            [how, code, [list(condition) for condition in conditions]]
                            for how, code, conditions in assignments
                        ],
                        total,
                        [
                            [how, code, [list(condition) for condition in conditions]]
                            for how, code, conditions in later
                        ],
                        changed,
                    ]
                    for name, assignments, total, later, changed in new.definitions
                ],
                # And what it prints, on which path.
                **(
                    {
                        "printed": [
                            [shown, [list(condition) for condition in conditions]]
                            for shown, conditions in new.printed
                        ],
                        "printed_total": new.printed_total,
                    }
                    if new.printed
                    else {}
                ),
                # And what it leaves changed on its instance or its parameters, on which path.
                **(
                    {
                        "left": [
                            [how, what, shown, [list(condition) for condition in conditions]]
                            for how, what, shown, conditions in new.left
                        ],
                        "left_total": new.left_total,
                        "left_parameters": [list(item) for item in new.left_parameters],
                    }
                    if new.left
                    else {}
                ),
            }
            if new.exits
            else {}
        )
        return [
            make_structural_delta(
                path,
                old,
                new,
                hunk_id,
                "symbol_added",
                None,
                new.display or new.signature,
                ambiguous_match=new.match_ambiguous,
                **exits,
            )
        ]
    if new is None:
        return [
            make_structural_delta(
                path,
                old,
                new,
                hunk_id,
                "symbol_removed",
                old.display or old.signature,
                None,
                ambiguous_match=old.match_ambiguous,
                # What its code called, by the name each call was written with: a private
                # callable only it called went out with it, as claim-ledger's `_collapses` did
                # with `_render`. Not `old_calls`, which relates a changed call's findings.
                called_before=sorted(
                    {item.split("(", 1)[0] for item in feature_texts(old, "calls")}
                ),
            )
        ]
    refactor = _refactor_without_behavior(path, old, new, hunk_id, renamed or {})
    if refactor is not None:
        if effective_old_path != effective_new_path:
            refactor.metadata.update(old_path=effective_old_path, new_path=effective_new_path)
        return [refactor]
    old, new = _withheld_alike(old, new)
    result: list[StructuralDelta] = []
    default_changed = old.default_map != new.default_map
    # The signature shows no secret, so one that a default alone changed reads as it did.
    if old.signature != new.signature or default_changed:
        result.append(
            make_structural_delta(
                path,
                old,
                new,
                hunk_id,
                "signature_change",
                old.signature,
                new.signature,
                default_changed=default_changed,
                old_defaults=old.default_map,
                new_defaults=new.default_map,
                # A parameter a caller may omit, added beside the old ones, changes no default
                # the old calls relied on: what they got is what omitting it should still give.
                optional_added=(gained := list(optional_additions(old, new))),
                # With the position a call passes each at, for the tests that pass it already.
                optional_positions=_call_positions(new, gained),
                # Only annotations, the return annotation, or type parameters differ: callers
                # pass what they passed before.
                annotations_only=old.parameters is not None
                and old.parameters == new.parameters
                and not default_changed,
            )
        )
    if old.decorators != new.decorators:
        result.append(
            make_structural_delta(
                path,
                old,
                new,
                hunk_id,
                "decorator_change",
                ", ".join(old.decorators),
                ", ".join(new.decorators),
                **changed_value_metadata(*_changed_sides(old.decorators, new.decorators)),
            )
        )
    reworded = is_reworded(old, new)
    if not reworded:
        # A reworded message changes the text of its raise and of the call that builds the
        # exception, and nothing either does.
        _append_feature_deltas(result, path, old, new, hunk_id)
        _append_call_delta(result, path, old, new, hunk_id, own_calls, first_party)
    result = suppress_redundant_deltas(result)
    result = _maybe_drop_return_when_comparison_explained(result, old, new)
    result = _maybe_drop_return_when_call_explained(result, old, new)
    result = _maybe_drop_return_when_value_kept(result, old, new)
    if is_reordering(old.statement_order, new.statement_order) and not any(
        item.kind in ORDER_SENSITIVE_KINDS for item in result
    ):
        result.append(
            make_structural_delta(
                path,
                old,
                new,
                hunk_id,
                "statement_order_change",
                "; ".join(old.statement_order),
                "; ".join(new.statement_order),
            )
        )
    if not result:
        result.append(_delta_without_features(path, old, new, hunk_id, reworded=reworded))
    note_partial_failures(result, old, new)
    if is_redescribed(old, new):
        # What the descriptions say is for an agent given the tool, whose obligation is a test of
        # what it then tells the user and calls; no code computes with them.
        for item in result:
            item.metadata["described_only"] = True
    if effective_old_path != effective_new_path:
        for item in result:
            item.metadata.update(old_path=effective_old_path, new_path=effective_new_path)
    return result
