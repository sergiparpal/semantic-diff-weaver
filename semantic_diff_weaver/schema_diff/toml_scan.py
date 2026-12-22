"""What `tomllib` would take to parse a TOML document, told before it does.

`tomllib` checks no budget, and nothing interrupts it. For each key written with dots, it keeps the
path of every table on the way as a tuple of its own, the header's parts and as many of the key's,
until the next header: memory and time grow with the square of a key's parts, and with a header's
parts times the dotted keys below it. 16,000 parts, in 32 KB, took 1.0 GB. And each table that a
header or a dotted key names costs it more than a kilobyte, six times what the JSON decoder takes
for a mapping, so a megabyte of dotted keys of 8 parts took 360 MB. All of them were left unread
after, for their depth or their nodes.

Two counts of characters tell most documents apart at once. Each node of a document needs one
`=`, `[`, `.`, or `,` outside any string: a key's value its `=`, an array's first value its `[` and
the others a comma, a table a header's `[` or a dot of a key or a header, and the element of an
array of tables its second `[`. And a key or a header lies on one line, so it has one part more
than the dots of its line at most. A document of fewer such characters than the node budget, and
with no line of half as many dots as the depth budget, gives `tomllib` no more to build than one
within the budgets does, and the copy of `load.py` then counts it as before. Of 18,026 real
documents that `tomllib` reads, 4 are not told apart so, each with a line of 40,000 characters.

Any other is read as `tomllib` reads it, as far as where each header, key, and value starts and
ends, with no value built: strings, multi-line ones included, and comments are passed over whole,
so nothing in them is taken for a key. Every table, array, and value is counted at its depth, as
the copy counts it, so a document that the copy would refuse is refused before it is parsed, and
one that it would not is not. Only the tables that headers and dotted keys name are kept, as a
tree of their names, since a name may be written again to reach a table already made; each is a
node, so the tree holds no more than the node budget. TOML 1.1, which lets an inline table span
lines, is read too, whichever version `tomllib` reads.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from ..ast_diff.limits import Deadline

Refusal = Literal["depth", "nodes", "syntax", "time"]

# No pattern repeats a group without a bound: the regular expressions of Python keep a few hundred
# bytes for each time a group is repeated, and 20 million blank lines took 2.3 GB.
_BLANKS = re.compile(r"[ \t]*")
_BLANK_LINES = re.compile(r"[ \t\n]*")
# Bare parts of a key and the dots between them, when no blanks are: `a.b.c`.
_BARE_RUN = re.compile(r"[A-Za-z0-9_.-]+")
_LITERAL = re.compile(r"'([^'\n]*)'")
_BASIC_RUN = re.compile(r'[^"\\\n]*')
_MULTILINE_BASIC_RUN = re.compile(r'[^"\\]*')
# A number, a date, a time, a boolean, or the blanks after one: none holds one of these.
_SCALAR = re.compile(r"[^,\]}#\n]+")
_ESCAPE = re.compile(r"\\(?:u([0-9A-Fa-f]{4})|U([0-9A-Fa-f]{8})|x([0-9A-Fa-f]{2})|(.))", re.DOTALL)
# `\e` and `\x` came with TOML 1.1.
_ESCAPED = {
    "b": "\b",
    "t": "\t",
    "n": "\n",
    "f": "\f",
    "r": "\r",
    '"': '"',
    "\\": "\\",
    "e": "\x1b",
}
# The key that marks a table of the tree as an array of tables, whose names are those of its last
# element. No name is None.
_ARRAY = None


def _run(pattern: re.Pattern[str], src: str, pos: int) -> int:
    """Where the run of a pattern that also matches nothing ends."""
    match = pattern.match(src, pos)
    return pos if match is None else match.end()


class _Refused(Exception):
    def __init__(self, reason: Refusal) -> None:
        super().__init__(reason)
        self.reason: Refusal = reason


def toml_refusal(
    text: str, max_depth: int, max_nodes: int, deadline: Deadline | None = None
) -> Refusal | None:
    """Why the document is refused before it is parsed, or None if `tomllib` may parse it.

    "depth" and "nodes" are the budgets of the copy, "syntax" is TOML that `tomllib` would not
    read either, and "time" is the deadline reached, which is asked at each header and each key.
    """
    if sum(map(text.count, "=[.,")) < max_nodes and not _dotted_line(text, max(max_depth // 2, 1)):
        return None
    return read_refusal(text, max_depth, max_nodes, deadline)


def _dotted_line(text: str, dots: int) -> bool:
    """Whether a line holds this many dots. Each line that holds one is gone through from its first
    dot to its end twice, to find the end and to count the dots, so it takes two passes over the
    text at most, and a step for each such line."""
    dot = text.find(".")
    while dot >= 0:
        end = text.find("\n", dot)
        if end < 0:
            end = len(text)
        if text.count(".", dot, end) >= dots:
            return True
        dot = text.find(".", end)
    return False


def read_refusal(
    text: str, max_depth: int, max_nodes: int, deadline: Deadline | None = None
) -> Refusal | None:
    """Why the copy of the document would be refused, read whole; None if it would not be."""
    # As `tomllib` reads it.
    src = text.replace("\r\n", "\n") if "\r" in text else text
    try:
        _Scan(src, max_depth, max_nodes, deadline).document()
    except _Refused as refused:
        return refused.reason
    return None


class _Scan:
    def __init__(self, src: str, max_depth: int, max_nodes: int, deadline: Deadline | None) -> None:
        self._src = src
        self._end = len(src)
        self._max_depth = max_depth
        self._room = max_nodes
        self._deadline = deadline

    def document(self) -> None:
        src, end = self._src, self._end
        root: dict[Any, Any] = {}
        self._node(0)
        # The table that keys are set in, and its depth.
        table, depth = root, 0
        pos = 0
        while True:
            pos = _run(_BLANKS, src, pos)
            if pos >= end:
                return
            char = src[pos]
            if char == "\n":
                pos += 1
                continue
            if char == "[":
                self._time()
                close = "]]" if src.startswith("[[", pos) else "]"
                pos, parts = self._key(_run(_BLANKS, src, pos + len(close)), 0)
                if not src.startswith(close, pos):
                    raise _Refused("syntax")
                pos += len(close)
                if close == "]]":
                    table, depth = self._element(root, parts)
                else:
                    table, depth = self._walk(root, 0, parts)
            elif char != "#":
                self._time()
                pos = self._pair(pos, table, depth)
            pos = _run(_BLANKS, src, pos)
            if src.startswith("#", pos):
                pos = src.find("\n", pos)
                if pos < 0:
                    return
            if pos < end and src[pos] != "\n":
                raise _Refused("syntax")
            pos += 1

    def _time(self) -> None:
        if self._deadline is not None and self._deadline.reached():
            raise _Refused("time")

    def _node(self, depth: int) -> None:
        """One more node, at this depth."""
        self._room -= 1
        if self._room < 0:
            raise _Refused("nodes")
        if depth > self._max_depth:
            raise _Refused("depth")

    def _walk(
        self, table: dict[Any, Any], depth: int, parts: list[str]
    ) -> tuple[dict[Any, Any], int]:
        """The table these names reach from that one, and its depth, making those not made yet.

        Through an array of tables they go into its last element, one level further down. A table
        is always reached at the depth it was made at, which was counted then."""
        for part in parts:
            inner = table.get(part)
            if inner is None:
                inner = table[part] = {}
                self._node(depth + 1)
            depth += 2 if _ARRAY in inner else 1
            table = inner
        return table, depth

    def _element(self, root: dict[Any, Any], parts: list[str]) -> tuple[dict[Any, Any], int]:
        """The new last element of the array of tables that `[[...]]` names, and its depth."""
        table, depth = self._walk(root, 0, parts[:-1])
        array = table.get(parts[-1])
        if array is None:
            array = table[parts[-1]] = {}
            self._node(depth + 1)
        elif _ARRAY not in array:
            # A table, which `tomllib` does not turn into an array.
            raise _Refused("syntax")
        # The names of the elements before are not reached again.
        array.clear()
        array[_ARRAY] = True
        self._node(depth + 2)
        return array, depth + 2

    def _pair(self, pos: int, table: dict[Any, Any], depth: int) -> int:
        """A key, its value, and the tables its dots name below `table`."""
        src = self._src
        pos, parts = self._key(pos, depth)
        if not src.startswith("=", pos):
            raise _Refused("syntax")
        pos = _run(_BLANKS, src, pos + 1)
        _, depth = self._walk(table, depth, parts[:-1])
        self._node(depth + 1)
        return self._value(pos, depth + 1)

    def _key(self, pos: int, depth: int) -> tuple[int, list[str]]:
        """A key's parts, as `tomllib` reads them: each of them one level below `depth`."""
        src = self._src
        parts: list[str] = []
        while True:
            if src.startswith('"', pos):
                pos, part = self._basic(pos + 1)
                parts.append(_unescaped(part) if "\\" in part else part)
            elif src.startswith("'", pos):
                match = _LITERAL.match(src, pos)
                if match is None:
                    raise _Refused("syntax")
                pos = match.end()
                parts.append(match.group(1))
            else:
                match = _BARE_RUN.match(src, pos)
                run = "" if match is None else match.group()
                if run.startswith(".") or ".." in run:
                    raise _Refused("syntax")
                # A last dot is read below, before a part that is quoted or after blanks.
                run = run.removesuffix(".")
                if not run:
                    raise _Refused("syntax")
                # Counted before they are taken apart, however many they are.
                if depth + len(parts) + run.count(".") + 1 > self._max_depth:
                    raise _Refused("depth")
                pos += len(run)
                parts.extend(run.split("."))
            # Before the next part is read, however many follow.
            if depth + len(parts) > self._max_depth:
                raise _Refused("depth")
            pos = _run(_BLANKS, src, pos)
            if not src.startswith(".", pos):
                return pos, parts
            pos = _run(_BLANKS, src, pos + 1)

    def _value(self, pos: int, depth: int) -> int:
        """Where the value at `pos` ends; its depth is `depth`, already counted."""
        src = self._src
        if src.startswith('"""', pos):
            return self._multiline_basic(pos + 3)
        if src.startswith('"', pos):
            return self._basic(pos + 1)[0]
        if src.startswith("'''", pos):
            close = src.find("'''", pos + 3)
            if close < 0:
                raise _Refused("syntax")
            return self._quotes(close + 3, "'")
        if src.startswith("[", pos):
            return self._array(pos + 1, depth)
        if src.startswith("{", pos):
            return self._inline_table(pos + 1, depth)
        match = (_LITERAL if src.startswith("'", pos) else _SCALAR).match(src, pos)
        if match is None:
            raise _Refused("syntax")
        return match.end()

    def _basic(self, pos: int) -> tuple[int, str]:
        """Where the one-line basic string whose quote opens before `pos` ends, and what is between
        its quotes, escapes as they are written."""
        src, start = self._src, pos
        while True:
            pos = _run(_BASIC_RUN, src, pos)
            if pos >= self._end or src[pos] == "\n":
                raise _Refused("syntax")
            if src[pos] == '"':
                return pos + 1, src[start:pos]
            # A backslash, and what it escapes.
            pos += 2

    def _multiline_basic(self, pos: int) -> int:
        src = self._src
        while True:
            pos = _run(_MULTILINE_BASIC_RUN, src, pos)
            if pos >= self._end:
                raise _Refused("syntax")
            if src[pos] == "\\":
                pos += 2
            elif src.startswith('"""', pos):
                return self._quotes(pos + 3, '"')
            else:
                pos += 1

    def _quotes(self, pos: int, quote: str) -> int:
        """Where a multi-line string closed before `pos` ends: one or two more quotes are its own."""
        for _ in range(2):
            if self._src.startswith(quote, pos):
                pos += 1
        return pos

    def _gaps(self, pos: int) -> int:
        """Past the blanks, line breaks, and comments that may stand between the values of an
        array, and, since TOML 1.1, of an inline table."""
        src = self._src
        pos = _run(_BLANK_LINES, src, pos)
        while src.startswith("#", pos):
            pos = src.find("\n", pos)
            if pos < 0:
                return self._end
            pos = _run(_BLANK_LINES, src, pos)
        return pos

    def _array(self, pos: int, depth: int) -> int:
        """Where the array that opens before `pos` ends."""
        src = self._src
        pos = self._gaps(pos)
        while not src.startswith("]", pos):
            self._node(depth + 1)
            pos = self._gaps(self._value(pos, depth + 1))
            if src.startswith(",", pos):
                pos = self._gaps(pos + 1)
            elif not src.startswith("]", pos):
                raise _Refused("syntax")
        return pos + 1

    def _inline_table(self, pos: int, depth: int) -> int:
        """Where the inline table that opens before `pos` ends. Its dotted keys name tables of a
        tree of its own, since nothing outside it can add to it."""
        src = self._src
        names: dict[Any, Any] = {}
        pos = self._gaps(pos)
        while not src.startswith("}", pos):
            pos = self._gaps(self._pair(pos, names, depth))
            if src.startswith(",", pos):
                pos = self._gaps(pos + 1)
            elif not src.startswith("}", pos):
                raise _Refused("syntax")
        return pos + 1


def _unescaped(text: str) -> str:
    """A basic string's text as `tomllib` reads it, so that a name is the same table however it
    is written."""

    def character(match: re.Match[str]) -> str:
        if match.group(4) is not None:
            if match.group(4) not in _ESCAPED:
                raise _Refused("syntax")
            return _ESCAPED[match.group(4)]
        point = int(match.group(1) or match.group(2) or match.group(3), 16)
        if point > 0x10FFFF or 0xD800 <= point <= 0xDFFF:
            raise _Refused("syntax")
        return chr(point)

    return _ESCAPE.sub(character, text)
