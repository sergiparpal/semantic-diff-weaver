"""The deltas a document's comparison makes, as `compare` and `settings` both make them: bounded in
number, each named by one of the document's own keys, cut to length, and shown redacted."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from ..ast_diff import StructuralDelta
from ..ast_diff.limits import Deadline
from ..ast_diff.withheld import REDACTED
from .load import check_time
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


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(", ", ": "))


def shown(location: str, value: Any, way: Way) -> str | None:
    """The value as evidence text: where it is, then its JSON, bounded and redacted, without what
    the names on the `way` to it, and its own, tell to be a secret. A value that holds names alone
    is shown on `NAMES_ALONE`, since they tell none."""
    return _cut(_redacted(location, value, way))


def _cut(text: str | None) -> str | None:
    return text and text[:MAX_SHOWN_CHARS]


def _redacted(location: str, value: Any, way: Way) -> str | None:
    """What `shown` gives, as far as it was read."""
    if value is ABSENT:
        return None
    # Written and redacted as far as well past what is shown: a large subtree, or one that aliases
    # repeat, then costs no more than a small one, and a credential that starts within what is
    # shown stays whole enough for its pattern to match.
    return redacted_json(f"{location}: "[:MAX_READ_CHARS], value, way)


def _values(side: list[Any], text: str, way: Way) -> list[str]:
    """Each value of a list as it is shown: of a secret's, the mark, unless it tells nothing, as
    `null` does, and of any other, what the list's text shows, or none where that has no end."""
    if way.secret:
        told = (type(None), bool, int, float)
        return [
            _json(value) if isinstance(value, told) and not way.withholds(value) else REDACTED
            for value in side
        ]
    try:
        values = json.loads(text)
    except ValueError:
        return []
    return [_json(value) for value in values] if isinstance(values, list) else []


def _apart(old: Any, new: Any, way: Way, texts: list[str]) -> dict[str, list[str]]:
    """The values that only one of two lists holds, each as it is shown, where some are redacted."""
    sides = (old, new)
    if not all(isinstance(side, list) and len(side) <= MAX_LISTED_VALUES for side in sides):
        return {}
    if not way.secret and not any(REDACTED in text for text in texts):
        return {}
    before, after = (_values(side, text, way) for side, text in zip(sides, texts, strict=True))
    if (len(before), len(after)) != (len(old), len(new)):
        return {}
    return {
        "gained": [text for value, text in zip(new, after, strict=True) if value not in old],
        "lost": [text for value, text in zip(old, before, strict=True) if value not in new],
    }


@dataclass
class Deltas:
    """One document's deltas, up to the budget, and whether one past it was left out."""

    path: str
    # The end of the time that the documents of the change have, which each comparison asks.
    deadline: Deadline | None = None
    items: list[StructuralDelta] = field(default_factory=list)
    truncated: bool = False

    def check_time(self) -> None:
        check_time(self.deadline)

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
        texts = [_redacted(location, side, way) for side in (old, new)]
        if kind in LISTED_KINDS:
            # The scenario reads them from the two texts, where those redacted can read alike, and
            # where the marks of some can leave no room for others.
            lists = [(text or "").removeprefix(f"{location}: ") for text in texts]
            metadata |= _apart(old, new, way, lists)
        if len(symbol) > MAX_SYMBOL_CHARS:
            symbol = symbol[: MAX_SYMBOL_CHARS - 3] + "..."
        self.items.append(
            StructuralDelta(
                path=self.path,
                symbol=symbol,
                kind=kind,
                old=_cut(texts[0]),
                new=_cut(texts[1]),
                old_lines=None,
                new_lines=None,
                hunk_id=None,
                metadata={"location": location, "context": context, **metadata},
            )
        )
