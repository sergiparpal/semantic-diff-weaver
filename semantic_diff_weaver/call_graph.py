"""Which symbols of the analyzed repository reach which, across its modules.

Candidate mapping follows a test into the code it calls: from the modules the test imports,
through every call and reference their symbols make, and into other modules through those
modules' own imports. A test that calls `cli.main`, which calls
`messages.unexpected_failure`, reaches it although it never imports `messages`.

A call on an instance, `cart.total()`, names no class, so it is followed through the classes
the calling code knows: those it names, wherever they live, those the functions it calls are
annotated to return, those the module-level variables it uses hold, imported or not, and the
classes their instances hold in fields.

Modules are read at the head revision, starting from the ones tests import and the changed
ones and following imports from there, as untrusted source: parsed under the AST stage's
budgets, never imported or executed, and bounded like the candidate-test index.
"""

from __future__ import annotations

import time
from collections import OrderedDict, defaultdict
from collections.abc import Callable, Iterable, Mapping
from collections.abc import Set as AbstractSet
from pathlib import PurePosixPath

from .ast_diff import AstResourceLimit, ModuleReferences, SymbolReferences, module_references
from .ast_diff.limits import check_deadline
from .errors import WeaverError
from .git_diff import GitRepository
from .models import WeaverConfig
from .path_policy import exclusion_reason, glob_matches, is_test_support_path

MAX_CALL_GRAPH_FILES = 500
MAX_CALL_GRAPH_BYTES = 8 * 1024 * 1024
# How long the modules may take to read, and then, as long again, their symbols to link.
CALL_GRAPH_TIMEOUT_SECONDS = 5.0
# How many links the graph may hold: the symbols each symbol uses, and what each class, variable,
# and symbol was found to lead to on the way there. Its memory goes to them, a hundred bytes each
# or more, and they grow with the square of the symbols: eleven modules whose every function reads
# one table of functions, 300 KB, took more than three gigabytes. SQLAlchemy, the most of thirteen
# large projects, takes 670,000.
MAX_CALL_GRAPH_LINKS = 2_000_000
# How many symbols the questions asked of the linked graph may walk between them, and how many
# links take as long as one. Each question walks all that leads to a symbol, and a repository's
# configuration may have thousands of changed symbols asked about. Of 17 large projects,
# SQLAlchemy takes the most, 2,600,000 for a change of a hundred.
MAX_WALKED_SYMBOLS = 30_000_000
LINKS_PER_SYMBOL = 50
# How many symbols the answers kept for the next time may name, the oldest forgotten first. One
# about a function that 77,000 symbols reach takes four megabytes, and 1,400 such took all the
# memory there was.
MAX_KEPT_ANSWERS = 2_000_000
# How many re-exporting imports a name is followed through, as `pkg/__init__.py` does with
# `from .analyze import analyze_ast`.
MAX_REEXPORT_HOPS = 5
# How deep in packages a module is looked up by its name. Each prefix of a name is a lookup of its
# own, so that the time for all of them grew with the square of the name: a test that passes
# `import_module` one of 50,000 parts, 100 KB, took up to 44 seconds.
MAX_MODULE_PARTS = 64

Node = tuple[str, str]
"""A symbol of an indexed module: its path and qualified name."""

Variable = tuple[str, str]
"""A module-level variable of an indexed module: its path and name."""

Value = tuple[set[Node], list[tuple[Variable, list[str]]]]
"""What a variable's value gives: the nodes it names itself, and each variable it reads, with the
attributes it reads of it."""

CUT_SHORT = (
    "Following calls across modules stopped at its time or size budget; tests and connected "
    "changes that reach a change through some calls may be missing."
)

# What extraction calls a function defined in a class body, which an instance reaches by name.
METHOD_KINDS = frozenset({"method", "async_method"})


def bare_name(identifier: str) -> str:
    """An identifier casefolded and without the underscores that make it private.

    A test's `_serve(...)` helper wraps `serve`, so the two read alike. A dunder such as
    `__init__` is a protocol name rather than a word, and stays whole.
    """
    folded = identifier.casefold()
    if len(folded) > 4 and folded.startswith("__") and folded.endswith("__"):
        return folded
    return folded.strip("_")


# Directories that hold a repository's packages rather than being one.
SOURCE_ROOTS = frozenset({"src", "lib"})


def source_roots(paths: Iterable[str]) -> frozenset[str]:
    """The source roots of a repository: a `src` or `lib` with an `__init__.py` is a package."""
    files = set(paths)
    return frozenset(root for root in SOURCE_ROOTS if f"{root}/__init__.py" not in files)


def importable_name(path: str, roots: frozenset[str] = SOURCE_ROOTS) -> str:
    """The dotted name code imports a file by.

    `src/distiller/cli.py` is `distiller.cli`, and a package's `__init__.py` is the package.
    A `src` that is a package itself, as `meal-manager`'s is, keeps its name: `src/dish.py` is
    `src.dish`, the module that `from .. import dish` in `src/handlers` climbs to.
    """
    parts = list(PurePosixPath(path).with_suffix("").parts)
    if parts and parts[0] in roots:
        parts = parts[1:]
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def package_of(path: str, roots: frozenset[str] = SOURCE_ROOTS) -> str:
    """The package a file's relative imports resolve against."""
    name = importable_name(path, roots)
    return name if PurePosixPath(path).name == "__init__.py" else name.rpartition(".")[0]


def module_locator(paths: Iterable[str], roots: frozenset[str]) -> dict[str, str]:
    """Importable name to path; the first path in order wins a shared name.

    Case counts, as it does for Python's imports: `shop.Cart` is what `shop/__init__.py` binds,
    perhaps a class it re-exports, and never the module `shop/cart.py`. A module under a `src`
    package is also found by its name without `src`, after every other name.
    """
    ordered = sorted(paths)
    located: dict[str, str] = {}
    for names in (roots, SOURCE_ROOTS):
        for path in ordered:
            located.setdefault(importable_name(path, names), path)
    return located


def _closure(node: Node, edges: Mapping[Node, AbstractSet[Node]]) -> frozenset[Node]:
    """`node` and everything its edges lead to, transitively."""
    return _walk((node,), edges)[0]


def _walk(
    nodes: Iterable[Node], edges: Mapping[Node, AbstractSet[Node]]
) -> tuple[frozenset[Node], int]:
    """`nodes` and everything their edges lead to, transitively, in one walk, and what it took, as
    `MAX_WALKED_SYMBOLS` counts it."""
    seen = set(nodes)
    pending = list(seen)
    links = 0
    while pending:
        if following := edges.get(pending.pop()):
            links += len(following)
            new = following - seen
            seen |= new
            pending.extend(new)
    return frozenset(seen), len(seen) + links // LINKS_PER_SYMBOL


def locate_module(located: Mapping[str, str], dotted: str) -> tuple[str, list[str]] | None:
    """The file a dotted name's longest importable prefix names, and the rest of the name.

    A name written from the repository root, such as `src.distiller.cli`, is read without its
    `src` or `lib` too. One that starts with a dot is relative to the repository's root package,
    `""`, as a test loading its own package names it: `.register` is a module of that name, or
    what the root `__init__.py` binds.
    """
    parts = dotted.split(".")
    if parts[0] in {"src", "lib"}:
        starts = [parts, parts[1:]]
    elif not parts[0]:
        starts = [parts[1:], parts]
    else:
        starts = [parts]
    for candidate in starts:
        for size in range(min(len(candidate), MAX_MODULE_PARTS), 0, -1):
            path = located.get(".".join(candidate[:size]))
            if path is not None:
                return path, candidate[size:]
    return None


class CallGraph:
    """Which symbols of the indexed modules use which, through names, imports, and instances."""

    def __init__(
        self,
        modules: Mapping[str, ModuleReferences],
        *,
        incomplete: bool = False,
        warnings: Iterable[str] = (),
        roots: frozenset[str] | None = None,
        deadline: float | None = None,
    ) -> None:
        """Link the modules' symbols. Past `deadline` or `MAX_CALL_GRAPH_LINKS` the graph keeps
        the links it has by then and is incomplete."""
        self.modules = dict(modules)
        self.incomplete = incomplete
        self.warnings = list(warnings)
        self._links = 0
        self._deadline = deadline
        self._located = module_locator(
            self.modules, source_roots(self.modules) if roots is None else roots
        )
        self._named: dict[str, dict[str, frozenset[str]]] = {}
        # Per module, each class's protocol methods, which making an instance runs although
        # nothing calls them by name.
        self._protocol: dict[str, dict[str, set[str]]] = {}
        # Per class, its own methods by bare name, which a call on one of its instances reaches.
        self._methods: dict[Node, dict[str, frozenset[str]]] = {}
        for path, module in self.modules.items():
            named: dict[str, set[str]] = defaultdict(set)
            protocol: dict[str, set[str]] = defaultdict(set)
            methods: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
            for qualified, item in module.symbols.items():
                owner, _, leaf = qualified.rpartition(".")
                named[bare_name(leaf)].add(qualified)
                if owner in module.symbols and leaf.startswith("__") and leaf.endswith("__"):
                    protocol[owner].add(qualified)
                if item.kind in METHOD_KINDS:
                    methods[owner][bare_name(leaf)].add(qualified)
            self._named[path] = {name: frozenset(items) for name, items in named.items()}
            self._protocol[path] = protocol
            for owner, by_name in methods.items():
                self._methods[(path, owner)] = {
                    name: frozenset(items) for name, items in by_name.items()
                }
        # Per method name, the classes that define one: code calls few names, and knows classes of
        # hundreds of methods.
        self._owners: dict[str, set[Node]] = defaultdict(set)
        for owning, defined in self._methods.items():
            for name in defined:
                self._owners[name].add(owning)
        # Every method of the indexed classes.
        self.methods = frozenset(
            (path, method)
            for (path, _), by_name in self._methods.items()
            for items in by_name.values()
            for method in items
        )
        self._resolved: dict[str, Node | None] = {}
        # Per class, the classes it names as bases that the indexed modules define, and the
        # reverse: which classes inherit from it directly.
        self._bases: dict[Node, frozenset[Node]] = {}
        self._derived: dict[Node, set[Node]] = defaultdict(set)
        for path, module in self.modules.items():
            for qualified, item in module.symbols.items():
                if item.kind == "class":
                    bases = frozenset(
                        base
                        for written in item.bases
                        if (base := self._class(path, module, written)) is not None
                    )
                    self._bases[(path, qualified)] = bases
                    for base in bases:
                        self._derived[base].add((path, qualified))
        # Per function, the classes its return annotation names.
        self._returns: dict[Node, frozenset[Node]] = {}
        for path, module in self.modules.items():
            for qualified, item in module.symbols.items():
                returned = frozenset(
                    cls
                    for written in item.returns
                    if (cls := self._class(path, module, written)) is not None
                )
                if returned:
                    self._returns[(path, qualified)] = returned
        # What each module-level variable holds, and each dotted name that names one.
        self._holdings: dict[Variable, frozenset[Node]] = {}
        self._instances: dict[str, frozenset[Node]] = {}
        # What each module-level variable's value names, and each dotted name naming one.
        self._contents: dict[Variable, frozenset[Node]] = {}
        self._imported_contents: dict[str, frozenset[Node]] = {}
        uses: dict[Node, set[Node]] = {}
        try:
            self._settle(self._contents, self._named_by)
            self._settle(self._holdings, self._held_by)
            for path, module in self.modules.items():
                for qualified, item in module.symbols.items():
                    found = uses[(path, qualified)] = self._uses(path, module, qualified, item)
                    self._spend(len(found))
            self._call_methods(uses)
        except AstResourceLimit:
            self.cut_short()
        # The time was for linking: the questions asked of the graph later have a size to keep.
        self._deadline = None
        self._users: dict[Node, set[Node]] = defaultdict(set)
        for node, targets in uses.items():
            targets.discard(node)
            for target in targets:
                self._users[target].add(node)
        # The answers to those questions, by what was asked of which symbol, the latest last.
        self._answers: OrderedDict[tuple[str, Node], frozenset[Node]] = OrderedDict()
        self._answered = 0
        self._walked = 0
        # Whether a question came past their budget, and was answered with what it asked about.
        self.unanswered = False
        self._calling: dict[Node, set[Node]] | None = None
        self._variables: dict[str, tuple[str, str] | None] = {}
        self._readers: dict[tuple[str, str], set[Node]] | None = None

    def _spend(self, links: int) -> None:
        """Count links found, and stop past `MAX_CALL_GRAPH_LINKS` or the time to link."""
        self._links += links
        if self._links > MAX_CALL_GRAPH_LINKS:
            raise AstResourceLimit("call graph link budget exceeded")
        check_deadline(self._deadline)

    def _leading(
        self, nodes: Iterable[Node], edges: Mapping[Node, AbstractSet[Node]]
    ) -> frozenset[Node]:
        """`nodes` and everything their edges lead to, or `nodes` alone once the questions asked of
        the graph have walked `MAX_WALKED_SYMBOLS`."""
        if self._walked >= MAX_WALKED_SYMBOLS:
            self.unanswered = True
            self.cut_short()
            return frozenset(nodes)
        found, walked = _walk(nodes, edges)
        self._walked += walked
        return found

    def _answer(
        self, question: str, node: Node, edges: Mapping[Node, AbstractSet[Node]]
    ) -> frozenset[Node]:
        """What `_leading` finds from `node`, kept while `MAX_KEPT_ANSWERS` has room for it."""
        key = (question, node)
        if key in self._answers:
            self._answers.move_to_end(key)
            return self._answers[key]
        found = self._answers[key] = self._leading((node,), edges)
        self._answered += len(found)
        while self._answered > MAX_KEPT_ANSWERS and len(self._answers) > 1:
            self._answered -= len(self._answers.popitem(last=False)[1])
        return found

    def cut_short(self) -> None:
        """Mark what the graph says as a part, since a budget kept it from the rest."""
        self.incomplete = True
        if CUT_SHORT not in self.warnings:
            self.warnings.append(CUT_SHORT)

    def _settle(
        self, settled: dict[Variable, frozenset[Node]], value_of: Callable[[str, str], Value]
    ) -> None:
        """Gather in `settled` the nodes every module-level variable gives, by what `value_of`
        reads in its value: those it names itself, and those that what it reads gives.

        A variable waits for those its value reads on a list, not in a call of its own for each:
        four hundred variables, each copied from the one before, ended the analysis at Python's
        recursion limit. `a = b` and `b = a` give nothing more than what else they are assigned.
        """
        pending: list[tuple[Variable, Value | None]] = [
            ((path, variable), None)
            for path, module in self.modules.items()
            for variable in module.variables
            if variable not in module.symbols
        ]
        while pending:
            key, value = pending.pop()
            if value is not None:
                named, read = value
                for other, attributes in read:
                    named |= self._through(settled[other], attributes)
                settled[key] = frozenset(named)
                self._spend(len(named))
            elif key not in settled:
                settled[key] = frozenset()
                value = value_of(*key)
                pending.append((key, value))
                pending.extend((other, None) for other, _ in value[1])

    def defines(self, node: Node) -> bool:
        """Whether a symbol is one of the indexed modules' own."""
        module = self.modules.get(node[0])
        return module is not None and node[1] in module.symbols

    def locate(self, dotted: str) -> tuple[str, list[str]] | None:
        """The indexed module a dotted name starts with, and the rest of the name."""
        return locate_module(self._located, dotted)

    def named(self, path: str, name: str) -> frozenset[str]:
        """The symbols of a module whose own name reads as `name`, already bare."""
        return self._named.get(path, {}).get(name, frozenset())

    def resolve(self, dotted: str) -> Node | None:
        """The symbol an absolute dotted name stands for, through re-exporting imports."""
        if dotted not in self._resolved:
            self._resolved[dotted] = self._resolve(dotted, 0)
        return self._resolved[dotted]

    def _resolve(self, dotted: str, hops: int) -> Node | None:
        located = self.locate(dotted)
        if located is None:
            return None
        path, rest = located
        if not rest:
            return None
        module = self.modules[path]
        # `mod.Class.method` names the method; `mod.Class.attribute` still names the class.
        for size in range(len(rest), 0, -1):
            qualified = ".".join(rest[:size])
            if qualified in module.symbols:
                return path, qualified
        target = module.imports.get(rest[0])
        if target is None or hops >= MAX_REEXPORT_HOPS:
            return None
        return self._resolve(".".join([target, *rest[1:]]), hops + 1)

    def _symbol(self, path: str, module: ModuleReferences, written: str) -> Node | None:
        """The symbol a name written in a module stands for: its own, or one an import binds."""
        if written in module.symbols:
            return path, written
        root, _, rest = written.partition(".")
        bound = module.imports.get(root)
        if not bound:
            return None
        return self.resolve(f"{bound}.{rest}" if rest else bound)

    def _class(self, path: str, module: ModuleReferences, written: str) -> Node | None:
        """The class a name written in a module stands for: its own, or one an import binds."""
        node = self._symbol(path, module, written)
        if node is None or self.modules[node[0]].symbols[node[1]].kind != "class":
            return None
        return node

    def instances(self, dotted: str) -> frozenset[Node]:
        """The classes whose instances an absolute dotted name holds, when it names a module-level
        variable, as `repositories.dish_repo` does, or a method called on one; none otherwise.

        Followed through re-exporting imports like `resolve`.
        """
        if dotted not in self._instances:
            self._instances[dotted] = frozenset()
            if found := self._find_instances(dotted, 0):
                variable, attributes = found
                try:
                    self._instances[dotted] = self._through(
                        self._holdings.get(variable, frozenset()), attributes
                    )
                except AstResourceLimit:
                    self.cut_short()
        return self._instances[dotted]

    def _find_instances(self, dotted: str, hops: int) -> tuple[Variable, list[str]] | None:
        """The module-level variable a dotted name starts with, and the attributes read of it."""
        located = self.locate(dotted)
        if located is None or not located[1]:
            return None
        path, (variable, *attributes) = located
        module = self.modules[path]
        if variable in module.variables and variable not in module.symbols:
            return (path, variable), attributes
        target = module.imports.get(variable)
        if target is None or hops >= MAX_REEXPORT_HOPS:
            return None
        return self._find_instances(".".join([target, *attributes]), hops + 1)

    def _named_by(self, path: str, variable: str) -> Value:
        """The symbols a module-level variable's value names, the functions of a dispatch table,
        and the variables and imports it copies."""
        module = self.modules[path]
        named: set[Node] = set()
        read: list[tuple[Variable, list[str]]] = []
        for written in sorted(module.tables.get(variable, ())):
            if (node := self._symbol(path, module, written)) is not None:
                named.add(node)
            elif written in module.variables:
                read.append(((path, written), []))
            elif (bound := module.imports.get(written)) and (
                copied := self._find_contents(bound, 0)
            ):
                read.append((copied, []))
        return named, read

    def contents(self, dotted: str) -> frozenset[Node]:
        """The symbols named by the value of the module-level variable an absolute dotted name
        names, through re-exporting imports like `resolve`; none for anything else."""
        if dotted not in self._imported_contents:
            variable = self._find_contents(dotted, 0)
            self._imported_contents[dotted] = (
                self._contents.get(variable, frozenset()) if variable else frozenset()
            )
        return self._imported_contents[dotted]

    def _find_contents(self, dotted: str, hops: int) -> Variable | None:
        located = self.locate(dotted)
        if located is None or len(located[1]) != 1:
            return None
        path, [variable] = located
        module = self.modules[path]
        if variable in module.variables and variable not in module.symbols:
            return path, variable
        target = module.imports.get(variable)
        if target is None or hops >= MAX_REEXPORT_HOPS:
            return None
        return self._find_contents(target, hops + 1)

    def variable(self, dotted: str) -> tuple[str, str] | None:
        """The module-level variable an absolute dotted name names, or reads an attribute of:
        `shop.limits.RETRY_CODES.count` reads `RETRY_CODES`. Followed through re-exporting
        imports like `resolve`; a name a module also defines a symbol by is the symbol's."""
        if dotted not in self._variables:
            self._variables[dotted] = self._find_variable(dotted, 0)
        return self._variables[dotted]

    def _find_variable(self, dotted: str, hops: int) -> tuple[str, str] | None:
        located = self.locate(dotted)
        if located is None or not located[1]:
            return None
        path, (name, *attributes) = located
        module = self.modules[path]
        if name in module.symbols:
            return None
        if name in module.variables:
            return path, name
        target = module.imports.get(name)
        if target is None or hops >= MAX_REEXPORT_HOPS:
            return None
        return self._find_variable(".".join([target, *attributes]), hops + 1)

    def readers(self, path: str, variable: str) -> frozenset[Node]:
        """Every symbol whose code reads a module-level variable: by name in its own module, or
        through an import of the variable or of its module, unless the symbol binds that name
        itself. A module's top-level code is no reader: loading it hands no one what it reads.
        """
        if self._readers is None:
            self._readers = defaultdict(set)
            for module_path, module in self.modules.items():
                for qualified, item in module.symbols.items():
                    if qualified == "<module>":
                        continue
                    for found in self._read(module_path, module, item):
                        self._readers[found].add((module_path, qualified))
        return frozenset(self._readers.get((path, variable), ()))

    def _read(
        self, path: str, module: ModuleReferences, item: SymbolReferences
    ) -> Iterable[tuple[str, str]]:
        """The module-level variables a symbol's code reads, wherever they are defined."""
        for name in item.names - item.bound:
            if name in module.variables and name not in module.symbols:
                yield path, name
            elif (target := module.imports.get(name)) and (found := self.variable(target)):
                yield found
        for chain in item.dotted:
            # `limits.RETRY_CODES`, with `limits` an imported module, or one of its attributes.
            root, _, rest = chain.partition(".")
            if root in item.bound or not (target := module.imports.get(root)):
                continue
            if found := self.variable(f"{target}.{rest}"):
                yield found

    def _held_by(self, path: str, variable: str) -> Value:
        """The classes whose instances a module-level variable's value is, a class itself or what
        a function returns, and the variables it reads."""
        module = self.modules[path]
        held: set[Node] = set()
        read: list[tuple[Variable, list[str]]] = []
        for written in sorted(module.variables[variable]):
            node = self._symbol(path, module, written)
            if node is not None:
                if self.modules[node[0]].symbols[node[1]].kind == "class":
                    held.add(node)
                else:
                    held |= self._returns.get(node, frozenset())
                continue
            root, _, rest = written.partition(".")
            if root in module.variables and root not in module.symbols:
                read.append(((path, root), rest.split(".") if rest else []))
            elif (bound := module.imports.get(root)) and (
                found := self._find_instances(f"{bound}.{rest}" if rest else bound, 0)
            ):
                read.append(found)
        return held, read

    def _through(self, classes: frozenset[Node], attributes: list[str]) -> frozenset[Node]:
        """What instances of `classes` give through `attributes`: themselves, or what a method of
        theirs returns, `dish_repo.load()` being whatever `load` returns."""
        if not attributes:
            return classes
        if len(attributes) > 1:
            return frozenset()
        name = bare_name(attributes[0])
        found: set[Node] = set()
        for cls in classes:
            ancestors = _closure(cls, self._bases)
            self._spend(len(ancestors))
            for ancestor in ancestors:
                for method in self._methods.get(ancestor, {}).get(name, ()):
                    found |= self._returns.get((ancestor[0], method), frozenset())
        self._spend(len(found))
        return frozenset(found)

    def _family(self, node: Node) -> Node | None:
        """The class whose instance `self` is in a symbol: its own, or the nearest enclosing."""
        path, qualified = node
        while qualified:
            if (path, qualified) in self._bases:
                return path, qualified
            qualified = qualified.rpartition(".")[0]
        return None

    def _uses(
        self, path: str, module: ModuleReferences, qualified: str, item: SymbolReferences
    ) -> set[Node]:
        named = self._named[path]
        uses: set[Node] = set()
        written = item.names | item.attributes | item.own_attributes | item.super_attributes
        for name in {bare_name(name) for name in written}:
            # A name in the module's own code, by name alone: `self._helper()` reaches the
            # method, at the cost of every other symbol called `_helper`.
            uses.update((path, symbol) for symbol in named.get(name, ()))
        for name in item.names:
            # An attribute is never what an import binds: `self.messages` is not `messages`.
            if (bound := module.imports.get(name)) and (node := self.resolve(bound)):
                uses.add(node)
            # A table of functions is how code calls them later: `classify_delta` runs each of
            # the classifiers `CLASSIFIERS` names, which no call names.
            if name in module.variables and name not in module.symbols:
                uses |= self._contents[(path, name)]
            elif bound:
                uses |= self.contents(bound)
        for chain in item.dotted:
            root, _, rest = chain.partition(".")
            if (bound := module.imports.get(root)) and (node := self.resolve(f"{bound}.{rest}")):
                uses.add(node)
        uses.update((path, symbol) for symbol in self._protocol[path].get(qualified, ()))
        if qualified == "<module>":
            # Loading a module loads what it imports, which runs their top-level code.
            for loaded in module.loads:
                found = self.locate(loaded)
                if found and "<module>" in self.modules[found[0]].symbols:
                    uses.add((found[0], "<module>"))
        return uses

    def _call_methods(self, uses: Mapping[Node, set[Node]]) -> None:
        """Add to each symbol's uses the methods it may call on instances of the classes it knows.

        `cart.total()` names no class, so the call is followed through the classes the symbol
        knows, wherever they live: those it uses — making one, annotating with it, or inheriting
        from it — those the functions it calls are annotated to return, and those the
        module-level variables it uses hold, its own module's or imported ones, such as
        `dish_repo = JsonDishRepository(path)`. An instance holds what its class inherits and the
        instances its class body names, as a dataclass's fields do. A class's members also know
        the class and whatever any of them knows, since `self.cart = Cart()` in `__init__` holds
        what `self.cart.total()` calls in another method, while `self.path` reads a member of
        the class itself. Any other attribute the symbol uses reaches the method of that name on
        each class it so knows, and what that method returns is known in turn. A subclass's
        override is reached only where the subclass is known: following every override from a
        base class would credit a test of one subclass with all of its siblings.
        """
        named: dict[Node, set[Node]] = {}
        for node, targets in uses.items():
            path, qualified = node
            module = self.modules[path]
            item = module.symbols[qualified]
            classes = {
                cls
                for target in targets
                for cls in ((target,) if target in self._bases else self._returns.get(target, ()))
            }
            for name in item.names:
                if name in module.variables and name not in module.symbols:
                    classes |= self._holdings[(path, name)]
                elif bound := module.imports.get(name):
                    classes |= self.instances(bound)
            for chain in item.dotted:
                root, _, rest = chain.partition(".")
                if bound := module.imports.get(root):
                    classes |= self.instances(f"{bound}.{rest}")
            named[node] = classes
            self._spend(len(classes))
        holds = {cls: self._bases[cls] | named[cls] for cls in self._bases}
        held: dict[Node, frozenset[Node]] = {}
        # The attributes each symbol uses that name a method: the methods it may call.
        calls = {
            (path, qualified): self._method_names(item.attributes | item.super_attributes)
            for path, module in self.modules.items()
            for qualified, item in module.symbols.items()
        }

        def known(start: Iterable[Node], called: frozenset[str]) -> set[Node]:
            """The classes code knows from `start`: what their instances hold, and what the
            methods it calls on them return, transitively."""
            seen: set[Node] = set()
            following = set(start)
            while following:
                found: set[Node] = set()
                for cls in following - seen:
                    if cls in found:
                        continue
                    if cls not in held:
                        held[cls] = _closure(cls, holds)
                        self._spend(len(held[cls]))
                    found |= held[cls]
                found -= seen
                seen |= found
                following = {
                    returned
                    for name in called
                    for cls in found & self._owners[name]
                    for method in self._methods[cls][name]
                    for returned in self._returns.get((cls[0], method), ())
                }
            return seen

        shared: dict[Node, set[Node]] = defaultdict(set)
        for node in uses:
            if (family := self._family(node)) is not None:
                before = len(shared[family])
                shared[family].update(known(named[node], calls[node]), (family,))
                self._spend(len(shared[family]) - before)
        for node, targets in uses.items():
            path, qualified = node
            before = len(targets)
            family = self._family(node)
            start = set(named[node])
            if family is not None:
                start |= shared[family]
                # `self.path` is a member of the method's own class or of one it inherits from,
                # never of another class its class knows.
                ancestors = _closure(family, self._bases)
                members = self.modules[path].symbols[qualified].own_attributes
                for name in self._method_names(members):
                    for cls in ancestors & self._owners[name]:
                        for method in self._methods[cls][name]:
                            targets.add((cls[0], method))
                            start.update(self._returns.get((cls[0], method), ()))
            if calls[node]:
                classes = known(start, calls[node])
                for name in calls[node]:
                    for cls in classes & self._owners[name]:
                        targets.update((cls[0], method) for method in self._methods[cls][name])
            self._spend(len(targets) - before)

    def _method_names(self, attributes: Iterable[str]) -> frozenset[str]:
        """The names among `attributes`, bare, that some indexed class defines a method by."""
        return frozenset(
            name for attribute in attributes if (name := bare_name(attribute)) in self._owners
        )

    def receivers(self, node: Node) -> frozenset[Node]:
        """The classes whose instances reach a method by its name: its own and every class that
        inherits from it, and none for any other symbol."""
        path, qualified = node
        module = self.modules.get(path)
        item = module.symbols.get(qualified) if module else None
        if item is None or item.kind not in METHOD_KINDS:
            return frozenset()
        return self._answer("heirs", (path, qualified.rpartition(".")[0]), self._derived)

    def reaching(self, node: Node) -> frozenset[Node]:
        """Every symbol from which `node` is reached, itself included."""
        return self._answer("reaching", node, self._users)

    def callers(self, node: Node) -> frozenset[Node]:
        """Every symbol from which `node` is reached through calls, without loading a module.

        Loading `dii/__init__.py` makes its `_store`, which hands no one an instance: code
        holds one only through a call that makes or returns it, or by reading the variable.
        """
        return self._answer("callers", node, self._calls())

    def users(self, node: Node) -> frozenset[Node]:
        """The symbols whose own code calls or names `node`, top-level code left out."""
        return frozenset(self._calls().get(node, ()))

    def calling(self, node: Node) -> frozenset[Node]:
        """Those of `node`'s users whose own code calls it by its name as it is: a function's
        `_clean(name)` or `text._clean(name)`, and a method's `box._clean()`, `self._clean()` in a
        method of its class or of one inheriting from it, or `super()._clean()` in a method of a
        class inheriting from its class.

        `users` also counts every name that reads alike, as `self._helper()` reaching the method
        needs, at the cost of a variable `branch` reaching `_branch`, an attribute `.exits`
        reaching `_exits`, a method's `self._label()` reaching a function `_label`, and
        `super().__init__()` reaching every `__init__` in the module: a test may reach the symbol
        that way, but no call shows it. And it counts a name the code only hands on, as attrs's
        `add_replace` hands the `__replace__` it defines to `_add_method_dunders`, which stores it
        on the class: what is handed on runs when something else calls it, so running the code
        that hands it on need not reach it.
        """
        return self._spelling(node, called=True)

    def naming(self, node: Node) -> frozenset[Node]:
        """Those of `node`'s users whose own code names it as it is, calling it or handing it on,
        by the rules `calling` reads a call by: `register(_clean)` names `_clean`, while a
        dataclass's field `extractor` only reads like a class `_Extractor`."""
        return self._spelling(node, called=False)

    def handing_state(self, node: Node, slots: frozenset[str]) -> frozenset[Node]:
        """Those of the code calling `node` (see `calling`) that hand it their own instance, or
        what that holds, at one of `slots`, positions and keywords: `self._keep(self._dec, key,
        got)` hands `_keep` the cache `self._dec` at `0`, and what `_keep` changes in it outlives
        the call."""
        name = node[1].rpartition(".")[2]
        return frozenset(
            user
            for user in self.calling(node)
            if any(
                (name, slot) in self.modules[user[0]].symbols[user[1]].state_arguments
                for slot in slots
            )
        )

    def _spelling(self, node: Node, *, called: bool) -> frozenset[Node]:
        owner, _, name = node[1].rpartition(".")
        # A method is reached as an attribute, never by its bare name; a function by either.
        cls = (node[0], owner) if owner and (node[0], owner) in self._bases else None
        found: set[Node] = set()
        for user in self.users(node):
            # Every user is a symbol of an indexed module: `users` reads no other.
            item = self.modules[user[0]].symbols[user[1]]
            if called:
                names, attributes = item.called_names, item.called_attributes
                own, inherited = item.called_own_attributes, item.called_super_attributes
            else:
                names, attributes = item.names, item.attributes
                own, inherited = item.own_attributes, item.super_attributes
            if name in attributes or (cls is None and name in names):
                found.add(user)
            elif cls is not None and (name in own or name in inherited):
                family = self._family(user)
                if family is None:
                    continue
                ancestors = self._answer("ancestors", family, self._bases)
                # `self._clean` is a member of the method's own class or of one it inherits
                # from, and `super()._clean` of one it inherits from alone.
                if (name in own and cls in ancestors) or (
                    name in inherited and cls != family and cls in ancestors
                ):
                    found.add(user)
        return frozenset(found)

    def reading(self, path: str, variable: str) -> frozenset[Node]:
        """Every symbol from which code reading a module-level variable is reached through calls,
        that code included, in one walk however many symbols read it."""
        return self._leading(self.readers(path, variable), self._calls())

    def _calls(self) -> dict[Node, set[Node]]:
        """Each symbol, to the symbols whose code calls or names it, top-level code left out."""
        if self._calling is None:
            self._calling = {
                target: {user for user in found if user[1] != "<module>"}
                for target, found in self._users.items()
            }
        return self._calling


def build_call_graph(
    repo: GitRepository,
    head_commit: str,
    config: WeaverConfig,
    *,
    imports: Iterable[str],
    changed: Iterable[str],
) -> CallGraph:
    """Index the modules tests import and the changed ones, following imports, under bounds.

    Reaching a bound makes the graph incomplete, which stops it from ruling a helper untested
    but keeps every reach it did find.
    """
    try:
        repository_files = repo.list_files(head_commit)
    except WeaverError:
        return CallGraph(
            {},
            incomplete=True,
            warnings=["Following calls across modules exceeded a safe Git boundary."],
        )
    product = [
        path
        for path in repository_files
        if path.endswith(".py")
        and not exclusion_reason(path)
        and not any(glob_matches(path, pattern) for pattern in config.paths.exclude)
        and not is_test_support_path(path, config.paths.test_roots)
    ]
    roots = source_roots(repository_files)
    located = module_locator(product, roots)
    known = set(product)
    seeds = {path for path in changed if path in known}
    # Once each: a file imports for all of its tests, and each of them names its imports.
    seeds.update(found[0] for name in set(imports) if (found := locate_module(located, name)))
    pending = sorted(seeds)
    seen = set(pending)
    modules: dict[str, ModuleReferences] = {}
    warnings: list[str] = []
    incomplete = False
    read_bytes = 0
    deadline = time.monotonic() + CALL_GRAPH_TIMEOUT_SECONDS
    while pending:
        room = MAX_CALL_GRAPH_FILES - len(modules)
        if len(pending) > room:
            incomplete = True
            warnings.append(
                f"Following calls across modules was capped at {MAX_CALL_GRAPH_FILES} modules; "
                "tests and connected changes that reach a change through other modules may be "
                "missing."
            )
            pending = pending[:room]
        entries = repo.tree_entries(head_commit, pending)
        eligible = {
            path: entry for path, entry in entries.items() if entry.mode not in {"120000", "160000"}
        }
        texts = repo.read_blob_objects(
            {entry.object_id for entry in eligible.values()},
            config.rules.max_file_bytes,
            max_total_bytes=max(0, MAX_CALL_GRAPH_BYTES - read_bytes),
        )
        following: set[str] = set()
        for path in pending:
            entry = eligible.get(path)
            source = texts.get(entry.object_id) if entry else None
            if source is None or time.monotonic() > deadline:
                incomplete = True
                continue
            read_bytes += len(source.encode("utf-8"))
            try:
                module = module_references(source, package_of(path, roots), deadline=deadline)
            except (
                AstResourceLimit,
                MemoryError,
                RecursionError,
                SyntaxError,
                TypeError,
                ValueError,
            ):
                incomplete = True
                continue
            modules[path] = module
            for name in (*module.imports.values(), *module.loads):
                found = locate_module(located, name)
                if found and found[0] not in seen:
                    seen.add(found[0])
                    following.add(found[0])
        pending = sorted(following)
    if incomplete and not warnings:
        warnings.append(
            "At least one module could not be read within bounds for following calls; tests "
            "and connected changes that reach a change through it may be missing."
        )
    # As long again to link what was read: a repository whose modules take all the time there is to
    # read would otherwise have none of them linked.
    return CallGraph(
        modules,
        incomplete=incomplete,
        warnings=warnings,
        roots=roots,
        deadline=time.monotonic() + CALL_GRAPH_TIMEOUT_SECONDS,
    )
