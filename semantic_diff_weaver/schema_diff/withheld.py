"""Withhold what a document gives a sensitive name from the text that shows it.

`path_policy.redact_text` tells a secret by the name right beside it in the same text. A document
keeps the two apart: the `default` of a property `password` is a level below that name, and so is
what a configuration file nests under `credentials`. The names on the way to a value tell what it
is, so each such value is withheld where they are still known, as its text is written.

A string of a document can hold both, as a description does that shows a JSON example. The text that
shows it is JSON, which escapes its quotes and its line breaks, and the patterns read no name and no
value past an escape. So they read each string that has one by itself too, as the document means it.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from collections.abc import Iterable, Iterator
from functools import lru_cache
from itertools import accumulate
from typing import NamedTuple

from ..ast_diff.withheld import HOLDS_A_SECRET, REDACTED, names_a_secret
from ..path_policy import Span, redact_spans, redact_text, secret_spans
from .load import JsonValue

# How much is written of a text, and read of the names in a key or a location: a name that goes on
# past it leaves no room for what it is given.
MAX_READ_CHARS = 1200
# How much of an object's own `name` is read.
_MAX_NAME_CHARS = 200
_JSON = json.JSONEncoder(ensure_ascii=False)
# The names that a key, or a delta's location, holds, as `spring.mail.password` and
# `parameter query api_key default` do; `[]` and `*` stand for each item of what comes before.
_NAMES = re.compile(r"\[\]|\*|[\w$-]+")
_WORDS = re.compile(r"\w+")
# A string of a document's JSON, as far as its closing quote or, where the text is cut within it, its
# last whole character, and how JSON writes each character of one.
_STRING = re.compile(r'"(?P<body>[^"\\]*(?:\\(?:[^u]|u[0-9a-f]{4})[^"\\]*)*)"?')
_WRITTEN = re.compile(r"[^\\]|\\(?:[^u]|u[0-9a-f]{4})")
# A quote that a text within a string escapes, as `curl -d "{\"password\": \"x\"}"` does, and each
# character of a string, one of those quotes with its backslashes.
_ESCAPED_QUOTE = re.compile(r"\\[\"']")
_UNESCAPED = re.compile(r"(?s)(?:(?<!\\)\\+(?=[\"']))?.")
# The words of a schema that say something about a value and tell none, so a test needs them and
# they stay shown: the type of a `password`, its format, and its description.
_DESCRIBES = frozenset(
    {
        "$anchor",
        "$comment",
        "$id",
        "$ref",
        "$schema",
        "collectionformat",
        "contentencoding",
        "contentmediatype",
        "description",
        "discriminator",
        "externaldocs",
        "format",
        "in",
        "markdowndescription",
        "name",
        "pattern",
        "required",
        "style",
        "summary",
        "title",
        "type",
    }
)
# The keys whose list is of values, or of schemas, that may each stand there.
_CHOICES = frozenset({"allof", "anyof", "enum", "examples", "oneof", "prefixitems"})
# The keys that say nothing of what they hold, which is then still what the name around them is
# given: those of a schema for a value or for another schema, and those such as `value`.
_SAYS_NOTHING = _CHOICES | {
    "additionalproperties",
    "const",
    "content",
    "data",
    "default",
    "else",
    "example",
    "if",
    "items",
    "key",
    "not",
    "properties",
    "schema",
    "then",
    "value",
    "values",
}


class Way(NamedTuple):
    """What the names on the way to a value tell of it."""

    # Whether one of them is sensitive, and none after it says that what it holds only describes
    # the secret.
    secret: bool = False
    # Whether a number would be the secret itself, since the nearest name that says anything is a
    # secret's own: that of `password`, and not that of `password.min_length`.
    number: bool = False
    # Whether that name is a plural, `passwords`: a number is how many, but one in a list is one
    # of them.
    several: bool = False

    def into(self, names: str) -> Way:
        """The way on through a key, or a delta's location, and each name it holds."""
        way = self
        for name in _NAMES.findall(names[:MAX_READ_CHARS]):
            way = _past(way, name)
        return way

    def item(self) -> Way:
        """The way on to each item of a list."""
        return Way(self.secret, self.number or self.several)

    def withholds(self, value: JsonValue) -> bool:
        """Whether a value would tell the secret: a string with a letter or a digit, or a number.
        `null` and the booleans stay shown."""
        if isinstance(value, str):
            return self.secret and _WORDS.search(value) is not None
        return self.number and type(value) in (int, float)

    def named(self, name: JsonValue) -> Way:
        """The way to what an object gives its own `name`, as a parameter does, and a variable of
        a list: its `schema`, its `default`, its `value`."""
        own = Way().into(name[:_MAX_NAME_CHARS]) if isinstance(name, str) else self
        return own if own.secret else self


class _NamesAlone(Way):
    """The way into a value that holds names alone, as what an operation requires of its callers
    does: an `api_key` there is the name of a scheme, and nothing on the way is withheld. It goes
    on as itself, and so never through `_past`, whose cache would take it for `Way()`."""

    __slots__ = ()

    def into(self, names: str) -> Way:
        return self

    def item(self) -> Way:
        return self

    def withholds(self, value: JsonValue) -> bool:
        return False

    def named(self, name: JsonValue) -> Way:
        return self


NAMES_ALONE: Way = _NamesAlone()


# Each key of a document is one of few names, over and over.
@lru_cache(maxsize=1024)
def _past(way: Way, name: str) -> Way:
    if name in {"[]", "*"}:
        return way.item()
    word = _keyword(name)
    if word in _DESCRIBES:
        return Way()
    if word in _SAYS_NOTHING:
        return way._replace(several=way.several and word not in _CHOICES)
    if names_a_secret(name):
        return Way(secret=True, number=HOLDS_A_SECRET.search(name) is not None)
    if word.endswith("s") and names_a_secret(name[:-1]):
        return Way(secret=True, several=True)
    return Way(secret=way.secret)


def _keyword(name: str) -> str:
    """A key as the words above are written, without the mark of an extension: `x-example`."""
    return name.casefold().removeprefix("x-")


def _parts(value: JsonValue, way: Way) -> Iterator[tuple[str, str]]:
    """The JSON of a value, part by part: each as it is shown, and as the document has it. The two
    are the same but for what is withheld."""
    if isinstance(value, dict) and value:
        own = way.named(value.get("name"))
        opening = "{"
        for key in sorted(value):
            before = f"{opening}{_JSON.encode(key)}: "
            yield before, before
            around = own if _keyword(key) in _SAYS_NOTHING else way
            yield from _parts(value[key], around.into(key))
            opening = ", "
        yield "}", "}"
    elif isinstance(value, list) and value:
        way = way.item()
        opening = "["
        for item in value:
            yield opening, opening
            yield from _parts(item, way)
            opening = ", "
        yield "]", "]"
    else:
        text = _JSON.encode(value)
        yield f'"{REDACTED}"' if way.withholds(value) else text, text


def _redact(text: str) -> str:
    return redact_text(text, max_chars=sys.maxsize)


def _words(redacted: str) -> Counter[str]:
    return Counter(_WORDS.findall(redacted.replace(REDACTED, " ")))


def _spread(secrets: Iterable[Span], units: list[str], start: int = 0) -> list[Span]:
    """Where the secrets of a text are in another, which writes each of its characters as one of these
    units, from `start` on."""
    at = list(accumulate(map(len, units), initial=start))
    return [(at[first], at[last]) for first, last in secrets]


def _secrets_of_strings(shown: str, start: int) -> list[Span]:
    """Where the patterns find a secret in a string of the JSON from `start` on, read by itself."""
    secrets: list[Span] = []
    for string in _STRING.finditer(shown, start):
        if "\\" not in string["body"]:
            continue
        text = json.loads(f'"{string["body"]}"')
        found = list(secret_spans(text))
        if _ESCAPED_QUOTE.search(text):
            units = _UNESCAPED.findall(text)
            found += _spread(secret_spans("".join(unit[-1] for unit in units)), units)
        if found:
            secrets += _spread(found, _WRITTEN.findall(string["body"]), string.start("body"))
    return secrets


def redact_shown(shown: str, start: int) -> str:
    """What is shown of a document, its JSON from `start` on, without what the patterns redact in it
    or in any of its strings read by itself."""
    secrets = _secrets_of_strings(shown, start) if "\\" in shown else []
    return redact_spans(shown, [*secret_spans(shown), *secrets]) if secrets else _redact(shown)


def _last_word(text: str) -> str:
    """The word a text ends with, if it ends with one."""
    found = _WORDS.match(text[::-1])
    return found[0][::-1] if found else ""


def redacted_json(place: str, value: JsonValue, way: Way) -> str:
    """`place` and the JSON of a value, redacted, and without what the names on the way to it, and
    those within it, tell to be a secret. On `NAMES_ALONE`, the patterns are all that redact it.

    The JSON is written a part at a time, as far as is read of it: aliases can repeat a value
    without repeating its text, and so make it far longer written than the document is. The
    patterns read the document's own text too, as far as `MAX_READ_CHARS`, and no word they
    redact there is shown here. They can read on past a value that is withheld, as from the
    `token=` that one ends with or the private key that one opens and does not close, and redact
    what follows it. Where a word of that would then be shown, the whole value is withheld.
    """
    shown = own = place
    # Where, in what is shown, what is read of the document's own text ends. After a long secret
    # more is shown than that, and after short ones no less, though the mark is longer than they
    # are: a pattern needs the end of what it redacts, as the `@` after the password of an address.
    end = len(place)
    for part, written in _parts(value, way):
        if len(own) < MAX_READ_CHARS:
            read = written[: MAX_READ_CHARS - len(own)]
            own += read
            end = len(shown) + len(read if part == written else part)
        shown += part[: max(MAX_READ_CHARS, end) - len(shown)]
        if len(own) >= MAX_READ_CHARS and len(shown) >= MAX_READ_CHARS:
            break
    if shown == own:
        return redact_shown(shown, len(place))
    told, left = _redact(shown), _redact(own)
    # A word that is read in part, and that the patterns leave, is shown whole.
    divided = _last_word(shown[:end])
    if divided == _last_word(left):
        end -= len(divided)
    if _words(told) <= _words(left) + _words(shown[end:]):
        return redact_shown(shown, len(place))
    whole = _redact(place) + REDACTED
    return whole if _words(whole) <= _words(left) else REDACTED
