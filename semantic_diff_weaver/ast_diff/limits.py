"""Immutable AST analysis budgets and matching thresholds."""

from __future__ import annotations

import time
from dataclasses import dataclass

# The largest module read. Real code takes about 12 microseconds a node and revision, so one of
# this size takes an eighth of `AST_ANALYSIS_TIMEOUT_SECONDS`, and a machine six times slower
# still reads it in time. This bounds the memory a module takes and how long one step over it can
# run, which no deadline interrupts; the deadline bounds the rest (see `check_deadline`).
MAX_AST_NODES_PER_FILE = 100_000
MAX_AST_DEPTH = 200
MAX_SYMBOLS_PER_FILE = 2_000
# How long a dotted name an import holds may be in any file, and one it loads, package included, in
# a module the call graph reads. Python's own parser keeps each prefix of such a name, in memory
# that grows with its square: one of 40,000 parts, 80 KB, took 1.7 gigabytes. The graph spells it
# whole for each attribute chain read through it: one of 100,000 characters under nine thousand
# chains, a file of 180 KB, took 1.8. In 59,637 real files, the longest held has 155 and the
# longest loaded 214.
MAX_IMPORTED_NAME_CHARS = 500
MAX_AST_SOURCE_BYTES_PER_VERSION = 1_000_000
MAX_AST_SOURCE_BYTES_TOTAL = 16 * 1024 * 1024
MAX_EXTRACTED_SYMBOLS_TOTAL = 4_000
# How long the changed files may take to read and compare, in seconds of processor time (see
# `Deadline`). The same module takes four times as many on a busy machine as on a quiet one.
AST_ANALYSIS_TIMEOUT_SECONDS = 20.0
# How much of that time reading the changed files may take, before what was read is compared in the
# rest, counted from where reading ended. Over 111 commits of seven projects, reading took from 91
# to 99 percent of the time both took.
AST_READING_SHARE = 0.85
# How many times its processor time a stage may take by the clock. With three busy programs to a
# processor, stages took twice as long by the clock as they ran, and the longest three times.
CLOCK_PER_PROCESSOR_TIME = 3
MAX_SIMILARITY_CANDIDATES = 64
MAX_EXACT_GROUP_COMPARISONS = 4_096
# How many pairs of a changed return and a changed comparison are read to tell whether each return
# only shows a comparison that changed (see `compare._maybe_drop_return_when_comparison_explained`).
MAX_EXPLAINED_PAIRS = 65_536
SIMILARITY_ACCEPT_THRESHOLD = 0.82
SIMILARITY_TIE_MARGIN = 0.03

FEATURE_DELTA_KINDS: tuple[tuple[str, str], ...] = (
    ("comparisons", "comparison_change"),
    ("conditions", "condition_change"),
    ("raises", "raise_change"),
    ("handlers", "exception_handler_change"),
    ("returns", "return_change"),
    ("assignments", "assignment_change"),
    ("loops", "loop_change"),
    ("contexts", "context_manager_change"),
)

FEATURE_NAMES: tuple[str, ...] = (
    *(name for name, _ in FEATURE_DELTA_KINDS),
    "calls",
)

# The features whose deltas the category rules search for keywords, and so the only ones that
# record a probe (see `extract.category_probe`). The other kinds are classified by structure alone.
# An assignment's probe covers its targets only, not the value it assigns, and a loop's what it
# iterates over or stops on. The rules read the probes of the values a delta changed, not of
# every value it shows: an unchanged `row['valid']` made a `recorder is not None` added beside it
# a validation guard, an unchanged `write_text()` a side effect of whatever call changed beside
# it, and an unchanged `order.status = ...` a state transition of a changed `count = ...`.
PROBED_FEATURES: tuple[str, ...] = ("comparisons", "conditions", "calls", "assignments", "loops")
MAX_PROBE_CHARS_PER_FEATURE = 500
# A safety bound only: a side's probe already covers no more values than its display text.
MAX_PROBE_CHARS_PER_SIDE = 3_000
# A delta's `old` and `new` display texts are each cut to this length.
MAX_DELTA_TEXT_CHARS = 1_500
# How much of an assignment's value its feature shows. A value cut there ends with a digest of the
# whole of it, so that two values differing past the cut still differ (see `extract.unparse_whole`).
MAX_ASSIGNED_VALUE_CHARS = 250
# How much of each argument of a call its feature shows, and how much of the whole call. A call
# cut at either ends with a digest of all of it, so that two calls differing past a cut still
# differ (see `extract.call_text`).
MAX_CALL_ARGUMENT_CHARS = 100
MAX_CALL_CHARS = 1_000
# How many of the values a delta changed it records on each side, beside how many there were, and
# how much of each. Its test obligations quote them (see `evidence_scenarios`).
MAX_CHANGED_VALUES = 4
MAX_CHANGED_VALUE_CHARS = 200
# How much of what a changed call shares with the one it replaced each recorded value keeps before
# where the two first differ, when either is too long to record whole: as much as a quote keeps
# around a difference (see `evidence_scenarios.SHARED_CONTEXT_CHARS`).
MAX_CHANGED_CALL_CONTEXT_CHARS = 30
# How many exits of a callable's own code, each a `return` or a `raise`, its snapshot records,
# beside how many it has, and how much of each value and branch test. An added callable's test
# obligation lists them (see `extract.function_exits`). An exit on a path through more conditions
# than `MAX_EXIT_CONDITIONS` records how many there are instead.
MAX_FUNCTION_EXITS = 12
MAX_EXIT_CHARS = 200
MAX_EXIT_CONDITIONS = 4
# How many of the calls a callable's own code makes to print its snapshot records, each with what
# it prints, at most `MAX_EXIT_CHARS` of it, and its path, beside how many there are (see
# `extract.callable_exits`).
MAX_FUNCTION_PRINTS = 12
# How many of the statements a callable's own code changes its instance or a parameter's object in
# place with its snapshot records, each with what it changes, at most `MAX_EXIT_CHARS` of it, and
# its path, beside how many there are (see `extract.callable_exits`).
MAX_LEFT_CHANGES = 6
# How many of the reads of a callable's own code that call for a discriminating input its
# snapshot records, and how many items of a value that lists cases an assignment's record keeps,
# each at most `MAX_EXIT_CHARS` (see `extract.input_hints` and `extract.listed_items`).
MAX_INPUT_HINTS = 12
MAX_LISTED_ITEMS = 64
# How many classes of its own file a class's bases are followed through to find an exception
# among them (see `extract.extract_symbols`).
MAX_EXCEPTION_BASE_DEPTH = 8
# How many of the local variables an exit's value reads a callable's snapshot defines, and how
# many assignments of each and later changes to what each names, beside how many there are.
MAX_DEFINED_LOCALS = 4
MAX_LOCAL_ASSIGNMENTS = 3
MAX_LOCAL_CHANGES = 2
# How many of the `description` texts of the schemas an assigned value holds its snapshot records,
# and how much of each. An obligation quotes a changed one around where it changed (see
# `extract.described_value`).
MAX_ASSIGNED_DESCRIPTIONS = 16
MAX_DESCRIPTION_CHARS = 2_000
# How many keys of an assigned dict literal its snapshot records, each the path down to it through
# the dicts it holds, at most `MAX_DICT_KEY_DEPTH` dicts deep, and how much of each key a path
# shows (see `extract.dict_keys`). A dict with more keys, or one that unpacks another into it,
# records none.
MAX_DICT_KEYS = 64
MAX_DICT_KEY_DEPTH = 4
MAX_DICT_KEY_CHARS = 120
# How many names a module's `__all__` lists its snapshot records.
MAX_EXPORTED_NAMES = 500
# How many handlers that undo something and then raise a callable's snapshot records, and how many
# of the guarded calls and of the undoing calls of each. A changed handler's test obligation names
# them (see `extract.handled_failures`).
MAX_HANDLED_FAILURES = 4
MAX_HANDLER_CALLS = 3
# How many file operations a callable's snapshot records of its own code, and how many it records
# in order through the functions of the analyzed files it calls, and how many calls deep it follows
# them (see `analyze.attach_reached_steps`).
MAX_FILE_STEPS = 16
MAX_REACHED_STEPS = 32
REACHED_STEPS_DEPTH = 2
# How many routes the table of callables a returned value calls through may hold for its snapshot
# to record it, and how much of each key and callable, of what picks the route, and of the
# arguments the chosen callable is called with it shows. A part cut there ends with a digest of all
# of it, so two that differ past the cut still differ (see `extract.dispatch_table`).
MAX_DISPATCH_ROUTES = 64
MAX_ROUTE_CHARS = 120
# How much of an added or removed class or module its display text names.
MAX_DISPLAY_CLASS_FIELDS = 20
MAX_DISPLAY_MODULE_STATEMENTS = 5


class AstResourceLimit(ValueError):
    """Raised when untrusted source exceeds an immutable structural safety budget."""


class Deadline:
    """The end of a stage's time: `seconds` of processor time, or by the clock
    `CLOCK_PER_PROCESSOR_TIME` times as many.

    Processor time is what reading a repository costs. The clock also counts the time the machine
    gives to other programs, so by it alone what an analysis read depended on what else was
    running. The clock still bounds a stage that waits more than it works, as when memory is short.

    It counts the thread it is made on, since a host runs others of its own, so only that thread
    can ask it.
    """

    __slots__ = ("_clock", "_processor", "_soonest")

    def __init__(self, seconds: float) -> None:
        now = time.monotonic()
        self._processor = time.thread_time() + seconds
        self._clock = now + seconds * CLOCK_PER_PROCESSOR_TIME
        # Before this the clock has not counted the processor time that is left, and no thread
        # uses more than it counts.
        self._soonest = now + seconds

    def leave(self, seconds: float) -> None:
        """Put the end off until `seconds` from now, where it comes sooner."""
        later = Deadline(seconds)
        self._processor = max(self._processor, later._processor)
        self._clock = max(self._clock, later._clock)

    def reached(self) -> bool:
        """Whether the time is spent, inclusively of its last instant.

        The comparisons must not be strict. Either clock is only as fine as the platform's,
        roughly 15.6ms on Windows, so two reads inside one tick return the same value, and a
        strict ``>`` would let time already spent read as left. No seconds at all is exactly the
        case a caller uses to mean "do no further work".
        """
        now = time.monotonic()
        # Asked at every node read, and reading the thread's processor time takes ten times as
        # long as reading the clock: it is read only when the clock says it may be spent.
        if now < self._soonest:
            return False
        left = self._processor - time.thread_time()
        self._soonest = min(now + left, self._clock)
        return left <= 0 or now >= self._clock


def check_deadline(deadline: Deadline | None) -> None:
    """Stop reading a file once the analysis's time is spent; no deadline never is.

    Checked between two symbols and at every node a symbol's features are gathered from, not only
    between two files: a module within every size budget, its calls nested a hundred deep, took
    most of a minute, as each call is written out whole again for the one around it.
    """
    if deadline is not None and deadline.reached():
        raise AstResourceLimit("AST analysis deadline exceeded")


@dataclass(frozen=True)
class AstBudget:
    """The safety budgets one AST analysis run is allowed to spend.

    Passed explicitly down the extraction call chain instead of being read from ambient module
    state, so a caller can bound a run without mutating process-wide globals. ``default`` reads
    the module constants at call time, which keeps them the single place to change a limit.
    """

    max_nodes_per_file: int
    max_depth: int
    max_symbols_per_file: int
    max_source_bytes_per_version: int
    max_source_bytes_total: int
    max_extracted_symbols_total: int
    analysis_timeout_seconds: float

    @classmethod
    def default(cls) -> AstBudget:
        return cls(
            max_nodes_per_file=MAX_AST_NODES_PER_FILE,
            max_depth=MAX_AST_DEPTH,
            max_symbols_per_file=MAX_SYMBOLS_PER_FILE,
            max_source_bytes_per_version=MAX_AST_SOURCE_BYTES_PER_VERSION,
            max_source_bytes_total=MAX_AST_SOURCE_BYTES_TOTAL,
            max_extracted_symbols_total=MAX_EXTRACTED_SYMBOLS_TOTAL,
            analysis_timeout_seconds=AST_ANALYSIS_TIMEOUT_SECONDS,
        )
