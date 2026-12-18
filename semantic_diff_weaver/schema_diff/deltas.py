"""The deltas a document's comparison makes, as `compare` and `settings` both make them: bounded in
number, each named by one of the document's own keys, cut to length, and shown redacted."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from ..ast_diff import StructuralDelta
from ..ast_diff.withheld import REDACTED
from .withheld import MAX_READ_CHARS, NAMES_ALONE, Way, redacted_json

MAX_DOCUMENT_DELTAS = 500
MAX_SHOWN_CHARS = 300
# A list with more values than this is not shown whole, since each takes a character and what parts
# it from the next, and so a scenario names none of them.
MAX_LISTED_VALUES = MAX_SHOWN_CHARS // 3
# A symbol is one of the document's own keys, `GET /orders/{id}`, `Order`, or `database.port`,
# and every delta of it repeats it in the output, so a long one is cut.
MAX_SYMBOL_CHARS = 200
# The contexts whose symbol is the name a document gives a schema, `Password`, and so one more of
# the names on the way to a value; any other is an operation's, or what stands for the document.
NAMED_CONTEXTS = frozenset({"component", "schema"})
# What an operation requires of its callers, and how they may give it: it names schemes and scopes,
# and holds no value, so an `api_key` there is the name of a scheme, and what it holds is shown.
NAMING_KINDS = frozenset({"api_security_change"})
# The change whose scenario names the values that a list gained and lost, one by one.
LISTED_KINDS = frozenset({"schema_enum_change"})


class _Absent:
    """A key a mapping does not have, which is not the same as one holding `null`."""


ABSENT: Any = _Absent()


def shown(location: str, value: Any, way: Way) -> str | None:
    """The value as evidence text: where it is, then its JSON, bounded and redacted, without what
    the names on the `way` to it, and its own, tell to be a secret. A value that holds names alone
    is shown on `NAMES_ALONE`, since they tell none."""
    if value is ABSENT:
        return None
    # Written and redacted as far as well past what is shown: a large subtree, or one that aliases
    # repeat, then costs no more than a small one, and a credential that starts within what is
    # shown stays whole enough for its pattern to match.
    return redacted_json(f"{location}: "[:MAX_READ_CHARS], value, way)[:MAX_SHOWN_CHARS]


def _apart(old: Any, new: Any, way: Way) -> dict[str, list[str]]:
    """The values that only one of two lists holds: those that tell nothing, as `null` does, and
    the mark for each of the others."""
    if not all(isinstance(side, list) and len(side) <= MAX_LISTED_VALUES for side in (old, new)):
        return {}

    def text(value: Any) -> str:
        told = isinstance(value, (bool, int, float, type(None))) and not way.withholds(value)
        return json.dumps(value) if told else REDACTED

    return {
        "gained": [text(value) for value in new if value not in old],
        "lost": [text(value) for value in old if value not in new],
    }


@dataclass
class Deltas:
    """One document's deltas, up to the budget, and whether one past it was left out."""

    path: str
    items: list[StructuralDelta] = field(default_factory=list)
    truncated: bool = False

    def add(
        self,
        symbol: str,
        kind: str,
        old: Any,
        new: Any,
        *,
        location: str,
        context: str,
        **metadata: Any,
    ) -> None:
        if len(self.items) >= MAX_DOCUMENT_DELTAS:
            self.truncated = True
            return
        way = NAMES_ALONE
        if kind not in NAMING_KINDS:
            way = Way().into(symbol if context in NAMED_CONTEXTS else "").into(location)
            if kind in LISTED_KINDS and way.secret:
                # The scenario reads them from the two texts, where those withheld all read alike.
                metadata |= _apart(old, new, way)
        if len(symbol) > MAX_SYMBOL_CHARS:
            symbol = symbol[: MAX_SYMBOL_CHARS - 3] + "..."
        self.items.append(
            StructuralDelta(
                path=self.path,
                symbol=symbol,
                kind=kind,
                old=shown(location, old, way),
                new=shown(location, new, way),
                old_lines=None,
                new_lines=None,
                hunk_id=None,
                metadata={"location": location, "context": context, **metadata},
            )
        )
