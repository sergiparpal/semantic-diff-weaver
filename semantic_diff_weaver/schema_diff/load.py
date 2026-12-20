"""Bounded reading of a YAML, JSON, or TOML document: an API schema or a configuration file.

The document is untrusted repository content. It is parsed with the standard library's JSON or
TOML decoder, or with a budgeted subclass of PyYAML's SafeLoader, which builds nothing but plain
data and counts an alias as all it stands for: a few can make a small file a large tree to walk.
What was parsed is then copied into plain JSON-shaped values under the same node and depth budgets,
whatever its format, and every string of the copy is one that UTF-8 writes. Nothing a document
names — a `$ref`, a URL, a file — is ever followed.
"""

from __future__ import annotations

import json
import re
import sys
import tomllib
from functools import lru_cache
from typing import Any, ClassVar

import yaml

from ..config import YAML_ERRORS, BoundedSafeLoader

MAX_DOCUMENT_NODES = 200_000
MAX_DOCUMENT_DEPTH = 64
MAX_DOCUMENT_ALIASES = 100
# Python's own limit on the decimal digits of an integer it writes, or reads, in decimal.
MAX_DOCUMENT_INTEGER_DIGITS = 4_300

# The escape of half a surrogate pair, the only way that a document in UTF-8 gives a half.
_HALF_ESCAPE = re.compile(r"\\(?:u|U0000)[dD][89a-fA-F]")

# Plain JSON-shaped data: a dict with string keys, a list, a string, a number, a bool, or None.
JsonValue = Any


class DocumentError(ValueError):
    """A document that cannot be read within its budgets."""


class _DocumentLoader(BoundedSafeLoader):
    max_nodes: ClassVar[int] = MAX_DOCUMENT_NODES
    max_depth: ClassVar[int] = MAX_DOCUMENT_DEPTH
    max_aliases: ClassVar[int] = MAX_DOCUMENT_ALIASES
    noun: ClassVar[str] = "document"

    def budget_error(self, message: str) -> Exception:
        return DocumentError(message)


class _PlainCopy:
    """A copy of a parsed document as plain data, within the node and depth budgets: every mapping
    key a string, every integer one that Python writes, and every string one that UTF-8 does.

    What aliases repeat is copied at each of its places, but its text is made once: a key or a
    binary value of a hundred thousand characters may have a hundred thousand places."""

    def __init__(self, digits: int, *, halves: bool) -> None:
        self._room = MAX_DOCUMENT_NODES
        self._too_long = _least_longer_than(digits)
        self._halves = halves
        # By the identity of the value, which the parsed document keeps alive.
        self._texts: dict[int, str] = {}

    def of(self, value: Any, depth: int = 0) -> JsonValue:
        self._room -= 1
        if self._room < 0:
            raise DocumentError("The document exceeds its node limit.")
        if depth > MAX_DOCUMENT_DEPTH:
            raise DocumentError("The document exceeds its depth limit.")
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


def load_document(path: str, text: str) -> JsonValue:
    """The document's data: JSON for a `.json` file, TOML for a `.toml` one, safe YAML for any
    other."""
    # YAML and TOML read an integer of any length in hexadecimal, octal, or binary, and showing one
    # that Python does not write would raise an error. A process can set a limit of fewer digits.
    digits = min(
        sys.get_int_max_str_digits() or MAX_DOCUMENT_INTEGER_DIGITS, MAX_DOCUMENT_INTEGER_DIGITS
    )
    try:
        if path.endswith(".json"):
            loaded = json.loads(text)
        elif path.endswith(".toml"):
            loaded = tomllib.loads(text)
        else:
            # A bounded subclass of SafeLoader: budgets, and no constructor beyond the safe ones.
            loaded = yaml.load(text, Loader=_DocumentLoader)  # noqa: S506
        return _PlainCopy(digits, halves=_HALF_ESCAPE.search(text) is not None).of(loaded)
    except DocumentError:
        raise
    except YAML_ERRORS as exc:
        raise DocumentError(
            "The document is not JSON, TOML, or YAML that reads within its budgets."
        ) from exc
