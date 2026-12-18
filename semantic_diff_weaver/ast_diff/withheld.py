"""Withhold the literals a sensitive name is given, or compared with, from every text that quotes
them.

`path_policy.redact_text` tells a secret by the name beside it in the same text. The analysis takes
code apart: it lists a call by itself and a parameter's default by itself, and it quotes the lines
that changed one by one, and then the name is in another text. The syntax tree holds the two
together, so each such literal is found there, before any text is written from the tree.
"""

from __future__ import annotations

import ast
import re
from bisect import bisect_left
from collections.abc import Callable, Iterable, Iterator, Sequence
from functools import lru_cache
from itertools import pairwise
from typing import Any, NamedTuple

from ..path_policy import (
    CAMEL_CASE_WORD,
    CAMEL_LABEL,
    LOOKUPS,
    SENSITIVE_LABELS,
    SENSITIVE_WORD,
)

# What is written for a withheld literal, as for what `redact_text` redacts.
REDACTED = "[REDACTED]"
# The attribute that marks a withheld literal and every node that holds one.
_HOLDS = "sdw_withheld"

# A sensitive word in a case-folded source. Unless a name is spelled with escapes, only code on a
# line that has one gives a literal to a sensitive name, and the tree is read no further than that.
_MENTION = re.compile(rf"(?x)(?<![a-z0-9]){SENSITIVE_WORD}(?![a-z0-9])")
# A sensitive word anywhere in a case-folded source, in a name or not, so on each line that has one
# of the others. It is found quickly, since what it starts with is all that is tried at each
# character, where `_MENTION` looks back at every one: the others are searched for on those lines
# only.
_ANYWHERE = re.compile(rf"(?x){SENSITIVE_WORD}")
# The end of a line as Python's parser counts them, which is not where `str.splitlines` ends some.
_LINE_END = re.compile(rb"\r\n|\r|\n")
_WORD = re.compile(r"\w")
# The end of a name that holds a secret itself, as `db_password`, `secret_access_key`, and
# `dbPassword` do, where `token_limit` and `password_min_length` hold something about one: only a
# name of the first kind is given a number to withhold.
HOLDS_A_SECRET = re.compile(
    rf"(?ix)(?:(?<![a-z0-9]){SENSITIVE_WORD}(?:(?:[_-]access)?[_-]key)? | {CAMEL_LABEL})\Z"
)
# The names of a keyword or a key that say nothing of what it holds, which is then still what the
# name around it is given: `password=Field(default='…')`. Any other, as `algorithm` or
# `description`, names what it holds, and that is no secret.
_SAYS_NOTHING = frozenset(
    {
        "const",
        "content",
        "data",
        "default",
        "default_value",
        "example",
        "examples",
        "fallback",
        "initial",
        "key",
        "plain",
        "plaintext",
        "raw",
        "text",
        "val",
        "value",
        "values",
    }
)
_CHARSETS = frozenset({"ascii", "latin-1", "latin1", "utf-8", "utf8"})
# The end of the name of a call that looks a value up by its name, or sets it under one, as the
# patterns read it, and the keywords that hold what a call falls back on.
_LOOKUP = re.compile(rf"(?i)(?<![a-z0-9])(?:{'|'.join(LOOKUPS)})\Z")
_FALLBACKS = frozenset({"default", "fallback"})
# A string put together, as `f'{salt}…'` is, and `t'…'`, which only exists on Python 3.14 and later.
_PUT_TOGETHER = (ast.JoinedStr, getattr(ast, "TemplateStr", ast.JoinedStr))


class Withheld(str):
    """A text some literals were withheld from, and the text it is compared as.

    The text shows each as `[REDACTED]`, so a call given one secret reads as that call given
    another. A change from one to the other is still a change, so the two are told apart by
    `compared`, the text that held the literals, which is never to be shown. It equals no plain
    text, not even the one it is compared as, so that no cache or table gives the one for the other.
    """

    __slots__ = ("compared",)
    compared: str

    def __new__(cls, shown: str, compared: str) -> Withheld:
        self = super().__new__(cls, shown)
        self.compared = compared
        return self

    def __getnewargs__(self) -> tuple[str, str]:  # type: ignore[override]
        return str(self), self.compared

    def __eq__(self, other: object) -> bool:
        return (
            isinstance(other, Withheld)
            and self.compared == other.compared
            and str(self) == str(other)
        )

    def __ne__(self, other: object) -> bool:
        return not self == other

    def __hash__(self) -> int:
        return hash((str(self), self.compared))


def compared(text: str) -> str:
    """The text that `text` is compared as, which is itself but for what was withheld from it."""
    return text.compared if isinstance(text, Withheld) else text


def composed(compose: Callable[[list[str]], str], parts: Iterable[str]) -> str:
    """The text `compose` makes of `parts`, compared as what it makes of what they are compared as."""
    texts = list(parts)
    shown = compose(texts)
    if not any(isinstance(text, Withheld) for text in texts):
        return shown
    whole = compose([compared(text) for text in texts])
    return shown if shown == whole else Withheld(shown, whole)


def unparsed(node: ast.AST, finish: Callable[[str], str]) -> str:
    """A node's code as `finish` leaves it, with the literals withheld from it, if it holds any."""
    whole = finish(ast.unparse(node))
    literals = _withheld_in(node)
    if not literals:
        return whole
    # Written over for one text and then restored, so that everything else the analysis reads of
    # the tree, a fingerprint among it, is of the code as it is.
    values = [literal.value for literal in literals]
    try:
        for literal in literals:
            literal.value = REDACTED.encode() if isinstance(literal.value, bytes) else REDACTED
        shown = finish(ast.unparse(node))
    finally:
        for literal, value in zip(literals, values, strict=True):
            literal.value = value
    return shown if shown == whole else Withheld(shown, whole)


def _withheld_in(node: ast.AST) -> list[ast.Constant]:
    """The literals `withhold` marked in a node. One put together since, as the parameters without
    their annotations are, holds marked nodes and has no mark of its own."""
    if not hasattr(node, _HOLDS) and (
        hasattr(node, "lineno")
        or not any(hasattr(child, _HOLDS) for child in ast.iter_child_nodes(node))
    ):
        return []
    return [
        child
        for child in ast.walk(node)
        if isinstance(child, ast.Constant) and hasattr(child, _HOLDS)
    ]


class Span(NamedTuple):
    """Where a withheld literal stands in its source: lines counted from 1, and columns in bytes."""

    line: int
    column: int
    end_line: int
    end_column: int


class _Part(NamedTuple):
    """A node to read; the sensitive name it is given to, if any; whether it is all that name is
    given; and what it holds, where each item it writes out has a name of its own."""

    node: ast.AST
    owner: str = ""
    whole: bool = False
    items: tuple[_Part, ...] | None = None


class _Held(NamedTuple):
    """A part, the f-string it is written in, if any, and the part that holds it."""

    part: _Part
    place: ast.AST | None
    holder: _Held | None


def withhold(tree: ast.Module, source: str) -> tuple[Span, ...]:
    """Mark in a module's tree each literal that a sensitive name is given or compared with, for
    `unparsed` to write `[REDACTED]` over, and return where they stand in its source, in order.

    A name is given what is assigned to it, alone or beside other targets; a parameter, its
    default; a keyword or a key, its value; a loop's variable, each item written out for it; and one
    that a call looks up, the string the call falls back on.
    What it is given may hold several literals, as `salt + '…'` and `Secret('…', encoding='utf-8')`
    do. Each is withheld but one that belongs to a nearer name, as the charset does there, or that
    a lookup looks up: `os.environ['PASSWORD']` names a secret and tells none.

    A literal is a string with a letter or a digit in it, or a number that is all that a name such
    as `password` is given. `None` and the booleans stay shown, and so does what is no literal.
    """
    mentions = _mentioning_lines(source)
    if not mentions:
        return ()
    spans: set[Span] = set()
    pending = [_Held(_Part(tree), None, None)]
    while pending:
        held = pending.pop()
        part, place, _ = held
        node = part.node
        # What is written out for several names is theirs, whatever line it is on.
        given = part.owner or part.items is not None
        if not given and not _mentions_one(node, mentions):
            continue
        if not isinstance(node, ast.Constant):
            if place is None and isinstance(node, ast.JoinedStr):
                # A piece of an f-string is placed in the whole of it: only from Python 3.12 does
                # it have a place of its own.
                place = node
            parts = _parts(node, part.owner) if part.items is None else part.items
            pending.extend(_Held(child, place, held) for child in parts)
        elif part.owner and _tells(node.value, part):
            spans.add(_span(place or node))
            marked: _Held | None = held
            while marked is not None and not hasattr(marked.part.node, _HOLDS):
                setattr(marked.part.node, _HOLDS, True)
                marked = marked.holder
    return tuple(sorted(spans))


def _mentioning_lines(source: str) -> list[int]:
    """The lines of a source that have a sensitive word, in order, counted as `_LINE_END` ends
    them."""
    text = source.replace("\r\n", "\n").replace("\r", "\n")
    folded = text.casefold()
    # The last word of a name in camel case, `dbPassword`, is told only by the source as it is
    # written. `CAMEL_CASE_WORD` ignores case as `re` does, which reads a dotless `i` and a capital
    # one with a dot as an `i`, where `casefold` keeps the first and writes the second with a dot
    # that combines.
    near = list(_lines_having(_ANYWHERE, folded.replace("\u0131", "i").replace("i\u0307", "i")))
    if not near:
        return []
    written, read = text.split("\n"), folded.split("\n")
    return [
        line
        for line in near
        if _MENTION.search(read[line - 1]) or CAMEL_CASE_WORD.search(written[line - 1])
    ]


def _lines_having(words: re.Pattern[str], text: str) -> Iterator[int]:
    """Each line of a text that has one of these words, once, counted from 1: a line is searched
    no further than its first."""
    line, read = 1, 0
    found = words.search(text)
    while found is not None:
        line += text.count("\n", read, found.start())
        yield line
        read = text.find("\n", found.end())
        if read < 0:
            return
        found = words.search(text, read)


def _mentions_one(node: Any, mentions: Sequence[int]) -> bool:
    """Whether a node takes one of these lines, or has no place of its own to tell by: the
    parameters of a function have none, and a `# type: ignore` has no end."""
    first, last = getattr(node, "lineno", None), getattr(node, "end_lineno", None)
    if first is None or last is None:
        return True
    for decorator in getattr(node, "decorator_list", ())[:1]:
        first = min(first, decorator.lineno)
    index = bisect_left(mentions, first)
    return index < len(mentions) and mentions[index] <= last


def _span(node: Any) -> Span:
    return Span(node.lineno, node.col_offset, node.end_lineno, node.end_col_offset)


def _tells(value: object, part: _Part) -> bool:
    """Whether a constant that a sensitive name is given tells a secret."""
    if isinstance(value, bytes):
        value = value.decode("latin-1")
    if isinstance(value, str):
        return _WORD.search(value) is not None
    number = type(value) in (int, float, complex)
    return number and part.whole and HOLDS_A_SECRET.search(part.owner) is not None


@lru_cache(maxsize=1024)
def names_a_secret(name: str) -> bool:
    """Whether the patterns redact a string that is compared with this name. They leave the kind of
    a secret shown, as in `token_type == 'bearer'`."""
    compared = f"{name} == '0'"
    return any(label.search(compared) is not None for label in SENSITIVE_LABELS)


def _string(node: ast.AST | None) -> str:
    """The string a literal holds, or none."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return ""


def _called(node: ast.Call) -> str:
    """The last name a call is made by: `get` for `form.get(…)`."""
    called = node.func
    return called.attr if isinstance(called, ast.Attribute) else getattr(called, "id", "")


def _looked_up(node: ast.Call) -> ast.expr | None:
    """The key that a call looks up, its first string: `form.get('password')`,
    `getattr(user, 'password')`, or `options.pop('password', None)`."""
    name = _called(node)
    if name.startswith("get") or name in {"pop", "setdefault"}:
        return next((item for item in node.args if _string(item)), None)
    return None


def _is_string(node: ast.AST) -> bool:
    """Whether an expression is a string by itself."""
    return isinstance(node, _PUT_TOGETHER) or (
        isinstance(node, ast.Constant) and isinstance(node.value, (bytes, str))
    )


def _sensitive(node: ast.AST) -> str:
    """The sensitive name that a string is, or ends in as `f'{prefix}_TOKEN'` does, or none."""
    name = _string(node.values[-1] if isinstance(node, ast.JoinedStr) and node.values else node)
    return name if names_a_secret(name) else ""


def _asked_for(node: ast.AST) -> str:
    """The sensitive name that a lookup is handed, or none: `getenv('PASSWORD')`."""
    if isinstance(node, ast.Call) and _LOOKUP.search(_called(node)):
        return next(filter(None, map(_sensitive, node.args)), "")
    return ""


def _fallbacks(node: ast.Call) -> dict[int, str]:
    """Each string that a call falls back on for a sensitive name it is handed, or sets under one,
    by its identity, to that name: the argument after the name in a lookup, as in
    `getenv('PASSWORD', '…')` or `setattr(user, 'password', '…')`, and in any call its `default` or
    its `fallback`, as in `add_argument('--password', default='…')`.

    Only a string by itself is one: what another call gives may be anything."""
    after = node.args[1:] if _LOOKUP.search(_called(node)) else []
    named = [item.value for item in node.keywords if item.arg in _FALLBACKS]
    if not (after or named):
        return {}
    names = [*map(_sensitive, node.args)]
    name = next(filter(None, names), "")
    found = [*zip(after, names, strict=False), *((value, name) for value in named)]
    return {id(value): name for value, name in found if name and _is_string(value)}


def _name_of(node: ast.AST | None) -> str:
    """What an expression is known by: a variable's name, an attribute's, or the key it looks up,
    `password` for `self.password`, `config['password']`, and `form.get('password')`."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, (ast.Await, ast.Starred)):
        return _name_of(node.value)
    if isinstance(node, ast.NamedExpr):
        return _name_of(node.target)
    if isinstance(node, ast.Subscript):
        return _string(node.slice)
    return _string(_looked_up(node)) if isinstance(node, ast.Call) else ""


def _secret(node: ast.AST | None) -> str:
    """The sensitive name an expression is known by, or none."""
    name = _name_of(node)
    return name if name and names_a_secret(name) else ""


def _named(name: str | None, value: ast.AST, owner: str) -> _Part:
    """What a keyword, a key, or a parameter is given: its own, unless its name says nothing of
    what it holds."""
    if name and names_a_secret(name):
        return _Part(value, name, True)
    if name and name.casefold() not in _SAYS_NOTHING:
        return _Part(value)
    return _Part(value, owner, True)


# Each target of an assignment, by its identity, to the first sensitive name in it, if any.
_Names = dict[int, str]


def _names_in(target: ast.expr, names: _Names) -> str:
    name = _secret(target)
    if isinstance(target, (ast.List, ast.Tuple)):
        found = [_names_in(item, names) for item in target.elts]
        name = next(filter(None, found), "")
    names[id(target)] = name
    return name


def _given(targets: Sequence[ast.expr], value: ast.expr, owner: str, names: _Names) -> _Part:
    """What the targets of an assignment are given: all of the value each, or where a target and
    the value are both written out, an item each, as in `user, password = 'admin', '…'`."""
    sensitive = [target for target in targets if names[id(target)]]
    if not sensitive:
        return _Part(value, owner, True)
    unpacked = [item for item in sensitive if isinstance(item, (ast.List, ast.Tuple))]
    items = value.elts if isinstance(value, (ast.List, ast.Tuple)) else []
    if (
        len(unpacked) == len(sensitive)
        and all(len(target.elts) == len(items) for target in unpacked)
        and not any(
            isinstance(item, ast.Starred)
            for written_out in (items, *(target.elts for target in unpacked))
            for item in written_out
        )
    ):
        each = (
            _given([target.elts[index] for target in unpacked], item, owner, names)
            for index, item in enumerate(items)
        )
        return _Part(value, items=tuple(each))
    return _Part(value, names[id(sensitive[0])], True)


def _assigned(
    targets: Sequence[ast.expr], value: ast.expr | None, owner: str = ""
) -> Iterator[_Part]:
    yield from map(_Part, targets)
    if value is not None:
        names: _Names = {}
        for target in targets:
            _names_in(target, names)
        yield _given(targets, value, owner, names)


def _iterated(target: ast.expr, iterable: ast.expr) -> Iterator[_Part]:
    """What a loop gives its target: each item of what it iterates, where they are written out."""
    yield _Part(target)
    names: _Names = {}
    if _names_in(target, names) and isinstance(iterable, (ast.List, ast.Set, ast.Tuple)):
        each = tuple(_given([target], item, "", names) for item in iterable.elts)
        yield _Part(iterable, items=each)
    else:
        yield _Part(iterable)


def _defaults(node: ast.arguments) -> Iterator[_Part]:
    positional = [*node.posonlyargs, *node.args]
    without = len(positional) - len(node.defaults)
    for argument, default in (
        *zip(positional[without:], node.defaults, strict=True),
        *zip(node.kwonlyargs, node.kw_defaults, strict=True),
    ):
        if default is not None:
            yield _named(argument.arg, default, "")
    every = (*positional, *node.kwonlyargs, node.vararg, node.kwarg)
    yield from (_Part(argument) for argument in every if argument is not None)


def _handed(node: ast.Call, owner: str) -> Iterator[_Part]:
    """What a call is handed, which goes into what it gives, but for the key it looks up, a
    charset, the name of an environment variable, as in `password = env('DB_PASSWORD')`, and a
    regular expression: one that finds secrets is none."""
    if _called(node) == "compile":
        owner = ""
    yield _Part(node.func, owner)
    key, fallbacks = _looked_up(node), _fallbacks(node)
    for item in node.args:
        text = _string(item)
        told = (
            item is key
            or text.casefold() in _CHARSETS
            or (text.isupper() and text.isidentifier() and names_a_secret(text))
        )
        yield _Part(item, fallbacks.get(id(item), "" if told else owner))
    for keyword in node.keywords:
        yield _Part(keyword, fallbacks.get(id(keyword.value), owner))


def _either(node: ast.BoolOp, owner: str) -> Iterator[_Part]:
    """What an `and` or an `or` gives, which is any of its values. In an `or`, a lookup by a
    sensitive name falls back on every string after it: `getenv('PASSWORD') or '…'`."""
    name = ""
    for value in node.values:
        yield _Part(value, name if name and _is_string(value) else owner)
        if isinstance(node.op, ast.Or):
            name = name or _asked_for(value)


def _compared(node: ast.Compare) -> Iterator[_Part]:
    """What each side of a comparison is compared with, where that has a sensitive name: by `==` or
    `!=`, in either order, or as the collection that `in` looks for it in."""
    sides = [node.left, *node.comparators]
    owners = [""] * len(sides)
    for index, (operator, (left, right)) in enumerate(zip(node.ops, pairwise(sides), strict=True)):
        if isinstance(operator, (ast.Eq, ast.NotEq)):
            owners[index] = owners[index] or _secret(right)
            owners[index + 1] = _secret(left)
        elif isinstance(operator, (ast.In, ast.NotIn)) and isinstance(
            right, (ast.List, ast.Set, ast.Tuple)
        ):
            owners[index + 1] = _secret(left)
    yield from map(_Part, sides, owners)


# The nodes whose value is made of what they hold: each part is given to what the whole is.
_MADE_OF = (
    ast.Attribute,
    ast.Await,
    ast.BinOp,
    ast.List,
    ast.MatchAs,
    ast.MatchOr,
    ast.MatchSequence,
    ast.MatchValue,
    ast.Set,
    ast.Starred,
    ast.Tuple,
    *_PUT_TOGETHER,
)


def _parts(node: ast.AST, owner: str) -> Iterator[_Part]:
    """What a node holds, each with the sensitive name it is given to."""
    if isinstance(node, ast.Assign):
        yield from _assigned(node.targets, node.value)
    elif isinstance(node, (ast.AnnAssign, ast.AugAssign, ast.NamedExpr)):
        yield from _assigned([node.target], node.value, owner)
        if isinstance(node, ast.AnnAssign):
            yield _Part(node.annotation)
    elif isinstance(node, ast.arguments):
        yield from _defaults(node)
    elif isinstance(node, ast.Call):
        yield from _handed(node, owner)
    elif isinstance(node, ast.BoolOp):
        yield from _either(node, owner)
    elif isinstance(node, ast.keyword):
        yield _named(node.arg, node.value, owner)
    elif isinstance(node, ast.Dict):
        for key, value in zip(node.keys, node.values, strict=True):
            if key is not None:
                yield _Part(key)
            yield _named(_string(key) or _name_of(key), value, owner)
    elif isinstance(node, ast.Compare):
        yield from _compared(node)
    elif isinstance(node, (ast.AsyncFor, ast.For)):
        yield from _iterated(node.target, node.iter)
        yield from map(_Part, (*node.body, *node.orelse))
    elif isinstance(node, ast.comprehension):
        yield from _iterated(node.target, node.iter)
        yield from map(_Part, node.ifs)
    elif isinstance(node, ast.IfExp):
        yield from (_Part(node.test), _Part(node.body, owner), _Part(node.orelse, owner))
    elif isinstance(node, (ast.FormattedValue, ast.Subscript)):
        yield _Part(node.value, owner)
        rest = node.slice if isinstance(node, ast.Subscript) else node.format_spec
        if rest is not None:
            yield _Part(rest)
    elif isinstance(node, ast.Lambda):
        yield from (_Part(node.args), _Part(node.body, owner))
    elif isinstance(node, (ast.GeneratorExp, ast.ListComp, ast.SetComp)):
        yield _Part(node.elt, owner)
        yield from map(_Part, node.generators)
    elif isinstance(node, ast.Match):
        name = _secret(node.subject)
        yield _Part(node.subject)
        for case in node.cases:
            yield _Part(case.pattern, name)
            yield from (_Part(item) for item in (case.guard, *case.body) if item is not None)
    else:
        given = owner if isinstance(node, _MADE_OF) else ""
        yield from (_Part(child, given) for child in ast.iter_child_nodes(node))


def redacted_source(source: str, spans: Sequence[Span]) -> str:
    """A module's source with `[REDACTED]` over the literals at `spans`, on each line they take, so
    that any line of it can be quoted by itself."""
    if not spans:
        return source
    # In bytes, as the tree counts columns, so that a line of any length is read once.
    text = source.encode("utf-8", "surrogatepass")
    starts = [0, *(end.end() for end in _LINE_END.finditer(text))]
    parts: list[str] = []
    read = 0
    for line, column, end_line, end_column in spans:
        start, end = starts[line - 1] + column, starts[end_line - 1] + end_column
        parts.append(text[read:start].decode("utf-8", "surrogatepass"))
        for row in text[start:end].decode("utf-8", "surrogatepass").splitlines(keepends=True):
            # Quoted, since a pattern that meets the mark beside a name takes a string whole.
            shown = row.rstrip()
            parts.append(f"'{REDACTED}'{row[len(shown) :]}" if shown else row)
        read = end
    parts.append(text[read:].decode("utf-8", "surrogatepass"))
    return "".join(parts)
