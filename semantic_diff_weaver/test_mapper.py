"""Static discovery and ranking of unverified candidate existing tests."""

from __future__ import annotations

import ast
import hashlib
import math
import re
import time
from collections import ChainMap, Counter, defaultdict, deque
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, field, replace
from functools import cache, lru_cache
from itertools import pairwise
from pathlib import PurePosixPath
from typing import ClassVar, NamedTuple, TypeGuard, TypeVar
from urllib.parse import urlsplit

from .ast_diff import AstResourceLimit
from .ast_diff.extract import parse_python
from .call_graph import CallGraph, Node, bare_name, is_product_module
from .errors import WeaverError
from .git_diff import ChangedFile, ChangeHistory, GitRepository, GitTreeEntry
from .models import WHOLE_TEST_FILE, BehaviorCategory, CandidateTest, WeaverConfig
from .path_policy import (
    exclusion_reason,
    glob_matches,
    has_test_module_name,
    is_test_support_path,
    redact_text,
)
from .semantic_candidates import SemanticCandidate
from .source_layout import (
    SOURCE_ROOTS,
    TEST_DIRECTORIES,
    SourceLayout,
    importable_name,
    package_of,
)
from .taxonomy import CATEGORY_PROFILES
from .textutil import shown_name

TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
CAMEL_BOUNDARY_RE = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")
WORD_SPLIT_RE = re.compile(r"[^a-z0-9]+")
# Words that say nothing about what a test or a changed symbol is about.
SUBJECT_STOP_WORDS = frozenset(
    {
        "all",
        "and",
        "any",
        "are",
        "can",
        "does",
        "each",
        "every",
        "for",
        "from",
        "has",
        "have",
        "into",
        "its",
        "never",
        "not",
        "one",
        "only",
        "test",
        "tests",
        "than",
        "that",
        "the",
        "then",
        "this",
        "two",
        "was",
        "when",
        "with",
    }
)
MODULE_NAME_RE = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*")
# `-m pkg` inside one string: a shell command line, or what `shlex.split` is given.
RUN_FLAG_RE = re.compile(r"(?<!\S)-m\s+([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)")
# How deeply a module name built from literals is followed: `"pkg." + name`, an f-string.
MAX_NAME_EXPRESSION_DEPTH = 16
# How long a name joined from parts may be: a module's that a string or an assignment makes, an
# attribute chain, a test's with those of the classes around it. Joined to one another, names grow
# without end: forty lines of `b = a + a` made one of a terabyte. Of 61,000 files of 17 large
# projects, the longest has 212 characters.
MAX_NAME_CHARS = 1_000
# How many parts an attribute chain may have. Those files have chains of up to 12.
MAX_CHAIN_PARTS = 64
MAX_TEST_INDEX_FILES = 500
# The routes a test requests: string literals that are a path or a URL. Bounded per test.
MAX_ROUTES_PER_TEST = 20
MAX_ROUTE_CHARS = 200
# A test follows at most this many of its file's helpers, and as many of its class's methods,
# nearest first. A suite's tests use a few; a file chaining thousands, each calling the last,
# made reading their reach quadratic: 30 seconds for 2,000 helpers, 71 for 2,000 classes.
MAX_TEST_HELPERS = 64
# A test class reads at most this many classes of its file: itself and its bases, nearest first.
MAX_TEST_CLASS_BASES = 16
OPERATION_SYMBOL_RE = re.compile(r"(GET|PUT|POST|DELETE|OPTIONS|HEAD|PATCH|TRACE) (/\S*)")
HTTP_METHOD_NAMES = frozenset({"get", "put", "post", "delete", "options", "head", "patch", "trace"})
MAX_TEST_INDEX_BYTES = 8 * 1024 * 1024
# How many names the tests of one file may hold between them, and those of the index: what each
# imports, binds, and uses, with what the helpers and methods it runs use, counted for each test.
# A file imports for all of its tests, so a megabyte could hold 20,000 names for each of 10,000
# tests and end the analysis out of memory. Of those projects, the most is 400,000 in a file and
# 2,000,000 in an index.
MAX_NAMES_PER_TEST_FILE = 2_000_000
MAX_NAMES_PER_TEST_INDEX = 8_000_000
# What counts for as many names as take its memory or its time: a test itself, an expression read
# again, and every so many characters of a name.
NAMES_PER_TEST = 50
NAMES_PER_EXPRESSION = 10
CHARS_PER_NAME = 10
# How long reading the test files may take: several times what the largest of those projects does.
TEST_INDEX_TIMEOUT_SECONDS = 60.0
# How many symbols the tests may start from between them, as `map_candidate_tests` follows each
# into the modules it imports, with the tests it finds for each class; and how long it may take.
MAX_TEST_ENTRIES = 4_000_000
MAPPING_TIMEOUT_SECONDS = 60.0
INDEX_CUT_SHORT = (
    "Candidate test indexing reached its aggregate size or time limit; mapping is incomplete."
)
MAPPING_CUT_SHORT = (
    "Mapping changes to candidate tests stopped at its time or size limit; tests that reach a "
    "change may be missing."
)
# The symbol that stands for a module's own top-level code.
TOP_LEVEL_CODE = frozenset({"<module>"})
_Item = TypeVar("_Item")
_FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef
# A test file that changed with a module in this many of the commits up to the base is about
# it; one commit they share is a coincidence.
MIN_CO_CHANGES = 2
# How many of an obligation's places the analyzed change's own tests may take from older ones that
# rank before them (see `with_own_tests`).
OWN_TEST_PLACES = 3
# The reasons that say a test names the changed symbol, or a variable the changed code writes to.
NAMING_REASONS = frozenset(
    f"changed {name} in {place}"
    for name in ("symbol token", "module variable")
    for place in ("test name", "bounded test body")
)


@dataclass(frozen=True)
class IndexedTest:
    path: str
    symbol: str
    # As written, since case tells `from shop import Cart`, a class `shop/__init__.py` may
    # re-export, from the module `shop.cart`. Matching a changed module by name folds it.
    imports: frozenset[str]
    # Words as well as whole identifiers: category terminology reads these.
    name_tokens: frozenset[str]
    body_tokens: frozenset[str]
    # Whole identifiers, for whether the body uses a changed symbol or module by name.
    body_identifiers: frozenset[str] = frozenset()
    # The same identifiers in their own case, for whether the body spells a symbol's name as
    # Python reads it: neither a variable `handler` nor `logging.Handler` spells `HANDLER`.
    body_names: frozenset[str] = frozenset()
    # Modules the test's file runs as a program, as `python -m` or `runpy` does, as written.
    modules_run: frozenset[str] = frozenset()
    # Identifiers the test uses together with those of the same file's helpers and fixtures it
    # names, and of the methods of its class it runs: `run_args_from(...)` and
    # `self.run_main(...)` reach `cli.main` although the test never spells `main`.
    reach_names: frozenset[str] = frozenset()
    # The attributes among them, which alone call a method on an instance the test holds.
    reach_attributes: frozenset[str] = frozenset()
    # Names the test and its file bind, each with the absolute name it stands for: `from shop
    # import Cart` binds `Cart` to `shop.Cart`, and `add_dish = _load_handler("add_dish")`
    # binds `add_dish` to `src.handlers.add_dish.HANDLER`.
    bound: frozenset[tuple[str, str]] = frozenset()
    # Attribute chains rooted at a name, in the test, the same-file helpers it names, and the
    # methods of its class it runs: `_repos_mod.JsonFridgeRepository` is what the module
    # `_repos_mod` stands for binds.
    reach_chains: frozenset[str] = frozenset()
    # The URL paths the test, the same-file helpers it names, and the methods of its class it
    # runs write out, `/orders/1`, for an API operation's route to be matched against.
    routes: frozenset[str] = frozenset()
    # What the calls in the test, the same-file helpers it names, and the methods of its class it
    # runs pass (see `_passed`).
    passed: frozenset[tuple[str, str | int, bool]] = frozenset()


class ReadingBudget:
    """How much more reading a file, or following the tests into what they import, may take: names
    held for the tests that share them, or read again for each, and time.

    It counts names so that the same input is read or refused alike on any machine. Time is the
    last resort, for work that only grows with the input.
    """

    def __init__(self, names: int | None = None, deadline: float = math.inf) -> None:
        self.names = MAX_NAMES_PER_TEST_FILE if names is None else names
        self.deadline = deadline

    def spend(self, names: int, chars: int = 0) -> None:
        """Count `names` more, each of `chars` characters, and stop past either bound."""
        self.names -= names * (1 + chars // CHARS_PER_NAME)
        self.check()

    def check(self) -> None:
        """Stop past either bound, which a budget already spent is."""
        if self.names < 0:
            raise AstResourceLimit("test file name budget exceeded")
        if time.monotonic() >= self.deadline:
            raise AstResourceLimit("test file deadline exceeded")


@dataclass
class TestIndex:
    __test__: ClassVar[bool] = False
    tests: list[IndexedTest]
    incomplete: bool
    warnings: list[str]
    # The directories the tests import from that their modules' names do not leave out.
    layout: SourceLayout = field(default_factory=SourceLayout)


@dataclass(frozen=True)
class Executed:
    """The tests a coverage report's contexts say executed a finding's changed lines."""

    # How many of the finding's changed lines the report measures, executed or not.
    measured: int
    # Per test, by its position in the index, how many of those lines it executed.
    tests: Mapping[int, int]


class _Ranked(NamedTuple):
    """A test as mapping ranks it. Only the few kept become a `CandidateTest`, which checks the
    path and copies it: a change reached by thousands of tests spent most of its time on that."""

    path: str
    symbol: str
    match_score: float
    match_reasons: list[str]


# A candidate test as mapping ranks it, or as an obligation pools it.
_Test = TypeVar("_Test", _Ranked, CandidateTest)
# What begins the reason of a test that a coverage report says ran some of the changed lines.
EXECUTED = "executed "


def executed_reason(lines: int, measured: int) -> str:
    """How much of a finding's changed code a test executed, as its match reason says it."""
    if measured == 1:
        return "executed the changed line in the coverage report"
    if lines >= measured:
        return f"executed all {measured} changed lines in the coverage report"
    return f"executed {lines} of the {measured} changed lines in the coverage report"


def _static_imports(nodes: Iterable[ast.AST], budget: ReadingBudget) -> set[str]:
    """What the `import` statements among `nodes` import."""
    imports: set[str] = set()
    for node in nodes:
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                budget.spend(len(node.names), len(node.module))
                imports.add(node.module)
                imports.update(f"{node.module}.{alias.name}" for alias in node.names)
            elif node.level:
                imports.update(alias.name for alias in node.names)
    return imports


def _static_bindings(nodes: Iterable[ast.AST]) -> dict[str, str]:
    """What each name the `import` statements among `nodes` bind stands for: `import a.b`
    binds `a`, and `from x import y as z` binds `z` to `x.y`."""
    bound: dict[str, str] = {}
    for node in nodes:
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    bound[alias.asname] = alias.name
                else:
                    root = alias.name.split(".", 1)[0]
                    bound[root] = root
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            for alias in node.names:
                if alias.name != "*":
                    bound[alias.asname or alias.name] = f"{node.module}.{alias.name}"
    return bound


def _chains(nodes: Iterable[ast.AST]) -> frozenset[str]:
    """Every attribute chain rooted at a name in a walk of code, `a.b` and `a.b.c` for `a.b.c`, up
    to the longest followed."""
    chains: set[str] = set()
    # The links of a chain already read whole: a walk meets a chain before the shorter ones in it.
    read: set[int] = set()
    for item in nodes:
        if not isinstance(item, ast.Attribute) or id(item) in read:
            continue
        parts: list[str] = []
        value: ast.expr = item
        while isinstance(value, ast.Attribute):
            read.add(id(value))
            parts.append(value.attr)
            value = value.value
        if not isinstance(value, ast.Name):
            continue
        chain = value.id
        for part in reversed(parts[-MAX_CHAIN_PARTS:]):
            chain = f"{chain}.{part}"
            if len(chain) > MAX_NAME_CHARS:
                break
            chains.add(chain)
    return frozenset(chains)


def _outside(tree: ast.AST, excluded: set[int]) -> Iterator[ast.AST]:
    """Every node of `tree` except those inside the excluded ones, by identity."""
    pending = [tree]
    while pending:
        node = pending.pop()
        if id(node) not in excluded:
            yield node
            pending.extend(ast.iter_child_nodes(node))


def _loads_module(node: ast.AST) -> TypeGuard[ast.Call]:
    """Whether a call is `importlib.import_module`, written either way."""
    if not isinstance(node, ast.Call):
        return False
    function = node.func
    if isinstance(function, ast.Name):
        return function.id == "import_module"
    return (
        isinstance(function, ast.Attribute)
        and function.attr == "import_module"
        and isinstance(function.value, ast.Name)
        and function.value.id == "importlib"
    )


@dataclass(frozen=True)
class _Scope:
    """What a test file's module-level names stand for, to read a module name with."""

    # Names bound to strings: literals, and what concatenating or formatting those makes.
    constants: Mapping[str, str]
    # Names bound to the file's own path, `"file"`, as `__file__` is, or to its `"directory"`.
    paths: Mapping[str, str]
    # The test file's own package as the call graph names it: `""` for a test at the root.
    package: str
    # What reading an expression again spends: one in a function that loads what its arguments
    # name is read for each call to it.
    again: ReadingBudget | None = None


# Calls and methods that give back the path they are given, made absolute or resolved.
PATH_CALLS = frozenset({"Path", "pathlib.Path", "os.path.abspath", "os.path.realpath"})
PATH_METHODS = frozenset({"resolve", "absolute"})


def _callee(node: ast.expr) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    return _chain(node) if isinstance(node, ast.Attribute) else None


def _path_of(node: ast.AST, scope: _Scope, depth: int = 0) -> str | None:
    """Whether an expression is the test file's own path, `"file"`, or its directory.

    `Path(__file__).resolve().parent` is the directory `meal-manager`'s tests live in, and so
    is `os.path.dirname(__file__)`.
    """
    if depth > MAX_NAME_EXPRESSION_DEPTH:
        return None
    if isinstance(node, ast.Name):
        return "file" if node.id == "__file__" else scope.paths.get(node.id)
    if isinstance(node, ast.Attribute) and node.attr == "parent":
        return "directory" if _path_of(node.value, scope, depth + 1) == "file" else None
    if isinstance(node, ast.Call):
        callee = _callee(node.func)
        if callee == "os.path.dirname" and node.args:
            return "directory" if _path_of(node.args[0], scope, depth + 1) == "file" else None
        if callee in PATH_CALLS and node.args:
            return _path_of(node.args[0], scope, depth + 1)
        if isinstance(node.func, ast.Attribute) and node.func.attr in PATH_METHODS:
            return _path_of(node.func.value, scope, depth + 1)
    return None


def _text(node: ast.AST | None, scope: _Scope, depth: int = 0) -> str | None:
    """The string an expression always is: a literal, a name the file binds to one, an f-string
    or concatenation of those, or the name of the test file's own package. None for anything
    known only when it runs, or too long to name a module.

    `Path(__file__).parent.name` names the directory a test lives in, which the test imports as
    a package, so it reads as that package: `__package__` does too.
    """
    if node is None or depth > MAX_NAME_EXPRESSION_DEPTH:
        return None
    if scope.again is not None:
        scope.again.spend(NAMES_PER_EXPRESSION)
    if isinstance(node, ast.Constant):
        literal = node.value
        return literal if isinstance(literal, str) and len(literal) <= MAX_NAME_CHARS else None
    if isinstance(node, ast.Name):
        return scope.package if node.id == "__package__" else scope.constants.get(node.id)
    if isinstance(node, ast.Attribute) and node.attr == "name":
        return scope.package if _path_of(node.value, scope, depth + 1) == "directory" else None
    if isinstance(node, ast.Call):
        if _callee(node.func) == "os.path.basename" and node.args:
            directory = _path_of(node.args[0], scope, depth + 1) == "directory"
            return scope.package if directory else None
        return None
    if isinstance(node, ast.JoinedStr):
        parts: list[str] = []
        room = MAX_NAME_CHARS
        for value in node.values:
            if isinstance(value, ast.FormattedValue):
                if value.conversion != -1 or value.format_spec is not None:
                    return None
                value = value.value
            text = _text(value, scope, depth + 1)
            if text is None or len(text) > room:
                return None
            room -= len(text)
            parts.append(text)
        return "".join(parts)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = _text(node.left, scope, depth + 1)
        right = _text(node.right, scope, depth + 1)
        if left is None or right is None or len(left) + len(right) > MAX_NAME_CHARS:
            return None
        return left + right
    return None


def _argument(call: ast.Call, position: int, keyword: str) -> ast.expr | None:
    if position < len(call.args):
        return call.args[position]
    return next((item.value for item in call.keywords if item.arg == keyword), None)


def _loaded(call: ast.Call, scope: _Scope) -> str | None:
    """The absolute name of the module an `import_module` call loads, when the file says it.

    A relative name resolves against the package the call names, or, when that is known only
    at run time, against the test file's own: `meal-manager` passes `Path(__file__).parent`'s
    name to load `.src.dish` from the package its tests live in, and that name alone to load
    the package itself, the repository's root, which the call graph names `""`.
    """
    if scope.again is not None:
        scope.again.spend(len(call.keywords))
    name = _text(_argument(call, 0, "name"), scope)
    if name is None:
        return None
    level = len(name) - len(name.lstrip("."))
    if level:
        anchor_name = _text(_argument(call, 1, "package"), scope)
        anchor = (scope.package if anchor_name is None else anchor_name).split(".")
        anchor = [part for part in anchor if part]
        if level - 1 > len(anchor):
            return None
        name = ".".join([*anchor[: len(anchor) - (level - 1)], *filter(None, [name[level:]])])
    return name if name == scope.package or MODULE_NAME_RE.fullmatch(name) else None


@dataclass(frozen=True)
class _Loader:
    """A same-file function that loads a module named by its arguments, as a test's
    `_load_handler(module_suffix)` loads `f".src.handlers.{module_suffix}"`."""

    parameters: tuple[str, ...]
    calls: tuple[ast.Call, ...]
    # What of the module it loads the function returns: "" for the module itself, `HANDLER`
    # for `return mod.HANDLER`, and None for anything else.
    returns: str | None


def _loader(node: ast.FunctionDef | ast.AsyncFunctionDef) -> _Loader | None:
    calls = tuple(item for item in ast.walk(node) if _loads_module(item))
    if not calls:
        return None
    holders = {
        item.targets[0].id
        for item in ast.walk(node)
        if isinstance(item, ast.Assign)
        and len(item.targets) == 1
        and isinstance(item.targets[0], ast.Name)
        and _loads_module(item.value)
    }
    returns: str | None = None
    for item in ast.walk(node):
        if isinstance(item, ast.Return) and item.value is not None:
            value = item.value
            if _loads_module(value) or (isinstance(value, ast.Name) and value.id in holders):
                returns = ""
            elif isinstance(value, ast.Attribute) and (chain := _chain(value)):
                root, _, rest = chain.partition(".")
                returns = rest if root in holders else None
            break
    parameters = tuple(arg.arg for arg in [*node.args.posonlyargs, *node.args.args])
    return _Loader(parameters=parameters, calls=calls, returns=returns)


def _chain(node: ast.Attribute) -> str | None:
    """`a.b.c` for an attribute chain rooted at a name, unless it is longer than one is followed."""
    parts = [node.attr]
    value = node.value
    while isinstance(value, ast.Attribute) and len(parts) < MAX_CHAIN_PARTS:
        parts.append(value.attr)
        value = value.value
    if not isinstance(value, ast.Name):
        return None
    parts.append(value.id)
    chain = ".".join(reversed(parts))
    return chain if len(chain) <= MAX_NAME_CHARS else None


class _DynamicImports:
    """The modules a test file loads by name, as `importlib.import_module` does, and what each
    name it assigns from one stands for.

    `dish_mod = importlib.import_module(".src.dish", PACKAGE)` loads `src.dish` and binds
    `dish_mod` to it, `Dish = dish_mod.Dish` binds `Dish` to `src.dish.Dish`, and a same-file
    function that builds the name from its arguments loads one module for each call that
    passes them written out. A name known only when the test runs loads nothing the index can
    tell.
    """

    def __init__(self, tree: ast.Module, package: str, budget: ReadingBudget) -> None:
        constants: dict[str, str] = {}
        paths: dict[str, str] = {}
        self.scope = _Scope(constants=constants, paths=paths, package=package)
        for statement in tree.body:
            if not (
                isinstance(statement, ast.Assign)
                and len(statement.targets) == 1
                and isinstance(statement.targets[0], ast.Name)
            ):
                continue
            # In order, and forgotten when assigned again with something else.
            name = statement.targets[0].id
            text = _text(statement.value, self.scope)
            kind = _path_of(statement.value, self.scope) if text is None else None
            constants.pop(name, None)
            paths.pop(name, None)
            if text is not None:
                constants[name] = text
            elif kind is not None:
                paths[name] = kind
        self._constants = constants
        self._budget = budget
        self.loaders = {
            statement.name: found
            for statement in tree.body
            if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef))
            and not statement.name.startswith("test")
            and (found := _loader(statement)) is not None
        }

    def load(self, call: ast.Call) -> tuple[set[str], str | None]:
        """What a call loads, and what it returns: a module or one of its attributes."""
        if _loads_module(call):
            module = _loaded(call, self.scope)
            return ({module} if module is not None else set()), module
        if not isinstance(call.func, ast.Name) or call.func.id not in self.loaders:
            return set(), None
        loader = self.loaders[call.func.id]
        arguments: dict[str, str] = {}
        for name, value in zip(loader.parameters, call.args, strict=False):
            if (text := _text(value, self.scope)) is not None:
                arguments[name] = text
        for keyword in call.keywords:
            if keyword.arg and (text := _text(keyword.value, self.scope)) is not None:
                arguments[keyword.arg] = text
        within = replace(
            self.scope, constants=ChainMap(arguments, self._constants), again=self._budget
        )
        modules = {module for item in loader.calls if (module := _loaded(item, within)) is not None}
        returned = None
        if loader.returns is not None and len(modules) == 1:
            [module] = modules
            returned = f"{module}.{loader.returns}" if loader.returns else module
        return modules, returned

    def scan(
        self,
        nodes: Iterable[ast.AST],
        bound: dict[str, str],
        around: dict[str, str] | None = None,
    ) -> tuple[set[str], dict[str, str]]:
        """What `nodes` load, and the names they bind, those `bound` by their imports among
        them, given what the code `around` them binds."""
        imports: set[str] = set()
        binding = dict(bound)
        known = ChainMap(binding, around or {})
        ordered = sorted(
            (item for item in nodes if isinstance(item, (ast.Assign, ast.Call))),
            key=lambda item: (item.lineno, item.col_offset),
        )
        for item in ordered:
            if isinstance(item, ast.Call):
                imports |= self.load(item)[0]
            elif len(item.targets) == 1 and isinstance(item.targets[0], ast.Name):
                value = item.value
                target: str | None = None
                if isinstance(value, ast.Call):
                    target = self.load(value)[1]
                elif isinstance(value, ast.Name):
                    target = known.get(value.id)
                elif isinstance(value, ast.Attribute) and (chain := _chain(value)):
                    root, _, rest = chain.partition(".")
                    target = f"{known[root]}.{rest}" if root in known else None
                if target is not None and len(target) <= MAX_NAME_CHARS:
                    self._budget.spend(1, len(target))
                    binding[item.targets[0].id] = target
        return imports, binding


def _modules_run(nodes: Iterable[ast.AST]) -> frozenset[str]:
    """The modules code runs as a program rather than imports, among every node of a file, by
    names no longer than one is followed.

    `[sys.executable, "-m", "pkg"]`, `"python -m pkg"`, and `runpy.run_module("pkg")` all run
    `pkg/__main__.py`, which no import reaches.
    """
    modules: set[str] = set()
    for node in nodes:
        if isinstance(node, (ast.List, ast.Tuple)):
            values = [item.value if isinstance(item, ast.Constant) else None for item in node.elts]
            modules.update(
                value
                for flag, value in pairwise(values)
                if flag == "-m" and isinstance(value, str) and MODULE_NAME_RE.fullmatch(value)
            )
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            modules.update(RUN_FLAG_RE.findall(node.value))
        elif isinstance(node, ast.Call):
            function = node.func
            runs_module = (
                isinstance(function, ast.Attribute) and function.attr == "run_module"
            ) or (isinstance(function, ast.Name) and function.id == "run_module")
            first = node.args[0] if node.args else None
            if (
                runs_module
                and isinstance(first, ast.Constant)
                and isinstance(first.value, str)
                and MODULE_NAME_RE.fullmatch(first.value)
            ):
                modules.add(first.value)
    return frozenset(module for module in modules if len(module) <= MAX_NAME_CHARS)


def _tokens(text: str) -> frozenset[str]:
    tokens: set[str] = set()
    for item in TOKEN_RE.findall(text):
        lowered = item.casefold()
        tokens.add(lowered)
        tokens.update(part for part in lowered.split("_") if part)
    return frozenset(tokens)


def _as_written(identifier: str) -> str:
    """An identifier without the underscores that make it private, as `bare_name` reads it, but in
    its own case."""
    if len(identifier) > 4 and identifier.startswith("__") and identifier.endswith("__"):
        return identifier
    return identifier.strip("_")


def _names(text: str) -> frozenset[str]:
    """Whole identifiers in their own case, so `run_args_from` does not read as `run`."""
    return frozenset(name for item in TOKEN_RE.findall(text) if (name := _as_written(item)))


def _code_names(nodes: Iterable[ast.AST]) -> frozenset[str]:
    """The identifiers code uses — names, attributes, and parameters — read as bodies are."""
    names: set[str] = set()
    for child in nodes:
        if isinstance(child, ast.Name):
            raw = child.id
        elif isinstance(child, ast.Attribute):
            raw = child.attr
        elif isinstance(child, ast.arg):
            raw = child.arg
        else:
            continue
        if name := bare_name(raw):
            names.add(name)
    return frozenset(names)


def _attributes(nodes: Iterable[ast.AST]) -> frozenset[str]:
    """The attributes code uses, read as bodies are."""
    return frozenset(
        name
        for child in nodes
        if isinstance(child, ast.Attribute) and (name := bare_name(child.attr))
    )


def _first(names: Iterable[str], known: Callable[[str], bool]) -> list[str]:
    """Those of `names` that are `known`, in an order that does not depend on hashing, and no more
    than a test follows: by the last of these, it has followed as many."""
    return sorted(filter(known, names))[:MAX_TEST_HELPERS]


def _helpers_named(names: frozenset[str], helpers: Mapping[str, Sequence[str]]) -> set[str]:
    """The same-file helpers and fixtures code names, with those they name in turn, which
    `helpers` holds for each: nearest first, and at most `MAX_TEST_HELPERS`."""
    pending = deque(_first(names, helpers.__contains__))
    visited: set[str] = set()
    while pending and len(visited) < MAX_TEST_HELPERS:
        helper = pending.popleft()
        if helper not in visited:
            visited.add(helper)
            pending.extend(helpers[helper])
    return visited


# The methods a framework runs before each test of a class, which the test never names:
# unittest's, Django's class-wide data, and pytest's for the tests of a class. A tear-down only
# cleans up after the test, and stays out.
SETUP_METHODS = frozenset(
    {"setUp", "asyncSetUp", "setUpClass", "setUpTestData", "setup_method", "setup_class"}
)


def _decorator_name(node: ast.expr) -> str | None:
    """A decorator's last name: `fixture` for `@pytest.fixture(autouse=True)`."""
    target = node.func if isinstance(node, ast.Call) else node
    if isinstance(target, ast.Attribute):
        return target.attr
    return target.id if isinstance(target, ast.Name) else None


def _fixture_kind(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str | None:
    """`"autouse"` for a pytest fixture that each test of its class uses unasked, `"fixture"`
    for one a test asks for by naming it as a parameter, and None for any other method."""
    kind = None
    for decorator in node.decorator_list:
        if _decorator_name(decorator) != "fixture":
            continue
        kind = "fixture"
        if isinstance(decorator, ast.Call) and any(
            keyword.arg == "autouse"
            and isinstance(keyword.value, ast.Constant)
            and keyword.value.value is True
            for keyword in decorator.keywords
        ):
            return "autouse"
    return kind


class _Method:
    """What a method reads of the class that runs it, read once for every class of the file that
    derives from its own."""

    def __init__(self, node: _FunctionNode) -> None:
        positional = [*node.args.posonlyargs, *node.args.args]
        static = any(_decorator_name(item) == "staticmethod" for item in node.decorator_list)
        # Its first parameter, whatever it is called, except in a static method, which has none.
        self._receiver = positional[0].arg if positional and not static else None
        # The fixtures it asks for: its parameters after the first.
        self.requested = frozenset(
            argument.arg for argument in [*positional[1:], *node.args.kwonlyargs]
        )
        self.fixture = _fixture_kind(node)
        # The attributes it reads, by the name it reads each from, or `super()`.
        read: dict[str, set[str]] = defaultdict(set)
        for child in ast.walk(node):
            if not isinstance(child, ast.Attribute):
                continue
            if isinstance(child.value, ast.Name):
                read[child.value.id].add(child.attr)
            elif (
                isinstance(child.value, ast.Call)
                and isinstance(child.value.func, ast.Name)
                and child.value.func.id == "super"
            ):
                read["super()"].add(child.attr)
        self._read = read

    def own_attributes(self, classes: frozenset[str]) -> set[str]:
        """The attributes it reads from its own instance or class: `self.run_main(...)`,
        `cls.make(...)`, `super().setUp()`, and `Case.invoke(...)` for a class named in
        `classes`. The same name on any other object is another object's."""
        receivers = {"super()", *classes}
        if self._receiver is not None:
            receivers.add(self._receiver)
        return set().union(*(self._read[name] for name in receivers if name in self._read))


def _owners(body: list[ast.stmt]) -> dict[int, ast.ClassDef]:
    """The class each method of the file's classes is defined in, by the method's identity."""
    owners: dict[int, ast.ClassDef] = {}
    pending = [node for node in body if isinstance(node, ast.ClassDef)]
    while pending:
        owner = pending.pop()
        for node in owner.body:
            if isinstance(node, ast.ClassDef):
                pending.append(node)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                owners[id(node)] = owner
    return owners


class _ClassBody:
    """What a class of the file defines itself, read once for every class that derives from it:
    its methods that are no tests, every definition of each, and its bases."""

    def __init__(
        self,
        node: ast.ClassDef,
        classes: Mapping[str, ast.ClassDef],
        read: Callable[[_FunctionNode], _Method],
    ) -> None:
        self.name = node.name
        methods: dict[str, list[_FunctionNode]] = defaultdict(list)
        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and not (
                item.name.startswith("test")
            ):
                methods[item.name].append(item)
        self.methods = dict(methods)
        kinds = {
            name: {read(method).fixture for method in found} for name, found in methods.items()
        }
        self.fixtures = frozenset(name for name, found in kinds.items() if found != {None})
        # Those that run before each test unasked. No test follows more than the first of them.
        self.unasked = [
            name for name, found in kinds.items() if name in SETUP_METHODS or "autouse" in found
        ][:MAX_TEST_HELPERS]
        # A base imported from another file is not followed, nor one defined in a class.
        bases = {
            id(classes[base.id]): classes[base.id]
            for base in node.bases
            if isinstance(base, ast.Name) and base.id in classes
        }
        self.bases = list(bases.values())[:MAX_TEST_CLASS_BASES]


class _ClassCode:
    """What a test class runs of its own code: the methods that are no tests, its own and those
    of the classes of the same file it derives from.

    `self.run_main(...)` calling the module's `main` is the test's call as much as a same-file
    function's would be. Followed only through the file's functions, every test that reached
    `main` this way had no candidate.
    """

    def __init__(
        self,
        owner: ast.ClassDef,
        body_of: Callable[[ast.ClassDef], _ClassBody],
        read: Callable[[_FunctionNode], _Method],
        budget: ReadingBudget,
    ) -> None:
        # The class's own body, then its bases', nearest first.
        bodies: dict[int, _ClassBody] = {}
        pending = deque([owner])
        while pending and len(bodies) < MAX_TEST_CLASS_BASES:
            current = pending.popleft()
            if id(current) not in bodies:
                bodies[id(current)] = body_of(current)
                pending.extend(bodies[id(current)].bases)
        self._bodies = list(bodies.values())
        self._names = frozenset(body.name for body in self._bodies)
        self._read = read
        self._budget = budget
        # What each method leads to, for the tests that run it.
        self._following: dict[int, list[str]] = {}

    def _methods(self, name: str) -> list[_FunctionNode]:
        """Every definition of a name along the bases, as an override may call the one it
        hides."""
        return [method for body in self._bodies for method in body.methods.get(name, ())]

    def _follows(self, method: _FunctionNode) -> list[str]:
        """The methods one leads to: those it reads from the instance or the class, then the
        fixtures it asks for."""
        found = self._read(method)
        own = found.own_attributes(self._names)
        self._budget.spend(len(own) + len(found.requested))
        return [
            *_first(own, lambda name: any(name in body.methods for body in self._bodies)),
            *_first(
                found.requested, lambda name: any(name in body.fixtures for body in self._bodies)
            ),
        ]

    def reached(self, test: _FunctionNode) -> list[_FunctionNode]:
        """The methods a test runs: those it and they read from the instance or the class, the
        fixtures they ask for, and those that run before each test unasked. Nearest first, in
        an order that does not depend on hashing, and at most `MAX_TEST_HELPERS` names."""
        pending = deque(self._follows(test))
        for body in self._bodies:
            pending.extend(body.unasked)
        visited: set[str] = set()
        found: list[_FunctionNode] = []
        while pending and len(visited) < MAX_TEST_HELPERS:
            name = pending.popleft()
            if name in visited:
                continue
            visited.add(name)
            methods = self._methods(name)
            self._budget.spend(len(methods))
            for method in methods:
                found.append(method)
                if id(method) not in self._following:
                    self._following[id(method)] = self._follows(method)
                pending.extend(self._following[id(method)])
        return found


def _test_functions(
    body: list[ast.stmt], prefix: str = ""
) -> Iterator[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]]:
    """Yield each test function's qualified name and node, as pytest would collect them."""
    for node in body:
        if not isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if len(prefix) + len(node.name) > MAX_NAME_CHARS:
            raise AstResourceLimit("test name budget exceeded")
        if isinstance(node, ast.ClassDef):
            yield from _test_functions(node.body, f"{prefix}{node.name}.")
        elif node.name.startswith("test"):
            yield f"{prefix}{node.name}", node


def _routes(nodes: Iterable[ast.AST]) -> frozenset[str]:
    """The URL paths a walk's string literals write out: `/orders/1`, or the path of a URL.

    An f-string's value placeholders stand as one segment each, `f"/orders/{order.id}"` as
    `/orders/x`, which a route template's parameter matches.
    """
    routes: list[str] = []
    # An f-string's literal parts are read as the f-string, never as strings of their own:
    # `f"/orders/{order.id}"` requests no `/orders/`. A walk meets a node before its parts.
    parts: set[int] = set()
    for item in nodes:
        if isinstance(item, ast.JoinedStr):
            parts.update(id(part) for part in item.values)
            text = "".join(
                part.value
                if isinstance(part, ast.Constant) and isinstance(part.value, str)
                else "x"
                for part in item.values
            )
        elif isinstance(item, ast.Constant) and isinstance(item.value, str):
            if id(item) in parts:
                continue
            text = item.value
        else:
            continue
        if len(text) > MAX_ROUTE_CHARS:
            continue
        if text.startswith(("http://", "https://")):
            try:
                text = urlsplit(text).path
            except ValueError:
                # `http://[` is no URL `urlsplit` reads, and its test file still indexes.
                continue
        if text.startswith("/") and not text.startswith("//"):
            routes.append(text)
        if len(routes) >= MAX_ROUTES_PER_TEST:
            break
    return frozenset(routes)


def _passed(nodes: Iterable[ast.AST]) -> frozenset[tuple[str, str | int, bool]]:
    """What the calls of code pass: the last name of what is called, a keyword or how many
    arguments by position, and whether the code calls what it is handed, a parameter of its own."""
    calls: list[ast.Call] = []
    handed: set[str] = set()
    # One reading of the nodes, which every test's code takes: the exact type is the cheap test.
    for node in nodes:
        kind = type(node)
        if kind is ast.Call:
            calls.append(node)  # type: ignore[arg-type]
        elif kind is ast.arg:
            handed.add(node.arg)  # type: ignore[attr-defined]
    found: set[tuple[str, str | int, bool]] = set()
    for call in calls:
        if isinstance(call.func, ast.Attribute):
            name, given = call.func.attr, False
        elif isinstance(call.func, ast.Name):
            name, given = call.func.id, call.func.id in handed
        else:
            continue
        for keyword in call.keywords:
            if keyword.arg:
                found.add((name, keyword.arg, given))
        count = 0
        for item in call.args:
            # Past an unpacked argument, positions are not known.
            if isinstance(item, ast.Starred):
                break
            count += 1
        if count:
            found.add((name, count, given))
    return frozenset(found)


@dataclass(frozen=True)
class PassedArguments:
    """What the calls in the tests pass, by the name each called thing has in its own module."""

    # The most arguments passed by position.
    positional: Mapping[str, int] = field(default_factory=dict)
    keywords: Mapping[str, AbstractSet[str]] = field(default_factory=dict)
    # The keywords the tests the change adds or edits pass to what they are handed, a fixture or a
    # parameter, whose name says not what it calls.
    handed: frozenset[str] = frozenset()


def passed_in(
    tests: Iterable[IndexedTest], own: Collection[tuple[str, str]] = ()
) -> PassedArguments:
    """What the calls in the tests pass; `own` are those the change adds or edits."""
    positional: dict[str, int] = defaultdict(int)
    keywords: dict[str, set[str]] = defaultdict(set)
    handed: set[str] = set()
    for test in tests:
        bound = dict(test.bound)
        mine = (test.path, test.symbol) in own
        for name, what, given in test.passed:
            called = name if given else bound.get(name, name).rpartition(".")[2]
            if isinstance(what, int):
                positional[called] = max(positional[called], what)
                continue
            keywords[called].add(what)
            if mine and given:
                handed.add(what)
    return PassedArguments(positional, keywords, frozenset(handed))


class _Uses(NamedTuple):
    """What a function's code uses, read from one walk of it."""

    names: frozenset[str]
    attributes: frozenset[str]
    chains: frozenset[str]
    routes: frozenset[str]
    passed: frozenset[tuple[str, str | int, bool]]

    @classmethod
    def of(cls, nodes: Sequence[ast.AST]) -> _Uses:
        return cls(
            _code_names(nodes),
            _attributes(nodes),
            _chains(nodes),
            _routes(nodes),
            _passed(nodes),
        )


def _index_source(path: str, source: str, budget: ReadingBudget | None = None) -> list[IndexedTest]:
    """The tests a file defines, or an `AstResourceLimit` when they would take more than
    `budget`."""
    budget = budget or ReadingBudget()
    budget.check()
    # No type comment is read here, and ``type_comments=True`` only narrows the accepted
    # grammar, so requesting them would drop otherwise-indexable test files for a signal
    # this function never uses.
    tree = parse_python(source)
    tests = list(_test_functions(tree.body))
    if not tests:
        return []
    budget.spend(len(tests) * NAMES_PER_TEST)
    # An import in a test's own body is that test's; the rest of the file imports for all.
    shared = list(_outside(tree, {id(node) for _, node in tests}))
    dynamic = _DynamicImports(tree, package_of(path), budget)
    file_imports = frozenset(_static_imports(shared, budget))
    file_loaded, file_bound = dynamic.scan(shared, _static_bindings(shared))
    file_imports |= file_loaded
    # Every test of the file has these read again.
    if any(len(name) > MAX_NAME_CHARS for name in (*file_imports, *file_bound)):
        raise AstResourceLimit("test file name budget exceeded")
    file_bindings = frozenset(file_bound.items())
    modules_run = _modules_run(ast.walk(tree))
    helpers = {
        bare_name(node.name): _Uses.of(list(ast.walk(node)))
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and not node.name.startswith("test")
    }
    helpers_named = {
        name: _first(uses.names, helpers.__contains__) for name, uses in helpers.items()
    }
    # A test in a class runs the class's own code too, which only the class's methods show.
    classes = {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}
    owners = _owners(tree.body)
    class_code: dict[int, _ClassCode] = {}
    class_bodies: dict[int, _ClassBody] = {}
    # What each method a test runs uses, read once however many of the class's tests run it.
    method_uses: dict[int, _Uses] = {}
    methods_read: dict[int, _Method] = {}

    def read(method: _FunctionNode) -> _Method:
        if id(method) not in methods_read:
            methods_read[id(method)] = _Method(method)
        return methods_read[id(method)]

    def body_of(node: ast.ClassDef) -> _ClassBody:
        if id(node) not in class_bodies:
            class_bodies[id(node)] = _ClassBody(node, classes, read)
        return class_bodies[id(node)]

    def uses_of(method: _FunctionNode) -> _Uses:
        if id(method) not in method_uses:
            method_uses[id(method)] = _Uses.of(list(ast.walk(method)))
        return method_uses[id(method)]

    indexed: list[IndexedTest] = []
    for symbol, node in tests:
        budget.check()
        body_text = redact_text(ast.unparse(node), max_chars=4000)
        written = _names(body_text)
        methods: list[_FunctionNode] = []
        if (owner := owners.get(id(node))) is not None:
            if id(owner) not in class_code:
                class_code[id(owner)] = _ClassCode(owner, body_of, read, budget)
            methods = class_code[id(owner)].reached(node)
        own = list(ast.walk(node))
        used = [_Uses.of(own), *(uses_of(method) for method in methods)]
        # The file's helpers the class's methods name are the test's as much as those it names.
        names = frozenset[str]().union(*(uses.names for uses in used))
        used.extend(helpers[name] for name in _helpers_named(names, helpers_named))
        own_imports = _static_imports(own, budget)
        own_loaded, own_bound = dynamic.scan(own, _static_bindings(own), file_bound)
        own_imports |= own_loaded
        budget.spend(
            sum(len(part) for uses in used for part in uses)
            + len(file_imports)
            + len(file_bound)
            + len(modules_run)
        )
        indexed.append(
            IndexedTest(
                path=path,
                symbol=symbol,
                imports=file_imports | own_imports if own_imports else file_imports,
                name_tokens=_tokens(node.name),
                body_tokens=_tokens(body_text),
                body_identifiers=frozenset(map(bare_name, written)),
                body_names=written,
                modules_run=modules_run,
                reach_names=frozenset().union(*(uses.names for uses in used)),
                reach_attributes=frozenset().union(*(uses.attributes for uses in used)),
                bound=(
                    frozenset({**file_bound, **own_bound}.items()) if own_bound else file_bindings
                ),
                reach_chains=frozenset().union(*(uses.chains for uses in used)),
                routes=frozenset().union(*(uses.routes for uses in used)),
                passed=frozenset().union(*(uses.passed for uses in used)),
            )
        )
    return indexed


# What reading a repository's test file may raise: it does not parse, or it nests or grows past
# what Python or the budgets above allow.
READING_ERRORS = (MemoryError, RecursionError, SyntaxError, TypeError, ValueError)


def _test_digests(
    entry: GitTreeEntry | None, texts: Mapping[str, str | None]
) -> dict[str, str] | None:
    """Each test of a file's revision by qualified name, with its code as `ast.dump` writes it
    without positions, hashed, so that lines added above a test move it without editing it; or
    None when the revision cannot be read or parsed within bounds."""
    source = (
        texts.get(entry.object_id)
        if entry is not None and entry.mode not in {"120000", "160000"}
        else None
    )
    if source is None:
        return None
    try:
        return {
            name: hashlib.sha256(ast.dump(node).encode("utf-8")).hexdigest()
            for name, node in _test_functions(parse_python(source).body)
        }
    except READING_ERRORS:
        return None


def changed_tests(
    repo: GitRepository,
    base_commit: str,
    head_commit: str,
    index: TestIndex,
    changed: Iterable[ChangedFile],
    config: WeaverConfig,
) -> dict[tuple[str, str], bool]:
    """The indexed tests the analyzed change adds or edits, by path and symbol, each with whether
    its file is new.

    A test is the change's own when its file is new, or when its file's base revision holds no
    test of that name with the same code. Only the changed test files are read, both revisions,
    within the index's bounds and as long as mapping may take. A file either revision of which
    cannot be read or parsed names none of its tests, which may be old ones.
    """
    indexed: dict[str, set[str]] = defaultdict(set)
    for test in index.tests:
        indexed[test.path].add(test.symbol)
    owned: dict[tuple[str, str], bool] = {}
    base_paths: dict[str, str] = {}
    for item in changed:
        if item.new_path is None or item.new_path not in indexed:
            continue
        if item.old_path is None or item.status.startswith("C"):
            owned.update(((item.new_path, symbol), True) for symbol in indexed[item.new_path])
        else:
            base_paths[item.new_path] = item.old_path
    if not base_paths:
        return owned
    try:
        before = repo.tree_entries(base_commit, sorted(set(base_paths.values())))
        after = repo.tree_entries(head_commit, sorted(base_paths))
        texts = repo.read_blob_objects(
            {entry.object_id for entry in (*before.values(), *after.values())},
            config.rules.max_file_bytes,
            max_total_bytes=MAX_TEST_INDEX_BYTES,
        )
    except WeaverError:
        return owned
    deadline = time.monotonic() + MAPPING_TIMEOUT_SECONDS
    for path, base_path in sorted(base_paths.items()):
        if time.monotonic() >= deadline:
            break
        old = _test_digests(before.get(base_path), texts)
        new = _test_digests(after.get(path), texts)
        if old is None or new is None:
            continue
        owned.update(
            ((path, name), False)
            for name, digest in new.items()
            if name in indexed[path] and old.get(name) != digest
        )
    return owned


def with_own_tests(
    ranked: Sequence[_Test], limit: int, own: Mapping[tuple[str, str], bool]
) -> list[_Test]:
    """The first ``limit`` ranked candidates, up to ``OWN_TEST_PLACES`` of them the change's own.

    ``own`` holds the tests the analyzed change adds or edits, as `changed_tests` finds them. A test
    file it adds has no history, so older files that kept changing with the module score above it,
    and the cap cut the very tests written for the change. While fewer than ``OWN_TEST_PLACES`` of
    the change's own tests show, the next one takes the place of the last older test: first those of
    the files the change adds, then those it adds or edits in others, both in their ranked order.

    No score changes, and the first place never changes hands, so neither can what an obligation's
    coverage status and a finding's test gap read. The last test shown for naming the symbol gives
    its place only to another that names it. The tests chosen stay in their ranked order. Where a
    coverage report says which tests ran the changed lines, only those count as the change's own:
    its other tests would have taken the places of older ones that did run them.
    """
    keys = [(item.path, item.symbol) for item in ranked]
    mine = {place for place, key in enumerate(keys) if key in own}
    if ran := {place for place, item in enumerate(ranked) if _ran_change(item)}:
        mine &= ran
    shown = list(range(min(limit, len(ranked))))
    late = sorted(mine.difference(shown), key=lambda place: (not own[keys[place]], place))
    lacking = min(OWN_TEST_PLACES, limit - 1) - len(mine.intersection(shown))
    for entering in late[: max(0, lacking)]:
        naming = [place for place in shown if _names_symbol(ranked[place])]
        leaving = [
            place
            for place in shown[1:]
            if place not in mine and (naming != [place] or _names_symbol(ranked[entering]))
        ]
        if not leaving:
            break
        shown.remove(leaving[-1])
        shown.append(entering)
    return [ranked[place] for place in sorted(shown)]


def _names_symbol(item: _Ranked | CandidateTest) -> bool:
    return not NAMING_REASONS.isdisjoint(item.match_reasons)


def _ran_change(item: _Ranked | CandidateTest) -> bool:
    return any(reason.startswith(EXECUTED) for reason in item.match_reasons)


def defines_tests(source: str) -> bool:
    """Whether candidate-test discovery would find a test in this source.

    Source that does not parse defines none, so a file named like a test module but broken is
    analyzed, and the AST stage reports why it could not be read.
    """
    try:
        return has_tests(parse_python(source))
    except READING_ERRORS:
        return False


def has_tests(tree: ast.Module) -> bool:
    """Whether a parsed module defines a test, as candidate-test discovery collects them."""
    return next(_test_functions(tree.body), None) is not None


@dataclass(frozen=True)
class RunTimeLoads:
    """What a file loads only when it runs, as candidate-test discovery reads it."""

    # What `import_module` loads, directly or through a same-file loader.
    modules: frozenset[str]
    # What the file runs with `-m`, as written.
    programs: frozenset[str]
    # Whether a call loads a module by a name the file does not write out.
    unnamed: bool


def loads_at_run_time(
    tree: ast.Module,
    package: str,
    nodes: Sequence[ast.AST] | None = None,
    budget: ReadingBudget | None = None,
) -> RunTimeLoads:
    """The modules a file loads by name and runs, resolved against its `package`.

    A private same-file loader's own calls name their module through its parameters, so they
    are read at each call in the file that passes them; a public one may be called from any
    file. A call left with a name known only when it runs is unnamed. `nodes` is every node of
    `tree`, for a caller that walked it already. Past `budget`, it raises `AstResourceLimit`.
    """
    walked = list(ast.walk(tree)) if nodes is None else nodes
    dynamic = _DynamicImports(tree, package, budget or ReadingBudget())
    modules, _ = dynamic.scan(walked, {})
    inside = {
        id(node)
        for statement in tree.body
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef))
        and statement.name in dynamic.loaders
        and statement.name.startswith("_")
        for node in ast.walk(statement)
    }
    unnamed = any(
        (
            _loads_module(node)
            or (isinstance(node.func, ast.Name) and node.func.id in dynamic.loaders)
        )
        and not dynamic.load(node)[0]
        for node in walked
        if isinstance(node, ast.Call) and id(node) not in inside
    )
    return RunTimeLoads(modules=frozenset(modules), programs=_modules_run(walked), unnamed=unnamed)


def _all_imported(tests: Iterable[IndexedTest]) -> frozenset[str]:
    """What a file's tests import between them: most often one set, which they share."""
    first, *others = {test.imports for test in tests} or {frozenset[str]()}
    return first.union(*others) if others else first


def _with_full_names(
    path: str, tests: list[IndexedTest], layout: SourceLayout, budget: ReadingBudget
) -> list[IndexedTest]:
    """A file's tests with what it imports and runs named in full, as `layout` finds it, or an
    `AstResourceLimit` when that would take more than `budget`."""

    def named() -> Iterator[str]:
        for names in {shared for test in tests for shared in (test.imports, test.modules_run)}:
            yield from names
        for bound in {test.bound for test in tests}:
            yield from (target for _, target in bound)

    homes = layout.homes(path, named())
    if not homes:
        return tests
    budget.spend(len(homes), max(map(len, homes.values())))
    full = {name: f"{home}.{name}" for name, home in homes.items()}

    # Once for the tests that share a set, which they go on sharing.
    @cache
    def in_full(names: frozenset[str]) -> frozenset[str]:
        return frozenset(full.get(name, name) for name in names)

    @cache
    def bound_in_full(bound: frozenset[tuple[str, str]]) -> frozenset[tuple[str, str]]:
        return frozenset((name, full.get(target, target)) for name, target in bound)

    return [
        replace(
            test,
            imports=in_full(test.imports),
            modules_run=in_full(test.modules_run),
            bound=bound_in_full(test.bound),
        )
        for test in tests
    ]


def build_test_index(repo: GitRepository, head_commit: str, config: WeaverConfig) -> TestIndex:
    by_file: dict[str, list[IndexedTest]] = {}
    incomplete = False
    warnings: list[str] = []
    try:
        repository_files = repo.list_files(head_commit)
    except WeaverError:
        return TestIndex(
            tests=[],
            incomplete=True,
            warnings=["Candidate test file discovery exceeded a safe Git boundary."],
        )
    test_paths = sorted(
        path
        for path in repository_files
        if not exclusion_reason(path)
        and not any(glob_matches(path, pattern) for pattern in config.paths.exclude)
        and (is_test_support_path(path, config.paths.test_roots) or has_test_module_name(path))
    )
    if len(test_paths) > MAX_TEST_INDEX_FILES:
        incomplete = True
        warnings.append(
            f"Candidate test indexing was capped at {MAX_TEST_INDEX_FILES} files; mapping is incomplete."
        )
        test_paths = test_paths[:MAX_TEST_INDEX_FILES]
    entries = repo.tree_entries(head_commit, test_paths)
    eligible_entries = {
        path: entry for path, entry in entries.items() if entry.mode not in {"120000", "160000"}
    }
    blob_text = repo.read_blob_objects(
        {entry.object_id for entry in eligible_entries.values()},
        config.rules.max_file_bytes,
        max_total_bytes=MAX_TEST_INDEX_BYTES,
    )
    indexed_bytes = 0
    names = MAX_NAMES_PER_TEST_INDEX
    deadline = time.monotonic() + TEST_INDEX_TIMEOUT_SECONDS
    for path in test_paths:
        entry = eligible_entries.get(path)
        source = blob_text.get(entry.object_id) if entry else None
        if source is None:
            incomplete = True
            warnings.append(
                "At least one candidate test file exceeded bounded source limits or was not "
                "regular UTF-8 text."
            )
            continue
        source_bytes = len(source.encode("utf-8"))
        if indexed_bytes + source_bytes > MAX_TEST_INDEX_BYTES:
            incomplete = True
            warnings.append(
                "Candidate test indexing reached its aggregate byte cap; mapping is incomplete."
            )
            break
        indexed_bytes += source_bytes
        budget = ReadingBudget(min(names, MAX_NAMES_PER_TEST_FILE), deadline)
        room = budget.names
        try:
            by_file[path] = _index_source(path, source, budget)
            names -= room - budget.names
        except READING_ERRORS as exc:
            incomplete = True
            if time.monotonic() >= deadline or (
                budget.names < 0 and room < MAX_NAMES_PER_TEST_FILE
            ):
                # What the files before it took, rather than the file, leaves it no room.
                warnings.append(INDEX_CUT_SHORT)
                break
            warnings.append(
                f"Candidate test file '{shown_name(path)}' exceeded the bounds for reading it; "
                "mapping is incomplete."
                if isinstance(exc, (AstResourceLimit, MemoryError, RecursionError))
                else f"Could not parse candidate test file '{shown_name(path)}'; mapping is "
                "incomplete."
            )
    layout = SourceLayout.of(
        repository_files,
        {path: _all_imported(tests) for path, tests in by_file.items()},
        lambda path: is_product_module(path, config),
    )
    if layout.incomplete:
        incomplete = True
        warnings.append(
            "Finding the directories that tests import from exceeded its bound; mapping is "
            "incomplete."
        )
    budget = ReadingBudget(names, deadline)
    for path, tests in by_file.items() if layout.found else ():
        try:
            by_file[path] = _with_full_names(path, tests, layout, budget)
        except AstResourceLimit:
            incomplete = True
            warnings.append(INDEX_CUT_SHORT)
            break
    return TestIndex(
        tests=sorted(
            (test for tests in by_file.values() for test in tests),
            key=lambda item: (item.path, item.symbol),
        ),
        incomplete=incomplete,
        warnings=sorted(set(warnings)),
        layout=layout,
    )


def _as_module(path: str) -> str:
    """The path a changed file is named by: a package's `__init__.py` as the package's own
    file, `src/shop/__init__.py` as `src/shop.py`, and the repository's as the root package,
    `""`. Tests name a package, never its `__init__`."""
    pure = PurePosixPath(path)
    if pure.name != "__init__.py":
        return path
    return "" if pure.parent == PurePosixPath(".") else f"{pure.parent}.py"


def _distinctive_stem(path: str) -> str | None:
    """A changed file's stem when it is specific enough to name its module in a test.

    Handler-per-module code exports one generic symbol from every file — `HANDLER`, `main`,
    `run` — so the changed symbol cannot find its tests, while the tests name the module:
    `test_register_cooked_meal_rollback` calls `register_cooked_meal(...)`. A multi-word stem
    is that specific; a single word such as `store` or `base` turns up in tests about anything,
    and private or dunder modules (`_common`, `__main__`) are not named by tests at all. A
    package's `__init__.py` is named by its package.
    """
    stem = PurePosixPath(_as_module(path)).stem.casefold()
    if stem.startswith("_") or "_" not in stem:
        return None
    return stem


@lru_cache(maxsize=65536)
def _words(text: str) -> frozenset[str]:
    """The words of identifiers and paths: `JsonFridgeRepository.load_entries` reads json,
    fridge, repository, load, and entries."""
    folded = CAMEL_BOUNDARY_RE.sub("_", text).casefold()
    return frozenset(
        word
        for word in WORD_SPLIT_RE.split(folded)
        if len(word) > 2 and word not in SUBJECT_STOP_WORDS
    )


def _subject_words(path: str, symbol: str) -> frozenset[str]:
    """The words of what changed: its class, its function, and its module, a package's own
    for an `__init__.py`. A dunder or `<module>` says nothing about it, and neither does a
    function named by one word, `run` or `_uses`: the word turns up in test names about
    anything, as the name signal also holds. A class named by one, `Dish`, is a noun of the
    code's own."""
    parts = [
        part
        for part in symbol.split(".")
        if part != "<module>" and not (part.startswith("__") and part.endswith("__"))
    ]
    if parts and not parts[-1].lstrip("_")[:1].isupper() and len(_words(parts[-1])) == 1:
        parts.pop()
    return _words(" ".join([*parts, PurePosixPath(_as_module(path)).stem]))


def _name_words(name: str) -> str | None:
    """A changed symbol's name as the snake_case words a test name spells it in.

    `RunArgs` and `_run_args` both read `run_args`. A dunder such as `__init__` reads as
    nothing, since `init` in a test name is about something else, and so does a synthetic name
    such as `<module>`.
    """
    words = bare_name(CAMEL_BOUNDARY_RE.sub("_", name))
    return words if words.isidentifier() and not words.startswith("_") else None


def _same_place(source_parts: Sequence[str], test_parts: Sequence[str]) -> bool:
    """Whether a module's directories and a test's agree, as far as both name any."""
    source = [item for item in source_parts if item not in SOURCE_ROOTS]
    test = [item for item in test_parts if item not in TEST_DIRECTORIES]
    return not source or not test or source[-2:] == test[-2:]


@lru_cache(maxsize=16384)
def _mirrored(source_path: str, test_path: str, home: str = "") -> bool:
    """Whether a test file is named after a module and in its place among the tests.

    `home` is the directory the tests import the module from, as `SourceLayout.home_of` gives it.
    It is no part of the module's place, as `src` is none, and neither are the directories that
    hold both it and the test: `packages/core/tests/test_gate.py` mirrors
    `packages/core/src/core/gate.py`.
    """
    source = PurePosixPath(_as_module(source_path))
    test = PurePosixPath(test_path)
    # A test file names a module without the underscores that make it private or special:
    # `test_common.py` for `_common.py`, `test_main.py` for `__main__.py`.
    source_stem = source.stem.strip("_")
    test_stem = test.stem.removeprefix("test_").removesuffix("_test")
    if source_stem != test_stem:
        return False
    source_parts, test_parts = source.parent.parts, test.parent.parts
    if _same_place(source_parts, test_parts):
        return True
    above = PurePosixPath(home).parts
    shared = 0
    while shared < min(len(above), len(test_parts)) and above[shared] == test_parts[shared]:
        shared += 1
    return bool(above) and _same_place(source_parts[len(above) :], test_parts[shared:])


def _is_private(name: str) -> bool:
    return name.startswith("_") and not (name.startswith("__") and name.endswith("__"))


def _route_pattern(route: str) -> re.Pattern[str]:
    """A route template as a pattern for the paths a test requests: each `{parameter}` one
    segment, after any base path the API is served under, and before any query."""
    if route == "/":
        return re.compile(r"/(?:[?#].*)?")
    segments = (
        r"[^/?#]+" if segment.startswith("{") and segment.endswith("}") else re.escape(segment)
        for segment in route.split("/")
    )
    return re.compile(r"(?:/[^?#]*)?" + "/".join(segments) + r"/?(?:[?#].*)?")


def _route_candidates(
    candidate: SemanticCandidate, tests: list[IndexedTest], limit: int
) -> list[CandidateTest]:
    """The tests that request an API operation's route, and more strongly those that also call
    its HTTP method by name, as `client.get(...)`.

    A change to a reusable schema names no route, and gets no candidate: which operations use
    it is not followed through `$ref`.
    """
    match = OPERATION_SYMBOL_RE.fullmatch(candidate.symbol)
    if match is None:
        return []
    method, pattern = match.group(1).lower(), _route_pattern(match.group(2))
    found: list[CandidateTest] = []
    for test in tests:
        if not any(pattern.fullmatch(route) for route in test.routes):
            continue
        called = test.reach_attributes & HTTP_METHOD_NAMES
        # One that calls only other methods requests the route for another operation.
        if called and method not in called:
            continue
        reasons = ["requests the changed operation's route"]
        score = 0.55
        if method in called:
            score += 0.25
            reasons.append(f"calls `{method}`")
        found.append(
            CandidateTest(
                path=test.path, symbol=test.symbol, match_score=score, match_reasons=reasons
            )
        )
    found.sort(key=lambda item: (-item.match_score, item.path, item.symbol))
    return found[:limit]


def _config_candidates(
    candidate: SemanticCandidate, tests: list[IndexedTest], limit: int
) -> list[CandidateTest]:
    """The tests that name a changed configuration key: its last name when that is several
    words, `max_retries` or `maxRetries`, which tests about something else rarely use, and more
    strongly with every other name of its path, `database.pool`; or, for a last name of one
    word, every name of a path of several, `database` and `timeout`.

    A key of one word alone, `timeout`, names no test: the word turns up in tests of anything.
    """
    parts = candidate.symbol.split(".")
    names = {bare_name(part) for part in parts if TOKEN_RE.fullmatch(part)}
    leaf = parts[-1]
    distinctive = TOKEN_RE.fullmatch(leaf) is not None and "_" in (_name_words(leaf) or "")
    whole_path = len(parts) > 1 and all(TOKEN_RE.fullmatch(part) for part in parts)
    found: list[CandidateTest] = []
    for test in tests:
        uses_path = whole_path and names <= test.body_identifiers
        if distinctive and bare_name(leaf) in test.body_identifiers:
            reasons = ["uses the changed key's name"]
            score = 0.55
            if uses_path:
                reasons.append("and every name of its path")
                score += 0.2
        elif uses_path:
            reasons = ["uses every name of the changed key's path"]
            score = 0.45
        else:
            continue
        found.append(
            CandidateTest(
                path=test.path, symbol=test.symbol, match_score=score, match_reasons=reasons
            )
        )
    found.sort(key=lambda item: (-item.match_score, item.path, item.symbol))
    return found[:limit]


def map_candidate_tests(
    candidates: list[SemanticCandidate],
    index: TestIndex,
    config: WeaverConfig,
    graph: CallGraph | None = None,
    history: ChangeHistory | None = None,
    executed: Mapping[int, Executed] | None = None,
    own: Mapping[tuple[str, str], bool] | None = None,
) -> dict[int, list[CandidateTest]]:
    """Return capped static candidates; terminology alone can never create a match.

    With ``graph``, a test is followed from the modules it imports or runs through every call
    their symbols make, into other modules through their imports, to the changed symbols it
    reaches, which no name or import in the test shows. A test that reaches a class may hold
    one of its instances, and reaches the methods it calls on it by name. With ``history``, a
    test file that kept changing in the same commits as a module is evidence about it. With
    ``executed``, by candidate position, a test a coverage report says ran the candidate's
    changed lines is a candidate for it, whatever its name, imports, or calls show. ``own``
    holds the tests the analyzed change adds or edits, as `changed_tests` finds them: among equal
    scores, they come right after the tests whose body spells the symbol's name, and the cap
    keeps places for them (see `with_own_tests`).

    Past `MAX_TEST_ENTRIES` the tests not yet followed are followed no further, and past
    `MAPPING_TIMEOUT_SECONDS` the candidates left get no test; either leaves ``index`` incomplete,
    with a warning.
    """
    result: dict[int, list[CandidateTest]] = {}
    own = own or {}
    tests = index.tests
    budget = ReadingBudget(MAX_TEST_ENTRIES, time.monotonic() + MAPPING_TIMEOUT_SECONDS)
    cut_short = False

    def cut() -> None:
        nonlocal cut_short
        if not cut_short:
            cut_short = True
            index.incomplete = True
            index.warnings.append(MAPPING_CUT_SHORT)

    def in_time(items: Iterable[_Item]) -> Iterator[_Item]:
        """Each of `items` while there is time for another."""
        for item in items:
            if time.monotonic() >= budget.deadline:
                cut()
                return
            yield item

    def in_bounds(found: Iterable[_Item]) -> frozenset[_Item]:
        """All that a search finds, or nothing when it reaches a bound: what it had found by then
        would be another part of it in the next run."""
        try:
            budget.check()
            items = frozenset(found)
            budget.spend(len(items))
        except AstResourceLimit:
            cut()
            return frozenset()
        return items

    # Every signal below is resolved into a set of test positions, memoized on the only input
    # it actually depends on. A candidate then scores just the union of its structural hits
    # instead of the whole index, and repeated paths, modules, symbols, and categories — which
    # dominate a real diff — each cost one pass rather than one per (candidate, test) pair.
    tests_by_mapping: list[frozenset[int]] = [
        frozenset(
            position
            for position, test in enumerate(tests)
            if any(glob_matches(test.path, pattern) for pattern in mapping.tests)
        )
        for mapping in config.mapping
    ]
    body_identifier_positions: dict[str, set[int]] = defaultdict(set)
    body_name_positions: dict[str, set[int]] = defaultdict(set)
    run_positions: dict[str, set[int]] = defaultdict(set)
    # The tests that import each name. A file imports for all of its tests, so that matching the
    # names once each, not once for every test, costs a pass over the few there are.
    importing: dict[str, list[int]] = defaultdict(list)
    # Every attribute a test's code uses, with its same-file helpers': a method it calls on an
    # instance shows only as one.
    attribute_positions: dict[str, set[int]] = defaultdict(set)
    all_tokens_by_test: list[frozenset[str]] = []
    for position, test in enumerate(tests):
        all_tokens_by_test.append(test.name_tokens | test.body_tokens)
        for attribute in test.reach_attributes:
            attribute_positions[attribute].add(position)
        for identifier in test.body_identifiers:
            body_identifier_positions[identifier].add(position)
        for spelling in test.body_names:
            body_name_positions[spelling].add(position)
        for module_run in test.modules_run:
            run_positions[module_run.casefold()].add(position)
        for name in test.imports:
            importing[name].append(position)
    # Changed modules and symbols are matched by name, regardless of case.
    spellings: dict[str, list[str]] = defaultdict(list)
    for name in importing:
        spellings[name.casefold()].append(name)
    # ``imported.endswith(f".{symbol}")`` is an exact match on a dotted import's last segment,
    # so it indexes directly.
    by_leaf: dict[str, list[str]] = defaultdict(list)
    for folded in spellings:
        _, dot, leaf = folded.rpartition(".")
        if dot:
            by_leaf[leaf].append(folded)

    def importers(names: Iterable[str]) -> frozenset[int]:
        """The tests that import any of some folded names."""
        return frozenset(
            position
            for folded in names
            for name in spellings.get(folded, ())
            for position in importing[name]
        )

    @cache
    def mapped_for(source_path: str) -> frozenset[int]:
        matched: set[int] = set()
        for mapping_index, mapping in enumerate(config.mapping):
            if glob_matches(source_path, mapping.source):
                matched |= tests_by_mapping[mapping_index]
        return frozenset(matched)

    positions_by_path: dict[str, list[int]] = defaultdict(list)
    for position, test in enumerate(tests):
        positions_by_path[test.path].append(position)

    @cache
    def co_changed_for(source_path: str) -> Mapping[int, tuple[int, int]]:
        """The tests whose file changed with a module in the commits up to the base, each with
        how many of them changed both, and how many changed the module."""
        if history is None:
            return {}
        touching = [files for files in history.commits if source_path in files]
        together = Counter(
            path for files in touching for path in files if path in positions_by_path
        )
        return {
            position: (count, len(touching))
            for path, count in together.items()
            if count >= MIN_CO_CHANGES
            for position in positions_by_path[path]
        }

    @cache
    def mirrored_for(source_path: str) -> frozenset[int]:
        home = index.layout.home_of(source_path)
        return frozenset(
            position
            for position, test in enumerate(tests)
            if _mirrored(source_path, test.path, home)
        )

    @cache
    def module_imported_for(module: str) -> frozenset[int]:
        module_prefix = f"{module}."
        module_suffix = f".{module}"
        return importers(
            imported
            for imported in spellings
            if imported == module
            or imported.startswith(module_prefix)
            or imported.endswith(module_suffix)
        )

    @cache
    def file_words(path: str) -> frozenset[str]:
        return _words(PurePosixPath(path).stem)

    @cache
    def neighbour_words(directory: str) -> tuple[int, Mapping[str, int]]:
        """How many symbols the modules of a directory hold in the call graph, and how many of
        those name each word, to tell a word that singles out a symbol from one its neighbours
        share: every repository of `meal-manager` is `Json`, and one is about dishes."""
        counts: dict[str, int] = defaultdict(int)
        total = 0
        for path, module in graph.modules.items() if graph is not None else ():
            if str(PurePosixPath(path).parent) == directory:
                for qualified in module.symbols:
                    total += 1
                    for word in _subject_words(path, qualified):
                        counts[word] += 1
        return total, counts

    @cache
    def located(name: str) -> tuple[str, list[str]] | None:
        budget.check()
        return graph.locate(name) if graph is not None else None

    def resolved(name: str) -> Node | None:
        budget.check()
        return graph.resolve(name) if graph is not None else None

    def instances(name: str) -> frozenset[Node]:
        budget.check()
        return graph.instances(name) if graph is not None else frozenset()

    @cache
    def init_imported_for(path: str) -> frozenset[int]:
        """The tests that import a package's `__init__.py`: the package itself, or a name it
        binds, which the call graph locates in it.

        Importing one of the package's modules, `src.repositories.json_fridge`, runs the
        `__init__.py` too, as loading any module runs what it imports, which no test counts.
        Counted, every integration test of `meal-manager` imported `src/__init__.py`, and with
        category terminology outranked the unit tests of `atomic_write_json` it defines.
        """
        return in_bounds(
            position
            for name, positions in importing.items()
            if (found := located(name)) is not None and found[0] == path
            for position in positions
        )

    @cache
    def package_imported_for(module: str) -> frozenset[int]:
        return importers(module[:end] for end, mark in enumerate(module) if mark == ".")

    @cache
    def ran_for(module: str) -> frozenset[int]:
        # `python -m pkg` runs `pkg/__main__.py`, which no import reaches. Running any other
        # module relates a test to all of its symbols, as coarsely as an import already does.
        if not module.endswith(".__main__"):
            return frozenset()
        return frozenset(run_positions.get(module.removesuffix(".__main__"), ()))

    @cache
    def nodes_of(path: str, symbols: frozenset[str]) -> tuple[Node, ...]:
        """Symbols of a module that share a name, one object each for all the tests that start
        from them."""
        return tuple((path, symbol) for symbol in symbols)

    def starting(position: int) -> Iterator[Node]:
        if graph is None:
            return
        test = tests[position]
        paths: set[str] = set()
        for imported_name in test.imports:
            if (found := located(imported_name)) is not None:
                paths.add(found[0])
            # `from shop import Cart` names a class that `shop/__init__.py` only re-exports. The
            # file imports it for all of its tests, and only those that use it start from it.
            if bare_name(imported_name.rpartition(".")[2]) in test.reach_names and (
                symbol := resolved(imported_name)
            ):
                yield symbol
        for path in paths:
            budget.check()
            yield from nodes_of(path, TOP_LEVEL_CODE)
            for name in test.reach_names:
                if symbols := graph.named(path, name):
                    yield from nodes_of(path, symbols)
        # `list_fridge = _load_handler("list_fridge")` is the module's `HANDLER` by another name,
        # and `_repos_mod.JsonFridgeRepository` the class `_repos_mod`'s module re-exports.
        bound = dict(test.bound)
        for name, target in bound.items():
            if bare_name(name) in test.reach_names and (symbol := resolved(target)):
                yield symbol
        for chain in test.reach_chains:
            root, _, rest = chain.partition(".")
            if root in bound and (symbol := resolved(f"{bound[root]}.{rest}")):
                yield symbol
        for program in test.modules_run:
            found = located(f"{program}.__main__")
            if found is not None and not found[1]:
                yield found[0], "<module>"

    @cache
    def entries_of(position: int) -> frozenset[Node]:
        """The symbols a test starts from: what it names in each module it imports, and the
        top-level code of every module it imports or runs, which loading executes."""
        return in_bounds(starting(position))

    def holding(position: int) -> Iterator[Node]:
        if graph is None:
            return
        test = tests[position]
        bound = dict(test.bound)
        for name, target in bound.items():
            if bare_name(name) in test.reach_names:
                yield from instances(target)
        for chain in test.reach_chains:
            root, _, rest = chain.partition(".")
            if root in bound:
                yield from instances(f"{bound[root]}.{rest}")

    @cache
    def held_of(position: int) -> frozenset[Node]:
        """The classes of the module-level instances a test reads, as `_dii_mod._store`."""
        return in_bounds(holding(position))

    @cache
    def tests_at(of: Callable[[int], frozenset[Node]]) -> dict[Node, list[int]]:
        """The tests by each symbol that `entries_of` or `held_of` gives them, so that what
        thousands of classes lead to is not looked for in every test."""
        found: dict[Node, list[int]] = defaultdict(list)
        for position in range(len(tests)):
            for node in of(position):
                found[node].append(position)
        return found

    @cache
    def started() -> frozenset[Node]:
        """The symbols that some test starts from."""
        return frozenset(tests_at(entries_of))

    def starting_from(symbols: frozenset[Node]) -> set[int]:
        """The tests that start from any of some symbols."""
        by_symbol = tests_at(entries_of)
        return set[int]().union(*(by_symbol[node] for node in symbols & started()))

    @cache
    def class_reachers(cls: Node) -> frozenset[int]:
        """The tests that may hold an instance of a class: they reach it through calls, which
        make or return one, or read a module-level variable holding one. Loading the module
        that makes one at import hands the test none."""
        callers = graph.callers(cls) if graph is not None else frozenset()
        return in_bounds(starting_from(callers).union(tests_at(held_of).get(cls, ())))

    def reaching_through(symbols: frozenset[Node], path: str, local: frozenset[int]) -> set[int]:
        """The tests that start from any of some symbols. One related to a module by its file,
        not its imports, starts from what it names there."""
        return starting_from(symbols).union(
            position
            for position in local
            if any(
                (path, symbol) in symbols
                for name in tests[position].reach_names
                for symbol in (graph.named(path, name) if graph else ())
            )
        )

    @cache
    def named_for(words: str) -> frozenset[int]:
        # Whole words only: `register_cooked_meal` names `test_register_cooked_meal_rollback`,
        # but `cooked_meal` must not match `test_uncooked_meals`.
        marker = f"_{words}_"
        return frozenset(
            position
            for position, test in enumerate(tests)
            if marker in f"_{test.symbol.rsplit('.', 1)[-1].casefold()}_"
        )

    @cache
    def name_signals(name: str) -> tuple[frozenset[int], frozenset[int], frozenset[int]]:
        """The tests whose body uses a name, those named after it, and those whose body spells
        it in its own case."""
        # Whole identifiers: by its words, `run` was in the body of every test that called
        # `run_args_from(...)`, and every test name was in its own body through the `def` line.
        key = bare_name(name)
        bodied = frozenset(body_identifier_positions.get(key, ())) if key else frozenset()
        written = _as_written(name)
        spelled = frozenset(body_name_positions.get(written, ())) if written else frozenset()
        # Whole words in sequence, as for a module: by single words, a compound name such as
        # `pr_number` could never match `test_pr_number_rejects_zero`.
        words = _name_words(name)
        named = named_for(words) if words else frozenset()
        if words and "_" not in words:
            # A single word turns up in test names about something else — `run` in
            # `test_evaluate_gets_its_options_as_run_args` — so it names the symbol only in a
            # test whose body uses the symbol too.
            named = named & bodied
        return bodied, named, spelled

    @cache
    def terminology_for(category: BehaviorCategory) -> frozenset[int]:
        terms = CATEGORY_PROFILES[category].test_terms
        return frozenset(
            position for position, tokens in enumerate(all_tokens_by_test) if terms & tokens
        )

    for candidate_index, candidate in in_time(enumerate(candidates)):
        # A change to an API schema reaches tests through the routes they request, and one to a
        # configuration file through the names of the key they use, not through Python imports
        # or calls.
        if not candidate.path.endswith(".py"):
            documented = (
                _config_candidates
                if candidate.evidence[0].kind.startswith("config_")
                else _route_candidates
            )
            result[candidate_index] = documented(
                candidate, tests, config.rules.max_candidate_tests_per_obligation
            )
            continue
        name = candidate.symbol.rsplit(".", 1)[-1]
        symbol_token = name.casefold()
        module = importable_name(candidate.path).casefold()
        mapped = mapped_for(candidate.path)
        mirrored = mirrored_for(candidate.path)
        co_changed = co_changed_for(candidate.path)
        co_changing = set(co_changed)
        ran_changed = executed.get(candidate_index) if executed else None
        executing = set(ran_changed.tests) if ran_changed else set()
        empty: set[int] = set()
        imported = (
            init_imported_for(candidate.path)
            if PurePosixPath(candidate.path).name == "__init__.py"
            else module_imported_for(module)
        ) | (importers(by_leaf.get(symbol_token, ())) if symbol_token else empty)
        # Importing a package reaches a module in it only if something along the way imports
        # that module. Counted as a direct import, `from distiller import cli` imported every
        # module of `distiller`, and with category terminology alone a test crossed the
        # threshold for modules it never touches. It now confirms a test name, never alone.
        package = package_imported_for(module) - imported
        ran = ran_for(module)
        body_key = bare_name(name)
        bodied, named, spelled = name_signals(name)
        # Top-level code is no name a test can use, but the variables its changed assignments
        # write to are: a test reading `CODE_ROOTS` is about the tuple that gained an entry,
        # where the rest of its file only imports the module.
        changed_name = "symbol token"
        if candidate.symbol == "<module>" and candidate.assigned_names:
            changed_name = "module variable"
            for variable in sorted(candidate.assigned_names):
                variable_bodied, variable_named, variable_spelled = name_signals(variable)
                bodied |= variable_bodied
                named |= variable_named
                spelled |= variable_spelled
        stem = _distinctive_stem(candidate.path)
        module_named = named_for(stem) if stem else empty
        # The body only confirms a test already named after the module. On its own a module
        # mention is everywhere — this suite writes `mcp_server.X` in tests of anything — and
        # with the package-import rule it promoted unrelated tests over the real ones.
        module_bodied = module_named & body_identifier_positions.get(stem, empty) if stem else empty
        in_graph = (
            graph is not None
            and candidate.path in graph.modules
            and candidate.symbol in graph.modules[candidate.path].symbols
        )
        reaching: set[int] = set()
        # The tests that call the symbol itself rather than something that calls it.
        direct: set[int] = set()
        # The tests that reach it through calls. The others only load a module whose top-level
        # code names it, as a table of functions does, which runs it only once something calls
        # the code that reads the table.
        called: set[int] = set()
        if graph is not None and in_graph:
            node = (candidate.path, candidate.symbol)
            ancestors = graph.reaching(node)
            local = mapped | mirrored
            reaching = reaching_through(ancestors, candidate.path, local)
            called = reaching & reaching_through(graph.callers(node), candidate.path, local)
            # They start from it, naming it in a module they import, through a helper too, or
            # call it on an instance of a class they make or name themselves or read from a
            # module-level variable: `repo = JsonFridgeRepository(path); repo.load_entries()`.
            # A mention in their text is no call: a message saying "resolve" and a path ending
            # in `__init__.py` name no method, and neither does `.resolve()` on a path in a test
            # that reaches the class only deep inside what it calls.
            direct = {
                position
                for position in reaching
                if node in entries_of(position)
                or (position in local and body_key in tests[position].reach_names)
            }
            if node in graph.methods:
                receivers = graph.receivers(node)
                direct.update(
                    position
                    for position in attribute_positions.get(body_key, empty)
                    if not receivers.isdisjoint(entries_of(position))
                    or not receivers.isdisjoint(held_of(position))
                )
            # `cart = make_cart(); cart.total()`: a test that reaches a class through its calls
            # and uses a method's name as an attribute reaches the method. Only the classes its
            # own entries reach count, not those of the methods it reaches this way.
            for method in in_time(ancestors & graph.methods):
                callers = (
                    attribute_positions.get(bare_name(method[1].rpartition(".")[2]), empty)
                    - reaching
                )
                for receiver in in_time(graph.receivers(method)) if callers else ():
                    holders = callers & class_reachers(receiver)
                    reaching |= holders
                    called |= holders
        related = mapped | mirrored | imported | ran | co_changing
        if candidate.symbol == "<module>":
            # Loading a module runs its top-level code, which the import or run already counted,
            # and loading it through other modules is true of nearly every test.
            reached = reached_elsewhere = empty
        else:
            reached = reaching & related
            reached_elsewhere = reaching - related
        # A mention in the body and a reach are one piece of evidence, that the test exercises
        # the symbol, and the reach is the stronger, so it replaces the mention. A test calling
        # the symbol directly used to keep its mention, 0.10, below one reaching the symbol
        # through other calls, 0.15, while a reach from afar added to the mention.
        mentioned = bodied - reached - reached_elsewhere
        # Reaching the module through another is what importing its package could only suggest,
        # so the package import adds nothing more to such a test.
        package -= reached_elsewhere
        terminology = terminology_for(candidate.category)
        # Category words confirm a test tied to the change itself: one named after the symbol
        # or its module, one that calls the symbol, or one that only its file ties to the
        # change. A test reaching the symbol through other calls is about what it calls, and
        # its words describe that. Counted, they had end-to-end tests outrank a unit test that
        # imports the module and reaches the symbol, and tests reaching `atomic_write_json`
        # through a repository's `save` outrank the tests that call it.
        terminology -= (reached | reached_elsewhere) - (named | module_named | direct)
        ranked: list[_Ranked] = []
        # A mapping, a mirrored name, an import, a run, or a package is evidence about a test
        # file, shared by every test in it, so it cannot single out the tests that exercise the
        # changed symbol. Tests matched by it alone stand as their file: one `cli.py` helper got
        # the first five of eight tests in `test_cli.py`, alphabetically, as five candidates.
        specific = named | bodied | module_named | reached | reached_elsewhere | executing
        by_file: dict[str, list[_Ranked]] = defaultdict(list)
        # Only a structural hit can produce a candidate, so tests outside this union would
        # score identically to being skipped. Terminology alone never clears the threshold.
        structural = (
            mapped
            | mirrored
            | imported
            | package
            | ran
            | named
            | bodied
            | module_named
            | reached_elsewhere
            | co_changing
            | executing
        )
        if (
            graph is not None
            and in_graph
            and not graph.incomplete
            and not cut_short
            and _is_private(name)
            and not graph.modules[candidate.path].symbols[candidate.symbol].decorated
            and not (reaching or bodied or named)
            and (related or starting_from(graph.reaching((candidate.path, "<module>"))))
        ):
            # A private helper is called only through its own module. When tests load the
            # module and none reaches or names the helper, neither their file nor a test named
            # after the module is evidence that it is tested; only a configured mapping counts,
            # and a run the coverage report saw. A graph cut short by its bounds rules nothing
            # out.
            structural = mapped | executing
        for test_position in sorted(structural):
            test = tests[test_position]
            score = 0.0
            reasons: list[str] = []
            # A candidate on its own, and the strongest evidence of all: the coverage report
            # saw the test run the changed lines, which no name, import, or call need show.
            if ran_changed is not None and test_position in executing:
                lines = ran_changed.tests[test_position]
                score += 0.65 if lines >= ran_changed.measured else 0.55
                reasons.append(executed_reason(lines, ran_changed.measured))
            if test_position in mapped:
                score += 0.30
                reasons.append("explicit configured mapping")
            if test_position in mirrored:
                score += 0.25
                reasons.append("mirrored source/test path")
            # A candidate on its own: the test's file kept changing with the module, whatever its
            # name or imports say, and more often counts for more.
            if test_position in co_changed:
                together, touching = co_changed[test_position]
                score += 0.35 + 0.05 * min(together - MIN_CO_CHANGES, 2)
                reasons.append(
                    f"changed with {candidate.path} in {together} of its last {touching} commits"
                )
            if test_position in imported:
                score += 0.25
                reasons.append("direct module or symbol import")
            # As strong as an import: running the module is how a test reaches `__main__`.
            if test_position in ran:
                score += 0.25
                reasons.append("changed module run with python -m")
            if test_position in package:
                score += 0.15
                reasons.append("changed module's package imported")
            if test_position in named:
                score += 0.20
                reasons.append(f"changed {changed_name} in test name")
            if test_position in mentioned:
                score += 0.10
                reasons.append(f"changed {changed_name} in bounded test body")
            # More than a body mention: the test exercises the symbol through what it calls.
            if test_position in reached:
                score += 0.15
                reasons.append("changed symbol reached through calls")
            # A candidate on its own, never a strong one: static reach through an orchestrator
            # takes every branch, so a test calling `service.analyze` reaches nearly everything.
            # It stays below a test that imports the module and reaches the symbol (0.40).
            if test_position in reached_elsewhere:
                score += 0.35
                reasons.append("changed symbol reached through another module's calls")
            # As strong as a mirrored file name: the test is named after the changed module.
            if test_position in module_named:
                score += 0.25
                reasons.append("changed module named in test name")
            if test_position in module_bodied:
                score += 0.10
                reasons.append("changed module named in bounded test body")
            if test_position in terminology:
                score += 0.10
                reasons.append("behavior-category terminology")
            score = min(1.0, score)
            if score >= 0.35:
                item = _Ranked(test.path, test.symbol, round(score, 2), reasons)
                if test_position in specific:
                    ranked.append(item)
                else:
                    by_file[test.path].append(item)
        for items in by_file.values():
            best = max(items, key=lambda item: item.match_score)
            ranked.append(best if len(items) == 1 else best._replace(symbol=WHOLE_TEST_FILE))
        # Among equal scores, a test that ran more of the change, by the coverage report, comes
        # first: scores cap at 1.0, and every test that builds a model runs its validator, so a test
        # that ran one of ten changed lines tied with one that ran them all. Then a test whose body
        # spells the symbol's name is about it, while one reaching it through other calls may be
        # about anything along the way. Spelled in its own case: a mention in another case keeps
        # its score, since a test passing `--labels` exercises a changed `LABELS`, but folded, a
        # loop variable `handler` and `logging.Handler` had put three older tests that reach every
        # handler ahead of the two a change added for one handler's `HANDLER` function. Then a
        # test the change itself adds or edits, which its author wrote for what changed: through
        # `main`, the four tests of another subcommand had tied with the new test of the changed
        # one and, sharing the word `run` with `contrast_run`, pushed it past the cap. Ahead of a
        # test naming the symbol, such a test had pushed out the one test that called `judge`
        # without the arguments its change made optional.
        # Among those, one whose name or file shares more words with what
        # changed — its class, function, or module — is likelier about it:
        # `test_fridge_unreadable_file_degrades_quietly` for `JsonFridgeRepository.load_entries`,
        # and `test_add_dish_dict` for `DishRepository`. Each word weighs by how few symbols beside
        # it name it too, an inverse document frequency over the modules of its directory: counted
        # alike, `json`, in the name of every repository, had put a test of atomic JSON writes
        # before `test_add_dish_dict` for `JsonDishRepository`. Then a test reaching the symbol
        # through calls comes before one that only loads a module naming it, which may never run it:
        # `test_every_condition_site_records_its_probe` extracts symbols and loads the module whose
        # table names `_classify_condition`. Category words only break what is left, as they
        # describe a test's topic rather than the change's subject: they had ranked a session test
        # first for `DishRepository`.
        shares = (
            {
                (tests[position].path, tests[position].symbol): lines / max(ran_changed.measured, 1)
                for position, lines in ran_changed.tests.items()
            }
            if ran_changed is not None
            else {}
        )
        naming = {(tests[position].path, tests[position].symbol) for position in spelled}
        calling = {(tests[position].path, tests[position].symbol) for position in called}
        wording = {
            (tests[position].path, tests[position].symbol)
            for position in terminology_for(candidate.category)
        }
        subject = _subject_words(candidate.path, candidate.symbol)
        total, counts = neighbour_words(str(PurePosixPath(candidate.path).parent))
        # Without the graph every shared word counts once.
        weights = {
            word: math.log((1 + total) / (1 + counts.get(word, 0))) if total else 1.0
            for word in sorted(subject)
        }

        def sharing(item: _Ranked, weights: Mapping[str, float] = weights) -> float:
            """How much of what changed a test's file, class, and name have words for."""
            named = [file_words(item.path), *map(_words, item.symbol.split("."))]
            return sum(
                weight for word, weight in weights.items() if any(word in words for words in named)
            )

        ranked.sort(
            key=lambda item: (
                -item.match_score,
                -shares.get((item.path, item.symbol), 0.0),
                (item.path, item.symbol) not in naming,
                (item.path, item.symbol) not in own,
                -sharing(item),
                (item.path, item.symbol) not in calling,
                (item.path, item.symbol) not in wording,
                item.path,
                item.symbol,
            )
        )
        kept = with_own_tests(ranked, config.rules.max_candidate_tests_per_obligation, own)
        result[candidate_index] = [CandidateTest(**item._asdict()) for item in kept]
    return result
