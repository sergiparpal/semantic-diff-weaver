"""Bounded reading of a YAML, JSON, or TOML document: an API schema or a configuration file.

The document is untrusted repository content. It is parsed with the standard library's JSON or
TOML decoder, or with a budgeted subclass of PyYAML's SafeLoader, which builds nothing but plain
data and counts an alias as all it stands for: a few can make a small file a large tree to walk.
What was parsed is then copied into plain JSON-shaped values under the same node and depth budgets,
whatever its format, and every string of the copy is one that UTF-8 writes. A TOML document that
the copy would refuse is refused before it is parsed (see `toml_scan`), since `tomllib` checks no
budget. Nothing a document names — a `$ref`, a URL, a file — is ever followed.

The budgets bound one document, and a change may hold 64 MiB of them, so all of them share a
deadline too: a document that it stops, or that comes after, is one left unread.
"""

from __future__ import annotations

import json
import re
import sys
import tomllib
from functools import lru_cache
from typing import Any, ClassVar

from ..ast_diff.limits import Deadline
from ..config import YAML_ERRORS, BoundedSafeLoader
from .toml_scan import Refusal, toml_refusal

MAX_DOCUMENT_NODES = 200_000
MAX_DOCUMENT_DEPTH = 64
MAX_DOCUMENT_ALIASES = 100
# Python's own limit on the decimal digits of an integer it writes, or reads, in decimal.
MAX_DOCUMENT_INTEGER_DIGITS = 4_300
# How long the documents of a change may take to read and compare, in seconds of processor time (see
# `Deadline`). The most that one of 12,324 real commits changes, 29 million characters of YAML, took
# 27, and 64 MiB like them would take about 60. A character of a hostile one can take 80 times as
# long.
DOCUMENTS_TIMEOUT_SECONDS = 120.0

# The escape of half a surrogate pair, the only way that a document in UTF-8 gives a half.
_HALF_ESCAPE = re.compile(r"\\(?:u|U0000)[dD][89a-fA-F]")

# Plain JSON-shaped data: a dict with string keys, a list, a string, a number, a bool, or None.
JsonValue = Any

_TIME_SPENT = "The documents of the change exceed their time limit."
_TOO_MANY_NODES = "The document exceeds its node limit."
_TOO_DEEP = "The document exceeds its depth limit."
_UNREADABLE = "The document is not JSON, TOML, or YAML that reads within its budgets."
_REFUSALS: dict[Refusal, str] = {
    "depth": _TOO_DEEP,
    "nodes": _TOO_MANY_NODES,
    "syntax": _UNREADABLE,
    "time": _TIME_SPENT,
}


class DocumentError(ValueError):
    """A document that cannot be read within its budgets."""


def check_time(deadline: Deadline | None) -> None:
    """Stop reading or comparing a document once the time of all of them is spent.

    Checked at each node a YAML document is composed of, since no budget of nodes or characters
    bounds what one takes: from some depths of the call stack, CPython 3.12 maps and unmaps memory
    at every call, and the same document takes 17 times as long.
    """
    if deadline is not None and deadline.reached():
        raise DocumentError(_TIME_SPENT)


class _DocumentLoader(BoundedSafeLoader):
    max_nodes: ClassVar[int] = MAX_DOCUMENT_NODES
    max_depth: ClassVar[int] = MAX_DOCUMENT_DEPTH
    max_aliases: ClassVar[int] = MAX_DOCUMENT_ALIASES
    noun: ClassVar[str] = "document"

    def __init__(self, stream: str, deadline: Deadline | None = None) -> None:
        super().__init__(stream)
        self._deadline = deadline

    def budget_error(self, message: str) -> Exception:
        return DocumentError(message)

    def _count(self, nodes: int, levels: int) -> None:
        check_time(self._deadline)
        super()._count(nodes, levels)


class _PlainCopy:
    """A copy of a parsed document as plain data, within the node and depth budgets: every mapping
    key a string, every integer one that Python writes, and every string one that UTF-8 does.

    What aliases repeat is copied at each of its places, but its text is made once, however many
    places a long key or binary value has."""

    def __init__(self, digits: int, *, halves: bool) -> None:
        self._room = MAX_DOCUMENT_NODES
        self._too_long = _least_longer_than(digits)
        self._halves = halves
        # By the identity of the value, which the parsed document keeps alive.
        self._texts: dict[int, str] = {}

    def of(self, value: Any, depth: int = 0) -> JsonValue:
        self._room -= 1
        if self._room < 0:
            raise DocumentError(_TOO_MANY_NODES)
        if depth > MAX_DOCUMENT_DEPTH:
            raise DocumentError(_TOO_DEEP)
        if isinstance(value, dict):
            # YAML reads an unquoted response code such as `200:` as an integer key.
            return {self._text(key): self.of(item, depth + 1) for key, item in value.items()}
        if isinstance(value, list):
            return [self.of(item, depth + 1) for item in value]
        if isinstance(value, int) and not -self._too_long < value < self._too_long:
            raise DocumentError("The document exceeds its integer digit limit.")
        if value is None or isinstance(value, (bool, int, float)):
            return value
        # A YAML or TOML timestamp and a YAML binary value are compared by their text.
        return self._text(value)

    def _text(self, value: Any) -> str:
        if isinstance(value, str) and (not self._halves or value.isascii()):
            return value
        text = self._texts.get(id(value))
        if text is None:
            text = self._texts[id(value)] = _whole_characters(str(value))
        return text


def _whole_characters(text: str) -> str:
    """The text with the two halves of a surrogate pair as their character, as the JSON decoder
    gives them and PyYAML does not, and with a half alone as its escape, since UTF-8 writes none."""
    joined = text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "surrogatepass")
    return joined.encode("utf-8", "backslashreplace").decode("utf-8")


@lru_cache(maxsize=1)
def _least_longer_than(digits: int) -> int:
    """The least integer of more decimal digits than these, kept since raising ten to 4,300 takes
    longer than reading a small document."""
    return 10**digits


def load_document(path: str, text: str, deadline: Deadline | None = None) -> JsonValue:
    """The document's data: JSON for a `.json` file, TOML for a `.toml` one, safe YAML for any
    other."""
    check_time(deadline)
    # YAML and TOML read an integer of any length in hexadecimal, octal, or binary, and showing one
    # that Python does not write would raise an error. A process can set a limit of fewer digits.
    digits = min(
        sys.get_int_max_str_digits() or MAX_DOCUMENT_INTEGER_DIGITS, MAX_DOCUMENT_INTEGER_DIGITS
    )
    try:
        if path.endswith(".json"):
            loaded = json.loads(text)
        elif path.endswith(".toml"):
            # Refused before it is parsed where the copy would refuse it after: `tomllib` checks
            # no budget, and some keys take it memory that grows with the square of their parts.
            refused = toml_refusal(text, MAX_DOCUMENT_DEPTH, MAX_DOCUMENT_NODES, deadline)
            if refused is not None:
                raise DocumentError(_REFUSALS[refused])
            loaded = tomllib.loads(text)
        else:
            # A bounded subclass of SafeLoader: budgets, and no constructor beyond the safe ones.
            loader = _DocumentLoader(text, deadline)
            try:
                loaded = loader.get_single_data()
            finally:
                loader.dispose()
        return _PlainCopy(digits, halves=_HALF_ESCAPE.search(text) is not None).of(loaded)
    except DocumentError:
        raise
    except YAML_ERRORS as exc:
        raise DocumentError(_UNREADABLE) from exc
