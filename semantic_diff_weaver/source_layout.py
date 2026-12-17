"""How the analyzed repository's modules are named, and where it keeps its packages.

A module is named by its path without a leading `src` or `lib`, which is what code imports it by
when its package is there or at the repository's root. Any other directory that holds packages is
found in the repository itself, by what its tests import: no file is `kg_engine.server` from the
root, and `scripts/kg_engine/server.py` is one from `scripts`. That module keeps the name its path
gives it, `scripts.kg_engine.server`, and a test or a module that imports it by the shorter name
is read as importing that.

Paths and names come from an untrusted repository, and are only ever compared: nothing here
opens, imports, or runs a file.
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Container, Iterable, Iterator, Mapping, Sequence
from collections.abc import Set as AbstractSet
from pathlib import PurePosixPath

# How deep in packages a module is looked up by its name. Each prefix of a name is a lookup of its
# own, so that the time for all of them grew with the square of the name: a test that passes
# `import_module` one of 50,000 parts, 100 KB, took up to 44 seconds.
MAX_MODULE_PARTS = 64
# How many directories deep one that holds packages is looked for: `packages/core/src` is three.
MAX_HOME_DEPTH = 8
# How many pairs of a module's name and a directory are kept in looking for them. A hostile
# repository can repeat one name at every depth of every path; past this, nothing is found.
MAX_PLACES = 200_000

# Directories that hold a repository's packages rather than being one.
SOURCE_ROOTS = frozenset({"src", "lib"})
# Where a module is found without looking any further: the repository's root and those.
FIXED_HOMES = ("", *sorted(SOURCE_ROOTS))
# Directories that hold tests, with the helpers those import, and no package of the product's.
TEST_DIRECTORIES = frozenset({"tests", "test"})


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


def locate_module(located: Mapping[str, str], dotted: str) -> tuple[str, list[str]] | None:
    """The file a dotted name's longest importable prefix names, and the rest of the name.

    A name written from the repository root, such as `src.distiller.cli`, is read without its
    `src` or `lib` too. One that starts with a dot is relative to the repository's root package,
    `""`, as a test loading its own package names it: `.register` is a module of that name, or
    what the root `__init__.py` binds.
    """
    parts = dotted.split(".")
    if parts[0] in SOURCE_ROOTS:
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


def _splits(parts: Sequence[str]) -> Iterator[tuple[str, str]]:
    """Each directory a path goes through, down to the bound, with the name that follows it:
    `("scripts", "kg_engine")` and `("scripts/kg_engine", "server")`."""
    for depth in range(1, min(len(parts), MAX_HOME_DEPTH + 1)):
        yield "/".join(parts[:depth]), parts[depth]


def _prefixes(name: str) -> list[str]:
    """The names a dotted name starts with, longest first: any of them may be the module."""
    parts = name.split(".", MAX_MODULE_PARTS)[:MAX_MODULE_PARTS]
    return [".".join(parts[:size]) for size in range(len(parts), 0, -1)]


def _is_module(path: str, files: AbstractSet[str]) -> bool:
    """Whether a path without its suffix, `scripts/kg_engine/gate`, is a module or a package."""
    return f"{path}.py" in files or f"{path}/__init__.py" in files


def in_own_package(path: str, name: str, files: AbstractSet[str]) -> bool:
    """Whether an absolute name is of a module in the package a file belongs to, where the
    repository keeps that package below some directory: `kg_engine.gate.check`, imported in
    `scripts/kg_engine/server.py`, when `scripts/kg_engine/gate.py` is one of `files`.

    The module has to be there. A directory is often named after the package it works with, and
    `django.conf`, imported in `integrations/django/middleware.py`, is Django's.
    """
    return any(
        name.startswith(f"{package}.")
        and f"{home}/__init__.py" not in files
        and any(
            _is_module(f"{home}/{module.replace('.', '/')}", files)
            for module in _prefixes(name)[:-1]
        )
        for home, package in _splits(path.split("/"))
    )


class _Modules:
    """Modules by dotted name, to find the one an imported name starts with: the longest, as
    `kg_engine.server` for `kg_engine.server.KGEngine`.

    One file can import a hundred thousand names from a single module, so what the names of a
    module share is looked up once.
    """

    def __init__(self, names: Container[str]) -> None:
        self._names = names
        self._starting: dict[str, str | None] = {}

    def starting(self, name: str) -> str | None:
        if name in self._names:
            return name
        above = name.rpartition(".")[0]
        if above not in self._starting:
            self._starting[above] = next(
                (module for module in _prefixes(above) if module in self._names), None
            )
        return self._starting[above]


class SourceLayout:
    """Where a repository keeps the packages its tests import, besides its root, `src`, and `lib`.

    `found` holds each such directory with the first part of the names imported from it, as
    `("scripts", "kg_engine")`. One with an `__init__.py` is a package itself, and never found.
    """

    def __init__(self) -> None:
        self.found: frozenset[tuple[str, str]] = frozenset()
        # Whether the search stopped at its bound, which leaves nothing found.
        self.incomplete = False
        self._files: frozenset[str] = frozenset()
        self._roots = SOURCE_ROOTS
        # The modules the root, `lib`, or `src` has, each with that directory.
        self._fixed: dict[str, str] = {}
        self._in_fixed = _Modules(self._fixed)
        # Each module by the name it has from any other directory, with that directory: whether
        # the product's packages may be kept there. Then, with each directory above one where
        # they may, that one, or None when several below it have the module.
        self._at: dict[tuple[str, str], bool] = {}
        self._below: dict[tuple[str, str], str | None] = {}
        self._elsewhere: set[str] = set()
        self._in_others = _Modules(self._elsewhere)
        # What `_home` found for the files of a directory.
        self._homes: dict[tuple[str, str], str | None] = {}

    @classmethod
    def of(
        cls,
        files: Iterable[str],
        imports: Mapping[str, AbstractSet[str]],
        is_product: Callable[[str], bool],
    ) -> SourceLayout:
        """Find the directories, given the names each test file imports, by its path."""
        layout = cls()
        layout._files = frozenset(files)
        layout._roots = source_roots(layout._files)
        stems = [
            path.removesuffix(".py").removesuffix("/__init__")
            for path in layout._files
            if path.endswith(".py")
        ]
        for fixed in FIXED_HOMES:
            above = f"{fixed}/" if fixed else ""
            for stem in stems:
                if stem.startswith(above):
                    layout._fixed.setdefault(stem[len(above) :].replace("/", "."), fixed)
        unexplained = {
            name.partition(".")[0]
            for names in imports.values()
            for name in names
            if layout._in_fixed.starting(name) is None
        }
        layout._index(unexplained - sys.stdlib_module_names, is_product)
        # Most repositories keep no package their tests import anywhere else.
        if not layout._below:
            return layout
        found: set[tuple[str, str]] = set()
        refuted: set[tuple[str, str]] = set()
        for importer, names in imports.items():
            modules = {module for name in names if (module := layout._module(name)) is not None}
            homes = {module: layout._home(importer, module) for module in modules}
            shown = {
                (home, module.partition(".")[0])
                for module, home in homes.items()
                if home is not None and home not in FIXED_HOMES
            }
            found |= shown
            # No file imports one module by two names: `redis`, imported beside
            # `opentelemetry.instrumentation.redis`, is another package, and an installed one.
            for module, home in homes.items():
                if shown and home is not None:
                    parts = [*filter(None, home.split("/")), *module.split(".")]
                    splits = {split for split in _splits(parts) if len(split[0]) > len(home)}
                    refuted |= shown & splits
        layout.found = frozenset(found - refuted)
        return layout

    def _index(self, tops: AbstractSet[str], is_product: Callable[[str], bool]) -> None:
        """Place each module whose path holds one of the names `tops` from the directory above
        that name."""
        for path in self._files:
            stem = path.removesuffix(".py").removesuffix("/__init__")
            parts = stem.split("/")
            if not path.endswith(".py") or tops.isdisjoint(parts):
                continue
            product = is_product(path)
            splits = list(_splits(parts))
            directories = ["", *(directory for directory, _ in splits)]
            for depth, (home, top) in enumerate(splits, start=1):
                if top not in tops:
                    continue
                module = stem[len(home) + 1 :].replace("/", ".")
                holds = (
                    product
                    and TEST_DIRECTORIES.isdisjoint(parts[:depth])
                    and f"{home}/__init__.py" not in self._files
                )
                self._at[module, home] = holds or self._at.get((module, home), False)
                for above in directories[:depth] if holds else ():
                    alone = self._below.get((module, above), home) == home
                    self._below[module, above] = home if alone else None
            if len(self._at) + len(self._below) > MAX_PLACES:
                self._at.clear()
                self._below.clear()
                self.incomplete = True
                break
        self._elsewhere.update(module for module, _ in self._at)

    def _module(self, name: str) -> str | None:
        """The module a dotted name starts with: one the root, `lib`, or `src` has, or where it
        starts with none of those, one any other directory has."""
        return self._in_fixed.starting(name) or self._in_others.starting(name)

    def _home(self, importer: str, module: str) -> str | None:
        """The directory a file finds a module in, if it can be told.

        The root, `src`, and `lib` come first, whatever file imports the name. Then, going up
        from the file's own directory, the first that has the module, or that has a single
        directory below it with the module: a service's tests mean their own service's `app`.
        One that holds no package of the product's, as the tests' own, explains the name too,
        unless another has more of it: `tests/kg_engine/__init__.py` is no `kg_engine.server`.
        """
        if module in self._fixed:
            return self._fixed[module]
        directory = importer.rpartition("/")[0]
        if (directory, module) not in self._homes:
            self._homes[directory, module] = self._nearest(directory, module)
        return self._homes[directory, module]

    def _nearest(self, importing: str, module: str) -> str | None:
        """The directory `_home` gives the files of the directory `importing`."""
        modules = _prefixes(module)
        above = [directory for directory, _ in _splits(f"{importing}/".split("/"))]
        for directory in (*reversed(above), ""):
            for position, name in enumerate(modules):
                holds = self._at.get((name, directory))
                if holds:
                    return directory
                if holds is None and (name, directory) in self._below:
                    return self._below[name, directory]
                if holds is False:
                    modules = modules[:position]
                    break
        return None

    def homes(self, importer: str, names: Iterable[str]) -> dict[str, str]:
        """Those of the names a file imports that a found directory explains, each with that
        directory's own: `scripts` for `kg_engine.server`, which the analysis names
        `scripts.kg_engine.server`.

        A path can be as long as a file, and one file can import a hundred thousand names, so what
        writes the names in full counts the characters first.
        """
        homes: dict[str, str] = {}
        by_module: dict[str, str | None] = {}
        for name in names if self.found else ():
            if (module := self._module(name)) is None:
                continue
            if module not in by_module:
                home, top = self._home(importer, module), module.partition(".")[0]
                by_module[module] = (
                    package_of(f"{home}/{top}.py", self._roots)
                    if home is not None and (home, top) in self.found
                    else None
                )
            if (above := by_module[module]) is not None:
                homes[name] = above
        return homes

    def home_of(self, path: str) -> str:
        """The found directory a file is imported from, or `""` for a file in none."""
        splits = _splits(path.removesuffix(".py").split("/"))
        return next((split[0] for split in splits if split in self.found), "")
