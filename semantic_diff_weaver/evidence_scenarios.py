"""Test-obligation scenarios written from a Python finding's own evidence.

The scenarios `taxonomy.py` keeps for each category name no symbol and no value, so they read the
same in every case. A blind review of 20 on the benchmark's development cases judged none worth
writing as proposed (`docs/benchmark.md`, "With a model"), while the evidence held what a test
needed: the default that changed, the call whose arguments did, the condition a branch now tests.
A finding's scenario quotes its evidence instead: what to run, what changed, and what to assert.
The category's scenarios remain for a finding no Python delta describes, such as one on an API
schema or a configuration file, or a change the parser could not read. A function that changed
only as the functions nested in it did has no line of its own to quote either, and its scenario
names them, whose findings say what changed. A callable added has no old code to quote, and its
scenario lists what its own code returns and raises, each with every condition on the path that
leads there, and what the local variables those values read are assigned. A schema that changed
only how it describes a tool changes nothing a test of the tool's code could tell apart, and its
scenario asks what an agent given the tool does with the new text. A handler the change adds that
undoes a step before it raises asks for the step it guards to fail. A call that changes a sequence
of file steps, one of which puts a file in place of another or copies it, asks for each step to
fail in turn. A return that calls through a table of callables written in place, whose routes alone
changed, asks where each changed key now leads: what it returns is what that callable returns.

Only what the evidence holds is quoted, already redacted and bounded, each fragment as a code
span. The renderer keeps it one, so a repository's text never becomes Markdown of its own.
"""

from __future__ import annotations

import ast
import re
from collections import defaultdict
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, NamedTuple

from .ast_diff import AstResourceLimit, StructuralDelta
from .ast_diff.extract import CUT_DIGEST, parse_python
from .ast_diff.types import (
    BARE_RAISE,
    CAUGHT_AGAIN,
    ENCLOSING_CONDITIONS,
    FILE_STEP_KINDS,
    ExitPath,
    FunctionExit,
    FunctionPrint,
    FunctionWrite,
    HandledFailure,
    LocalAssignment,
    LocalChange,
    LocalDefinition,
)
from .ast_diff.withheld import REDACTED
from .models import (
    MAX_OBLIGATION_TEXT_CHARS,
    MAX_OBLIGATION_TITLE_CHARS,
    BehaviorCategory,
    BehaviorChange,
    Evidence,
    ObligationType,
    Presentation,
)
from .semantic_candidates import (
    METHOD_KINDS,
    NAMING_NOTHING,
    SIDE_EFFECT_TERMS,
    effect_text,
    evidence_id,
    has_boundary_comparison,
    rule_words,
)
from .taxonomy import CATEGORY_PROFILES, Scenario
from .textutil import code_span, fit_text, split_code_spans

if TYPE_CHECKING:
    from .call_graph import CallGraph
    from .test_mapper import PassedArguments

# How much of one fragment of evidence a scenario quotes, how many values of each side, and how
# much of what two long versions of one value share it keeps around where they differ.
MAX_QUOTE_CHARS = 120
MAX_QUOTED_VALUES = 2
# How much of a changed `description` text a scenario quotes around where it changed: the words an
# agent given the tool is now told, which its test checks it follows.
MAX_DESCRIPTION_QUOTE_CHARS = 400
# How many of the things an added callable returns or raises its scenario names.
MAX_OUTCOMES = 3
SHARED_CONTEXT_CHARS = 30
# How many of a finding's changed lines that no test ran, by a coverage report, its obligation
# quotes, and how much of each; it counts the rest.
MAX_UNRUN_QUOTED_LINES = 3
MAX_UNRUN_LINE_CHARS = 80
# What a bare `raise` raises: no exception of its own.
RAISED_AGAIN = "again what it caught"
# A second scenario of one finding, the former default passed explicitly or either side of a
# boundary, follows the first. Relevance weighs a fifth of a priority, so a drop of 10 lowers it by
# 2: a drop of 5 lowered it by exactly 1, which rounding half to even could undo, and the title
# then ordered the two.
SECOND_SCENARIO_RELEVANCE_DROP = 10

# What a call reaches the outside world through: the network, files, or another process. A
# changed call of one is the effect itself, so a test intercepts it and asserts what it was handed.
# Any other call computes a value, a builtin's or a library's, and spying on it pins the symbol's
# implementation: a second blind review judged five such obligations noise, a spy on `next`,
# `isinstance`, `str.lower`, `environ.get`, or a file's `close`, and the one on an HTTP request
# useful. Its change matters through what the symbol returns, raises, or leaves.
OUTSIDE_MODULES = (
    "aiohttp",
    "ftplib",
    "http.client",
    "httpx",
    "requests",
    "shutil",
    "smtplib",
    "socket",
    "sqlite3",
    "ssl",
    "subprocess",
    "tempfile",
    "urllib.request",
    "urllib3",
    "webbrowser",
)
OUTSIDE_FUNCTIONS = frozenset(
    {
        "input",
        "open",
        "os.chmod",
        "os.kill",
        "os.makedirs",
        "os.mkdir",
        "os.popen",
        "os.remove",
        "os.rename",
        "os.replace",
        "os.rmdir",
        "os.system",
        "os.unlink",
        "os.write",
    }
)
OUTSIDE_METHODS = frozenset(
    {
        "commit",
        "connect",
        "execute",
        "executemany",
        "fetch",
        "flush",
        "mkdir",
        "patch",
        "post",
        "put",
        "read_bytes",
        "read_text",
        "recv",
        "recv_into",
        "request",
        "rmdir",
        "rollback",
        "send",
        "sendall",
        "sendfile",
        "sendto",
        "touch",
        "unlink",
        "urlopen",
        "write",
        "write_bytes",
        "write_text",
        "writelines",
    }
)
# A method name many types share, a mapping's `get` among them, reaches outside only on an object
# whose name says it is a client of something.
SHARED_METHODS = frozenset({"delete", "get", "head", "options"})
CLIENT_NAMES = ("client", "conn", "cursor", "http", "session", "sock", "transport")

ORDER_KINDS = frozenset({"call_order_change", "condition_order_change", "statement_order_change"})
# The kinds of the deltas `ast_diff` makes of Python code. A parse it could not complete, or a body
# that changed in no way it can name, describes no change a scenario could quote.
PYTHON_KINDS = frozenset(
    {
        "signature_change",
        "decorator_change",
        "comparison_change",
        "condition_change",
        "raise_change",
        "exception_handler_change",
        "return_change",
        "assignment_change",
        "loop_change",
        "context_manager_change",
        "call_change",
        "symbol_added",
        "symbol_removed",
        "structural_refactor",
        "unknown_structure",
        *ORDER_KINDS,
    }
)

# The kinds of evidence that best say what a finding of each category is about, first to last.
# Any other kind follows, in the order of `_GENERAL`.
_PREFERRED: dict[BehaviorCategory, tuple[str, ...]] = {
    BehaviorCategory.DEFAULT_BEHAVIOR: ("signature_change",),
    BehaviorCategory.BOUNDARY: ("comparison_change", "condition_change"),
    BehaviorCategory.RETRY_TIMEOUT: (
        "comparison_change",
        "condition_change",
        "loop_change",
        "call_change",
    ),
    BehaviorCategory.ERROR_HANDLING: ("raise_change", "exception_handler_change"),
    BehaviorCategory.OUTPUT_CONTRACT: ("return_change", "signature_change"),
    BehaviorCategory.STATE_TRANSITION: ("assignment_change",),
    BehaviorCategory.AUTHORIZATION: (
        "condition_change",
        "comparison_change",
        "call_change",
        "decorator_change",
    ),
    BehaviorCategory.VALIDATION: ("condition_change", "comparison_change", "call_change"),
    BehaviorCategory.SIDE_EFFECT: ("call_change",),
    BehaviorCategory.DEPENDENCY_INTERACTION: ("call_change",),
    BehaviorCategory.ORDERING: (
        "condition_order_change",
        "call_order_change",
        "statement_order_change",
    ),
    BehaviorCategory.REFACTOR: ("structural_refactor",),
}
# A branch says most about what to test, then what a symbol produces, then what it calls.
_GENERAL: tuple[str, ...] = (
    "condition_change",
    "comparison_change",
    "loop_change",
    "return_change",
    "raise_change",
    "exception_handler_change",
    "call_change",
    "context_manager_change",
    "assignment_change",
    "signature_change",
    "decorator_change",
    "condition_order_change",
    "call_order_change",
    "statement_order_change",
    "symbol_added",
    "symbol_removed",
    "structural_refactor",
    "unknown_structure",
)
# A kind without a place here would fail `_primary` on the first analysis that reached it.
if set(_GENERAL) != PYTHON_KINDS:  # pragma: no cover - guards an edit, not a runtime input
    raise RuntimeError(f"Kinds out of step: {sorted(set(_GENERAL) ^ PYTHON_KINDS)}")


@dataclass(frozen=True)
class Rekeyed:
    """What a changed assignment of a dict literal changed in it, key by key (see
    `compare._rekeyed_values`)."""

    # The target, as written.
    target: str
    # The keys the dict gained, lost, and holds another value for, each the path of keys down to
    # it, at most `MAX_CHANGED_VALUES` of each, and how many of each there are.
    added: tuple[tuple[str, ...], ...]
    removed: tuple[tuple[str, ...], ...]
    changed: tuple[tuple[str, ...], ...]
    added_total: int
    removed_total: int
    changed_total: int

    def paths(self, keys: Sequence[tuple[str, ...]]) -> list[str]:
        """Each path as code reads it: `SCHEMA['parameters']['properties']['date']`."""
        return [self.target + "".join(f"[{key}]" for key in path) for path in keys]


@dataclass(frozen=True)
class Routes:
    """What a changed return changed in the table of callables written in place that it calls
    through, when the table is all it changed (see `compare.route_changes`)."""

    # What picks the route, the arguments the chosen callable is called with, as code, the callable
    # a key the table lacks falls back to, empty where such a key raises `KeyError`, and whether
    # the call is awaited.
    key: str
    arguments: str
    fallback: str
    awaited: bool
    # The routes it gained and lost, each a key and its callable, and those it sent to another
    # callable, each a key and its callable before and after, at most `MAX_CHANGED_VALUES` of
    # each; how many of each there are, and how many routes it kept.
    added: tuple[tuple[str, str], ...]
    removed: tuple[tuple[str, str], ...]
    moved: tuple[tuple[str, str, str], ...]
    added_total: int
    removed_total: int
    moved_total: int
    kept: int


@dataclass(frozen=True)
class Change:
    """What one Python delta changed, as the scenarios of its evidence quote it."""

    kind: str
    # The values it changed on each side, at most `MAX_CHANGED_VALUES` of each, and how many.
    removed: tuple[str, ...] = ()
    added: tuple[str, ...] = ()
    removed_total: int = 0
    added_total: int = 0
    # Of those added, the ones the old side held already, and of those removed, the ones the new
    # side still holds: each is held in more places now, or in fewer, and is not new, or gone.
    held_before: tuple[str, ...] = ()
    held_after: tuple[str, ...] = ()
    # Whether what a changed return gives now is surely `None`, a boolean, or a number.
    plain: bool = False
    # Whether a changed return is empty: its callable gave nothing but `None` before, and gives
    # nothing else now, so what it returns tells the two versions apart in no test.
    nothing: bool = False
    # Whether each changed return is a generator's that gives no value, and only ends it.
    ends: bool = False
    # Whether the values of both sides read alike, and differ in what is redacted.
    redacted_only: bool = False
    # Each parameter whose default changed: its name, and its default before and after, if any.
    defaults: tuple[tuple[str, str | None, str | None], ...] = ()
    # The parameters the signature gained, when a caller may omit each and no old default changed.
    optional_added: tuple[str, ...] = ()
    # The position a call passes each of them at, -1 for one that only a keyword passes.
    optional_positions: tuple[int, ...] = ()
    # Whether only the signature's annotations changed, so callers pass what they passed.
    annotations_only: bool = False
    # Whether a changed comparison or condition compares a boundary.
    boundary: bool = False
    # Whether it replaced one comparison that compared one by one that tests membership or
    # identity, and so compares none, as a membership that replaced an ordering does.
    boundary_replaced: bool = False
    # Whether every call that changed reaches the project's own code, a builtin of Python's
    # included, and whether all of those calls are such builtins, `all`, or only some, `some`.
    internal: bool = False
    builtins: str | None = None
    # The names whose value is only ever read as a truth (see `ast_diff.CategoryProbe.truths`).
    truths: frozenset[str] = frozenset()
    # What every call the new side makes anew calls, as it is written, `self._clean`: a call
    # whose arguments changed is one of them, however many calls changed. A changed raise holds
    # those of the changed calls it stands for (`ast_diff.compare.suppress_redundant_deltas`).
    called_anew: tuple[str, ...] = ()
    # For a symbol removed, what its code called, as each call was written.
    called_before: tuple[str, ...] = ()
    # Whether an added or removed symbol had a near-equal match it could not choose between.
    ambiguous: bool = False
    # The variables a changed assignment writes to.
    assigned_names: tuple[str, ...] = ()
    # Of the changed assignments it shows, those that are annotations without a value, `b: int`,
    # each its target alone; and whether no changed assignment gives a value where one now stands.
    declared_values: tuple[str, ...] = ()
    no_value_added: bool = False
    # As extraction labels the symbol: `function`, `method`, `class`, `module`, and so on.
    symbol_kind: str | None = None
    # Whether its symbol changed nothing but the `description` texts of the schemas it holds.
    described_only: bool = False
    # The variables whose changed assignment differs only in those texts, the texts that changed,
    # each before and after, one side empty for one added or removed, and how many changed.
    described_names: tuple[str, ...] = ()
    described_texts: tuple[tuple[str, str], ...] = ()
    described_total: int = 0
    # The variables a changed assignment writes that no assignment of the old side wrote.
    added_names: tuple[str, ...] = ()
    # The variables a changed assignment gives a value that lists cases: a tuple, list, set, or
    # dict written out (see `extract.lists_cases`).
    listed_names: tuple[str, ...] = ()
    # Whether its symbol is a method that only declares what the implementations of its class
    # define (see `extract.declares_only`), and the bases of a method's class.
    declared_only: bool = False
    owner_bases: tuple[str, ...] = ()
    # Whether its symbol is an exception class with nothing of its own: no method, and a body of
    # a docstring, `...`, or `pass` alone (see `extract.extract_symbols`).
    bare_exception: bool = False
    # The names a module's `__all__` gained and lost, at most `MAX_CHANGED_VALUES` of each, and
    # how many.
    exports_added: tuple[str, ...] = ()
    exports_removed: tuple[str, ...] = ()
    exports_added_total: int = 0
    exports_removed_total: int = 0
    # An added callable's exits, as `ast_diff` records them: each a kind, `return` or `raise`, the
    # value, and the conditions on the path leading there, each a word and a test; and how many
    # it has.
    exits: tuple[FunctionExit, ...] = ()
    exits_total: int = 0
    # What an added callable's own code prints, as `ast_diff` records it: each what a call
    # prints and the conditions on its path; and how many calls print.
    printed: tuple[FunctionPrint, ...] = ()
    printed_total: int = 0
    # What an added callable's own code leaves changed in place on its instance or on what a
    # parameter names, as `ast_diff` records it: each how, what is left changed, the statement's
    # target or call as code, and the conditions on its path; how many statements do; and each
    # parameter so changed, with the position a caller passes it at, -1 for a keyword alone.
    left: tuple[FunctionWrite, ...] = ()
    left_total: int = 0
    left_parameters: tuple[tuple[str, int], ...] = ()
    # What its symbol's changed code reads that calls for a discriminating input, as `ast_diff`
    # records it (see `ast_diff.analyze.changed_inputs`): each a kind, what it reads, and, for the
    # calendar clock, how many reads.
    inputs: tuple[tuple[str, str, int], ...] = ()
    # Each variable a changed assignment gives a value listing cases, with the items it gained, at
    # most `MAX_CHANGED_VALUES`, how many, and whether the old side wrote the variable.
    gained_items: tuple[tuple[str, tuple[str, ...], int, bool], ...] = ()
    # The local variables its exits' values read, each with its assignments, as `ast_diff`
    # records them.
    definitions: tuple[LocalDefinition, ...] = ()
    # The handlers its symbol gained that undo or close something and then raise, as
    # `extract.handled_failures` records them: what each catches, the calls its `try` guards, the
    # calls it makes whenever it runs, before raising, whether a failure of those is only
    # reported, and what it raises, `CAUGHT_AGAIN` for what it caught.
    handled_failures: tuple[HandledFailure, ...] = ()
    # The file steps its symbol now takes in order, when a failure partway can leave a file
    # replaced or a copy lost: each a kind, the call, and the function it is taken through, empty
    # for its own code; and how many (see `analyze.attach_reached_steps`).
    file_steps: tuple[tuple[str, str, str], ...] = ()
    file_steps_total: int = 0
    # For a changed return that calls through a table of callables written in place, what it
    # changed in the table, when that is all it changed.
    routes: Routes | None = None
    # For changed assignments of dict literals, what each changed in its dict, key by key.
    rekeyed: tuple[Rekeyed, ...] = ()

    @property
    def removed_only(self) -> bool:
        return bool(self.removed) and not self.added

    @property
    def there(self) -> str:
        """What a scenario adds where it says that the removed values are gone: nothing, or, when
        its symbol still holds every one the change shows, that they are gone from there alone."""
        still = self.removed_only and all(value in self.held_after for value in self.removed)
        return " there" if still else ""


# What the obligation of an internal call change says the changed calls are, by whether none, some,
# or all of them are builtins of Python's: `round(delta.days / 365)` is not the project's code.
_BUILTINS: dict[str | None, str] = {
    None: "its own project's code",
    "some": "its own project's code or built into Python",
    "all": "built into Python",
}


def _strings(value: object) -> tuple[str, ...]:
    if not isinstance(value, (list, tuple)):
        return ()
    return tuple(item for item in value if isinstance(item, str) and item)


def _count(value: object, at_least: int) -> int:
    if isinstance(value, int) and not isinstance(value, bool):
        return max(value, at_least)
    return at_least


def _without_operators(comparison: str) -> str:
    """A comparison as code shows it: `extract` records `x < 5` as `x < 5 [Lt]`."""
    text, separator, operators = comparison.rpartition(" [")
    return text if separator and operators.endswith("]") else comparison


# The comparison operators that test membership or identity, as `extract` names them.
MEMBERSHIP_OPERATORS = frozenset({"In", "NotIn", "Is", "IsNot"})


def _operators(comparison: str) -> frozenset[str]:
    """The operators `extract` recorded a comparison with, `x < y <= z [Lt,LtE]`, or none where
    its text was cut before them."""
    _, separator, operators = comparison.rpartition(" [")
    if not (separator and operators.endswith("]")):
        return frozenset()
    return frozenset(operators[:-1].split(","))


def _defaults(delta: StructuralDelta) -> tuple[tuple[str, str | None, str | None], ...]:
    before, after = delta.metadata.get("old_defaults"), delta.metadata.get("new_defaults")
    if not isinstance(before, dict) or not isinstance(after, dict):
        return ()
    names = [*before, *(name for name in after if name not in before)]
    return tuple(
        (name, before.get(name), after.get(name))
        for name in names
        if isinstance(name, str) and before.get(name) != after.get(name)
    )


def describe_change(delta: StructuralDelta) -> Change | None:
    """What a Python delta changed, or None for a delta of another kind."""
    if delta.kind not in PYTHON_KINDS:
        return None
    metadata = delta.metadata
    removed, added = _strings(metadata.get("removed")), _strings(metadata.get("added"))
    before, after = _strings(metadata.get("held_before")), _strings(metadata.get("held_after"))
    # Whether each comparison the change added tests membership or identity, which no input sits
    # just below or above.
    membership = False
    if delta.kind == "comparison_change":
        membership = bool(added) and all(
            (operators := _operators(item)) and operators <= MEMBERSHIP_OPERATORS for item in added
        )
        removed = tuple(_without_operators(item) for item in removed)
        added = tuple(_without_operators(item) for item in added)
        before = tuple(_without_operators(item) for item in before)
        after = tuple(_without_operators(item) for item in after)
    if delta.kind == "unknown_structure" and not (removed or added):
        # Without the lines that changed there is nothing to quote: the category speaks.
        return None
    defaults_changed = delta.kind == "signature_change" and metadata.get("default_changed")
    return Change(
        kind=delta.kind,
        removed=removed,
        added=added,
        held_before=before,
        held_after=after,
        plain=metadata.get("returns_plain") is True,
        nothing=metadata.get("returns_nothing") is True,
        ends=metadata.get("only_ends") is True,
        redacted_only=bool(metadata.get("redacted_only")),
        removed_total=(gone := _count(metadata.get("removed_total"), len(removed))),
        added_total=(came := _count(metadata.get("added_total"), len(added))),
        defaults=_defaults(delta) if defaults_changed else (),
        optional_added=_strings(metadata.get("optional_added")) if defaults_changed else (),
        optional_positions=_positions(metadata.get("optional_positions")),
        annotations_only=bool(metadata.get("annotations_only")),
        boundary=(
            bounded := delta.kind in {"comparison_change", "condition_change"}
            and has_boundary_comparison(delta)
        ),
        # One comparison replaced by one other: where more were removed than added, the boundary
        # may have moved elsewhere rather than given way to what was added. And an equality the
        # probe saw no number or length in may still compare one, as `other._len` does.
        boundary_replaced=bounded
        and membership
        and (gone, came) == (1, 1)
        and metadata.get("compares_now") is False,
        internal=bool(metadata.get("internal_calls")),
        builtins=builtins if (builtins := metadata.get("internal_builtins")) in _BUILTINS else None,
        truths=delta.probe.truths if delta.probe is not None else frozenset(),
        called_anew=_strings(metadata.get("called_anew")),
        called_before=_strings(metadata.get("called_before")),
        ambiguous=bool(metadata.get("ambiguous_match")),
        assigned_names=_strings(metadata.get("assigned_names")),
        declared_values=_strings(metadata.get("declared_values")),
        no_value_added=bool(metadata.get("no_value_added")),
        symbol_kind=delta.symbol_kind,
        described_only=bool(metadata.get("described_only")),
        described_names=_strings(metadata.get("described_names")),
        described_texts=(texts := _text_pairs(metadata.get("described_texts"))),
        described_total=_count(metadata.get("described_total"), len(texts)),
        added_names=_strings(metadata.get("added_names")),
        listed_names=_strings(metadata.get("listed_names")),
        exports_added=(gained := _strings(metadata.get("exports_added"))),
        exports_removed=(lost := _strings(metadata.get("exports_removed"))),
        exports_added_total=_count(metadata.get("exports_added_total"), len(gained)),
        exports_removed_total=_count(metadata.get("exports_removed_total"), len(lost)),
        declared_only=bool(metadata.get("declared_only")),
        owner_bases=_strings(metadata.get("owner_bases")),
        bare_exception=bool(metadata.get("bare_exception")),
        exits=(exits := _exits(metadata.get("exits"))),
        exits_total=_count(metadata.get("exits_total"), len(exits)),
        printed=(printed := _printed(metadata.get("printed"))),
        printed_total=_count(metadata.get("printed_total"), len(printed)),
        left=(left := _left(metadata.get("left"))),
        left_total=_count(metadata.get("left_total"), len(left)),
        left_parameters=_left_parameters(metadata.get("left_parameters")),
        inputs=_inputs(metadata.get("inputs")),
        gained_items=_gained(metadata.get("gained_items")),
        definitions=_definitions(metadata.get("definitions")),
        handled_failures=_handled(metadata.get("handled_failures")),
        file_steps=(steps := _file_steps(metadata.get("file_steps"))),
        file_steps_total=_count(metadata.get("file_steps_total"), len(steps)),
        routes=_routes(metadata) if delta.kind == "return_change" else None,
        rekeyed=_rekeyed(metadata.get("rekeyed")) if delta.kind == "assignment_change" else (),
    )


def _names(value: object) -> tuple[str, ...] | None:
    """Names as metadata records them, each a string not empty, or None if any is not."""
    if not isinstance(value, (list, tuple)):
        return None
    names = tuple(item for item in value if isinstance(item, str) and item)
    return names if len(names) == len(value) else None


def _handled(value: object) -> tuple[HandledFailure, ...]:
    """The handlers a delta's metadata records, each what it catches, the calls it guards and the
    calls it makes, whether their failure is only reported, and what it raises. A handler any part
    of which is out of shape is dropped, and so is one that calls nothing."""
    if not isinstance(value, (list, tuple)):
        return ()
    found: list[HandledFailure] = []
    for item in value:
        if not (isinstance(item, (list, tuple)) and len(item) == 5):
            continue
        caught, guarded, work, reported, raised = item
        guarded, work = _names(guarded), _names(work)
        if (
            isinstance(caught, str)
            and guarded is not None
            and work
            and isinstance(reported, bool)
            and isinstance(raised, str)
            and raised
        ):
            found.append((caught, guarded, work, reported, raised))
    return tuple(found)


def _file_steps(value: object) -> tuple[tuple[str, str, str], ...]:
    """The file steps a delta's metadata records, each a kind, a call, and what it is taken
    through. A sequence with a step out of shape is dropped whole: its order is what it says."""
    if not isinstance(value, (list, tuple)):
        return ()
    steps = tuple(
        (item[0], item[1], item[2])
        for item in value
        if isinstance(item, (list, tuple))
        and len(item) == 3
        and item[0] in FILE_STEP_KINDS
        and isinstance(item[1], str)
        and item[1]
        and isinstance(item[2], str)
    )
    return steps if len(steps) == len(value) else ()


def _route_texts(value: object, size: int) -> tuple[tuple[str, ...], ...] | None:
    """The routes a delta's metadata records, each `size` texts none of them empty, or None for
    any of them out of shape."""
    if not isinstance(value, (list, tuple)):
        return None
    routes = tuple(
        tuple(item)
        for item in value
        if isinstance(item, (list, tuple))
        and len(item) == size
        and all(isinstance(text, str) and text for text in item)
    )
    return routes if len(routes) == len(value) else None


def _key_paths(value: object) -> tuple[tuple[str, ...], ...] | None:
    """Paths of keys as metadata records them, each a list of keys as written, or None if any is
    out of shape."""
    if not isinstance(value, (list, tuple)):
        return None
    paths = tuple(names for item in value if (names := _names(item)))
    return paths if len(paths) == len(value) else None


def _rekeyed(value: object) -> tuple[Rekeyed, ...]:
    """What a changed assignment's delta says each changed dict literal changed, key by key: none
    for anything out of shape."""
    if not isinstance(value, (list, tuple)):
        return ()
    found: list[Rekeyed] = []
    for item in value:
        if not (isinstance(item, (list, tuple)) and len(item) == 7 and isinstance(item[0], str)):
            return ()
        added, removed, changed = (_key_paths(item[index]) for index in (1, 3, 5))
        if not item[0] or added is None or removed is None or changed is None:
            return ()
        found.append(
            Rekeyed(
                target=item[0],
                added=added,
                removed=removed,
                changed=changed,
                added_total=_count(item[2], len(added)),
                removed_total=_count(item[4], len(removed)),
                changed_total=_count(item[6], len(changed)),
            )
        )
    return tuple(found)


def _routes(metadata: Mapping[str, object]) -> Routes | None:
    """What a return's delta says it changed in the table of callables it calls through, or None
    for a delta that says nothing of one, or anything of it out of shape."""
    key, arguments, fallback = (
        metadata.get("route_key"),
        metadata.get("route_arguments"),
        metadata.get("route_fallback"),
    )
    added = _route_texts(metadata.get("routes_added"), 2)
    removed = _route_texts(metadata.get("routes_removed"), 2)
    moved = _route_texts(metadata.get("routes_moved"), 3)
    if not (
        isinstance(key, str)
        and key
        and isinstance(arguments, str)
        and isinstance(fallback, str)
        and added is not None
        and removed is not None
        and moved is not None
        and (added or removed or moved)
    ):
        return None
    return Routes(
        key=key,
        arguments=arguments,
        fallback=fallback,
        awaited=metadata.get("route_awaited") is True,
        added=tuple((item[0], item[1]) for item in added),
        removed=tuple((item[0], item[1]) for item in removed),
        moved=tuple((item[0], item[1], item[2]) for item in moved),
        added_total=_count(metadata.get("routes_added_total"), len(added)),
        removed_total=_count(metadata.get("routes_removed_total"), len(removed)),
        moved_total=_count(metadata.get("routes_moved_total"), len(moved)),
        kept=_count(metadata.get("routes_kept"), 0),
    )


def _text_pairs(value: object) -> tuple[tuple[str, str], ...]:
    """The pairs of texts a delta's metadata records, each a before and an after, at least one of
    them not empty. A pair of anything else is dropped."""
    if not isinstance(value, (list, tuple)):
        return ()
    return tuple(
        (before, after)
        for item in value
        if isinstance(item, (list, tuple)) and len(item) == 2
        for before, after in [item]
        if isinstance(before, str) and isinstance(after, str) and (before or after)
    )


def _exits(value: object) -> tuple[FunctionExit, ...]:
    """The exits a delta's metadata records, each a kind, a value, and the conditions on its path,
    each two strings. An exit any part of which is anything else is dropped, rather than said to
    be reached on a path without that condition."""
    if not isinstance(value, (list, tuple)):
        return ()
    found: list[FunctionExit] = []
    for item in value:
        if not (
            isinstance(item, (list, tuple))
            and len(item) == 3
            and isinstance(item[0], str)
            and isinstance(item[1], str)
            and isinstance(item[2], (list, tuple))
        ):
            continue
        conditions = tuple(
            (condition[0], condition[1])
            for condition in item[2]
            if isinstance(condition, (list, tuple))
            and len(condition) == 2
            and all(isinstance(part, str) for part in condition)
        )
        if len(conditions) == len(item[2]):
            found.append((item[0], item[1], conditions))
    return tuple(found)


# The kinds of what a changed code reads that calls for a discriminating input.
_INPUT_KINDS = frozenset({"falsy", "none", "type", "key", "clock"})


def _inputs(value: object) -> tuple[tuple[str, str, int], ...]:
    """What a delta's metadata records its symbol's changed code reads that calls for a
    discriminating input: each a kind, what it reads, and a count for the clock. One out of shape
    is dropped."""
    if not isinstance(value, (list, tuple)):
        return ()
    found: list[tuple[str, str, int]] = []
    for item in value:
        if not (
            isinstance(item, (list, tuple))
            and len(item) in {2, 3}
            and item[0] in _INPUT_KINDS
            and isinstance(item[1], str)
            and item[1]
        ):
            continue
        count = item[2] if len(item) == 3 else 0
        if isinstance(count, int) and not isinstance(count, bool) and count >= 0:
            found.append((item[0], item[1], count))
    return tuple(found)


def _gained(value: object) -> tuple[tuple[str, tuple[str, ...], int, bool], ...]:
    """The items a delta's metadata records each listing variable gained, each the variable, the
    items, how many, and whether the old side wrote it. One out of shape is dropped."""
    if not isinstance(value, (list, tuple)):
        return ()
    found: list[tuple[str, tuple[str, ...], int, bool]] = []
    for item in value:
        if (
            isinstance(item, (list, tuple))
            and len(item) == 4
            and isinstance(item[0], str)
            and isinstance(item[1], (list, tuple))
            and item[1]
            and all(isinstance(part, str) for part in item[1])
            and isinstance(item[3], bool)
        ):
            found.append((item[0], tuple(item[1]), _count(item[2], len(item[1])), item[3]))
    return tuple(found)


def _printed(value: object) -> tuple[FunctionPrint, ...]:
    """What a delta's metadata records an added callable prints, each what a call prints and the
    conditions on its path. One out of shape is dropped, as an exit is."""
    if not isinstance(value, (list, tuple)):
        return ()
    found: list[FunctionPrint] = []
    for item in value:
        if isinstance(item, (list, tuple)) and len(item) == 2 and isinstance(item[0], str):
            path = _path(item[1])
            if path is not None:
                found.append((item[0], path))
    return tuple(found)


_LEFT_HOWS = frozenset({"set", "delete", "call"})


def _left(value: object) -> tuple[FunctionWrite, ...]:
    """What a delta's metadata records an added callable leaves changed, each how, what, the
    statement as code, and the conditions on its path. One out of shape is dropped."""
    if not isinstance(value, (list, tuple)):
        return ()
    found: list[FunctionWrite] = []
    for item in value:
        if (
            isinstance(item, (list, tuple))
            and len(item) == 4
            and item[0] in _LEFT_HOWS
            and all(isinstance(part, str) and part for part in item[1:3])
        ):
            path = _path(item[3])
            if path is not None:
                found.append((item[0], item[1], item[2], path))
    return tuple(found)


def _positions(value: object) -> tuple[int, ...]:
    return tuple(item for item in value if isinstance(item, int)) if isinstance(value, list) else ()


def _left_parameters(value: object) -> tuple[tuple[str, int], ...]:
    """The parameters a delta's metadata records an added callable changes, each a name and the
    position a caller passes it at. One out of shape is dropped."""
    if not isinstance(value, (list, tuple)):
        return ()
    return tuple(
        (item[0], item[1])
        for item in value
        if isinstance(item, (list, tuple))
        and len(item) == 2
        and isinstance(item[0], str)
        and item[0]
        and isinstance(item[1], int)
        and not isinstance(item[1], bool)
        and item[1] >= -1
    )


def _path(value: object) -> ExitPath | None:
    """Conditions as metadata records them, each two strings, or None if any is not."""
    if not isinstance(value, (list, tuple)):
        return None
    conditions = tuple(
        (condition[0], condition[1])
        for condition in value
        if isinstance(condition, (list, tuple))
        and len(condition) == 2
        and all(isinstance(part, str) for part in condition)
    )
    return conditions if len(conditions) == len(value) else None


def _steps(value: object, kinds: frozenset[str]) -> list[tuple[str, str, ExitPath]] | None:
    """Assignments or changes as metadata records them, each a kind of `kinds`, code, and a
    path, or None if any is out of shape."""
    if not isinstance(value, (list, tuple)):
        return None
    steps: list[tuple[str, str, ExitPath]] = []
    for step in value:
        if not (
            isinstance(step, (list, tuple))
            and len(step) == 3
            and step[0] in kinds
            and isinstance(step[1], str)
        ):
            return None
        path = _path(step[2])
        if path is None:
            return None
        steps.append((step[0], step[1], path))
    return steps


def _definitions(value: object) -> tuple[LocalDefinition, ...]:
    """The local variables a delta's metadata defines, each a name, its assignments and how many
    it has, and its later changes and how many. A variable any part of which is out of shape is
    dropped whole, rather than said to hold less than it may."""
    if not isinstance(value, (list, tuple)):
        return ()
    found: list[LocalDefinition] = []
    for item in value:
        if not (
            isinstance(item, (list, tuple))
            and len(item) == 5
            and isinstance(item[0], str)
            and all(
                isinstance(count, int) and not isinstance(count, bool)
                for count in (item[2], item[4])
            )
        ):
            continue
        assignments = _steps(item[1], frozenset({"value", "item"}))
        later = _steps(item[3], frozenset({"set", "delete", "call"}))
        if assignments and later is not None:
            assigned: tuple[LocalAssignment, ...] = tuple(assignments)
            changes: tuple[LocalChange, ...] = tuple(later)
            found.append(
                (
                    item[0],
                    assigned,
                    max(item[2], len(assigned)),
                    changes,
                    max(item[4], len(changes)),
                )
            )
    return tuple(found)


def leaves_the_process(call: str) -> bool:
    """Whether a call, as extraction records it, `session.post(url, data=body)`, reaches the
    network, a file, or another process, by its name alone."""
    callee = call.split("(", 1)[0]
    if callee in OUTSIDE_FUNCTIONS or any(
        callee == module or callee.startswith(f"{module}.") for module in OUTSIDE_MODULES
    ):
        return True
    receiver, _, method = callee.rpartition(".")
    if not receiver:
        return False
    if method in OUTSIDE_METHODS:
        return True
    owner = receiver.rpartition(".")[2].casefold()
    return method in SHARED_METHODS and any(name in owner for name in CLIENT_NAMES)


def changes_by_evidence(deltas: Sequence[StructuralDelta]) -> dict[str, Change]:
    """What each Python delta changed, by the ID of the evidence `build_candidates` makes of it."""
    return {
        evidence_id(position): change
        for position, delta in enumerate(deltas, start=1)
        if (change := describe_change(delta)) is not None
    }


def _flat(text: str | None) -> str:
    """Evidence as a quote shows it: its whitespace collapsed, without the digest that tells a cut
    value from another one cut alike (see `extract.CUT_DIGEST`)."""
    return " ".join(CUT_DIGEST.sub("", text or "").split())


def quote(text: str | None, limit: int = MAX_QUOTE_CHARS) -> str:
    """A fragment of evidence as a code span, its whitespace collapsed and its length bounded."""
    shown = _flat(text)
    if len(shown) > limit:
        shown = shown[: limit - 1].rstrip() + "…"
    return code_span(shown or "∅")


def quote_pair(before: str, after: str, limit: int = MAX_QUOTE_CHARS) -> tuple[str, str]:
    """Two versions of one value, each cut around where they differ when either is too long.

    Cut at the end alone, a long `__all__` that gained a name read the same on both sides.
    """
    old, new = _flat(before), _flat(after)
    if max(len(old), len(new)) <= limit:
        return quote(old, limit), quote(new, limit)
    shortest = min(len(old), len(new))
    prefix = 0
    while prefix < shortest and old[prefix] == new[prefix]:
        prefix += 1
    suffix = 0
    while suffix < shortest - prefix and old[-1 - suffix] == new[-1 - suffix]:
        suffix += 1
    start = max(0, prefix - SHARED_CONTEXT_CHARS)
    kept_suffix = max(0, suffix - SHARED_CONTEXT_CHARS)

    def around(text: str) -> str:
        end = len(text) - kept_suffix
        return f"{'…' if start else ''}{text[start:end]}{'…' if kept_suffix else ''}"

    return quote(around(old), limit), quote(around(new), limit)


def _series(items: Sequence[str]) -> str:
    if len(items) <= 2:
        return " and ".join(items)
    return f"{', '.join(items[:-1])}, and {items[-1]}"


def _either(items: Sequence[str]) -> str:
    if len(items) <= 2:
        return " or ".join(items)
    return f"{', '.join(items[:-1])}, or {items[-1]}"


def quotes(values: Sequence[str], total: int) -> str:
    """Up to `MAX_QUOTED_VALUES` distinct values, and how many more there are."""
    distinct = list(dict.fromkeys(values))
    shown = [quote(value) for value in distinct[:MAX_QUOTED_VALUES]]
    more = max(0, total - len(values)) + len(distinct) - len(shown)
    if more > 0:
        shown.append(f"{more} more")
    return _series(shown)


class UnrunLine(NamedTuple):
    """A changed line of a finding's own code that a coverage report says no test ran."""

    path: str
    number: int
    # As the file has it, stripped and redacted.
    text: str


def with_unrun_lines(given: str, lines: Sequence[UnrunLine]) -> str:
    """`given`, and the changed lines of the finding's own code that no test ran.

    Its scenario asks for each outcome, or for both sides of a condition, and these lines are the
    ones the suite does not reach yet: where the change's own tests ran every other changed line,
    they were the error path or the branch left to test. Their numbers come by file, and the first
    `MAX_UNRUN_QUOTED_LINES` are quoted. Where the text would be too long for the obligation, fewer
    are quoted, and none are named where even their numbers would not fit.
    """
    ordered = sorted(set(lines))
    for quoted in range(min(len(ordered), MAX_UNRUN_QUOTED_LINES), -1, -1):
        text = f"{given}; {_unrun_clause(ordered, quoted)}"
        if len(text) <= MAX_OBLIGATION_TEXT_CHARS:
            return text
    return given


def _unrun_clause(lines: Sequence[UnrunLine], quoted: int) -> str:
    by_path: dict[str, list[int]] = {}
    for line in lines:
        by_path.setdefault(line.path, []).append(line.number)
    places = _series(
        [f"{_line_numbers(numbers)} of {code_span(path)}" for path, numbers in by_path.items()]
    )
    clause = f"no test ran the changed {'line' if len(lines) == 1 else 'lines'} {places}"
    if not quoted:
        return clause
    shown = [quote(line.text, MAX_UNRUN_LINE_CHARS) for line in lines[:quoted]]
    if len(lines) > quoted:
        shown.append(f"{len(lines) - quoted} more")
    return f"{clause}: {_series(shown)}"


def _line_numbers(numbers: Sequence[int]) -> str:
    """Line numbers in order, each run of consecutive ones as its first and last: `234-237, 240`."""
    runs: list[list[int]] = []
    for number in sorted(set(numbers)):
        if runs and number == runs[-1][1] + 1:
            runs[-1][1] = number
        else:
            runs.append([number, number])
    return ", ".join(str(first) if first == last else f"{first}-{last}" for first, last in runs)


def _raise_values(values: Sequence[str], total: int) -> str:
    """What a raise change names, as `quotes` names it, but a bare `raise` as what it does:
    it raises again what its handler caught."""
    named = [value for value in values if value != BARE_RAISE]
    if len(named) == len(values):
        return quotes(values, total)
    rest = total - (len(values) - len(named))
    if rest <= 0:
        return RAISED_AGAIN
    return f"{quotes(named, rest)}, and {RAISED_AGAIN}"


def _callers_within(callers: Sequence[str], room: int) -> str:
    """The callers as `quotes` names them, or the first and how many more where that takes more
    than `room` characters: a title holds less than a `given` does."""
    named = quotes(callers, len(callers))
    if len(named) > room and len(callers) > 1:
        return f"{quote(callers[0])} and {len(callers) - 1} more"
    return named


def _subject(evidence: Evidence) -> str:
    symbol = evidence.symbol or "<module>"
    if symbol == "<module>":
        return f"the top-level code of {quote(evidence.path)}"
    if symbol.startswith("<"):
        return quote(evidence.path)
    return quote(symbol)


def _sentence(text: str) -> str:
    return text[:1].upper() + text[1:]


def _runs(subject: str, evidence: Evidence, change: Change) -> str:
    """How a test reaches the code of the symbol: a class's body runs as code uses the class."""
    if (evidence.symbol or "<module>") == "<module>":
        return f"{subject} runs as the module is imported"
    if change.symbol_kind == "class":
        return f"Code that uses {subject} runs"
    return f"{subject} runs"


def _called(subject: str, evidence: Evidence) -> str:
    symbol = evidence.symbol or ""
    owner, _, name = symbol.rpartition(".")
    if name == "__init__" and owner:
        return f"{quote(owner)} is instantiated"
    return f"{subject} is called"


@dataclass(frozen=True)
class _Verb:
    """How a scenario says what a symbol does now, what it did, and what it holds."""

    now: str
    before: str
    noun: str


_VERBS = {
    "comparison_change": _Verb("compares", "compared", "comparisons"),
    "condition_change": _Verb("tests", "tested", "conditions"),
    "raise_change": _Verb("raises", "raised", "raised exceptions"),
    "exception_handler_change": _Verb("handles", "handled", "exception handlers"),
    "return_change": _Verb("returns", "returned", "returned values"),
    "assignment_change": _Verb("assigns", "assigned", "assignments"),
    "loop_change": _Verb("runs the loop", "ran the loop", "loops"),
    "context_manager_change": _Verb("enters", "entered", "with blocks"),
    "call_change": _Verb("calls", "called", "calls"),
    "decorator_change": _Verb("is decorated with", "was decorated with", "decorators"),
}


def _rekeyed_text(subject: str, rekeyed: Rekeyed) -> str:
    """What one changed assignment of a dict literal changed in it, key by key: the keys added,
    removed, and changed, each as code reads it."""
    told = [
        f"{quotes(rekeyed.paths(paths), total)} {verb}"
        for paths, total, verb in (
            (rekeyed.added, rekeyed.added_total, "added"),
            (rekeyed.removed, rekeyed.removed_total, "removed"),
            (rekeyed.changed, rekeyed.changed_total, "changed"),
        )
        if total
    ]
    # Each part may name two keys already, `a` and `b` added: a semicolon sets them apart.
    parts = told[0] if len(told) == 1 else "; ".join(told)
    return f"{subject} now assigns {quote(rekeyed.target)} with {parts}"


def _written(change: Change, values: Sequence[str], total: int, *, now: bool, gone: bool) -> str:
    """What changed assignments write, each quoted after its verb: those that give a value, and
    then the annotations without one, `b: int`, which declare a name and assign it nothing."""
    distinct = list(dict.fromkeys(values))
    shown = distinct[:MAX_QUOTED_VALUES]
    valued = [quote(value) for value in shown if value not in change.declared_values]
    declared = [quote(value) for value in shown if value in change.declared_values]
    assigns, declares = ("assigns", "declares") if now else ("assigned", "declared")
    parts = [f"{assigns} {_series(valued)}"] if valued else []
    if declared:
        # A name no longer declared may be given a value by what stands in its place.
        parts.append(f"{declares} {_series(declared)}{'' if gone else ' without a value'}")
    more = max(0, total - len(values)) + len(distinct) - len(shown)
    return (" or " if gone else " and ").join(parts) + (f", and {more} more" if more else "")


def _declared_changed(subject: str, change: Change) -> str:
    """What changed among assignments of which some are annotations without a value."""
    if not change.added:
        lost = _written(change, change.removed, change.removed_total, now=True, gone=True)
        return f"{subject} no longer {lost}"
    added = _written(change, change.added, change.added_total, now=True, gone=False)
    if not change.removed:
        return f"{subject} now also {added}"
    removed = _written(change, change.removed, change.removed_total, now=False, gone=False)
    return f"{subject} now {added} where it {removed}"


def _one_sided(change: Change) -> tuple[tuple[str, ...], int, tuple[str, ...]]:
    """The values a change that only added, or only removed, shows, how many it changed, and those
    of them both sides hold."""
    if change.added:
        return change.added, change.added_total, change.held_before
    return change.removed, change.removed_total, change.held_after


def _tells_places(change: Change) -> bool:
    """Whether what a change says it did ends with a value it does in more places, or in fewer: one
    that only added, or only removed, values some of which both sides hold, and that has room to
    quote one beside those that are new, or gone."""
    if change.added and change.removed:
        return False
    values, _, both = _one_sided(change)
    alone = {value for value in values if value not in both}
    return len(alone) < min(len(set(values)), MAX_QUOTED_VALUES)


def _more_or_less(subject: str, change: Change) -> str:
    """What a change that only added, or only removed, did. A value both sides hold is not new, or
    not gone: `f` that returned `False` before "now returns `False` in one more place". The values
    that are new, or gone, are quoted first."""
    verb = _VERBS[change.kind].now
    named = _raise_values if change.kind == "raise_change" else quotes
    values, total, both = _one_sided(change)
    alone = [value for value in values if value not in both]
    kept = [value for value in values if value in both]
    said = f"now also {verb}" if change.added else f"no longer {verb}"
    if not _tells_places(change):
        return f"{subject} {said} {named([*alone, *kept], total)}"
    first, held = list(dict.fromkeys(alone)), list(dict.fromkeys(kept))
    shown = held[: MAX_QUOTED_VALUES - len(first)]
    unseen = max(0, total - len(values))
    if len(shown) == 1 and kept.count(shown[0]) == 1 and not unseen:
        where = "one more place" if change.added else "one place fewer"
    else:
        where = "more places" if change.added else "fewer places"
    places = f"{named(shown, len(shown))} in {where}"
    if more := unseen + len(held) - len(shown):
        places += f", with {more} more {'added' if change.added else 'removed'}"
    if not first:
        return f"{subject} now {verb} {places}"
    again = "" if change.added else f"{verb} "
    return f"{subject} {said} {named(first, len(first))}, and {again}{places}"


def _what_changed(subject: str, evidence: Evidence, change: Change) -> str:
    """`subject` now does what the change added, where it did what the change removed."""
    if change.ends:
        many = change.added_total or change.removed_total
        returns = f"{'one' if many == 1 else many} {'more' if change.added else 'fewer'} `return`"
        return f"{subject} now ends at {returns}{'' if many == 1 else 's'}"
    verb = _VERBS[change.kind]
    named = _raise_values if change.kind == "raise_change" else quotes
    if (change.removed_total, change.added_total) == (1, 1) and len(change.rekeyed) == 1:
        # One dict literal assigned anew: the keys say what changed in it, where a quote of the
        # value as far as recorded need not reach that.
        return _rekeyed_text(subject, change.rekeyed[0])
    if any(value in change.declared_values for value in (*change.added, *change.removed)):
        return _declared_changed(subject, change)
    if change.redacted_only:
        now = named(change.added, change.added_total)
        differs = "it differs" if change.added_total == 1 else "they differ"
        return (
            f"{subject} now {verb.now} {now} ({differs} from what it {verb.before} only in what "
            "is redacted)"
        )
    if (
        (change.removed_total, change.added_total) == (1, 1)
        and change.removed
        and change.added
        and BARE_RAISE not in (change.removed[0], change.added[0])
    ):
        if _flat(change.removed[0]) == _flat(change.added[0]):
            # Each side is recorded only so far, and the two differ past it: quoted around where
            # they differ, both read the same.
            return (
                f"{subject} now {verb.now} {quote(change.added[0])} (it differs from what it "
                f"{verb.before} only past the part shown)"
            )
        removed, added = quote_pair(change.removed[0], change.added[0])
    else:
        added = named(change.added, change.added_total)
        removed = named(change.removed, change.removed_total)
    if change.kind == "decorator_change":
        if change.added and change.removed:
            return f"{subject} is now decorated with {added} where it was decorated with {removed}"
        if change.added:
            return f"{subject} is now also decorated with {added}"
        if change.removed:
            return f"{subject} is no longer decorated with {removed}"
    elif change.added and change.removed:
        return f"{subject} now {verb.now} {added} where it {verb.before} {removed}"
    elif change.added or change.removed:
        return _more_or_less(subject, change)
    # The same values in another order, or a delta that recorded none.
    return f"{subject} changed its {verb.noun}, now {quote(evidence.new)}"


def fitted_scenario(
    kind: ObligationType, title: str, given: str, when: str, then: str, relevance: int
) -> Scenario:
    """A scenario whose texts fit the obligation they become. Each scenario bounds what it
    quotes, but names and code an analyzed repository chooses could still make one too long, and
    an obligation that does not validate fails the whole analysis; so one is cut where that
    happens, rather than a pull request's names deciding whether it can be reviewed."""
    return Scenario(
        kind,
        fit_text(_sentence(title), MAX_OBLIGATION_TITLE_CHARS),
        fit_text(_sentence(given), MAX_OBLIGATION_TEXT_CHARS),
        fit_text(_sentence(when), MAX_OBLIGATION_TEXT_CHARS),
        fit_text(_sentence(then), MAX_OBLIGATION_TEXT_CHARS),
        relevance,
    )


@dataclass(frozen=True)
class _Finding:
    """What every scenario of one finding draws on."""

    category: BehaviorCategory
    evidence: Evidence
    change: Change
    subject: str
    # What changed, as `_what_changed` says it, for the kinds it can say.
    changed: str
    relevance: int
    # The symbols whose code reads a module-level variable a changed assignment writes.
    readers: tuple[str, ...] = ()
    # The symbols whose code calls an added symbol.
    callers: tuple[str, ...] = ()
    # Each module-level variable a changed assignment writes, with the symbols whose code reads
    # it; and those of them the module adds whose readers' findings say how they read them.
    read_by: tuple[tuple[str, tuple[str, ...]], ...] = ()
    covered: tuple[str, ...] = ()
    # What a private callable it adds leaves changed that outlives its callers' calls.
    leaves: tuple[str, ...] = ()

    @property
    def runs(self) -> str:
        return _runs(self.subject, self.evidence, self.change)

    @property
    def called(self) -> str:
        return _called(self.subject, self.evidence)

    def scenario(
        self,
        kind: ObligationType,
        title: str,
        given: str,
        when: str,
        then: str,
        *,
        second: bool = False,
    ) -> Scenario:
        drop = SECOND_SCENARIO_RELEVANCE_DROP if second else 0
        return fitted_scenario(kind, title, given, when, then, max(0, self.relevance - drop))


def _default_scenarios(found: _Finding) -> tuple[Scenario, ...]:
    name, before, after = found.change.defaults[0]
    parameter, subject = quote(name), found.subject
    # Two that read alike, as two secrets do, are told apart by nothing the scenario can quote.
    redacted = before is not None and after is not None and str(before) == str(after)
    others = len(found.change.defaults) - 1
    also = f"; {others} more parameter default(s) changed too" if others else ""
    if name in found.change.optional_added:
        # A parameter the callable gained, not a default it changed: the calls made before it
        # existed omit it, and should get what they got then.
        also = f"; {others} more optional parameter(s) added too" if others else ""
        given = f"{parameter} is omitted, as every call written before it was added does"
        then = f"The result is the one {subject} gave before {parameter} was added"
    elif redacted:
        given = (
            f"{parameter} is omitted, so its new default {quote(after)} applies, which differs "
            "from its former one only in what is redacted"
        )
        then = "The result is the one the new default gives, not the former one"
    elif before is not None and after is not None:
        old, new = quote_pair(before, after)
        given = f"{parameter} is omitted, so its new default {new} applies where {old} did"
        then = f"The result is the one the default {new} gives, not {old}"
    elif after is not None:
        given = f"{parameter} is omitted, which its new default {quote(after)} allows"
        then = f"The result is the one the default {quote(after)} gives"
    else:
        given = f"{parameter} is omitted, which its former default {quote(before)} allowed"
        then = f"The call now fails explicitly where it applied {quote(before)}"
    omitted = found.scenario(
        ObligationType.REGRESSION,
        f"Verify omitted-input behavior of {subject} without {parameter}",
        given + also,
        found.called,
        then,
    )
    if before is None:
        return (omitted,)
    former = "its former default" if redacted else quote(before)
    explicit = found.scenario(
        ObligationType.POSITIVE,
        f"Verify {subject} with {parameter} passed as "
        f"{former if redacted else f'the former default {former}'}",
        f"{parameter} is passed explicitly as {former}, what callers got by omitting it",
        found.called,
        f"The result is the one {'that default' if redacted else former} gave before the change",
        second=True,
    )
    return (omitted, explicit)


def _names_it(text: str, name: str) -> bool:
    """Whether a scenario's text shows code that reads a variable of this name: not an attribute,
    `path.name`, a keyword it is passed as, `name=value`, or the start of a string."""
    pattern = rf"(?<![\w.'\"]){re.escape(name)}(?![\w'\"]|\s*=(?!=))"
    return any(re.search(pattern, part) for part, code in split_code_spans(text) if code)


def _reading(text: str, name: str) -> str | None:
    """The changed code `text`, cut around where it reads the variable `name`; None where it does
    not, binds the name itself, or was cut so that it no longer parses."""
    shown = _flat(text)
    # A loop or a `with` is recorded by its header alone, `for item in items`.
    header = shown.startswith(("for ", "while ", "with ", "async "))
    try:
        nodes = list(ast.walk(parse_python(f"{shown}: pass" if header else shown)))
    except (AstResourceLimit, SyntaxError, ValueError, RecursionError, MemoryError):
        return None
    named = [node for node in nodes if isinstance(node, ast.Name) and node.id == name]
    if not named or not all(isinstance(node.ctx, ast.Load) for node in named):
        return None
    if len(shown) <= MAX_QUOTE_CHARS or not shown.isascii():
        return shown
    at = min(node.col_offset for node in named)
    start = max(0, min(at - MAX_QUOTE_CHARS // 2, len(shown) - MAX_QUOTE_CHARS + 1))
    return f"{'…' if start else ''}{shown[start:]}"


def _passed_scenario(found: _Finding, names: Sequence[str], changes: Sequence[Change]) -> Scenario:
    """The call that passes the optional parameters a callable gained, `names`, which nothing else
    asked of the change names.

    The call that omits them gives what it gave before, so the code before the change passes its
    test too, and so does code that takes the parameter and ignores it. `changes` are those of
    the callable, whose first to read one of them is quoted.
    """
    defaults = {name: after for name, _, after in found.change.defaults}
    first, passed = names[0], quotes(names, len(names))
    known = defaults.get(first)
    if len(names) > 1:
        given = f"{passed} are each passed a value other than its default"
    elif known is None or REDACTED in known:
        given = f"{passed} is passed a value of its own"
    else:
        given = f"{passed} is passed a value other than its default {quote(known)}"
    given += ", which no call written before the change does"
    ordered = sorted(changes, key=lambda change: _GENERAL.index(change.kind))
    read = next(
        (
            (name, code)
            for name in names
            for change in ordered
            if change.kind != "signature_change"
            for text in change.added
            if (code := _reading(text, name)) is not None
        ),
        None,
    )
    if read is not None:
        given += f"; {found.subject} reads {quote(read[0])} in {quote(read[1])}"
    return found.scenario(
        ObligationType.POSITIVE,
        f"Assert what passing {passed} to {found.subject} changes",
        given,
        found.called,
        "What it returns, raises, or leaves is asserted where the value passed decides it, rather "
        "than only that the call accepts it",
        second=True,
    )


def _signature_scenario(found: _Finding) -> Scenario:
    old, new = quote_pair(found.evidence.old or "", found.evidence.new or "")
    if found.change.annotations_only:
        return found.scenario(
            ObligationType.REVIEW,
            f"Check the consumer-visible contract of the annotations of {found.subject}",
            f"The declared types of {found.subject} changed from {old} to {new}, while callers "
            "pass the same arguments",
            "A type checker, or code that reads annotations at runtime, reads the new signature",
            "Callers, and whatever reads the annotations, accept the new declared contract",
        )
    return found.scenario(
        ObligationType.NEGATIVE,
        f"Check former contract behavior of {found.subject}",
        f"A caller calls {found.subject} as its former signature {old} allowed; it is now {new}",
        "That call runs",
        "It still works, or fails with an explicit error",
    )


def _boundary_scenarios(found: _Finding) -> tuple[Scenario, ...]:
    retry = found.category is BehaviorCategory.RETRY_TIMEOUT
    exact = (
        f"Exercise the exact retry or timeout limit of {found.subject}"
        if retry
        else f"Exercise the exact changed boundary in {found.subject}"
    )
    if found.change.removed_only:
        return (
            found.scenario(
                ObligationType.BOUNDARY,
                exact,
                f"{found.changed}; inputs sit on each side of that former boundary",
                f"{found.runs} with each",
                f"Each gets the outcome intended now that nothing{found.change.there} tells them "
                "apart, which is asserted",
            ),
        )
    if found.change.boundary_replaced:
        # What replaced the boundary compares none: a membership has no input just below or just
        # above it, only inputs it holds for and inputs it does not.
        limit = "retry or timeout limit of" if retry else "boundary in"
        return (
            found.scenario(
                ObligationType.BOUNDARY,
                f"Exercise the comparison that replaced the {limit} {found.subject}",
                f"{found.changed}; inputs sit on each side of that former boundary, and the new "
                "comparison holds for one and not for another",
                f"{found.runs} with each",
                "Each gets the outcome the new comparison gives it, which is asserted",
            ),
        )
    return (
        found.scenario(
            ObligationType.BOUNDARY,
            exact,
            f"{found.changed}; an input sits exactly at that boundary",
            found.runs,
            "The outcome at the boundary, which the change may have flipped, is asserted",
        ),
        found.scenario(
            ObligationType.BOUNDARY,
            f"Exercise either side of the changed boundary in {found.subject}",
            f"{found.changed}; inputs sit just below and just above that boundary",
            f"{found.runs} with each",
            "The outcome on each side is asserted",
            second=True,
        ),
    )


def _condition_scenario(found: _Finding) -> Scenario:
    gone = found.change.removed_only
    satisfy = "satisfied the removed condition" if gone else "satisfies the condition"
    intended = (
        f"Each gets the outcome intended now that the condition is gone{found.change.there}, which "
        "is asserted"
    )
    outcome = intended if gone else None
    if found.category is BehaviorCategory.AUTHORIZATION:
        return found.scenario(
            ObligationType.NEGATIVE,
            f"Verify an allowed and a denied principal at the changed guard of {found.subject}",
            found.changed,
            f"A principal that {satisfy.replace('condition', 'guard')}, and one that does not, "
            "attempt the operation",
            outcome
            or "The allowed one gets its outcome, and the denied one is refused without the "
            "protected side effect",
        )
    if found.category is BehaviorCategory.VALIDATION:
        return found.scenario(
            ObligationType.NEGATIVE,
            "Verify newly accepted and newly rejected input at the changed validation of "
            f"{found.subject}",
            found.changed,
            f"An input that {satisfy}, and one that does not, are validated",
            outcome or "The first is accepted and the second rejected observably",
        )
    if found.category is BehaviorCategory.RETRY_TIMEOUT:
        return found.scenario(
            ObligationType.BOUNDARY,
            f"Exercise the exact retry or timeout limit of the changed predicate of "
            f"{found.subject}",
            found.changed,
            "A failure the predicate now judges differently occurs, again and again",
            "The number of attempts, and when they stop, are asserted",
        )
    if gone:
        return found.scenario(
            ObligationType.REGRESSION,
            f"Exercise the cases the removed condition told apart in {found.subject}",
            found.changed,
            f"{found.runs} once with input that made the condition true and once with input "
            "that made it false",
            intended,
        )
    return found.scenario(
        ObligationType.REGRESSION,
        f"Exercise both outcomes of the changed condition in {found.subject}",
        found.changed,
        f"{found.runs} once with input that makes the condition true and once with input that "
        "makes it false",
        "The outcome of each branch is asserted",
    )


# The categories of a call change whose scenario its callable's file steps write when the change
# touches them: what the call does to a file is a step, and a failure between steps is the test.
STEP_CATEGORIES = frozenset(
    {
        BehaviorCategory.SIDE_EFFECT,
        BehaviorCategory.DEPENDENCY_INTERACTION,
        BehaviorCategory.UNKNOWN,
    }
)
# How many of a callable's file steps its scenario lists, in order.
MAX_LISTED_STEPS = 6


def _file_steps_scenario(found: _Finding) -> Scenario:
    """A callable whose file steps changed, one of them putting a file in place of another or
    beside it, so a failure between two of them can leave the original replaced or its copy lost.

    The field test's `atomic_write_json` came to move an unreadable file aside through a helper
    before writing a temporary file and replacing the original with it. Its obligation asked for
    "the side-effect occurrence of the changed call", which the user judged noise. What the user
    missed was a test of each step failing: the original, or the copy set aside, survives, and
    the error propagates.
    """
    steps = found.change.file_steps
    shown = [
        f"{quote(name)} in {quote(through)}" if through else quote(name)
        for _, name, through in steps[:MAX_LISTED_STEPS]
    ]
    more = found.change.file_steps_total - len(shown)
    listed = ", ".join(shown) + (f", and {more} more" if more > 0 else "")
    return found.scenario(
        ObligationType.ERROR,
        f"Make each file step of {found.subject} fail in turn",
        f"{found.changed}; its file steps now run in this order: {listed}",
        "Each step raises in turn, through a stub or a failing file system, after the steps "
        "before it succeed",
        "After each failure the original file, or the copy set aside, is still in place, no "
        "partial file replaces it, and the caller learns of the error",
    )


def _call_scenario(found: _Finding) -> Scenario:
    if found.change.file_steps and found.category in STEP_CATEGORIES:
        return _file_steps_scenario(found)
    observed = f"{found.runs}, with the call observed through a stub or a spy"
    if found.category is BehaviorCategory.SIDE_EFFECT and (effect := _effect_scenario(found)):
        return effect
    if found.category is BehaviorCategory.AUTHORIZATION:
        return found.scenario(
            ObligationType.NEGATIVE,
            f"Verify an allowed and a denied principal through the changed call in {found.subject}",
            found.changed,
            "A principal the call authorizes, and one it does not, attempt the operation",
            "The allowed one gets its outcome, and the denied one is refused without the "
            "protected side effect",
        )
    if found.category is BehaviorCategory.VALIDATION:
        return found.scenario(
            ObligationType.NEGATIVE,
            f"Verify newly accepted and newly rejected input through the changed call in "
            f"{found.subject}",
            found.changed,
            "An input the validator accepts, and one it rejects, pass through it",
            "The first is accepted and the second rejected observably",
        )
    if found.category is BehaviorCategory.RETRY_TIMEOUT:
        return found.scenario(
            ObligationType.INTERACTION,
            f"Exercise the exact retry or timeout limit through the changed call in "
            f"{found.subject}",
            found.changed,
            "The callee fails until the limit is reached",
            "The attempts, the waits, and the final outcome are asserted",
        )
    outside = _outside(found.change)
    if outside.removed_only:
        return found.scenario(
            ObligationType.INTERACTION,
            f"Assert what {found.subject} does without its former call",
            _what_changed(found.subject, found.evidence, outside),
            observed,
            f"The call no longer happens{outside.there}, and what takes its place is asserted",
        )
    if outside.added and not outside.removed:
        return found.scenario(
            ObligationType.INTERACTION,
            f"Assert the arguments of the new call in {found.subject}",
            _what_changed(found.subject, found.evidence, outside),
            observed,
            "The call happens when intended, with the arguments intended",
        )
    if outside.added:
        return found.scenario(
            ObligationType.INTERACTION,
            f"Assert the arguments of the changed call in {found.subject}",
            _what_changed(found.subject, found.evidence, outside),
            observed,
            "The arguments it passes, and what it does with the result, match the intended change",
        )
    # No changed call leaves the process: what the symbol makes of the call is what to check.
    own = _BUILTINS[found.change.builtins] if found.change.internal else ""
    if own:
        # Beside "in one more place", a bare "its own project's code" would tell which place.
        own = f"; what it calls is {own}" if _tells_places(found.change) else f", {own}"
    # A module's top-level code takes no input: it runs as the module is imported.
    module = (found.evidence.symbol or "<module>") == "<module>"
    return found.scenario(
        ObligationType.REGRESSION,
        f"Assert the outcome of {found.subject} that depends on its changed call",
        f"{found.changed}{own}",
        found.runs if module else f"{found.runs} with input that reaches the changed call",
        "What it returns, raises, or leaves is asserted, rather than the call itself",
    )


# The words of a callee that make its call an effect, as the category rule reads them; and those
# of an effect whose result is what whoever runs the code reads, a printed line or a warning.
EFFECT_WORDS = frozenset(SIDE_EFFECT_TERMS)
OUTPUT_WORDS = frozenset({"print", "warn"})
STREAM_WORDS = frozenset({"stdout", "stderr"})


def _changed_callee(call: str, change: Change) -> str:
    """What a changed call calls, as it is written. A long call replaced by another is recorded
    from shortly before where the two differ, `…, keep_unreadable=False)`: the two share their
    start, where the callee is written, and the new one is the one call the side made anew."""
    if call.startswith("…"):
        return change.called_anew[0] if len(change.called_anew) == 1 else ""
    return call.split("(", 1)[0]


def _effect_calls(calls: Sequence[str], change: Change) -> list[str]:
    """The calls among `calls` whose callee is an effect, as `self.save` and `warnings.warn` are,
    and `runs_commit`, which asks, is not."""
    return [
        call
        for call in calls
        if rule_words(effect_text(_changed_callee(call, change), change.truths)) & EFFECT_WORDS
    ]


def _prints(callee: str) -> bool:
    """Whether a call's result is what whoever runs the code reads: a printed line, a warning, or
    a write to `stdout` or `stderr`."""
    words = rule_words(callee)
    return bool(words & OUTPUT_WORDS) or ("write" in words and bool(words & STREAM_WORDS))


def _effect_scenario(found: _Finding) -> Scenario | None:
    """A side-effect call change, from the effect calls it changed: what a printed line or a
    warning now reads, or what a write, a send, or a save leaves where it lands.

    One scenario once stood for every such change, "Verify the side-effect occurrence of the
    changed call", and six of the eight field cards kept with it were judged noise. A `print`
    that gained two counters, under the same conditions, read as a question of whether it
    prints; a call to `atomic_write_json` that gained `keep_unreadable=False` asked to observe
    the call, where the user's note asked for the files it leaves.

    None when no changed call is an effect, since the category then came from the symbol's own
    name, as `send_file`'s, or from an argument; and when effect calls were only removed, since a
    call may be one fewer where it moved: starlette#3736 hoisted `self._remove_converter(...)` out
    of two branches into one place. The finding's calls then say what changed as any other's do.
    """
    change = found.change
    removed = _effect_calls(change.removed, change)
    added = _effect_calls(change.added, change)
    callees = tuple(dict.fromkeys(_changed_callee(call, change) for call in (*removed, *added)))
    if not callees:
        return None
    if all(_prints(callee) for callee in callees):
        if all("warn" in rule_words(callee) for callee in callees):
            return found.scenario(
                ObligationType.REGRESSION,
                f"Assert the warnings {found.subject} now emits",
                found.changed,
                f"{found.runs} where a warning is due and where it is not, with the warnings it "
                "emits recorded",
                "Each warning, its category and its message, is asserted where it is due, and none "
                "where it is not",
            )
        return found.scenario(
            ObligationType.REGRESSION,
            f"Assert what {found.subject} now prints",
            found.changed,
            f"{found.runs}, with what it prints captured",
            "What it prints is asserted, the changed part included, rather than only that it "
            "prints",
        )
    if not added:
        return None
    named = quotes(callees, len(callees))
    one = len(callees) == 1
    calls = "call" if one else "calls"
    lands = "with the effect observed where it lands: the file, record, or message it leaves"
    if removed:
        return found.scenario(
            ObligationType.INTERACTION,
            f"Assert what the changed {calls} to {named} in {found.subject} "
            f"{'leaves' if one else 'leave'}",
            found.changed,
            f"{found.runs}, {lands}",
            f"What {'it leaves' if one else 'they leave'} is asserted for the case the changed "
            f"arguments decide, rather than only the arguments the {calls} "
            f"{'is' if one else 'are'} passed",
        )
    return found.scenario(
        ObligationType.INTERACTION,
        f"Assert the effect of the new {calls} to {named} in {found.subject}",
        found.changed,
        f"{found.runs} once where the effect is due and once where it is not, {lands}",
        f"What {'it leaves' if one else 'they leave'} is asserted where the effect is due, and "
        f"nothing is left where it is not, rather than only that the {calls} "
        f"{'happens' if one else 'happen'}",
    )


def _outside(change: Change) -> Change:
    """The change narrowed to the calls it changed that leave the process."""
    added = tuple(value for value in change.added if leaves_the_process(value))
    removed = tuple(value for value in change.removed if leaves_the_process(value))
    return replace(
        change, added=added, removed=removed, added_total=len(added), removed_total=len(removed)
    )


def _assignment_scenario(found: _Finding) -> Scenario:
    if found.category is BehaviorCategory.STATE_TRANSITION:
        return found.scenario(
            ObligationType.STATE,
            f"Verify the allowed transition {found.subject} now makes",
            found.changed,
            f"{found.runs} from a state that permits the transition",
            # Not "keeps it stable": a handler that counts what it is handed moves on each call.
            "The resulting state is asserted, and so is the state a repeated call leaves",
        )
    module = (found.evidence.symbol or "<module>") == "<module>"
    if module and found.change.assigned_names and found.readers:
        names = quotes(found.change.assigned_names, len(found.change.assigned_names))
        readers = quotes(found.readers, len(found.readers))
        verb = "does" if len(found.readers) == 1 else "do"
        return found.scenario(
            ObligationType.REGRESSION,
            f"Clarify and characterize what {readers} {verb} with the changed {names}",
            f"{found.changed}, which {readers} {'reads' if len(found.readers) == 1 else 'read'}",
            _including(
                f"{quote(found.readers[0])} is called with input the changed value decides",
                _gained_phrases(found.change),
            ),
            # Declared without a value, the name has none: what its reader does then is the result.
            "Its result under the new value is asserted"
            if not found.change.no_value_added
            else "What it does without the value is asserted",
        )
    if (module or found.change.symbol_kind == "class") and found.change.assigned_names:
        names = quotes(found.change.assigned_names, len(found.change.assigned_names))
        if found.change.no_value_added:
            # Nothing here gives the name a value, so there is no new one to read.
            when, then = f"Code that reads {names} runs", "Its outcome is asserted"
        else:
            when = _including("Code that reads the new value runs", _gained_phrases(found.change))
            then = "Its outcome with the new value is asserted"
        return found.scenario(
            ObligationType.REVIEW,
            f"Clarify and characterize the code that reads {names}",
            found.changed,
            when,
            then,
        )
    return found.scenario(
        ObligationType.REGRESSION,
        f"Assert what {found.subject} computes from its changed assignment",
        found.changed,
        found.runs,
        "The value it computes from the assignment, as returned or stored, is asserted",
    )


def _order_scenario(found: _Finding) -> Scenario:
    before, after = quote_pair(found.evidence.old or "", found.evidence.new or "")
    if found.change.kind == "condition_order_change":
        return found.scenario(
            ObligationType.REGRESSION,
            f"Exercise competing conditions in {found.subject}",
            f"{found.subject} now tests {after} in that order, where it tested {before}",
            "An input satisfies more than one of them",
            "The condition that now comes first decides the outcome, and that is asserted",
        )
    if found.change.kind == "call_order_change":
        return found.scenario(
            ObligationType.INTERACTION,
            f"Verify the sequence of the reordered calls in {found.subject}",
            f"{found.subject} now calls {after} in that order, where it called {before}",
            f"{found.runs} with the callees observed",
            "The calls occur in the new order, and the outcome that depends on it is asserted",
        )
    return found.scenario(
        ObligationType.REGRESSION,
        f"Verify the outcome of the reordered statements in {found.subject}",
        f"{found.subject} now runs {after} in that order, where it ran {before}",
        found.runs,
        "The outcome that depends on the order is asserted",
    )


@dataclass(frozen=True)
class _Outcome:
    """One thing an added callable returns or raises, and the paths that lead there, each the
    conditions on it: none when its code reaches it with no condition to name."""

    kind: str
    value: str
    paths: tuple[ExitPath, ...]


def outcomes_of(change: Change) -> list[_Outcome]:
    """What an added callable returns or raises, each distinct value once, in the order its code
    first reaches them and those it reaches with no condition last.

    A path names what the loops and the `try` statements around an exit need only when two
    outcomes would otherwise both be reached with no condition, and both read "otherwise": the
    first item of a loop and the `None` past it, or what a `try` returns and the `None` after a
    handler that returns nothing. Empty when that says nothing a test could tell from a call that
    returned at all: every exit a `return None`, or a stub's `raise NotImplementedError`.
    """
    grouped: dict[tuple[str, str], list[ExitPath]] = {}
    for kind, value, conditions in change.exits:
        grouped.setdefault((kind, value), []).append(conditions)

    def named(path: ExitPath, around: bool) -> ExitPath:
        """The path's conditions, those of what is around the exit only when `around` asks."""
        return path if around or not path or path[0][0] not in ENCLOSING_CONDITIONS else ()

    def plain(paths: list[ExitPath], around: bool) -> bool:
        return not all(named(path, around) for path in paths)

    around = sum(plain(paths, False) for paths in grouped.values()) > 1
    outcomes = [
        _Outcome(
            kind,
            value,
            ()
            if plain(paths, around)
            else tuple(dict.fromkeys(named(path, around) for path in paths)),
        )
        for (kind, value), paths in grouped.items()
    ]
    outcomes.sort(key=lambda item: not item.paths)
    if all(item.kind == "return" and item.value == "None" for item in outcomes):
        return []
    if all(
        item.kind == "raise" and item.value.startswith("NotImplementedError") for item in outcomes
    ):
        return []
    return outcomes


def _raised(caught: str) -> str:
    return f"{quote(caught)} is raised" if caught else "anything is raised"


def _path_text(path: ExitPath, summary: bool) -> str:
    """What leads along one path to an exit: `when `a` and `b` unless `c``, each test that holds
    there and each that does not, the case it is in, or what a loop or a `try` around it needs.
    A long path given in `summary` says how many conditions it has instead."""
    if path[0][0] == "deep" or (summary and len(path) > 1):
        count = path[0][1] if path[0][0] == "deep" else str(len(path))
        return f"on a path through {count} conditions"
    parts = [
        f"for an item of {quote(test)}" if word == "for" else f"while {quote(test)}"
        for word, test in path
        if word in {"for", "while"}
    ]
    cases = [quote(test) for word, test in path if word == "case"]
    if cases:
        parts.append(f"in the case {' and the case '.join(cases)}")
    others = [quote(test) for word, test in path if word == "other"]
    if others:
        parts.append(f"in a case other than {' or '.join(others)}")
    holds = [
        quote(test) if word == "if" else _raised(test)
        for word, test in path
        if word in {"if", "except"}
    ]
    if holds:
        parts.append(f"when {' and '.join(holds)}")
    fails = [quote(test) for word, test in path if word == "else"]
    if caught := list(dict.fromkeys(test for word, test in path if word == "try")):
        fails.append(
            "anything is raised"
            if "" in caught
            else f"{' or '.join(quote(item) for item in caught)} is raised"
        )
    if fails:
        parts.append(f"unless {' or '.join(fails)}")
    return " ".join(parts)


def _outcome_text(
    outcome: _Outcome, *, alone: bool, last: bool, branches: int, summary: bool
) -> str:
    if outcome.kind == "raise":
        what = f"raises {quote(outcome.value) if outcome.value else RAISED_AGAIN}"
    else:
        what = f"returns {quote(outcome.value)}"
    if not outcome.paths:
        if alone:
            return what
        # Only the last of the outcomes named is what happens where none before it does.
        return f"{what} otherwise" if last else f"{what} on one of its paths"
    # Each path's phrase, and how many conditions it names.
    phrases: dict[str, int] = {}
    for path in outcome.paths:
        phrases.setdefault(_path_text(path, summary), 1 if summary else len(path))
    shown = list(phrases)[:branches]
    several = any(phrases[phrase] > 1 for phrase in shown)
    if more := len(phrases) - len(shown):
        shown.append(f"in {more} more case{'s' if more > 1 else ''}")
    if several:
        # A path that names several conditions joins them with `and`, so its alternatives are
        # joined with `or`: `when `a` and `b`, or when `c``.
        return f"{what} {', or '.join(shown)}"
    return f"{what} {_series(shown)}"


# How much of an added callable's outcomes its obligation names, from the most to the least: how
# many outcomes, how many paths of each, and whether a path through several conditions says only
# how many. The first that fits the obligation's text is taken.
_OUTCOME_DETAIL = (
    (MAX_OUTCOMES, MAX_QUOTED_VALUES, False),
    (MAX_OUTCOMES, 1, False),
    (2, 1, False),
    (MAX_OUTCOMES, 1, True),
    (1, 1, True),
)


def _outcomes_text(outcomes: Sequence[_Outcome], change: Change, room: int) -> str:
    """`it returns `None` when `x < 0`, or returns `x` otherwise`, in at most `room` characters: at
    most `MAX_OUTCOMES`, the one reached with no condition kept, and how many exits there are when
    not all of them are named. Where that is longer, fewer paths and outcomes, and then how many
    conditions a long path has, are named, as a long signature and long tests need. The least of
    them, which fits what any signature leaves, is what `fitted_scenario` cuts where it would not."""
    texts = [
        listed + _definitions_text(change, *defined, listed)
        for listed in (_outcomes_at(outcomes, change, *detail) for detail in _OUTCOME_DETAIL)
        for defined in _DEFINITION_DETAIL
    ]
    fitting = [text for text in texts if len(text) <= room]
    return fitting[0] if fitting else texts[-1]


# How many of the local variables the outcomes read an obligation defines, and how many
# assignments of each, from the most to the least. Each level of the outcomes' own detail tries
# them all before naming less of the outcomes: what a value is comes after what it is.
_DEFINITION_DETAIL = ((MAX_QUOTED_VALUES, MAX_QUOTED_VALUES), (1, 1), (0, 0))


def _definitions_text(change: Change, count: int, assignments: int, listed: str) -> str:
    """`; `cls` is `self.environ.get('wsgi.file_wrapper', _FileWrapper)``: what the first
    `count` local variables the outcomes read are assigned, each with at most `assignments` of
    its assignments and how many more it has, or nothing. A loop's variable whose outcome
    already says it comes `for an item of` what it iterates is not defined again."""
    defined = [
        item
        for item in change.definitions
        if not (
            len(item[1]) == item[2] == 1
            and not item[4]
            and item[1][0][0] == "item"
            and f"for an item of {quote(item[1][0][1])}" in listed
        )
    ]
    return "".join(f"; {_definition_text(item, assignments)}" for item in defined[:count])


def _definition_text(definition: LocalDefinition, shown: int) -> str:
    """`` `x` is `0`, or `x + 1` when `y` ``. A variable assigned once is what that assignment
    gives wherever an exit reads it, so only one assigned more than once says where."""
    name, assignments, total, changes, changed = definition
    texts = []
    for how, code, conditions in assignments[:shown]:
        value = f"an item of {quote(code)}" if how == "item" else quote(code)
        if conditions and total > 1:
            value = f"{value} {_path_text(conditions, False)}"
        texts.append(value)
    if more := total - len(texts):
        texts.append(f"{more} more")
    said = f"{quote(name)} is {', or '.join(texts)}"
    if changes:
        # What it names is then changed in place: `dict(state)` is not what is returned.
        how, code, conditions = changes[0]
        done = {"set": "is set", "delete": "is deleted", "call": "runs"}[how]
        said = f"{said}, then {quote(code)} {done}"
        if conditions:
            said = f"{said} {_path_text(conditions, False)}"
        if more := changed - 1:
            said = f"{said}, and {more} more change{'s' if more > 1 else ''}"
    return said


def _outcomes_at(
    outcomes: Sequence[_Outcome], change: Change, count: int, branches: int, summary: bool
) -> str:
    """The outcomes at one of `_OUTCOME_DETAIL`'s levels."""
    shown = list(outcomes)
    if len(shown) > count:
        shown = [*outcomes[: count - 1], outcomes[-1]] if count > 1 else [outcomes[0]]
    texts = [
        _outcome_text(
            item,
            alone=len(outcomes) == 1,
            last=0 < index == len(shown) - 1,
            branches=branches,
            summary=summary,
        )
        for index, item in enumerate(shown)
    ]
    # Each outcome lists its paths with commas, so a comma comes before the `or` of the next.
    joined = f"{', '.join(texts[:-1])}, or {texts[-1]}" if len(texts) > 1 else texts[0]
    if len(shown) < len(outcomes) or change.exits_total > len(change.exits):
        return f"among its {change.exits_total} exits, it {joined}"
    return f"it {joined}"


# A value written as a constant: a number, `True`, `False`, `None`, or a string with no escape.
_CONSTANT = re.compile(r"-?\d+(?:\.\d+)?|True|False|None|'[^'\\]*'|\"[^\"\\]*\"")


def says_little(outcomes: Sequence[_Outcome]) -> bool:
    """Whether an added callable's outcomes leave a test nothing to tell apart: none, as for one
    that returns only `None`, or one constant it returns, as a command's exit status `0` is.

    In the Action's field test on claim-ledger, the new commands `misplaced` and `earlier` each
    printed a report and returned `0`, and each obligation asked to assert that it "returns `0`".
    """
    if not outcomes:
        return True
    (only, *others) = outcomes
    return not others and only.kind == "return" and bool(_CONSTANT.fullmatch(only.value))


def _printed_line(text: str, path: ExitPath, summary: bool) -> str:
    shown = quote(text) if text else "an empty line"
    return f"{shown} {_path_text(path, summary)}" if path else shown


def _printed_text(change: Change, outcomes: Sequence[_Outcome], room: int) -> str:
    """`it prints `header`, `row` for an item of `rows`, and 2 more, and returns `0``: what an
    added callable's own code prints, each with the conditions on its path, and the one value it
    returns, in at most `room` characters. Where that is longer, fewer lines are named, and then
    how many conditions a long path has."""
    returned = f", and returns {quote(outcomes[0].value)}" if outcomes else ""
    lines = change.printed
    texts = []
    for count, summary in ((len(lines), False), (len(lines), True), (2, True), (1, True)):
        shown = [_printed_line(text, path, summary) for text, path in lines[:count]]
        if more := change.printed_total - len(shown):
            shown.append(f"{more} more")
        texts.append(f"it prints {_series(shown)}{returned}")
    fitting = [text for text in texts if len(text) <= room]
    return fitting[0] if fitting else texts[-1]


_LEFT_VERBS = {"set": "sets", "delete": "deletes", "call": "calls"}


def _left_line(how: str, shown: str, path: ExitPath, summary: bool) -> str:
    said = f"{_LEFT_VERBS[how]} {quote(shown)}"
    return f"{said} {_path_text(path, summary)}" if path else said


def _left_text(change: Change, room: int) -> str:
    """`it calls `cache.clear()` when `len(cache) >= self.cap`, and sets `cache[key]``: how an
    added callable's own code changes what outlives the call, each with the conditions on its
    path, in at most `room` characters. Where that is longer, fewer changes are named, and then
    how many conditions a long path has."""
    writes = change.left
    texts = []
    for count, summary in ((len(writes), False), (len(writes), True), (2, True), (1, True)):
        shown = [_left_line(how, code, path, summary) for how, _, code, path in writes[:count]]
        if more := change.left_total - len(shown):
            shown.append(f"{more} more")
        # A comma ends a path's condition before the next change: `when `a`, and sets `b``.
        pathed = len(shown) == 2 and bool(writes[0][3])
        texts.append(f"it {shown[0]}, and {shown[1]}" if pathed else f"it {_series(shown)}")
    fitting = [text for text in texts if len(text) <= room]
    return fitting[0] if fitting else texts[-1]


def _lifecycle_scenario(found: _Finding) -> Scenario:
    added = found.change.kind == "symbol_added"
    shown = quote(found.evidence.new if added else found.evidence.old)
    if found.change.ambiguous:
        return found.scenario(
            ObligationType.REVIEW,
            f"Clarify and characterize the contract of {found.subject}",
            f"{found.subject} was {'added' if added else 'removed'} without a reliable match to "
            f"another symbol: {shown}",
            "The cases its callers rely on are reviewed",
            "Their expected outcomes are documented and tested",
        )
    # What its own code returns and raises, and on which branch: what a test of it asserts. A
    # field test judged noise every obligation that said only "with a representative input".
    outcomes = outcomes_of(found.change) if added else []
    # What it prints, where what it returns tells nothing apart: a command's exit status `0`.
    printing = added and bool(found.change.printed) and says_little(outcomes)
    # What it leaves changed beyond the call, where it returns and prints nothing.
    leaving = added and bool(found.leaves) and not outcomes and not found.change.printed
    left_in = quotes(found.leaves, len(found.leaves))
    many = len(outcomes) > 1
    if added and found.callers and is_private(found.evidence.symbol or ""):
        # A private helper is tested through the code that calls it, whose input a test chooses.
        callers = quotes(found.callers, len(found.callers))
        verb = "calls" if len(found.callers) == 1 else "call"
        caller = quote(found.callers[0])
        lead = f"Exercise {'each outcome of ' if many else ''}the new {found.subject} through "
        title = lead + _callers_within(found.callers, MAX_OBLIGATION_TITLE_CHARS - len(lead))
        if printing:
            given = f"{found.subject} is new: {shown}, and {callers} {verb} it; "
            return found.scenario(
                ObligationType.REGRESSION,
                title,
                given
                + _printed_text(found.change, outcomes, MAX_OBLIGATION_TEXT_CHARS - len(given)),
                f"{caller} runs with input that reaches {found.subject}",
                f"What {found.subject} prints, through {caller}, is asserted line by line",
            )
        if outcomes:
            given = f"{found.subject} is new: {shown}, and {callers} {verb} it; "
            return found.scenario(
                ObligationType.REGRESSION,
                title,
                given
                + _outcomes_text(outcomes, found.change, MAX_OBLIGATION_TEXT_CHARS - len(given)),
                f"{caller} runs with input that "
                f"{f'leads {found.subject} to each outcome' if many else f'reaches {found.subject}'}",
                f"What {caller} returns, raises, or leaves is asserted{' for each' if many else ''}",
            )
        if leaving:
            given = f"{found.subject} is new: {shown}, and {callers} {verb} it; "
            return found.scenario(
                ObligationType.REGRESSION,
                title,
                given + _left_text(found.change, MAX_OBLIGATION_TEXT_CHARS - len(given)),
                f"{caller} runs with input that reaches {found.subject}",
                f"What {found.subject} leaves in {left_in}, through {caller}, is asserted",
            )
        return found.scenario(
            ObligationType.REGRESSION,
            title,
            f"{found.subject} is new: {shown}, and {callers} {verb} it",
            f"{caller} runs with input that reaches {found.subject}",
            f"What {caller} returns, raises, or leaves is asserted",
        )
    if printing:
        given = f"{found.subject} is new: {shown}; "
        paths = any(path for _, path in found.change.printed)
        return found.scenario(
            ObligationType.POSITIVE,
            f"Assert what the new {found.subject} prints",
            given + _printed_text(found.change, outcomes, MAX_OBLIGATION_TEXT_CHARS - len(given)),
            f"{found.called} once for each path to what it prints"
            if paths
            else f"{found.called}, and what it prints is captured",
            "What it prints is asserted line by line, not only what it returns"
            if outcomes
            else "What it prints is asserted line by line",
        )
    if leaving:
        given = f"{found.subject} is new: {shown}; "
        paths = any(path for *_, path in found.change.left)
        return found.scenario(
            ObligationType.POSITIVE,
            f"Assert what the new {found.subject} leaves in {left_in}",
            given + _left_text(found.change, MAX_OBLIGATION_TEXT_CHARS - len(given)),
            f"{found.called} once for each path to what it changes"
            if paths
            else f"{found.called} with a representative input",
            f"What it leaves in {left_in} is asserted",
        )
    if added and outcomes:
        first = outcomes[0]
        if many:
            title = f"Assert each outcome of the new {found.subject}"
            then = "Each outcome is asserted for the input leading to it"
        elif first.kind == "raise":
            title = f"Assert what the new {found.subject} raises"
            then = "The exception it raises is asserted"
        else:
            title = f"Assert what the new {found.subject} returns"
            then = "What it returns is asserted exactly"
        if many:
            reached = "once for each outcome"
        elif first.paths:
            reached = "with input that reaches it"
        else:
            reached = "with a representative input"
        given = f"{found.subject} is new: {shown}; "
        return found.scenario(
            ObligationType.POSITIVE,
            title,
            given + _outcomes_text(outcomes, found.change, MAX_OBLIGATION_TEXT_CHARS - len(given)),
            f"{found.called} {reached}",
            then,
        )
    if added:
        return found.scenario(
            ObligationType.POSITIVE,
            f"Characterize the new {found.subject}",
            f"{found.subject} is new: {shown}",
            f"{found.called} with a representative input",
            "Its result is asserted as its intended contract",
        )
    return found.scenario(
        ObligationType.NEGATIVE,
        f"Check what still depends on the removed {found.subject}",
        f"{found.subject} was removed: {shown}",
        "Code that called or imported it runs",
        "Nothing still depends on it, or its failure is the intended one",
    )


# What a handler catches when it names no failure in particular.
BROAD_CATCHES = frozenset({"", "Exception", "BaseException"})


def _undo_scenario(found: _Finding, *, second: bool = False) -> Scenario:
    """A handler the change gave its symbol that undoes or closes something and then raises.

    The field test's `HANDLER` came to put a retracted event back with `reinstate_event` when
    restoring the fridge failed, to report a failure of that, and to raise again what it caught.
    Its obligation said only "Exercise the changed failure trigger", which was about a validation
    the same change added. The user missed what this one asks: the guarded step fails, the undoing
    runs, and the caller gets the original error. When the undoing fails too, that is reported
    without hiding the first.
    """
    caught, guarded, work, reported, raised = found.change.handled_failures[0]
    # One guarded step is the one to make fail. Of several, the test picks which, so the title
    # names none and the `when` lists them.
    failing = quote(guarded[0]) if len(guarded) == 1 else "its guarded code"
    what = "an exception" if caught in BROAD_CATCHES else quote(caught)
    steps = failing if len(guarded) == 1 else "the code its handler guards"
    raising = f"{steps} raises {what}"
    if len(guarded) > 1:
        names = [quote(name) for name in guarded]
        listed = f"{', '.join(names[:-1])}{',' if len(names) > 2 else ''} or {names[-1]}"
        raising = f"A step of the code its handler guards, such as {listed}, raises {what}"
    undoing = quotes(work, len(work))
    again = raised == CAUGHT_AGAIN
    gets = "the exception it caught" if again else quote(raised)
    others = len(found.change.handled_failures) - 1
    also = f"; {others} more such handler(s) changed too" if others else ""
    then = f"{undoing} {'runs' if len(work) == 1 else 'run'}, and the caller gets {gets}"
    if reported:
        then += (
            f"; if {quote(work[0])} fails too, that is reported and the caller still gets {gets}"
        )
    # The handler is what changed that the test is about: the symbol's other changes have their
    # own place, and a raise change beside it named a validation that it does not guard.
    return found.scenario(
        ObligationType.ERROR,
        f"Verify what {found.subject} undoes when {failing} fails",
        f"When {steps} raises {what}, {found.subject} now calls {undoing} and then raises "
        f"{'it again' if again else gets}{also}",
        f"{raising} while {found.subject} runs",
        then,
        second=second,
    )


def _explained_by_undoing(change: Change) -> bool:
    """Whether the handlers that undo something and raise are all a raise or handler change added.

    A raise change's values are each a handler's raise again, or a new exception it raises. A
    handler change's values are each what such a handler catches. The field test's `HANDLER` also
    raised a new `ValueError` for a flag that was not a boolean, and the user judged its
    obligation useful for that. So it keeps it, and the undoing is asked second.
    """
    if change.added_total != len(change.added):
        return False
    if change.kind == "raise_change":
        again = any(item[4] == CAUGHT_AGAIN for item in change.handled_failures)
        # A new exception is named by its class, which a raised name cannot be confused with.
        named = {item[4] for item in change.handled_failures if item[4] != CAUGHT_AGAIN}
        return all(
            again if value == BARE_RAISE else value.split("(", 1)[0] in named
            for value in change.added
        )
    caught = {item[0] for item in change.handled_failures}
    return all(value in caught for value in change.added)


def _error_scenarios(found: _Finding) -> tuple[Scenario, ...]:
    """A raise or handler change's scenarios. When the change's handlers that undo something
    explain all it added, their scenario is the one. Otherwise what else it raises or catches
    comes first, and the undoing second."""
    if not found.change.handled_failures:
        return (_error_scenario(found),)
    if _explained_by_undoing(found.change):
        return (_undo_scenario(found),)
    rest = replace(found, change=replace(found.change, handled_failures=()))
    return (_error_scenario(rest), _undo_scenario(found, second=True))


def _error_scenario(found: _Finding) -> Scenario:
    if found.change.kind == "raise_change" and found.change.removed_only and found.evidence.new:
        # A symbol that still raises something else: "what it does instead of raising" misled a
        # reviewer when the symbol went on raising a group of the same errors.
        return found.scenario(
            ObligationType.ERROR,
            f"Exercise the changed failure trigger in {found.subject}",
            f"{found.changed}; it still raises {_raise_values([found.evidence.new], 1)}",
            "An input reaches the path the removed raise was on",
            "Which exception reaches the caller there, and what it carries, is asserted",
        )
    if found.change.kind == "raise_change":
        return found.scenario(
            ObligationType.ERROR,
            f"Exercise the changed failure trigger in {found.subject}",
            found.changed,
            "An input reaches that path",
            "What it does instead of raising is asserted"
            if found.change.removed_only
            else "The exception's type, and its message where callers read it, are asserted",
        )
    if found.change.removed_only:
        return found.scenario(
            ObligationType.ERROR,
            f"Verify what propagates {'where' if found.change.there else 'now that'} "
            f"{found.subject} no longer handles the exception",
            found.changed,
            "The code it guarded raises that exception",
            "What happens without the handler, the exception propagating or no longer arising, "
            "is asserted",
        )
    return found.scenario(
        ObligationType.ERROR,
        f"Verify recovery or propagation through the changed handler of {found.subject}",
        found.changed,
        "The code it guards raises that exception",
        "The error is recovered, wrapped, or propagated as intended, and that is asserted",
    )


def _loop_scenario(found: _Finding) -> Scenario:
    if found.category is BehaviorCategory.RETRY_TIMEOUT:
        return found.scenario(
            ObligationType.BOUNDARY,
            f"Exercise the exact retry or timeout limit of the changed loop in {found.subject}",
            found.changed,
            "The loop runs up to its stop condition",
            "The number of iterations, and the outcome at the limit, are asserted",
        )
    if found.change.removed_only:
        return found.scenario(
            ObligationType.REGRESSION,
            f"Assert what {found.subject} does without its former loop",
            found.changed,
            f"{found.runs} over no item, one item, and several",
            "The outcome of each is asserted",
        )
    return found.scenario(
        ObligationType.REGRESSION,
        f"Exercise the changed loop in {found.subject} with no item, one, and several",
        found.changed,
        f"{found.runs} over no item, one item, and several",
        "The outcome of each is asserted",
    )


def _decorator_scenario(found: _Finding) -> Scenario:
    if found.category is BehaviorCategory.AUTHORIZATION:
        return found.scenario(
            ObligationType.NEGATIVE,
            f"Verify an allowed and a denied principal at the changed decorators of "
            f"{found.subject}",
            found.changed,
            "A principal they admit, and one they do not, call it",
            "The allowed one gets its outcome, and the denied one is refused without the "
            "protected side effect",
        )
    return found.scenario(
        ObligationType.REGRESSION,
        f"Assert what the changed decorators of {found.subject} add",
        found.changed,
        f"{found.called} through its decorators",
        "The behavior they add, such as access, caching, or registration, is asserted",
    )


def _unnamed_scenario(found: _Finding) -> Scenario:
    """A change no structural rule names, told by the lines of the symbol's code that changed."""
    change = found.change
    if (change.removed_total, change.added_total) == (1, 1) and change.removed and change.added:
        removed, added = quote_pair(change.removed[0], change.added[0])
    else:
        added = quotes(change.added, change.added_total)
        removed = quotes(change.removed, change.removed_total)
    unnamed = f"{found.subject} changed in a way no rule names"
    if change.redacted_only:
        given = (
            f"{unnamed}: it now reads {quotes(change.added, change.added_total)}, which differs "
            "from what it read only in what is redacted"
        )
    elif change.added and change.removed:
        given = f"{unnamed}: it now reads {added} where it read {removed}"
    elif change.added:
        given = f"{unnamed}: it now also reads {added}"
    else:
        given = f"{unnamed}: it no longer reads {removed}"
    module = (found.evidence.symbol or "<module>") == "<module>"
    return found.scenario(
        ObligationType.REVIEW,
        f"Clarify and characterize what the changed lines of {found.subject} do",
        given,
        found.runs if module else f"{found.runs} with input that reaches the changed lines",
        "What the module defines or exposes is asserted"
        if module
        else "What it returns, raises, or leaves there is asserted",
    )


def _described_scenario(found: _Finding, names: Sequence[str] = ()) -> Scenario:
    """What an agent does with a tool whose schema changed only how it describes the tool.

    No code computes with a description, so asserting what the tool's handler returns tests what
    it returned before: the schema's agent reads the new text before it calls the tool, and what
    it then tells the user, waits for, and calls is what changed. The scenario quotes the text
    that changed, around where it changed, which is what the test checks the agent follows.
    """
    names = tuple(names) or found.change.assigned_names
    described = quotes(names, len(names)) if names else found.subject
    return found.scenario(
        ObligationType.INTERACTION,
        f"Check that an agent follows the changed description in {described}",
        f"{_redescribed(found, described)}: only schema descriptions changed, which an agent "
        "given the tool reads before it calls it, and no code computes with",
        "An agent is given the tool under the new description, with a request the changed text "
        "speaks to",
        "What the agent tells the user, asks before it acts, and calls follows the new text",
    )


def _redescribed(found: _Finding, described: str) -> str:
    """What changed in the descriptions, quoted around where the first changed text changed, or,
    for a delta that recorded none, the assignments as `_what_changed` says them."""
    change = found.change
    if not change.described_texts:
        return found.changed
    before, after = change.described_texts[0]
    if before and after:
        old, new = quote_pair(before, after, MAX_DESCRIPTION_QUOTE_CHARS)
        said = f"a description in {described} now reads {new} where it read {old}"
    elif after:
        said = f"{described} gained the description {quote(after, MAX_DESCRIPTION_QUOTE_CHARS)}"
    else:
        said = f"{described} lost the description {quote(before, MAX_DESCRIPTION_QUOTE_CHARS)}"
    more = max(change.described_total, len(change.described_texts)) - 1
    if more:
        said += f", and {more} more {'description' if more == 1 else 'descriptions'} changed"
    return f"In {found.subject}, {said}"


def _exports_scenario(found: _Finding) -> Scenario:
    """What a star import of a module binds, now that its `__all__` lists other names."""
    change = found.change
    gained = quotes(change.exports_added, change.exports_added_total)
    lost = quotes(change.exports_removed, change.exports_removed_total)
    if change.exports_added and change.exports_removed:
        listed = f"`__all__` now lists {gained} where it listed {lost}"
    elif change.exports_added:
        listed = f"`__all__` now also lists {gained}"
    else:
        listed = f"`__all__` no longer lists {lost}"
    return found.scenario(
        ObligationType.REGRESSION,
        f"Assert the names a star import of {quote(found.evidence.path)} binds",
        f"In {found.subject}, {listed}",
        "Code imports `*` from the module",
        "It binds each name `__all__` lists, and none it no longer lists",
    )


def _writes_any(value: str, names: Sequence[str]) -> bool:
    """Whether an assignment, as extraction records it, `a, b = f()` or `x Add= 1`, writes one of
    `names`: a name its targets, the text before its operator, mention."""
    target = re.split(r" \w*= ", value, maxsplit=1)[0]
    return any(word in names for word in re.findall(r"[A-Za-z_]\w*", target))


def _narrowed(found: _Finding, names: Sequence[str]) -> _Finding:
    """The finding as its scenario says it for some of the variables its assignments write: the
    assignments writing them, and the symbols reading them. Unchanged for all of them."""
    if tuple(names) == found.change.assigned_names:
        return found
    change = found.change
    added = tuple(value for value in change.added if _writes_any(value, names))
    removed = tuple(value for value in change.removed if _writes_any(value, names))
    narrowed = replace(
        change,
        added=added,
        removed=removed,
        # What the delta did not show stays counted: it may write one of `names`.
        added_total=len(added) + max(0, change.added_total - len(change.added)),
        removed_total=len(removed) + max(0, change.removed_total - len(change.removed)),
        assigned_names=tuple(names),
    )
    by_name = dict(found.read_by)
    readers = (
        tuple(dict.fromkeys(reader for name in names for reader in by_name.get(name, ())))
        if found.read_by
        else found.readers
    )
    return replace(
        found,
        change=narrowed,
        changed=_what_changed(found.subject, found.evidence, narrowed),
        readers=readers,
    )


def _read_apart(
    names: Sequence[str],
    read_by: Sequence[tuple[str, tuple[str, ...]]],
    readers: Sequence[str],
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """The names some code reads, and those none does, by `read_by`, or, without it, all of them
    in the first when any code reads the module's names at all."""
    if not read_by:
        return (tuple(names), ()) if readers else ((), tuple(names))
    by_name = dict(read_by)
    return (
        tuple(name for name in names if by_name.get(name)),
        tuple(name for name in names if not by_name.get(name)),
    )


def _module_scenarios(found: _Finding) -> tuple[Scenario, ...]:
    """A module's changed top-level names, each judged on its own (see `module_parts`): a schema
    only redescribed asks for the agent's dialog, a changed `__all__` for what a star import
    binds, and the other names, but for those their readers' findings cover, for what their
    readers do with them. Names no code reads are asked about apart: named beside the others,
    each read as read by all of their readers."""
    described, exported, rest = module_parts(found.change, found.covered)
    read, unread = _read_apart(rest, found.read_by, found.readers)
    if not (described or exported or read):
        # Nothing on its own says what to assert: the one scenario for them all, which names
        # every reader, rather than a link to a call of the top-level code, which runs only as
        # the module is imported.
        return (_assignment_scenario(found),)
    scenarios: list[Scenario] = []
    if described:
        scenarios.append(_described_scenario(found, described))
    if exported:
        scenarios.append(_exports_scenario(found))
    for names in (read, unread):
        if names:
            scenarios.append(_assignment_scenario(_narrowed(found, names)))
    return tuple(scenarios)


def _declared_scenario(found: _Finding) -> Scenario:
    """A method that only declares what the implementations of its class define: a member of a
    `Protocol`, or an abstract method, whose body is only `...`. No code of its own runs, so a test
    reaches each implementation through it, which is where its contract holds or fails.

    A finding on one beside the finding on an implementation the same change touches joins that
    one, with its evidence (see `service._join_declared_to_implementation`): this is the
    obligation of one that stays.
    """
    owner = (found.evidence.symbol or "").rpartition(".")[0]
    kind = found.change.kind
    if kind == "symbol_added":
        declared = f"{found.subject} is new: {quote(found.evidence.new)}"
    elif kind == "signature_change":
        before, after = quote_pair(found.evidence.old or "", found.evidence.new or "")
        declared = f"{found.subject} now declares {after} where it declared {before}"
    else:
        declared = f"{found.subject} changed"
    return found.scenario(
        ObligationType.REGRESSION,
        f"Exercise {found.subject} through each class that implements it",
        f"{declared}, which {quote(owner)} only declares, with no code of its own to run",
        f"Each class that implements {quote(owner)} is called through {found.subject}",
        "What each returns, raises, or leaves is what the declaration promises",
    )


# A callable a route reaches that a call can follow as written: a name or an attribute chain.
_CALLABLE_NAME = re.compile(r"[A-Za-z_][\w.]*")


def _route_call(target: str, routes: Routes) -> str:
    """A route's callable called as the table's call calls it, `misplaced(args)`, as code."""
    callee = target if _CALLABLE_NAME.fullmatch(target) else f"({target})"
    return quote(f"{callee}({routes.arguments})")


def _routed(pairs: Sequence[tuple[str, str]], total: int) -> str:
    """Routes as a table holds them, each a key to its callable, and how many more there are."""
    shown = [f"{quote(key)} to {quote(target)}" for key, target in pairs[:MAX_QUOTED_VALUES]]
    if total > len(shown):
        shown.append(f"{total - len(shown)} more")
    return _series(shown)


def _route_scenario(found: _Finding, routes: Routes) -> Scenario:
    """Where each key the table changed now leads, and that every other key leads where it did.

    What the return hands back is what the callable the key picks returns, so the type, fields,
    and shape the scenario of a changed return asks for are that callable's: claim-ledger's `main`
    gained the route `'misplaced'`, and its test calls `main` with that command.
    """
    subject, key = found.subject, quote(routes.key)
    calls, called = ("awaits", "awaited") if routes.awaited else ("calls", "called")
    told: list[str] = []
    if routes.added:
        told.append(f"now also routes {_routed(routes.added, routes.added_total)}")
    if routes.moved:
        moved = [
            f"{quote(name)} to {quote(after)} where it routed it to {quote(before)}"
            for name, before, after in routes.moved[:MAX_QUOTED_VALUES]
        ]
        if routes.moved_total > len(moved):
            moved.append(f"{routes.moved_total - len(moved)} more")
        told.append(f"now routes {_series(moved)}")
    if routes.removed:
        lost = quotes([name for name, _ in routes.removed], routes.removed_total)
        told.append(f"no longer routes {lost}")
    # Each part may name two routes already, `'a'` to `x` and `'b'` to `y`: a comma sets them apart.
    parts = told[0] if len(told) == 1 else f"{', '.join(told[:-1])}, and {told[-1]}"
    given = f"{subject} {calls} what its table holds for {key}, and the table {parts}"
    if routes.fallback:
        given += f"; a key it does not hold falls back to {quote(routes.fallback)}"
    keys = [
        *(name for name, _ in routes.added),
        *(name for name, _, _ in routes.moved),
        *(name for name, _ in routes.removed),
    ]
    total = routes.added_total + routes.moved_total + routes.removed_total
    if total == 1:
        title = f"Assert the route {subject} takes for {quote(keys[0])}"
        when = f"{found.called} with input for which {key} is {quote(keys[0])}"
        if routes.added:
            target = _route_call(routes.added[0][1], routes)
            then = f"It {calls} {target} and returns what that returns"
        elif routes.moved:
            _, before, after = routes.moved[0]
            then = (
                f"It {calls} {_route_call(after, routes)}, not {_route_call(before, routes)}, "
                "and returns what that returns"
            )
        else:
            former = _route_call(routes.removed[0][1], routes)
            then = (
                f"It {calls} the fallback {_route_call(routes.fallback, routes)}, where it "
                f"{called} {former}"
                if routes.fallback
                else f"The table's lookup raises `KeyError`, where it {called} {former}"
            )
    else:
        title = f"Assert the route {subject} takes for each changed key"
        when = f"{found.called} with input for which {key} is each of {quotes(keys, total)}"
        unrouted = (
            f"falls back to {_route_call(routes.fallback, routes)}"
            if routes.fallback
            else "raises `KeyError` in the table's lookup"
        )
        if not (routes.added or routes.moved):
            then = f"Each {unrouted}"
        elif routes.removed:
            then = (
                "Each it routes reaches the callable the table now holds for it, and each it no "
                f"longer routes {unrouted}"
            )
        else:
            then = "Each reaches the callable the table now routes it to"
    if routes.kept:
        then += "; every other key reaches the callable it reached before"
    return found.scenario(ObligationType.REGRESSION, title, given, when, then)


def _scenarios_of(found: _Finding) -> tuple[Scenario, ...]:
    kind, change = found.change.kind, found.change
    if change.declared_only and kind != "symbol_removed":
        return (_declared_scenario(found),)
    if change.described_only:
        return (_described_scenario(found),)
    if (
        kind == "assignment_change"
        and found.category is not BehaviorCategory.STATE_TRANSITION
        and (found.evidence.symbol or "<module>") == "<module>"
        and change.assigned_names
    ):
        return _module_scenarios(found)
    if kind == "signature_change":
        return _default_scenarios(found) if change.defaults else (_signature_scenario(found),)
    if kind in {"comparison_change", "condition_change"}:
        if change.boundary and found.category in {
            BehaviorCategory.BOUNDARY,
            BehaviorCategory.RETRY_TIMEOUT,
        }:
            return _boundary_scenarios(found)
        return (_condition_scenario(found),)
    if kind == "structural_refactor":
        return (
            found.scenario(
                ObligationType.REGRESSION,
                f"Preserve characterized behavior of {found.subject}",
                f"Representative inputs that reached {found.subject} before the change",
                "The refactored code runs",
                "The outcomes match those before the change",
            ),
        )
    if kind == "return_change":
        if change.routes is not None:
            return (_route_scenario(found, change.routes),)
        if change.ends:
            # What its caller gets is what it yields: the `return` gives it nothing.
            return (
                found.scenario(
                    ObligationType.REGRESSION,
                    f"Assert what {found.subject} yields where it "
                    f"{'now ends' if change.added else 'no longer ends'}",
                    found.changed,
                    f"{found.subject} is iterated to its end with input that "
                    f"{'reaches the added' if change.added else 'reached the removed'} `return`",
                    "What it yields up to there, and nothing after it, is asserted"
                    if change.added
                    else "What it yields past that point is asserted",
                ),
            )
        return (
            found.scenario(
                ObligationType.REGRESSION,
                f"Assert the consumer-visible contract of what {found.subject} returns",
                found.changed,
                f"{found.called} with input that reaches the changed return",
                # A boolean, a number, and `None` have no fields and no shape. Their type is still
                # worth asserting: `1 == True`.
                f"The returned value, its {'type' if change.plain else 'type, fields, and shape'} "
                "included, is asserted exactly",
            ),
        )
    if kind == "context_manager_change":
        return (
            found.scenario(
                ObligationType.REGRESSION,
                f"Assert what {found.subject} acquires and releases in its changed with block",
                found.changed,
                f"{found.runs} once normally and once with the block raising",
                "What it acquires is released both times, and the outcome is asserted",
            ),
        )
    if kind in {"raise_change", "exception_handler_change"}:
        return _error_scenarios(found)
    builders = {
        "call_change": _call_scenario,
        "assignment_change": _assignment_scenario,
        "loop_change": _loop_scenario,
        "decorator_change": _decorator_scenario,
        "symbol_added": _lifecycle_scenario,
        "symbol_removed": _lifecycle_scenario,
        "unknown_structure": _unnamed_scenario,
        **dict.fromkeys(ORDER_KINDS, _order_scenario),
    }
    return (builders[kind](found),)


def _primary(
    behavior: BehaviorChange, changes: Mapping[str, Change], followed: Collection[str] = ()
) -> tuple[Evidence, Change] | None:
    """The evidence that best says what the finding is about, with what its delta changed.

    Evidence on the finding's own symbol comes first, then the kinds its category is about. A
    changed signature every call followed comes last of all (see `Context.followed`).
    """
    described = [(item, changes[item.id]) for item in behavior.evidence if item.id in changes]
    if not described:
        return None
    own = (behavior.evidence[0].path, behavior.evidence[0].symbol)
    order = (*_PREFERRED.get(behavior.category, ()), *_GENERAL)

    def rank(pair: tuple[Evidence, Change]) -> tuple[bool, bool, int]:
        item, change = pair
        return item.id in followed, (item.path, item.symbol) != own, order.index(change.kind)

    return min(described, key=rank)


@dataclass(frozen=True)
class Context:
    """What the call graph and the other findings say around a finding, for its scenario."""

    # The symbols whose code reads a module-level variable the finding assigns.
    readers: tuple[str, ...] = ()
    # The symbols whose code calls the symbol the finding adds.
    callers: tuple[str, ...] = ()
    # The findings' symbols, as (path, symbol), whose obligation speaks for this one when its
    # own would say little: the code naming a private symbol it adds as it is (see
    # `CallGraph.naming`), the code that stopped calling one it removes, and the other symbols of
    # its class.
    related: tuple[tuple[str, str], ...] = ()
    # For a function that changed only as the functions nested in it did, those of them whose
    # findings are in its category, in its module: they say what changed, and a test reaches
    # them only through it.
    nested: tuple[str, ...] = ()
    # Each module-level variable the finding assigns, with the symbols whose code reads it.
    read_by: tuple[tuple[str, tuple[str, ...]], ...] = ()
    # The variables the module adds that only symbols with findings of their own read: what those
    # findings say covers the variable, which their code changed to read.
    covered: tuple[str, ...] = ()
    # The IDs of the finding's evidence on a private callable's changed signature that every call
    # to it followed: each symbol calling it changed that call in this change, so no code makes
    # the call its former signature allowed, and the findings of its callers say what the new one
    # does. In the Action's field test, each "former contract" obligation of such a callable asked
    # that a call no code makes still work, or fail explicitly.
    followed: tuple[str, ...] = ()
    # When every variable the finding's top-level code writes is covered, and none is given a
    # value that lists cases, the symbols, as (path, symbol), whose code reads them, those of its
    # own module first: their findings say all the finding does, and it joins the first of them
    # (`service._join_covered_names_to_reader`).
    covering: tuple[tuple[str, str], ...] = ()
    # What a private callable the finding adds, returning nothing, leaves changed that outlives
    # the calls of the code calling it: its own instance, as `self._seen`, in a class there
    # before the change, or what that code hands it from its own instance, as a parameter
    # `cache` handed `self._dec`. What it leaves there is what a test of it asserts, which the
    # obligations of that code do not list (see `_leaves`).
    leaves: tuple[str, ...] = ()
    # For a symbol the finding removes, the findings whose changed call stopped calling it: what
    # the code does in its place is where a test of that code sees what the symbol did, which
    # the code's other findings, as a handler it gained, need not reach. And those of a symbol
    # removed with it that called it, whose own finding says what went out.
    stopping: tuple[str, ...] = ()


NO_CONTEXT = Context()


def is_private(symbol: str) -> bool:
    """Whether a qualified name has a part only its own module uses: `_x`, not `__init__`."""
    return any(
        part.startswith("_") and not (part.startswith("__") and part.endswith("__"))
        for part in symbol.split(".")
    )


def evidence_scenarios(
    behavior: BehaviorChange, changes: Mapping[str, Change], context: Context | None = None
) -> tuple[Scenario, ...]:
    """The scenarios a finding's evidence supports: none when no Python delta describes it, but
    for a function that changed only as the functions nested in it did, which has one naming them.

    One scenario says what to run, what changed, and what to assert. A changed default has a
    second, for the former value passed explicitly, and a changed boundary one for either side.
    """
    context = context or NO_CONTEXT
    relevance = CATEGORY_PROFILES[behavior.category].scenarios[0].relevance
    picked = _primary(behavior, changes, context.followed)
    if picked is None:
        return (_nested_scenario(behavior, context.nested, relevance),) if context.nested else ()
    evidence, change = picked
    scenarios = _with_inputs(
        _scenarios_of(_found(behavior, evidence, change, relevance, context)), change
    )
    beside = _beside_the_return(behavior, changes, evidence, change)
    if beside is None:
        return scenarios
    # What feeds the changed return names inputs its expression alone does not: a condition's
    # two outcomes. It was a finding and an obligation of its own until `SDW-RULE-OUTPUT-FLOW`
    # joined it to the return's.
    second = _found(behavior, *beside, max(0, relevance - SECOND_SCENARIO_RELEVANCE_DROP), context)
    return (*scenarios, *_scenarios_of(second)[:1])


def _input_phrases(inputs: Sequence[tuple[str, str, int]]) -> list[str]:
    """What a test passes to tell the change's code from a plausible slip, from what the code
    reads (see `Change.inputs`): the clock first, then the fields whose truth, being `None`, or
    type decides a test, then a key's parts."""
    phrases: list[str] = []
    clock = next((item for item in inputs if item[0] == "clock"), None)
    if clock is not None:
        phrases.append(
            f"a call during which the date changes between its {clock[2]} reads of "
            f"{quote(clock[1])}"
        )
    for kind, ending in (
        ("falsy", "is `0` or empty"),
        ("none", "is `None`"),
        ("type", "is missing or of another type"),
    ):
        fields = [text for item_kind, text, _ in inputs if item_kind == kind]
        if not fields:
            continue
        shown = [quote(text) for text in fields[:MAX_QUOTED_VALUES]]
        if more := len(fields) - len(shown):
            shown.append(f"{more} more")
        joined = _either(shown)
        if kind == "none" and all(".get(" in text for text in fields):
            # A field read with `get` is `None` when the record lacks it too.
            ending = "is missing or `None`"
        phrases.append(f"a case where {joined} {ending}")
    key = next((text for kind, text, _ in inputs if kind == "key"), None)
    if key is not None:
        parts = [quote(part) for part in key.split("\n")]
        phrases.append(
            f"two items that differ only in {parts[0]}, and two that differ only in {parts[1]}"
            if len(parts) == 2
            else f"two items that differ only in one of {_series(parts)}"
        )
    return phrases


# How many symbols may hand a callable its arguments: its class's heirs, the code that calls it, and
# the code that calls that. A helper that a whole project calls has more than a test could tell.
MAX_FORWARDING_SYMBOLS = 200
# The methods a call of their class runs with the arguments it is given.
_CALLED_BY_CLASS = frozenset({"__init__", "__new__"})


def _call_name(symbol: str) -> str:
    """The name a call gives a callable: a constructor's is its class's."""
    owner, _, name = symbol.rpartition(".")
    return owner.rpartition(".")[2] if owner and name in _CALLED_BY_CLASS else name


def _forwarding(
    node: tuple[str, str],
    graph: CallGraph,
    calling: dict[tuple[str, str], list[tuple[str, str]]],
) -> set[str]:
    """The names of what may hand a callable the arguments it is called with: the classes that
    inherit its constructor, and the code that calls it by its name, or calls that code. At most
    `MAX_FORWARDING_SYMBOLS` of them, each asked once of the graph, whose answers `calling` keeps.
    """
    # A constructor is called by the name of its class, or of one inheriting it.
    constructor = node[1].rpartition(".")[2] in _CALLED_BY_CLASS
    pending = sorted(graph.receivers(node))[:MAX_FORWARDING_SYMBOLS] if constructor else [node]
    seen = {node, *pending}
    while pending and len(seen) < MAX_FORWARDING_SYMBOLS:
        called = pending.pop()
        if called not in calling:
            calling[called] = sorted(graph.calling(called))[:MAX_FORWARDING_SYMBOLS]
        for path, symbol in calling[called]:
            if (path, symbol) in seen:
                continue
            seen.add((path, symbol))
            pending.append((path, symbol))
            if symbol.endswith(".__init__"):
                pending.append((path, symbol.rpartition(".")[0]))
    # What has the callable's own name is told from it by nothing a test says.
    return {_call_name(symbol) for _, symbol in seen} - {_call_name(node[1])}


def tested_parameters(
    behaviors: Sequence[BehaviorChange],
    changes: Mapping[str, Change],
    passed: PassedArguments,
    graph: CallGraph | None,
) -> dict[tuple[str, str], frozenset[str]]:
    """By symbol, the optional parameters a callable gained that a test passes already.

    A test passes one where it calls the callable by its name with it, by keyword or by position;
    where it gives that keyword to what may hand it on (see `_forwarding`); and where a test the
    change adds or edits gives it to what it is handed, a fixture or what it is parametrized with.
    No test calls a function nested in another by its name: what it calls by that name is another
    callable, such as the method a tool registered in a function forwards to.
    """
    found: dict[tuple[str, str], frozenset[str]] = {}
    calling: dict[tuple[str, str], list[tuple[str, str]]] = {}
    for behavior in behaviors:
        for item in behavior.evidence:
            change = changes.get(item.id)
            if change is None or not change.optional_added:
                continue
            node = (item.path, item.symbol or "<module>")
            names = _forwarding(node, graph, calling) if graph is not None else set()
            most = 0
            if "." not in node[1] or change.symbol_kind in METHOD_KINDS:
                names.add(own := _call_name(node[1]))
                most = passed.positional.get(own, 0)
            keywords = [passed.handed, *(passed.keywords.get(name, ()) for name in names)]
            positions = dict(zip(change.optional_added, change.optional_positions, strict=False))
            found[node] = frozenset(
                name
                for name in change.optional_added
                if any(name in given for given in keywords) or 0 <= positions.get(name, -1) < most
            )
    return found


def with_passed_parameters(
    behaviors: Sequence[BehaviorChange],
    changes: Mapping[str, Change],
    contexts: Mapping[str, Context],
    quoting: Mapping[str, tuple[Scenario, ...]],
    folded: Collection[str],
    tested: Mapping[tuple[str, str], Collection[str]],
) -> dict[str, tuple[Scenario, ...]]:
    """`quoting`, where the finding on a callable that gained optional parameters also asks for the
    call that passes them, for those that no other obligation of the callable names and no test
    passes already, as `tested` says by symbol (see `tested_parameters`).

    A condition or a call that reads the parameter has a finding of its own most times, whose
    obligation asks for both its outcomes. Where none has, the obligation of the call that omits it
    was all that was asked, and the code before the change passes that too.
    """
    result = dict(quoting)
    by_node: dict[tuple[str, str], list[BehaviorChange]] = defaultdict(list)
    for behavior in behaviors:
        by_node[_node(behavior)].append(behavior)
    for behavior in behaviors:
        context = contexts.get(behavior.id, NO_CONTEXT)
        picked = _primary(behavior, changes, context.followed)
        if picked is None or behavior.id in folded or not quoting[behavior.id]:
            continue
        evidence, change = picked
        if not change.optional_added or change.declared_only or change.described_only:
            continue
        path, symbol = _node(behavior)
        told = [
            text
            for node, others in by_node.items()
            if node[0] == path and (node[1] == symbol or node[1].startswith(f"{symbol}."))
            for other in others
            if other.id != behavior.id and other.id not in folded
            for scenario in quoting[other.id]
            for text in (scenario.title, scenario.given, scenario.when, scenario.then)
        ]
        passed = tested.get((path, symbol), ())
        names = [
            name
            for name in change.optional_added
            if name not in passed and not any(_names_it(text, name) for text in told)
        ]
        if not names:
            continue
        own = [
            changes[item.id]
            for other in by_node[(path, symbol)]
            for item in other.evidence
            if item.id in changes and (item.path, item.symbol or "<module>") == (path, symbol)
        ]
        relevance = CATEGORY_PROFILES[behavior.category].scenarios[0].relevance
        found = _found(behavior, evidence, change, relevance, context)
        result[behavior.id] = (*quoting[behavior.id], _passed_scenario(found, names, own))
    return result


# What leads the inputs a scenario's input names to tell the code from a plausible slip, which the
# obligations merge apart from (see `base_when`).
INCLUDING = ", including "


def base_when(when: str) -> str:
    """A scenario's input without the inputs `_including` named in it: two findings on one test
    whose evidence names different inputs still ask for one test."""
    return when.split(INCLUDING, 1)[0]


def with_inputs_of(when: str, folded: str) -> str:
    """`when`, naming the inputs that `folded`, the input of a finding that joins its obligation,
    named, where it names none and has room for them.

    claim-ledger's `_misplacement` came to call `e.record.get('turn_number')`, and the finding on
    that call asked for a record without one, the case the user judged worth a test. A finding that
    says little joins a stronger one's obligation, and the case went with its own.
    """
    _, including, inputs = folded.partition(INCLUDING)
    longer = f"{when}{including}{inputs}"
    if INCLUDING in when or len(longer) > MAX_OBLIGATION_TEXT_CHARS:
        return when
    return longer


def _including(when: str, phrases: Sequence[str]) -> str:
    """`when`, with as many of `phrases` as the obligation's text allows, from the first. A phrase
    may list values with commas, so two are joined with a semicolon."""
    for count in range(len(phrases), 0, -1):
        shown = list(phrases[:count])
        joined = shown[0] if count == 1 else f"{'; '.join(shown[:-1])}; and {shown[-1]}"
        longer = f"{when}{INCLUDING}{joined}"
        if len(longer) <= MAX_OBLIGATION_TEXT_CHARS:
            return longer
    return when


def _with_inputs(scenarios: tuple[Scenario, ...], change: Change) -> tuple[Scenario, ...]:
    """The scenarios, the first's input naming what tells the change's code from a plausible
    slip, where its symbol's changed code reads something that calls for it.

    In the Action's field test, the change's own tests covered what each obligation asked, and
    what they missed was such an input: a turn of 0 seconds, a commit with no `turn_number`, two
    sessions with one turn number, and a meal registered as midnight passed. Of a changed
    symbol's findings, each names what its own evidence quotes: a raise the change moved says
    nothing of the clock a changed comparison reads. An added symbol's names them all.
    """
    inputs = change.inputs
    if change.kind != "symbol_added":
        quoted = " ".join((*change.added, *change.removed))
        inputs = tuple(
            item for item in inputs if any(part in quoted for part in item[1].split("\n"))
        )
    phrases = _input_phrases(inputs)
    if not scenarios or not phrases:
        return scenarios
    first = scenarios[0]
    return (replace(first, when=_including(first.when, phrases)), *scenarios[1:])


def _gained_phrases(change: Change) -> list[str]:
    """Each value a module's listing variable gained, or holds when it is new: the cases its
    readers handle, which a test passes one by one (see `extract.listed_items`)."""
    names = set(change.assigned_names)
    phrases = []
    for name, items, total, existed in change.gained_items:
        if name not in names:
            continue
        # A secret is counted, and not named: its text tells it from no other.
        shown = [quote(item) for item in items if item.strip("b'") != REDACTED]
        if shown and (more := total - len(shown)):
            shown.append(f"{more} more")
        phrase = f"each value {quote(name)} {'gained' if existed else 'holds'}"
        phrases.append(f"{phrase}, {_series(shown)}" if shown else phrase)
    return phrases


def _found(
    behavior: BehaviorChange,
    evidence: Evidence,
    change: Change,
    relevance: int,
    context: Context,
) -> _Finding:
    subject = _subject(evidence)
    return _Finding(
        category=behavior.category,
        evidence=evidence,
        change=change,
        subject=subject,
        changed=_what_changed(subject, evidence, change) if change.kind in _VERBS else "",
        relevance=relevance,
        readers=context.readers,
        callers=context.callers,
        read_by=context.read_by,
        covered=context.covered,
        leaves=context.leaves,
    )


def _beside_the_return(
    behavior: BehaviorChange, changes: Mapping[str, Change], evidence: Evidence, change: Change
) -> tuple[Evidence, Change] | None:
    """In an output contract's finding written from its changed return, the change on the same
    symbol that feeds the value, in the order of `_GENERAL`, if there is one."""
    if behavior.category is not BehaviorCategory.OUTPUT_CONTRACT or change.kind != "return_change":
        return None
    own = (evidence.path, evidence.symbol)
    feeding = [
        (item, changes[item.id])
        for item in behavior.evidence
        if item.id in changes
        and (item.path, item.symbol) == own
        and changes[item.id].kind not in {"return_change", "signature_change"}
    ]
    if not feeding:
        return None
    return min(feeding, key=lambda pair: _GENERAL.index(pair[1].kind))


# The kinds of evidence whose scenario asks for the path a test takes through the code.
_PATH_KINDS = frozenset({"condition_change", "comparison_change", "exception_handler_change"})


def without_empty_returns(
    behaviors: Sequence[BehaviorChange],
    changes: Mapping[str, Change],
    contexts: Mapping[str, Context],
    quoting: Mapping[str, tuple[Scenario, ...]],
) -> tuple[dict[str, tuple[Scenario, ...]], dict[str, str]]:
    """`quoting` without the scenarios on an empty return (see `Change.nothing`) where another
    scenario of the callable asks for a path through its code, and the findings that leaves with
    none, each with the finding that other scenario is of.

    A callable that only returns `None` gains an early `return`. A test asserting the `None` passes
    before the change too: what the change does is what the `return` skips, and the scenario on the
    condition that guards it asks for both its outcomes. The user judged none of 8 such obligations
    useful. Where nothing asks for a path, the scenario stays, so that no finding goes without one.
    """
    asking: dict[tuple[str, str], str] = {}
    empty: list[tuple[str, tuple[str, str], str | None]] = []
    for behavior in behaviors:
        picked = _primary(behavior, changes, contexts.get(behavior.id, NO_CONTEXT).followed)
        if (
            picked is None
            or not quoting[behavior.id]
            or behavior.presentation is Presentation.REVIEW_QUESTION
        ):
            continue
        evidence, change = picked
        # The callable the scenario is about, which need not be that of the finding's first
        # evidence.
        node = (evidence.path, evidence.symbol or "<module>")
        if change.kind in _PATH_KINDS:
            asking.setdefault(node, behavior.id)
        elif change.nothing:
            beside = _beside_the_return(behavior, changes, evidence, change)
            empty.append((behavior.id, node, beside[1].kind if beside is not None else None))
    result = dict(quoting)
    joined: dict[str, str] = {}
    for behavior_id, node, beside_kind in empty:
        if beside_kind is None:
            if node in asking:
                joined[behavior_id] = asking[node]
        elif beside_kind in _PATH_KINDS or node in asking:
            # Its last scenario is that of the change beside the return.
            result[behavior_id] = quoting[behavior_id][-1:]
    return result, joined


def _nested_scenario(behavior: BehaviorChange, nested: Sequence[str], relevance: int) -> Scenario:
    """A function that changed only as the functions nested in it did, which a test reaches only
    through it: their findings say what changed, and its scenario where a test reaches it.

    Its own code reads the same, so its evidence has nothing to quote, and its category's general
    scenarios named neither it nor them. The title names the function alone, as the nested
    functions' names could take it past its bound.
    """
    subject = _subject(behavior.evidence[0])
    names = quotes(nested, len(nested))
    noun = "function" if len(nested) == 1 else "functions"
    return fitted_scenario(
        ObligationType.REGRESSION,
        f"Assert the outcome of {subject} that depends on its changed nested {noun}",
        f"{subject} changed only as its nested {noun} {names} did",
        f"{subject} runs with input that reaches {names}",
        f"What changed in {names} is asserted in what {subject} returns, raises, or leaves",
        relevance,
    )


def primary_kind(
    behavior: BehaviorChange, changes: Mapping[str, Change], context: Context | None = None
) -> str | None:
    """The kind of the delta a finding's scenario is written from, or None for none."""
    picked = _primary(behavior, changes, (context or NO_CONTEXT).followed)
    return picked[1].kind if picked is not None else None


WEAK_CALL_CATEGORIES = frozenset(
    {BehaviorCategory.DEPENDENCY_INTERACTION, BehaviorCategory.UNKNOWN}
)
LIFECYCLE_KINDS = frozenset({"symbol_added", "symbol_removed"})


def weakly_anchored(
    behavior: BehaviorChange, changes: Mapping[str, Change], context: Context | None = None
) -> bool:
    """Whether the finding's scenario names nothing a test could check beyond its symbol's result.

    A call that only computes a value, an assignment in a function, and a module-level one whose
    readers are unknown say where to look but not what to assert: the second blind review judged
    all six of the last two kinds noise. So, in the third, did a private symbol added or removed:
    only its own module uses it, and what to assert is what its callers do. A private callable
    added with something to return or raise is the exception: its own obligation lists that (see
    `outcomes_of`), which nothing its callers' say does. And a function that
    changed only as the functions nested in it did says where a test reaches them, while their
    findings say what changed. Another finding's scenario, on the same symbol or a related one,
    speaks better, and `generate_obligations` links the finding to it instead. So does one written
    from nothing but a private callable's changed signature that every call followed: the former
    call it would test is one no code makes (see `Context.followed`).
    """
    context = context or NO_CONTEXT
    picked = _primary(behavior, changes, context.followed)
    if picked is None:
        return bool(context.nested)
    evidence, change = picked
    if evidence.id in context.followed:
        return True
    if change.kind == "call_change":
        if change.file_steps and behavior.category in STEP_CATEGORIES:
            # Its file steps say what to make fail, which no other finding's scenario does.
            return False
        calls = (*change.added, *change.removed)
        return behavior.category in WEAK_CALL_CATEGORIES and not any(
            leaves_the_process(call) for call in calls
        )
    if change.kind == "assignment_change":
        module = (evidence.symbol or "<module>") == "<module>"
        if behavior.category is BehaviorCategory.STATE_TRANSITION:
            return False
        if not (module and change.assigned_names):
            return True
        # Each name on its own: a redescribed schema or a changed `__all__` says what to assert,
        # and a name the module adds says nothing its readers' findings do not.
        described, exported, rest = module_parts(change, context.covered)
        read, _ = _read_apart(rest, context.read_by, context.readers)
        if described or exported or read:
            return False
        # Nothing on its own says what to assert, so the one scenario for all its names stands,
        # and says enough when some code reads them.
        return not context.readers
    # A private callable added with something to assert keeps its own obligation, which lists
    # it: the code calling it says nothing of what it returns, as the field test's `_blend` did,
    # of what it prints, as `_set_against` did, joined to the obligation of `earlier`, or of what
    # it leaves changed beyond the call (see `Context.leaves`).
    return (
        change.kind in LIFECYCLE_KINDS
        and is_private(evidence.symbol or "")
        and not outcomes_of(change)
        and not change.printed
        and not context.leaves
    )


def _node(behavior: BehaviorChange) -> tuple[str, str]:
    first = behavior.evidence[0]
    return first.path, first.symbol or "<module>"


def _calls_ended(change: Change, *, removed: bool) -> tuple[str, ...]:
    """The calls a change ended: a changed call's removed ones, and, with `removed`, all those of
    a symbol it removed."""
    if change.kind == "call_change":
        return change.removed
    return change.called_before if removed else ()


def _callee(call: str) -> str:
    """A call's last name, as `extract` records it: `close` for `self.handler.close()`."""
    return call.split("(", 1)[0].rpartition(".")[2]


def _readers_of(
    behavior: BehaviorChange, changes: Mapping[str, Change], graph: CallGraph
) -> tuple[str, ...]:
    """The symbols whose code reads a module-level variable the finding's assignments write.

    The call graph knows them, in the variable's module and in the modules importing it that it
    indexes. Naming them tells a test what to call: top-level code runs as its module is
    imported, which tests nothing.
    """
    variables: set[tuple[str, str]] = set()
    for item in behavior.evidence:
        change = changes.get(item.id)
        if change is not None and change.kind == "assignment_change":
            if (item.symbol or "<module>") == "<module>":
                variables.update((item.path, name) for name in change.assigned_names)
    nodes = {node for variable in variables for node in graph.readers(*variable)}
    here = {path for path, _ in variables}
    ordered = sorted(nodes, key=lambda node: (node[0] not in here, node[0], node[1]))
    return tuple(dict.fromkeys(qualified for _, qualified in ordered))


def _module_assignment(
    behavior: BehaviorChange, changes: Mapping[str, Change]
) -> tuple[Evidence, Change] | None:
    """The finding's first changed assignment of a module's top-level code, if it has one."""
    for item in behavior.evidence:
        change = changes.get(item.id)
        if change is not None and change.kind == "assignment_change":
            if (item.symbol or "<module>") == "<module>" and change.assigned_names:
                return item, change
    return None


def _read_by(
    evidence: Evidence, change: Change, graph: CallGraph
) -> dict[str, list[tuple[str, str]]]:
    """Each variable a module's changed assignment writes, with the symbols whose code reads it,
    as (path, qualified name): those of its own module first, as `_readers_of` orders them."""
    return {
        name: sorted(
            graph.readers(evidence.path, name),
            key=lambda node: (node[0] != evidence.path, node[0], node[1]),
        )
        for name in change.assigned_names
    }


def module_parts(
    change: Change, covered: Sequence[str]
) -> tuple[tuple[str, ...], bool, tuple[str, ...]]:
    """A module's changed top-level names, each judged on its own: those whose values only their
    schemas' descriptions changed, whether `__all__` changed what it lists, and the rest, but for
    those added that the findings of their readers cover.

    One scenario for them all named every reader of any of them as reading all of them, and its
    redescribed schema, which an agent reads, beside a new constant, which a handler returns.
    """
    names = change.assigned_names
    described = tuple(name for name in names if name in change.described_names)
    exported = "__all__" in names and bool(change.exports_added or change.exports_removed)
    rest = tuple(
        name
        for name in names
        if name not in described and not (exported and name == "__all__") and name not in covered
    )
    return described, exported, rest


def _followed(
    behavior: BehaviorChange,
    changes: Mapping[str, Change],
    graph: CallGraph | None,
    called_anew: Mapping[tuple[str, str], set[str]],
    added: Collection[tuple[str, str]] = (),
) -> tuple[tuple[str, ...], list[tuple[str, str]]]:
    """The IDs of the finding's evidence on a private callable's changed signature that every
    call to it followed, and the symbols calling it (see `Context.followed`).

    The call graph names each symbol whose own code calls the callable by its name, and each must
    have a finding whose changed calls include a new call to it, or be one the change adds, all of
    whose calls are new: claim-ledger's `_blocks` and `_footer` were called only from the `_render`
    the change added. A caller left as it was still makes the call the former signature allowed,
    which is what the obligation asks about. Without a graph, or with one its bounds cut short, no
    caller can be ruled out.
    """
    if graph is None or graph.incomplete:
        return (), []
    followed: list[str] = []
    callers: list[tuple[str, str]] = []
    for item in behavior.evidence:
        change = changes.get(item.id)
        symbol = item.symbol or "<module>"
        if (
            change is None
            or change.kind != "signature_change"
            or change.defaults
            or change.annotations_only
            or symbol.startswith("<")
            or not is_private(symbol)
        ):
            continue
        owner, _, name = symbol.rpartition(".")
        # A constructor is called by its class's name.
        name = owner.rpartition(".")[2] if name == "__init__" and owner else name
        calling = sorted(graph.calling((item.path, symbol)))
        if calling and all(node in added or name in called_anew.get(node, ()) for node in calling):
            followed.append(item.id)
            callers.extend(calling)
    # The questions just asked may have been the ones that spent its budget.
    return ((), []) if graph.incomplete else (tuple(followed), callers)


def contexts_of(
    behaviors: Sequence[BehaviorChange], changes: Mapping[str, Change], graph: CallGraph | None
) -> dict[str, Context]:
    """By finding ID, what the call graph and the other findings say around each finding."""
    nodes = {behavior.id: _node(behavior) for behavior in behaviors}
    # By symbol, what the calls its changed code makes anew call: a call whose arguments changed
    # is one of them. A changed raise holds those of the changed calls it stands for.
    called_anew: dict[tuple[str, str], set[str]] = defaultdict(set)
    for behavior in behaviors:
        for item in behavior.evidence:
            change = changes.get(item.id)
            if change is not None and change.kind in ("call_change", "raise_change"):
                called_anew[(item.path, item.symbol or "<module>")].update(
                    _callee(call) for call in change.called_anew
                )
    # The symbols the change adds: a method of one of these classes changes no state the code
    # before it had, and relates to the class's other symbols.
    added = {
        (item.path, item.symbol or "<module>")
        for behavior in behaviors
        for item in behavior.evidence
        if (change := changes.get(item.id)) is not None and change.kind == "symbol_added"
    }
    found: dict[str, Context] = {}
    for behavior in behaviors:
        path, symbol = nodes[behavior.id]
        followed, following = _followed(behavior, changes, graph, called_anew, added)
        kind = primary_kind(behavior, changes, Context(followed=followed))
        readers = _readers_of(behavior, changes, graph) if graph is not None else ()
        callers: tuple[str, ...] = ()
        # The code calling a private callable whose changed signature every call followed.
        related: list[tuple[str, str]] = list(following)
        if kind == "symbol_added" and graph is not None:
            users = sorted(graph.users((path, symbol)), key=lambda node: (node[0] != path, node))
            # The code an obligation says calls it calls it by its name: `users` reaches it from
            # any name that reads alike, and from code that only hands it on, which serves the
            # candidate tests but no such claim.
            calling = graph.calling((path, symbol))
            callers = tuple(dict.fromkeys(node[1] for node in users if node in calling))
            # And the code whose finding speaks for it names it, calling it or handing it on: a
            # dataclass's field `extractor` that reads like a class `_Extractor` says nothing of
            # what `_Extractor` does.
            naming = graph.naming((path, symbol))
            related.extend(node for node in users if node in naming)
        stopping: list[str] = []
        if kind == "symbol_removed":
            owner, _, name = symbol.rpartition(".")
            # A removed constructor was called by its class's name.
            name = owner.rpartition(".")[2] if name == "__init__" and owner else name
            # A symbol removed with it that called it: claim-ledger's `_collapses` and `_counts`
            # went out with `_render`, the only code that called them. Only where a whole graph
            # shows that no code left names it, which would still depend on it.
            gone = graph is not None and not graph.incomplete and not graph.mentions(path, name)
            for other in behaviors:
                if other is behavior or nodes[other.id][0] != path:
                    continue
                if any(
                    _callee(call) == name
                    for item in other.evidence
                    if (change := changes.get(item.id)) is not None
                    for call in _calls_ended(change, removed=gone)
                ):
                    # The code that stopped calling it, and the finding of the call that did.
                    related.append(nodes[other.id])
                    stopping.append(other.id)
        if kind in LIFECYCLE_KINDS and is_private(symbol):
            owner = symbol.rpartition(".")[0]
            # Its class's own finding, as the `pass` a first method replaces, and the class's other
            # symbols where they are new with it, sharing the state it holds, or went out with it.
            # A method added to a class there before shares nothing with the class's other members
            # but the class: burgess's `KGEngine` gained `_take_passage` and `_annotate_passages`,
            # called from different tools, and the first joined the second's obligation.
            members = kind == "symbol_removed" or (path, owner) in added
            if owner:
                related.extend(
                    sorted(
                        node
                        for node in set(nodes.values())
                        if node[0] == path
                        and node != (path, symbol)
                        and (node[1] == owner or (members and node[1].startswith(f"{owner}.")))
                    )
                )
        nested = _nested_in(behavior, kind, behaviors, nodes)
        read_by: tuple[tuple[str, tuple[str, ...]], ...] = ()
        covered: tuple[str, ...] = ()
        covering: tuple[tuple[str, str], ...] = ()
        assignment = _module_assignment(behavior, changes)
        if assignment is not None and graph is not None:
            evidence, change = assignment
            by_name = _read_by(evidence, change, graph)
            read_by = tuple(
                (name, tuple(dict.fromkeys(qualified for _, qualified in readers_of_name)))
                for name, readers_of_name in by_name.items()
            )
            # A variable the module adds is read only by code that changed to read it. Where each
            # such reader has a finding of its own, that finding says what it does with it.
            others = {node for other, node in nodes.items() if other != behavior.id}
            covered = tuple(
                name
                for name in change.added_names
                if by_name.get(name) and all(node in others for node in by_name[name])
            )
            if covered and set(covered) == set(change.assigned_names) and not change.listed_names:
                # Nothing it writes says more than its readers' findings do. A value that lists
                # cases does: each is one its readers handle, which their findings do not list.
                covering = tuple(
                    dict.fromkeys(node for name in change.assigned_names for node in by_name[name])
                )
        leaves = (
            _leaves(behavior, changes, graph, added)
            if kind == "symbol_added" and is_private(symbol)
            else ()
        )
        if readers or callers or related or nested or read_by or followed or leaves:
            found[behavior.id] = Context(
                readers,
                callers,
                tuple(dict.fromkeys(related)),
                nested,
                read_by,
                covered,
                followed,
                covering,
                leaves,
                tuple(stopping),
            )
    return found


# What making an instance runs: its own state is the instance's to begin with.
CONSTRUCTORS = frozenset({"__init__", "__new__", "__post_init__"})


def _leaves(
    behavior: BehaviorChange,
    changes: Mapping[str, Change],
    graph: CallGraph | None,
    added: Collection[tuple[str, str]],
) -> tuple[str, ...]:
    """What a private callable the finding adds leaves changed that outlives its callers' calls
    (see `Context.leaves`).

    A method of a class there before the change that changes its own instance leaves what the
    class's existing code may read. One of a class the change adds shares the state of the
    class, which a test of the class reaches: burgess's `_Extractor` parses HTML with methods
    that each change the parser, and their one obligation runs the parser. A parameter changed
    in place counts only where code calling the callable hands it that code's own instance or
    what that holds: a local list a caller fills through it is what that caller returns, which
    its own obligation asserts.
    """
    picked = next(
        (
            (item, change)
            for item in behavior.evidence
            if (change := changes.get(item.id)) is not None and change.kind == "symbol_added"
        ),
        None,
    )
    if picked is None or not picked[1].left:
        return ()
    evidence, change = picked
    path, symbol = evidence.path, evidence.symbol or ""
    owner, _, name = symbol.rpartition(".")
    if name in CONSTRUCTORS:
        return ()
    handed = dict(change.left_parameters)
    found: list[str] = []
    for _, what, _, _ in change.left:
        if what in handed:
            if graph is None or what in found:
                continue
            position = handed[what]
            slots = frozenset({what, str(position)} if position >= 0 else {what})
            if graph.handing_state((path, symbol), slots):
                found.append(what)
        elif change.symbol_kind in METHOD_KINDS and owner and (path, owner) not in added:
            found.append(what)
    return tuple(dict.fromkeys(found))


def _nested_in(
    behavior: BehaviorChange,
    kind: str | None,
    behaviors: Sequence[BehaviorChange],
    nodes: Mapping[str, tuple[str, str]],
) -> tuple[str, ...]:
    """The nested functions whose findings in its category a function's finding took, as
    `SDW-RULE-NESTED` makes one: a category over the unknown change "body changed" alone, with no
    line of the function's own code to quote."""
    if kind is not None or behavior.category in NAMING_NOTHING:
        return ()
    if any(item.kind != "unknown_structure" for item in behavior.evidence):
        return ()
    path, symbol = nodes[behavior.id]
    return tuple(
        sorted(
            {
                nodes[other.id][1]
                for other in behaviors
                if other.category is behavior.category
                and nodes[other.id][0] == path
                and nodes[other.id][1].startswith(f"{symbol}.")
            }
        )
    )
