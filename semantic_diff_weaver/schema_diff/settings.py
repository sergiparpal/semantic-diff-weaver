"""What changed between two revisions of a configuration file, key by key.

A file the repository names in `paths.config_files` is compared as configuration: its values are
flattened to their dotted key paths, `database.pool.max_size`, and each key added, removed, or
given another value is a delta named by its path. A list is one value as a whole, since its items
have no names to compare them by. Nothing a value names — a URL, a host, a file — is followed.

A path is written out only for a value that changed. Written for every value, it repeats each key
above that value, so one long key above many values, or a few aliases that put it above many
more, made a file of a few kilobytes take gigabytes. So the dots of each key divide it into names,
and both revisions set their values in one tree of those names: `a.b: {c: 1}` and `a: {b.c: 1}`
set one place, where the last value read wins, as they once set one path. The names of a key that
lead on to one place alone are one way of the tree, until another key leaves them. The tree is
walked in the order of the paths it holds, and a path is written as far as what is read of one.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from itertools import chain
from typing import Any, NamedTuple

from ..ast_diff import StructuralDelta
from ..ast_diff.limits import Deadline
from .deltas import ABSENT, Deltas
from .load import MAX_DOCUMENT_NODES, DocumentError, JsonValue
from .withheld import MAX_READ_CHARS

# Past this depth, a mapping is one value as a whole.
MAX_KEY_DEPTH = 32
# How many names the keys of one revision may hold, counted each time a key is read, each dot in
# a key one more: as many as the nodes a document may hold, which keys without dots never reach.
MAX_KEY_NAMES = MAX_DOCUMENT_NODES
# The path of what a document sets when its root is no mapping, or when every key on the way to a
# value is empty.
ROOT_PATH = "<root>"


class _Place:
    """Where a dotted key path leads: what each revision sets there, and the ways on from it, each
    by the first name it takes. A way of one name is the place it leads to."""

    __slots__ = ("new", "old", "ways")

    def __init__(self) -> None:
        self.old: Any = ABSENT
        self.new: Any = ABSENT
        self.ways: dict[str, _Place | _Way] | None = None

    @property
    def holds(self) -> bool:
        """Whether either revision sets a value here."""
        return self.old is not ABSENT or self.new is not ABSENT


class _Way(NamedTuple):
    """Names of a key, `names[first:last]`, two or more, which lead from one place to `place`:
    none of them before the last holds a value or another way on."""

    names: tuple[str, ...]
    first: int
    last: int
    place: _Place


def _way(names: tuple[str, ...], first: int, last: int, place: _Place) -> _Place | _Way:
    return place if last - first == 1 else _Way(names, first, last, place)


def _end(way: _Place | _Way) -> _Place:
    return way if isinstance(way, _Place) else way.place


def _taken(name: str, way: _Place | _Way) -> Iterable[str]:
    """The names a way takes, the first of which names it."""
    if isinstance(way, _Place):
        return (name,)
    return (way.names[index] for index in range(way.first, way.last))


def _opens(name: str, other: str) -> bool:
    """Whether `other` sorts between `name` and `name.`: it goes on from `name` with a character
    that sorts before the dot, as `name-b` does."""
    return len(other) > len(name) and other.startswith(name) and other[len(name)] < "."


def _in_order(place: _Place) -> Iterator[tuple[str, _Place | _Way, bool]]:
    """The ways on from a place, in the order of the dotted key paths along them, and whether each
    is taken past its first name. A name holds no dot, so the paths past it sort where `name.`
    does: after those of the names it opens, which wait for them, and before any other's."""
    ways = place.ways or {}
    waiting: list[tuple[str, _Place | _Way]] = []
    for name in sorted(ways):
        while waiting and not _opens(waiting[-1][0], name):
            yield *waiting.pop(), True
        way = ways[name]
        if isinstance(way, _Place) and way.holds:
            yield name, way, False
        if isinstance(way, _Way) or way.ways:
            waiting.append((name, way))
    while waiting:
        yield *waiting.pop(), True


class _Places:
    """The places both revisions set values at: one tree of the names their keys hold."""

    def __init__(self) -> None:
        self.root = _Place()
        # Each key's names, divided once: an alias repeats a key without repeating its text.
        self._names: dict[str, tuple[str, ...]] = {}
        self._room = 0

    def set(self, document: JsonValue, *, new: bool) -> None:
        """Set each value of one revision at the place its dotted key path leads to."""
        self._room = MAX_KEY_NAMES
        self._set(document, None, 0, new=new)

    def _set(self, value: Any, place: _Place | None, depth: int, *, new: bool) -> None:
        # `place` is None while every key on the way is empty, which makes no path yet.
        if isinstance(value, dict) and value and depth < MAX_KEY_DEPTH:
            for key, item in value.items():
                if place is None and not key:
                    self._set(item, None, depth + 1, new=new)
                else:
                    following = self._at(self.root if place is None else place, key)
                    self._set(item, following, depth + 1, new=new)
            return
        if place is None:
            place = self._at(self.root, ROOT_PATH)
        if new:
            place.new = value
        else:
            place.old = value

    def _spend(self, names: int) -> None:
        self._room -= names
        if self._room < 0:
            raise DocumentError("The document's keys exceed their limit of names.")

    def _at(self, place: _Place, key: str) -> _Place:
        """Where the key's names lead from the place."""
        names = self._names.get(key)
        if names is None:
            # Counted before the key is divided, which they may not have room for.
            self._spend(key.count(".") + 1)
            names = self._names[key] = tuple(key.split("."))
        else:
            self._spend(len(names))
        start = 0
        while start < len(names):
            ways = place.ways
            if ways is None:
                ways = place.ways = {}
            name = names[start]
            way = ways.get(name)
            if way is None:
                following = _Place()
                ways[name] = _way(names, start, len(names), following)
                return following
            if isinstance(way, _Place):
                place, start = way, start + 1
                continue
            # How many of the way's names the key's next ones are.
            shared = 1
            while (
                way.first + shared < way.last
                and start + shared < len(names)
                and way.names[way.first + shared] == names[start + shared]
            ):
                shared += 1
            place, start = way.place, start + shared
            if way.first + shared < way.last:
                # The key leaves the way, or ends, partway along it: a place of its own there.
                place, rest = _Place(), way.first + shared
                place.ways = {way.names[rest]: _way(way.names, rest, way.last, way.place)}
                ways[name] = _way(way.names, way.first, rest, place)
        return place

    def ordered(self) -> Iterator[list[tuple[str, _Place | _Way]]]:
        """The ways to each place a value is set at, each with its first name, in the order of the
        dotted key paths they make. The walk keeps its own stack, as a path can take many ways,
        and the list it yields changes as it goes on."""
        trail: list[tuple[str, _Place | _Way]] = []
        pending = [_in_order(self.root)]
        while pending:
            step = next(pending[-1], None)
            if step is None:
                pending.pop()
                if pending:
                    trail.pop()
                continue
            name, way, past = step
            trail.append((name, way))
            if not past:
                yield trail
                trail.pop()
                continue
            # Past its first name, a way of several holds nothing but the path to its end.
            if isinstance(way, _Way) and way.place.holds:
                yield trail
            pending.append(_in_order(_end(way)))


def _written(names: Iterable[str]) -> str:
    """The dotted key path the names make, as far as `MAX_READ_CHARS`: no more of one is read."""
    taken: list[str] = []
    length = -1
    for name in names:
        taken.append(name[:MAX_READ_CHARS])
        length += 1 + len(taken[-1])
        if length >= MAX_READ_CHARS:
            break
    return ".".join(taken)[:MAX_READ_CHARS]


def value_type(value: Any) -> str | None:
    """What kind of value a key holds, for the classification: `boolean`, `number`, `string`,
    `list`, `mapping`, or `null`; None for a key that is not there."""
    if value is ABSENT:
        return None
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "list"
    return "null" if value is None else "mapping"


def compare_settings(
    path: str, old: JsonValue | None, new: JsonValue | None, deadline: Deadline | None = None
) -> tuple[list[StructuralDelta], bool]:
    """The deltas between two revisions of a configuration file, and whether their budget ran
    out. A side that is None — absent, or empty — sets nothing. A side whose keys hold more names
    than `MAX_KEY_NAMES` raises DocumentError, as one past the budgets of its reading does, and so
    does a comparison past the deadline."""
    deltas = Deltas(path, deadline)
    places = _Places()
    if old is not None:
        places.set(old, new=False)
    if new is not None:
        places.set(new, new=True)
    for trail in places.ordered():
        deltas.check_time()
        place = _end(trail[-1][1])
        old_value, new_value = place.old, place.new
        old_type, new_type = value_type(old_value), value_type(new_value)
        # `True == 1` in Python, but a switch turned into a count is a change.
        if old_type == new_type and old_value == new_value:
            continue
        if old_value is ABSENT:
            kind = "config_key_added"
        elif new_value is ABSENT:
            kind = "config_key_removed"
        else:
            kind = "config_value_change"
        key = _written(chain.from_iterable(_taken(name, way) for name, way in trail))
        deltas.add(
            key,
            kind,
            old_value,
            new_value,
            location=key,
            context="configuration",
            old_type=old_type,
            new_type=new_type,
        )
        if deltas.truncated:
            break
    return deltas.items, deltas.truncated
