"""Redaction searches text the analyzed repository wrote: no such text makes it slow or takes much
memory, and none shows what the patterns through 0.35.2 redacted, nor what the others redact where
names in camel case are not read. Nor does a document that holds it as a string, whose quotes and
line breaks its JSON escapes, show what is redacted in the string itself."""

from __future__ import annotations

import itertools
import json
import random
import re
import sys
import time
import tracemalloc
from collections import Counter
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from semantic_diff_weaver import path_policy
from semantic_diff_weaver.path_policy import (
    BEARER_VALUE,
    PRIVATE_KEY,
    REDACTIONS,
    redact_spans,
    redact_text,
    secret_spans,
)
from semantic_diff_weaver.schema_diff.withheld import redact_shown
from semantic_diff_weaver.service import analyze

ROOT = Path(__file__).parents[2]
# The patterns through 0.35.2 took more than 30 seconds on each text of this many characters that
# holds no secret, and would take months on the first. These take about a tenth of a second.
LENGTH = 300_000
SECONDS = 5.0
# Each time a pattern repeats a group takes memory until the search ends. The patterns through 0.35.2
# took at most 84 bytes a character, for a long label. A group that every bracket repeats takes 180.
BYTES = 100 * LENGTH

PASS = "pass_" * (LENGTH // 5)
LABEL = "x_" * (LENGTH // 2)
DOTTED = "a." * (LENGTH // 2)
BLANKS = " " * LENGTH
EYJ = "eyJ-" * (LENGTH // 4)
COMPARED = "password == " * (LENGTH // 12)
UNION = " | a" * (LENGTH // 4)
HUMPS = "aB" * (LENGTH // 2)
# Each hostile text and what redaction makes of it: the text itself where it holds no secret, and
# the secret gone where one follows what made the search slow.
HOSTILE = {
    "a sensitive word, over and over": (PASS, PASS),
    "a sensitive word, then a long label": (f"pass_{LABEL}", f"pass_{LABEL}"),
    "a label without a sensitive word": (LABEL, LABEL),
    "a name of many dashes": ("a-" * (LENGTH // 2), "a-" * (LENGTH // 2)),
    "a name of many dots": (DOTTED, DOTTED),
    "a name of many plus signs": ("a+" * (LENGTH // 2), "a+" * (LENGTH // 2)),
    # Long enough, it is a key to the pattern for keys, up to its last letter.
    "the start of a key, over and over": ("sk-" * (LENGTH // 3), "[REDACTED]-"),
    "a long scheme, then a long user": (f"{DOTTED}://{LABEL}", f"{DOTTED}://{LABEL}"),
    "blanks where a credential goes": (f"authorization:{BLANKS},", f"authorization:{BLANKS},"),
    "blank lines where a credential goes": (
        "authorization=" + "\n" * LENGTH,
        "authorization=" + "\n" * LENGTH,
    ),
    "the start of a token, over and over": (EYJ, EYJ),
    "a token whose last part ends no word": (
        f"{EYJ}.{'a' * LENGTH}.{'-' * LENGTH}",
        f"{EYJ}.{'a' * LENGTH}.{'-' * LENGTH}",
    ),
    "a secret after a sensitive word, over and over": (
        f"{PASS}id = 'hunter2'",
        f"{PASS}id = [REDACTED]",
    ),
    "a secret after a long label": (f"{LABEL}token: hunter2", f"{LABEL}token: [REDACTED]"),
    "a password after a long scheme": (
        f"{DOTTED}a://user:hunter2@host",
        f"{DOTTED}a://user:[REDACTED]@host",
    ),
    # Two patterns redact it, the second all but the first one's closing bracket.
    "a credential after blanks": (
        f"authorization:{BLANKS}hunter2",
        f"authorization:{BLANKS}[REDACTED]]",
    ),
    "a token after the start of one, over and over": (
        f"x-{EYJ}.{'a' * 10}.{'b' * 10}",
        "x-[REDACTED]",
    ),
    "a label, then an endless operator": ("password" + "=" * LENGTH, "password" + "=" * LENGTH),
    "a label that is a key, then blanks": (f"password']{BLANKS}", f"password']{BLANKS}"),
    "a label compared with no string, over and over": (
        f"{COMPARED}'hunter2'",
        f"{COMPARED}[REDACTED]",
    ),
    "a compared string without a word": (
        "password == '" + "(" * LENGTH,
        "password == '" + "(" * LENGTH,
    ),
    "a label and its value, over and over": (
        "pass=a " * (LENGTH // 7),
        "pass=[REDACTED] " * (LENGTH // 7),
    ),
    "the first line of a private key, over and over": (
        "-----BEGIN PRIVATE KEY-----" * (LENGTH // 27),
        "[REDACTED]",
    ),
    "a label within the value of another, over and over": (
        "password=(" * (LENGTH // 10),
        "password=[REDACTED]",
    ),
    "strings that open within a value, over and over": (
        "password=" + "('" * (LENGTH // 2),
        "password=[REDACTED]",
    ),
    "a string of escaped quotes that never closes": (
        "password='" + r"\'" * (LENGTH // 2),
        "password=[REDACTED]",
    ),
    "a string of the other quotes that never closes": (
        "password='" + '"' * LENGTH,
        "password=[REDACTED]",
    ),
    "a triple-quoted string of quotes that never closes": (
        "password='''" + "a'" * (LENGTH // 2),
        "password=[REDACTED]",
    ),
    "triple quotes that the next label's close, over and over": (
        "password='''a " * (LENGTH // 14 // 2 * 2),
        "password=[REDACTED] " * (LENGTH // 14 // 2),
    ),
    # A string that nothing closes is read as far as its line's end, whatever follows its quote, and
    # the label's line from its start, to tell whether that quote closes a string instead.
    "a bare quote after a label, then a long line": (
        "password = ' " + "a " * (LENGTH // 2),
        "password = [REDACTED]",
    ),
    "bare quotes after labels, each closing the last one's string": (
        "password = ' " * (LENGTH // 26 * 2),
        "password = [REDACTED] " * (LENGTH // 26),
    ),
    "labels within strings that their quotes close, over and over": (
        "'token=' in " * (LENGTH // 12),
        "'" + "token=[REDACTED]" * (LENGTH // 12) + " in ",
    ),
    "lines of a label and a bare quote": (
        "password = ' x\n" * (LENGTH // 15),
        "password = [REDACTED]\n" * (LENGTH // 15),
    ),
    "the same, each line ended by a carriage return": (
        "password = ' x\r" * (LENGTH // 15),
        "password = [REDACTED]\r" * (LENGTH // 15),
    ),
    "strings, then a label and a bare quote": (
        "'a' " * (LENGTH // 4) + "password = ' x",
        "'a' " * (LENGTH // 4) + "password = [REDACTED]",
    ),
    "many signs after a label, then a bare quote": (
        "password" + "=" * LENGTH + "' x",
        "password=[REDACTED]",
    ),
    "a long annotation, then a bare quote": (
        "password: " + "a" * LENGTH + " = ' x",
        "password: [REDACTED]",
    ),
    "a bare quote within a long string of the other kind": (
        '"' + "a " * (LENGTH // 2) + "password = ' x\" + y",
        '"' + "a " * (LENGTH // 2) + "password = [REDACTED] + y",
    ),
    "brackets that open in an annotation, over and over": (
        "password: a" + "[" * LENGTH,
        "password: [REDACTED]",
    ),
    "brackets within those of an annotation, over and over": (
        "password: a[" + "[]" * (LENGTH // 2),
        "password: [REDACTED]]" + "[]" * (LENGTH // 2 - 1),
    ),
    "an annotation of many types": (f"password: a{UNION}", f"password: [REDACTED]{UNION}"),
    "a lookup within a lookup, over and over": ("get(" * (LENGTH // 4), "get(" * (LENGTH // 4)),
    "a lookup of a long name": (f"get('{PASS}id', 'hunter2')", f"get('{PASS}id', [REDACTED])"),
    "a lookup, then blanks": (f"get('token'{BLANKS}", f"get('token'{BLANKS}"),
    "a lookup and what it gives, over and over": (
        "get('token','a')" * (LENGTH // 16),
        "get('token',[REDACTED])" * (LENGTH // 16),
    ),
    "a lookup and what is looked for, over and over": (
        "get('token')or'a' in " * (LENGTH // 21),
        "get('token')or'a' in " * (LENGTH // 21),
    ),
    "a lookup of escaped quotes": (
        "get('" + "\\'" * (LENGTH // 2) + "', 'token', 'hunter2')",
        "get('" + "\\'" * (LENGTH // 2) + "', 'token', [REDACTED])",
    ),
    "an escaped quote after a call's bracket, over and over": (
        '(\\"' * (LENGTH // 3),
        '(\\"' * (LENGTH // 3),
    ),
    "an escaped quote after a call's argument, over and over": (
        "('a'\\\"" * (LENGTH // 6),
        "('a'\\\"" * (LENGTH // 6),
    ),
    "a call of many sensitive names": (
        "f(" + "'token'," * (LENGTH // 8),
        "f(" + "'token'," * (LENGTH // 8),
    ),
    # Were a string here read as a value is, it could end at the quotes of any after it.
    "triple-quoted strings before the name of a lookup, over and over": (
        "get('''a''', " * (LENGTH // 13) + "'token', 'hunter2')",
        "get('''a''', " * (LENGTH // 13) + "'token', [REDACTED])",
    ),
    "triple quotes that the next lookup's close, over and over": (
        "get('token', '''" * (LENGTH // 16),
        "get('token', [REDACTED]",
    ),
    "calls that open with a sensitive name, then many arguments": (
        "f('token'," * (LENGTH // 20) + "a=1," * (LENGTH // 8) + "default='hunter2')",
        "f('token'," * (LENGTH // 20) + "a=1," * (LENGTH // 8) + "default=[REDACTED])",
    ),
    "a name of many words in camel case": (HUMPS, HUMPS),
    "a sensitive word that another follows, over and over": (
        "aToken" * (LENGTH // 6),
        "aToken" * (LENGTH // 6),
    ),
    # The last capital of a run starts the word that a small letter follows.
    "a secret after a long name in camel case": (
        f"{HUMPS}Token = 'hunter2'",
        f"{HUMPS}Token = [REDACTED]",
    ),
    "a secret after a run of capitals": (
        "A" * LENGTH + "Token=a",
        "A" * LENGTH + "Token=[REDACTED]",
    ),
    "a label in camel case and its value, over and over": (
        "aToken=a " * (LENGTH // 9),
        "aToken=[REDACTED] " * (LENGTH // 9),
    ),
    "a label in camel case within the value of another, over and over": (
        "aPassword=(" * (LENGTH // 11),
        "aPassword=[REDACTED]",
    ),
    "labels of both kinds within each other's values, over and over": (
        "password=(aToken=(" * (LENGTH // 18),
        "password=[REDACTED]",
    ),
    "a call of many names in camel case": (
        "f(" + "'aToken'," * (LENGTH // 9),
        "f(" + "'aToken'," * (LENGTH // 9),
    ),
    "a lookup of a long name in camel case": (
        f"get('{HUMPS}Token', 'hunter2')",
        f"get('{HUMPS}Token', [REDACTED])",
    ),
    "a lookup in camel case and what it gives, over and over": (
        "get('aToken','a')" * (LENGTH // 17),
        "get('aToken',[REDACTED])" * (LENGTH // 17),
    ),
    # Each kind of label reads its own values, so a line can be read once for each.
    "bare quotes after labels in camel case, each closing the last one's string": (
        "aPassword = ' " * (LENGTH // 28 * 2),
        "aPassword = [REDACTED] " * (LENGTH // 28),
    ),
    "lines of labels of both kinds and bare quotes": (
        "password = ' aToken: \" x\n" * (LENGTH // 25),
        "password = [REDACTED]\n" * (LENGTH // 25),
    ),
}


@pytest.mark.parametrize(("text", "expected"), HOSTILE.values(), ids=HOSTILE)
def test_hostile_text_is_redacted_in_memory_linear_in_its_length(text: str, expected: str) -> None:
    tracemalloc.start()
    try:
        redacted = redact_text(text, max_chars=sys.maxsize)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < BYTES
    # Compared first: pytest's account of how two such texts differ would never end.
    as_expected = redacted == expected
    assert as_expected


@pytest.mark.performance
@pytest.mark.no_cover
@pytest.mark.parametrize("text", [text for text, _ in HOSTILE.values()], ids=HOSTILE)
def test_hostile_text_is_redacted_in_time_linear_in_its_length(text: str) -> None:
    """Timed alone, as a performance test, and without tracemalloc, which took most of the time it
    was timed with. The clock is the processor's, and processes that share its cores lengthen that
    too: on 2026-12-18, with three pytest-xdist workers beside it, the test of one text took 4.97
    seconds on one of CI's legs."""
    # What the test above made of the text, if it ran in this process, is remembered.
    redact_text.cache_clear()
    started = time.process_time()
    redact_text(text, max_chars=sys.maxsize)
    assert time.process_time() - started < SECONDS


# As long a string of a document as makes a text as long as those above, and what redaction makes
# of it. Its JSON is read for its strings, each that holds an escape by itself, and by itself once
# more, without the backslashes before its quotes, where it escapes some itself.
WIDTH = LENGTH // 6
HOSTILE_STRINGS = {
    "quotes": ('"' * WIDTH,) * 2,
    "backslashes": ("\\" * WIDTH,) * 2,
    "line breaks": ("\n" * WIDTH,) * 2,
    "controls": ("\0" * WIDTH,) * 2,
    "quotes that it escapes": ('\\"' * (WIDTH // 2),) * 2,
    "long runs of backslashes before quotes": (("\\" * 999 + '"') * (WIDTH // 1000),) * 2,
    "a label between quotes that never ends": ('"' + "pass_" * (WIDTH // 5),) * 2,
    "examples": (
        '{"password": "x"}\n' * (WIDTH // 18),
        '{"password": [REDACTED]}\n' * (WIDTH // 18),
    ),
    "examples within a command": (
        r"{\"password\": \"x\"} " * (WIDTH // 22),
        r"{\"password\": [REDACTED]} " * (WIDTH // 22),
    ),
    "lines": ("\npassword: x" * (WIDTH // 12), "\npassword: [REDACTED]" * (WIDTH // 12)),
}


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False)


@pytest.mark.parametrize(("text", "expected"), HOSTILE_STRINGS.values(), ids=HOSTILE_STRINGS)
def test_a_hostile_string_is_redacted_in_memory_linear_in_its_length(
    text: str, expected: str
) -> None:
    written = _json(text)
    tracemalloc.start()
    try:
        redacted = redact_shown(written, 0)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    # Where a secret is takes more than the text does, and no document is read past 4,800 characters.
    assert peak < 2 * BYTES
    as_expected = redacted == _json(expected)
    assert as_expected


@pytest.mark.performance
@pytest.mark.no_cover
@pytest.mark.parametrize(
    "text", [text for text, _ in HOSTILE_STRINGS.values()], ids=HOSTILE_STRINGS
)
def test_a_hostile_string_is_redacted_in_time_linear_in_its_length(text: str) -> None:
    written = _json(text)
    redact_text.cache_clear()
    secret_spans.cache_clear()
    started = time.process_time()
    redact_shown(written, 0)
    assert time.process_time() - started < SECONDS


def test_a_committed_string_cannot_hold_an_analysis(repo_factory) -> None:
    """One constant of 6 KB took an analysis 250 seconds, in searches its AST deadline cannot stop.
    The file was then past that deadline, 10 seconds, and its changes went unread."""
    hostile = {
        "LABEL": "pass_" * 1200,
        "HEADER": "authorization:" + " " * 6000,
        "SCHEME": "a." * 3000,
    }
    repo, base, head = repo_factory(
        {"settings.py": "".join(f"{name} = 'a'\n" for name in hostile)},
        {"settings.py": "".join(f"{name} = {text!r}\n" for name, text in hostile.items())},
    )
    started = time.perf_counter()
    envelope = analyze({"repo_path": str(repo), "base_ref": base, "head_ref": head})
    assert time.perf_counter() - started < 10
    assert envelope["success"] is True
    assert envelope["analysis"]["scope"]["omitted"] == []
    (change,) = envelope["analysis"]["behavior_changes"]
    assert all(f"{name} = " in change["evidence"][0]["new"] for name in hostile)


# The four patterns that hostile text made slow, as they were through 0.35.2. They say more plainly
# than those that replaced them what is a secret, so they say here what redaction has to hide.
PLAIN_LABELED = (
    re.compile(r"(?i)(?P<label>\b[a-z][a-z0-9+.-]*://[^\s/@:]+:)[^\s/@]+(?=@)"),
    re.compile(
        r"(?i)(?P<label>\b(?:authorization|proxy-authorization)\b\s*[:=]\s*"
        r"[\"']?(?:basic|bearer)?\s*)[A-Za-z0-9+/_.=-]+"
    ),
    BEARER_VALUE,
    re.compile(
        r"""(?ix)
        (?P<label>
            (?<![A-Za-z0-9])
            [\"']?
            (?:[A-Za-z0-9]+[_-])*
            (?:
                api[_-]?key
                | access[_-]?token
                | auth(?:entication|orization)?[_-]?token
                | authorization
                | client[_-]?secret
                | credential(?:s)?
                | pass(?:word|wd)?
                | private[_-]?key
                | secret
                | token
            )
            (?:[_-][A-Za-z0-9]+)*
            [\"']?
            \s*[:=]\s*
        )
        (?:
            [rubf]*[\"'][^\"'\r\n]+[\"']
            | [^\s,}\]]+
        )
        """
    ),
)
PLAIN_WHOLE = (
    PRIVATE_KEY,
    *REDACTIONS,
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
)


def _redacted_plainly(text: str) -> str:
    for pattern in PLAIN_LABELED:
        text = pattern.sub(r"\g<label>[REDACTED]", text)
    for pattern in PLAIN_WHOLE:
        text = pattern.sub("[REDACTED]", text)
    return text


def _labels() -> Iterator[str]:
    prefixes = ("", "x_", "AWS-", "pass_", "x__", "_", "9", "\u00e9")
    # The last three hold no sensitive word, and the folded letters match `s` and `k`.
    words = (
        *("api_key", "APIKEY", "accessToken", "authtoken", "authentication_token"),
        *("Authorization", "clientsecret", "credentials", "credential", "pass", "passwd"),
        *("Password", "pa\u017f\u017fword", "private-\u212aey", "secret", "token"),
        *("key", "passport", "api__key"),
    )
    suffixes = ("", "_id", "-v2-x", "_token", "_tokens", "_api-key_x", "__x", "_", "2")
    closings = ("=", ": ", "' :\n\t", '"=', "== ", " ")
    values = ("'a b', c", "abc, d", 'f"x"y', "'open\n", "]", "")
    for parts in itertools.product(prefixes, words, suffixes, closings, values):
        yield "(" + "".join(parts)


def _uris() -> Iterator[str]:
    pieces = ("a", "9", "_", "\u00e9", "+", ".", "-")
    schemes = [
        "".join(item) for size in range(5) for item in itertools.product(pieces, repeat=size)
    ]
    rests = ("u:p@h", "u:p:q@h b.c://u:p@", "u:p", "u:@h", ":p@h", "u:p/q@h", "u x:p@h")
    for scheme, rest in itertools.product(schemes, rests):
        yield f" {scheme}://{rest}"


def _statements(
    names: tuple[str, ...] = ("password", "self.api_key", "token_type", "user_token_id"),
) -> Iterator[str]:
    """Code that gives a sensitive name a value or compares it with one, every string in it closed.
    No word but a name is there twice, so one that is shown again is told from one that always was.
    """
    names = (*names, "Authorization")
    places = (
        *("NAME = VALUE", "NAME=VALUE", "NAME == VALUE", "NAME==VALUE", "NAME != VALUE"),
        *("(NAME := VALUE)", "NAME: str = VALUE", "NAME: k1=VALUE", "NAME: k1[k2] | None=VALUE"),
        *(
            "NAME = k1 = VALUE",
            "(k1 in 'NAME=', \"k2\", VALUE)",
            "k1['NAME'] = VALUE",
            "k1['NAME'] == VALUE",
            "k1.get('NAME') != VALUE",
        ),
        *("{'NAME': VALUE, 'k1': k2}", "credentials = {'NAME': VALUE, 'k1': k2}"),
        *("k1.get('NAME', VALUE)", "k1.get('NAME') or VALUE", "k1('NAME', k2=k6, default=VALUE)"),
        *("valid_token = NAME == VALUE", "if NAME:\n    NAME = VALUE", "NAME:\n  k1: VALUE"),
    )
    values = (
        *("v1", "0", "-v1.v2", "''", "'('", "'v1 v2'", "rb'v1 v2'", "'v1\"v2 v3'"),
        *('"v1\'v2 v3"', "\"'v1' v2\"", r"'v1\'v2 v3'", r"'v1 v2\\'", "'''v1 'v2'\n\"v3\" v4'''"),
        *("Secret('v1 v2')", "v1('v2', 'v3 v4')", "v1['v2 v3']", "['v1', 'v2 v3']"),
        *("{'v1': 'v2 v3'}", "('v1 v2' + v3)", "v1 or 'v2 v3'"),
    )
    rests = ("", ", k3", ")", ":\n    k3 = 'k4 k5'", " or k3 == 'k4 k5'", '; k3 = "k4 \'k5"')
    for name, place, value, rest in itertools.product(names, places, values, rests):
        yield place.replace("NAME", name).replace("VALUE", value) + rest


def _statements_in_camel_case() -> Iterator[str]:
    return _statements(("dbPassword", "self.refreshToken", "DBPassword", "tokenUrl"))


KEY = "-----BEGIN PRIVATE KEY-----\nMIIE\n-----END PRIVATE KEY-----"
PIECES = (
    *("password", "token", "api_key", "authorization", "private_key", "token_type"),
    *(" = ", ": ", " == ", " != ", " := ", "'] = ", "') == ", '": ', "=", "+", " + "),
    *("'", '"', "'''", '"""', "\\'", "\\", "b'", " ", "\n", ",", "}", "]", "(", "{", "|"),
    *(KEY, "bearer ", "str"),
    *("get(", "getattr(k, ", "', '", '", "', "', default='"),
    *("') or '", "', '') or \"", "') in "),
    *("ghp_" + "a1" * 10, "sk-" + "b2" * 10, ".".join(("eyJ" + "c3" * 5, "d4" * 5, "e5" * 5))),
    "x://u:p@h",
)
# Names in camel case, those whose last word is sensitive and those whose is not, and the words
# and capitals they are made of.
CAMEL_CASE = (
    *("dbPassword", "DBPassword", "refreshToken", "xApiKey", "aCredentials", "tokenUrl"),
    *("refreshTokens", "tokenType", "Token", "Password", "db", "DB", "A", "9"),
)


def _pieces(pieces: tuple[str, ...] = PIECES, seed: int = 20261216) -> Iterator[str]:
    """Texts of any pieces at all, with quotes that have no pair and private keys cut short."""
    # What the plainer patterns hid in each of these, only reading a value as they did finds.
    yield "k1['password'] = 'token=b' + k2 + 'v1'"
    yield "k1['password'] = 'k2 token = ' v1 v2'"
    yield "token=k1_token = 'k2 pass=' v1 v2'"
    rng = random.Random(seed)  # noqa: S311
    for _ in range(30_000):
        chosen = [
            f"w{index}" if rng.random() < 0.25 else rng.choice(pieces)
            for index in range(rng.randint(2, 14))
        ]
        yield "".join(chosen) + (KEY[:33] if rng.random() < 0.05 else "")


def _pieces_in_camel_case() -> Iterator[str]:
    return _pieces((*PIECES, *CAMEL_CASE), seed=20261218)


def _credentials() -> Iterator[str]:
    pieces = (" ", "\n", ":", "=", '"', "bearer", "Basic", "x", "!", "_")
    for header in ("authorization", "Proxy-Authorization", "xauthorization"):
        for size in range(1, 5):
            for item in itertools.product(pieces, repeat=size):
                yield header + "".join(item)


def _tokens() -> Iterator[str]:
    pieces = ("eyJ", "a" * 5, "a" * 11, "-", "_")
    firsts = ["".join(item) for size in range(5) for item in itertools.product(pieces, repeat=size)]
    # The last of these, before the last of the thirds, starts a token where the first run does not.
    seconds = ("a" * 10, "a" * 9, "-eyJ" + "a" * 10)
    thirds = (
        "a" * 10,
        "a" * 10 + "--",
        "-" * 12,
        "_" * 10 + "\u00e9",
        "eyJ" + "a" * 8 + "." + "a" * 10,
    )
    for before, first, second, third in itertools.product((" ", "x", "="), firsts, seconds, thirds):
        yield f"{before}{first}.{second}.{third}"


def _own_files() -> Iterator[str]:
    for directory, pattern in (
        ("semantic_diff_weaver", "*.py"),
        ("tests/security", "*.py"),
        ("tests/fixtures", "*.json"),
        ("tests/fixtures", "*.py"),
    ):
        for path in sorted((ROOT / directory).rglob(pattern)):
            yield path.read_text(encoding="utf-8")


@pytest.mark.parametrize("texts", [_uris, _tokens], ids=["uris", "tokens"])
def test_redaction_gives_what_the_plainer_patterns_gave(texts: Callable[[], Iterator[str]]) -> None:
    changed = 0
    for text in texts():
        expected = _redacted_plainly(text)
        as_expected = redact_text(text, max_chars=sys.maxsize) == expected
        assert as_expected, text[:200]
        changed += text != expected
    # Enough of them hold a secret for the comparison to say something.
    assert changed >= 1_000


def _shown(redacted: str) -> Counter[str]:
    """The words and marks a redacted text shows, all but `=`, since of `token == expected` the
    plainer patterns took the second one for the token's value, and `]`, which a `[REDACTED]` can
    leave of itself within another."""
    return Counter(re.findall(r"\w+|[^\w\s=\]]", redacted.replace("[REDACTED]", " ")))


@pytest.mark.parametrize(
    ("texts", "at_least"),
    [
        (_labels, 10_000),
        (_statements, 5_000),
        (_pieces, 5_000),
        (_credentials, 1_000),
        (_own_files, 10),
    ],
    ids=["labels", "statements", "pieces", "credentials", "own-files"],
)
def test_redaction_shows_nothing_the_plainer_patterns_hid(
    texts: Callable[[], Iterator[str]], at_least: int
) -> None:
    """It hides more than they did, such as all of a string that holds a quote of the other kind,
    so what it gives is compared with what they gave word by word, and not as a whole."""
    changed = 0
    for text in texts():
        plainly = _redacted_plainly(text)
        shown_again = _shown(redact_text(text, max_chars=sys.maxsize)) - _shown(plainly)
        assert not shown_again, text[:200]
        changed += text != plainly
    assert changed >= at_least


@pytest.mark.parametrize(
    ("texts", "at_least"),
    [(_labels, 50), (_statements_in_camel_case, 5_000), (_pieces_in_camel_case, 500)],
    ids=["labels", "statements", "pieces"],
)
def test_names_in_camel_case_only_add_to_what_is_redacted(
    monkeypatch: pytest.MonkeyPatch, texts: Callable[[], Iterator[str]], at_least: int
) -> None:
    """Their labels and lookups are searched for apart from the others, and what they find is
    added to what the others do. Searched for together, a value read from one could take the
    place of another's, as that of `dbToken = f(password='a b` would of the password's."""
    given = [(text, redact_text(text, max_chars=sys.maxsize)) for text in texts()]
    monkeypatch.setattr(path_policy, "SENSITIVE_LABELS", (path_policy.SENSITIVE_LABEL,))
    monkeypatch.setattr(path_policy, "SENSITIVE_LOOKUPS", (path_policy.SENSITIVE_LOOKUP,))
    redact_text.cache_clear()
    changed = 0
    try:
        for text, redacted in given:
            without = redact_text(text, max_chars=sys.maxsize)
            shown_again = _shown(redacted) - _shown(without)
            assert not shown_again, text[:200]
            changed += redacted != without
    finally:
        redact_text.cache_clear()
    assert changed >= at_least


MARKS = re.compile(r"(?:\[REDACTED\]+)+")
ESCAPE = re.compile(r"\\(?:u[0-9a-f]{4}|.)")


@pytest.mark.parametrize(
    ("texts", "at_least"),
    [
        (_labels, 2_000),
        (_uris, 500),
        (_statements, 1_500),
        (_pieces, 2_000),
        (_pieces_in_camel_case, 2_000),
        (_credentials, 1_000),
        (_tokens, 400),
    ],
    ids=["labels", "uris", "statements", "pieces", "pieces-in-camel-case", "credentials", "tokens"],
)
def test_the_secrets_of_a_text_stand_where_redaction_redacts(
    texts: Callable[[], Iterator[str]], at_least: int
) -> None:
    """The same is left between its marks, though one that a later reading takes in part leaves a
    bracket of itself, and where each secret stands leaves none."""
    found = 0
    for text in itertools.islice(texts(), 0, None, 5):
        secrets = secret_spans(text)
        redacted = redact_text(text, max_chars=sys.maxsize)
        as_expected = MARKS.split(redact_spans(text, secrets)) == MARKS.split(redacted)
        assert as_expected, text[:200]
        found += bool(secrets)
    assert found >= at_least


def _words(written: str) -> Counter[str]:
    """The words that a redacted JSON text shows, whatever its escapes stand for."""
    return Counter(re.findall(r"\w+", ESCAPE.sub(" ", written).replace("[REDACTED]", " ")))


@pytest.mark.parametrize(
    ("texts", "at_least"),
    [(_statements, 1_000), (_pieces, 150), (_pieces_in_camel_case, 150), (_credentials, 200)],
    ids=["statements", "pieces", "pieces-in-camel-case", "credentials"],
)
def test_a_document_shows_no_word_that_redaction_hides_in_a_string_of_it(
    texts: Callable[[], Iterator[str]], at_least: int
) -> None:
    """Nor one that it hides in the whole document, though it reads there past no escape."""

    def document(string: str) -> str:
        return f"schema: {_json({'example': string, 'title': 'k9'})}"

    changed = 0
    for text in itertools.islice(texts(), 0, None, 2):
        written = document(text)
        shown = redact_shown(written, len("schema: "))
        as_before = redact_text(written, max_chars=sys.maxsize)
        unescaped = re.sub(r"\\+(?=[\"'])", "", text)
        by_itself = (
            document(redact_text(string, max_chars=sys.maxsize)) for string in (text, unescaped)
        )
        for redacted in (as_before, *by_itself):
            shown_again = _words(shown) - _words(redacted)
            assert not shown_again, text
        changed += _words(shown) != _words(as_before)
    assert changed >= at_least
