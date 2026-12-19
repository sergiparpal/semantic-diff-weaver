"""What a document gives a sensitive name is withheld as its text is written, by the names on the
way to it: the patterns of `redact_text` read a name only right beside its value. And what a string
of it gives one, as a JSON example in a description does, is told by reading that string itself."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import pytest

from semantic_diff_weaver.ast_diff import StructuralDelta
from semantic_diff_weaver.path_policy import redact_text, secret_spans
from semantic_diff_weaver.schema_diff import withheld
from semantic_diff_weaver.schema_diff.compare import compare_documents
from semantic_diff_weaver.schema_diff.deltas import MAX_SHOWN_CHARS, MAX_SYMBOL_CHARS, shown
from semantic_diff_weaver.schema_diff.settings import compare_settings
from semantic_diff_weaver.schema_diff.withheld import MAX_READ_CHARS, NAMES_ALONE, Way

MARK = "[REDACTED]"


def _text(location: str, value: Any) -> str:
    text = shown(location, value, Way().into(location))
    assert text is not None
    return text


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(", ", ": "))


@pytest.mark.parametrize(
    "location",
    [
        "request body application/json: password default",
        "request body application/json: login.password const",
        "parameter query api_key default",
        "parameter header X-Api-Key example",
        "parameter header Authorization schema",
        "response 200: access_token default",
        "request body application/json: credentials.user default",
        "request body application/json: passwords.* default",
        "request body application/json: api_keys[] default",
        "API_KEYS",
        "credentials.value",
        "spring.mail.password",
        "secrets.cookie",
        "password.x-example",
        # In camel case, where the last word of a name is sensitive, and its plural.
        "request body application/json: dbPassword default",
        "spring.datasource.adminPassword",
        "DBPassword",
        "response 200: refreshTokens[] default",
    ],
)
def test_a_string_is_withheld_for_any_sensitive_name_on_the_way(location: str) -> None:
    text = _text(location, "orange falcon")
    assert text.endswith(MARK) or text.endswith(f'"{MARK}"')
    assert "orange" not in text and "falcon" not in text


@pytest.mark.parametrize(
    "location",
    [
        "request body application/json: status default",
        "parameter query limit default",
        # These say something about the secret, and tell none.
        "request body application/json: password type",
        "request body application/json: password format",
        "parameter query api_key pattern",
        "request body application/json: token $ref",
        "credentials.type",
        "credentials.description",
        # And the patterns of `redact_text` leave the kind of a secret shown as well.
        "token_type default",
        # One word of these is in another, which is no name of a secret.
        "tokenizer.model",
        "authorizer.value",
        # In camel case another word follows the sensitive one, and the name holds no secret.
        "securitySchemes.oauth.flows.authorizationCode.tokenUrl",
        "authorizationUrl",
        "parameter query StemmerTokenFilterLanguage default",
        "bearerTokenSendingMethods",
    ],
)
def test_a_string_no_sensitive_name_is_given_is_shown(location: str) -> None:
    assert _text(location, "orange falcon") == f'{location}: "orange falcon"'


DESCRIBE = (
    "$anchor $comment $id $ref $schema collectionFormat contentEncoding contentMediaType "
    "description discriminator externalDocs format in markdownDescription name pattern required "
    "style summary title type x-pattern"
)
HOLD_ONE = (
    "additionalProperties const content data default else example if items key not properties "
    "schema then value values x-default"
)
HOLD_SEVERAL = "allOf anyOf enum examples oneOf prefixItems x-enum"


@pytest.mark.parametrize("word", DESCRIBE.split())
def test_a_word_that_describes_a_secret_tells_none(word: str) -> None:
    assert _text("password", {word: "orange falcon"}).endswith('"orange falcon"}')
    # Nor does anything under it: a name that is sensitive again starts anew.
    assert _text("credentials", [{word: {"any": "orange falcon"}}]).endswith('"orange falcon"}}]')
    assert _text("password", [{word: {"token": "orange"}}]).endswith(f'"token": {MARK}}}}}]')


@pytest.mark.parametrize("word", (*HOLD_ONE.split(), *HOLD_SEVERAL.split()))
def test_a_word_that_says_nothing_holds_what_the_name_around_it_does(word: str) -> None:
    assert _text(f"password {word}", 8412) == f'password {word}: "{MARK}"'
    users = [{"name": "token", word: 8412}, {"name": "limit", word: 8412}]
    told = [{"name": "token", word: MARK}, {"name": "limit", word: 8412}]
    assert _text("users", users) == f"users: {_json(told)}"
    # The number a plural is given is how many, and so is each of those that may stand there.
    assert _text(f"max_tokens {word}", 4096) == f"max_tokens {word}: 4096"
    listed = [4096 if word in HOLD_SEVERAL.split() else MARK]
    assert _text(f"max_tokens {word}", [4096]) == f"max_tokens {word}: {_json(listed)}"


def test_what_describes_a_secret_is_shown_beside_what_is_withheld() -> None:
    schema = {
        "type": ["string", "null"],
        "format": "password",
        "minLength": 12,
        "pattern": "^[a-z ]+$",
        "title": "The way in",
        "markdownDescription": "Twelve *letters*",
        "writeOnly": True,
    }
    assert _text("password schema", schema) == f"password schema: {_json(schema)}"
    held = {"default": "orange falcon", "enum": ["purple tiger", None], "x-example": "red panda"}
    told = {"default": MARK, "enum": [MARK, None], "x-example": MARK}
    assert _text("password schema", schema | held) == f"password schema: {_json(schema | told)}"


@pytest.mark.parametrize(
    ("location", "value", "told"),
    [
        # A number is the secret where the nearest name that says anything is the secret's own.
        ("password default", 8412, MARK),
        ("password enum", [8412, 9023], f'["{MARK}", "{MARK}"]'),
        ("credentials.value", 8412, MARK),
        ("client_secret.default", 84.12, MARK),
        ("adminPassword default", 8412, MARK),
        # Under another name it says something about it.
        ("password minLength", 12, "12"),
        ("credentials.port", 5432, "5432"),
        ("token_limit default", 4096, "4096"),
        ("dbPassword.maxLength", 64, "64"),
        # The number a plural is given is how many, and those of its list are the secrets.
        ("max_tokens default", 4096, "4096"),
        ("max_tokens enum", [1024, 4096], "[1024, 4096]"),
        ("passwords", [8412, 9023], f'["{MARK}", "{MARK}"]'),
        ("passwords[] default", 8412, MARK),
        ("passwords.* default", 8412, MARK),
        # Neither tells a secret, nor does a string with no letter and no digit.
        ("password default", None, "null"),
        ("credentials.value", False, "false"),
        ("password default", "", '""'),
        ("secrets.cookie", "***", '"***"'),
    ],
)
def test_a_number_is_withheld_only_where_it_is_the_secret(
    location: str, value: Any, told: str
) -> None:
    text = _text(location, value).removeprefix(f"{location}: ")
    assert text.strip('"') == told.strip('"')


def test_the_names_within_a_value_are_read_on_the_way_too() -> None:
    held = {"db": {"host": "db.internal", "credentials": [{"type": "basic", "user": "orange"}]}}
    told = {"db": {"host": "db.internal", "credentials": [{"type": "basic", "user": MARK}]}}
    # The patterns take what is right after the name for its value, as they did.
    read = _json(told).replace('[{"type":', MARK)
    assert _text("<root>", held) == f"<root>: {read}"


def test_an_object_s_own_name_tells_what_its_value_is() -> None:
    variables = [
        {"name": "DB_HOST", "value": "db.internal"},
        {"name": "DB_PASSWORD", "value": "orange falcon", "note": "rotated"},
        # A schema's property of that name is no name of the schema's.
        {"name": {"type": "password"}, "value": "kept"},
    ]
    assert _text("env", variables) == (
        'env: [{"name": "DB_HOST", "value": "db.internal"}, '
        f'{{"name": "DB_PASSWORD", "note": "rotated", "value": "{MARK}"}}, '
        '{"name": {"type": "password"}, "value": "kept"}]'
    )
    # One that names no secret takes nothing from the names around it.
    assert _text("credentials", {"list": [{"name": "host", "value": "orange"}]}) == (
        f'credentials: {MARK} [{{"name": "host", "value": "{MARK}"}}]}}'
    )


@pytest.mark.parametrize(
    "value",
    [
        {"b": [1, 2.5, {"z": None, "a": []}], "a": {"quote": 'say "ñandú"\n'}, "": {}},
        [],
        "plain",
        [[["deep"]], "", "…"],
    ],
)
def test_a_value_with_no_sensitive_name_reads_as_its_json(value: Any) -> None:
    assert _text("limits", value) == f"limits: {_json(value)}"


NOTE = "A note on what the vault is for, which goes on well past what a text shows of it. " * 9


@pytest.mark.parametrize("length", [1, 12, 299, *range(890, 1200, 3), 5000])
def test_a_secret_s_length_is_not_told(length: int) -> None:
    """What follows it is shown as far as it would be after any other, though the patterns read no
    more of the document's own text than they did, and end within the secret or a word after it."""
    for secrets in (["x" * length], ["x" * length, "y"]):
        value = {"credentials": {"list": secrets, "type": "x"}, "note": NOTE}
        told = {"credentials": {"list": [MARK] * len(secrets), "type": "x"}, "note": NOTE}
        assert _text("vault", value) == _text("vault", told)
        assert NOTE[:150] in _text("vault", value)


def test_a_word_that_the_patterns_read_in_part_and_redact_is_not_shown() -> None:
    """Where what they read of the document's own text ends within it, they take it for a key."""
    key = "AKIA" + "Q" * 16
    at = MAX_READ_CHARS - len(f'vault: {{"credentials": "", "note": "{key}')
    told = f'vault: {{"credentials": {MARK}, "note": "{key}QQQ"}}'
    for length in (at - 1, at, at + 1, 2000):
        text = _text("vault", {"credentials": "x" * length, "note": f"{key}QQQ"})
        assert text == (f"vault: {MARK}" if length == at else told)


@pytest.mark.parametrize(
    "secret",
    ["-----BEGIN PRIVATE KEY-----\npurple", "purple pass=x(", "purple api_key: {"],
)
def test_what_the_patterns_redact_after_a_secret_stays_redacted(secret: str) -> None:
    """They read on past the quote that closes it, and nothing they hide there comes back."""
    text = _text("vault", {"credentials": {"value": secret}, "host": "orange falcon"})
    assert text == f"vault: {MARK}"


def test_what_they_redact_there_is_not_shown_for_what_is_shown_elsewhere() -> None:
    read_on = {"credentials": {"value": "purple pass=x("}, "host": "orange falcon"}
    # The same words, shown before it.
    assert _text("vault", {"a": "host orange", **read_on}) == f"vault: {MARK}"
    # A later secret, where what they read of the document's own text ends.
    assert _text("vault", {**read_on, "secrets": {"value": "k" * 2000}}) == f"vault: {MARK}"


def test_a_place_is_shown_as_the_patterns_leave_it_where_its_value_is_not() -> None:
    read_on = {"credentials": {"value": "purple pass=x("}, "host": "orange falcon"}
    assert _text("token=tiger vault", read_on) == f"token={MARK} vault: {MARK}"
    # Here the string that opens in the place closes in the value, and the place ends within it.
    assert _text("'token=' in orange", {"credentials": ["it's"]}) == MARK
    # Unless it closes no string of the place's: the patterns then read it as far as its line's end,
    # in the place and in what is shown alike, and the place is shown as they leave it.
    assert _text("token='}orange", {"credentials": ["it's"]}) == f"token={MARK}"


def test_a_value_cut_short_is_redacted_whatever_follows_its_quote() -> None:
    """What is shown is read as far as `MAX_READ_CHARS`, which can fall within a string, and a blank
    after its quote left the rest of it shown."""
    value = {"password": "s" * 2000, "token_type": " zq1x " + "a" * 1500}
    expected = f'request body: {{"password": {MARK}, "token_type": {MARK}'
    assert _text("request body", value) == expected


@pytest.mark.parametrize("length", [400, 800, 1000])
def test_a_credential_that_ends_past_what_is_shown_is_redacted(length: int) -> None:
    """A pattern needs its end, the `@` here. The mark takes more room than a short secret does, so
    the text that is shown is read further than the document's own."""
    url = "https://user:" + "orange" * (length // 6) + "@host"
    redacted = f"https://user:{MARK}@host"
    assert _text("limits", {"url": url}) == f"limits: {_json({'url': redacted})}"
    told = {"codes": ["x", MARK], "items": [{"token": MARK}] * 6, "url": redacted}
    held = {"codes": ["x", MARK], "items": [{"token": "x"}] * 6, "url": url}
    assert _text("limits", held) == _text("limits", told)
    assert _text("limits", held).endswith(f'"url": "{redacted}"}}')


TOKEN = "ghp_" + "a1" * 10
KEY = "-----BEGIN PRIVATE KEY-----\nMIIE\n-----END PRIVATE KEY-----"
# What a string says, and what is shown of it. The JSON of a document escapes its quotes and its
# line breaks, and the patterns read no name and no value past an escape.
EXAMPLES = {
    "JSON example": (
        'Send {"user": "owl", "password": "purple tiger"} first.',
        'Send {"user": "owl", "password": [REDACTED]} first.',
    ),
    "one in single quotes": (
        "Send {'password': 'purple tiger'}\nfirst.",
        "Send {'password': [REDACTED]}\nfirst.",
    ),
    "assignment": ('set password = "purple tiger" here', "set password = [REDACTED] here"),
    "comparison": ('if token == "purple tiger":', "if token == [REDACTED]:"),
    "fallback": ('getenv("API_KEY", "purple tiger")', 'getenv("API_KEY", [REDACTED])'),
    "name in camel case": ('dbPassword: "purple tiger"', "dbPassword: [REDACTED]"),
    "value left open": (
        'password = " purple tiger\nthen "wait"',
        'password = [REDACTED]\nthen "wait"',
    ),
    "value left open to the end": ('password = "purple tiger', "password = [REDACTED]"),
    # Their names, or they, come right after an escape that ends with a letter.
    "line of its own": (
        "First:\npassword: purple\nthen wait",
        "First:\npassword: [REDACTED]\nthen wait",
    ),
    "after a tab": ("First:\tpassword: purple", "First:\tpassword: [REDACTED]"),
    "after a control": ("First:\x1fpassword: purple", "First:\x1fpassword: [REDACTED]"),
    "header": (
        "Send:\nAuthorization: Basic purple\nfirst",
        "Send:\nAuthorization: [REDACTED] [REDACTED]\nfirst",
    ),
    "scheme": ("Send:\nBearer purple", "Send:\nBearer [REDACTED]"),
    "token": (f"Send:\n{TOKEN}\nfirst", "Send:\n[REDACTED]\nfirst"),
    "web token": (
        "Send:\n" + ".".join(("eyJ" + "c3" * 5, "d4" * 5, "e5" * 5)),
        "Send:\n[REDACTED]",
    ),
    "private key": (f"Send:\n{KEY}\nfirst", "Send:\n[REDACTED]\nfirst"),
    # A text within the string's own escapes quotes too, and one within that text escapes them again.
    "command": (
        r"""curl -d "{\"user\": \"owl\", \"password\": \"purple tiger\"}" now""",
        r"""curl -d "{\"user\": \"owl\", \"password\": [REDACTED]}" now""",
    ),
    "command within a command": (
        r'''sh -c "curl -d \"{\\\"password\\\": \\\"purple tiger\\\"}\" now"''',
        r'''sh -c "curl -d \"{\\\"password\\\": [REDACTED]}\" now"''',
    ),
    # A pattern takes the mark that another left for a type, and reads on to what follows it.
    "annotated name": (
        "Authorization: str = 'purple tiger'\nthen wait",
        "Authorization: [REDACTED]\nthen wait",
    ),
}
HOLDERS = {
    "alone": lambda text: text,
    "description": lambda text: {"description": text, "type": "string"},
    "list": lambda text: [7, {"x-notes": [text, None]}],
    "key": lambda text: {text: {"type": "string"}},
}


@pytest.mark.parametrize("holding", HOLDERS.values(), ids=HOLDERS)
@pytest.mark.parametrize(("text", "told"), EXAMPLES.values(), ids=EXAMPLES)
def test_a_secret_that_a_string_gives_a_name_is_redacted_within_it(
    text: str, told: str, holding: Callable[[str], Any]
) -> None:
    """As it is in the string itself. The rest of the string is shown, and escaped, as it was."""
    expected = f"Login schema: {_json(holding(told))}"
    assert _text("Login schema", holding(text)) == expected
    # What names schemes and scopes is read without the names on the way to it.
    assert shown("Login schema", holding(text), NAMES_ALONE) == expected


@pytest.mark.parametrize(
    "text",
    [
        'Send {"user": "orange falcon", "tries": 3}\nfirst.',
        'A "password" is asked for,\nnever "shown".',
        'Ask "https://login.example/token" for one:\n\t"tokenUrl" names it.',
        "It stands in C:\\temp\\password\\orange",
        r"""curl -d "{\"user\": \"orange falcon\"}" now""",
        '\x00\x1f \\ " / \b\f\r é \u2028 \U0001f989 \ud800',
    ],
)
def test_a_string_that_gives_no_name_a_secret_is_shown_as_it_is(text: str) -> None:
    for holding in HOLDERS.values():
        assert _text("Login schema", holding(text)) == f"Login schema: {_json(holding(text))}"


def test_what_the_patterns_redact_in_the_document_stays_redacted_beside_its_strings() -> None:
    example = 'Send {"password": "purple tiger"} first.'
    # They read from one string to another, as from where a private key opens to where one closes.
    key = {"a": "owl -----BEGIN PRIVATE KEY-----", "b": example, "c": "-----END PRIVATE KEY-----"}
    assert _text("vault", {**key, "d": "owl"}) == f'vault: {{"a": "owl {MARK}", "d": "owl"}}'
    told = _json(example.replace('"purple tiger"', MARK))
    assert shown("vault", {"token": "purple", "use": example}, NAMES_ALONE) == (
        f'vault: {{"token": {MARK}, "use": {told}}}'
    )
    # And a value that is withheld whole still is.
    read_on = {"credentials": {"value": "purple pass=x("}, "host": "orange falcon"}
    assert _text("vault", {**read_on, "use": example}) == f"vault: {MARK}"


@pytest.mark.parametrize(
    "example",
    ['{"password": "SECRET", "token": "purple"}', "\npassword: SECRET\ntoken: purple\n"],
    ids=["quotes", "lines"],
)
def test_a_string_is_read_as_far_as_its_document_is(example: str) -> None:
    """The text can be cut within an escape or a secret, and a long secret brings where it is cut
    into what is shown."""
    for length in range(MAX_READ_CHARS - 60, MAX_READ_CHARS):
        text = _text("note", {"a": example.replace("SECRET", "s" * length)})
        assert MARK in text and "sss" not in text and "purp" not in text


def test_a_place_that_takes_all_the_room_shows_no_value() -> None:
    for names in (MAX_READ_CHARS, 100_000):
        location = "a" * names
        text = _text(location, {"password": {"default": "orange falcon"}})
        assert text == "a" * MAX_SHOWN_CHARS
    # Nor is a name past as much read, whatever it is.
    assert Way().into("a." * 99 + "password").secret
    assert not Way().into("a." * MAX_READ_CHARS + "password").secret


def test_the_patterns_read_no_more_of_a_text_than_decides_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    read: dict[str, list[int]] = {"redact_text": [], "secret_spans": []}

    def spied(reading: Callable[..., Any]) -> Callable[..., Any]:
        def read_it(text: str, **bounds: int) -> Any:
            read[reading.__name__].append(len(text))
            return reading(text, **bounds)

        return read_it

    for reading in (redact_text, secret_spans):
        monkeypatch.setattr(withheld, reading.__name__, spied(reading))
    value = {"a": "orange " * 20_000, "credentials": ["purple " * 20_000] * 9, "host": "x" * 9000}
    for location in ("vault", "v" * 100_000):
        for told in (value, {**value, "a": 'token: "purple" ' * 20_000}):
            assert "purple" not in _text(location, told)
            shown(location, told, NAMES_ALONE)
    assert all(lengths and max(lengths) == MAX_READ_CHARS for lengths in read.values())


def test_no_more_of_a_value_is_written_than_they_read(monkeypatch: pytest.MonkeyPatch) -> None:
    """Five hundred texts of a large document take milliseconds each, whatever they hold."""
    encoder, written = withheld._JSON, 0

    class Spy:
        @staticmethod
        def encode(value: Any) -> str:
            nonlocal written
            written += 1
            return encoder.encode(value)

    monkeypatch.setattr(withheld, "_JSON", Spy)
    for value in ([1] * 100_000, {"passwords": ["x"] * 100_000}, {"passwords": [12] * 100_000}):
        _text("vault", value)
    assert 0 < written < MAX_READ_CHARS


@pytest.mark.parametrize(
    "value",
    [
        [{"api_key": [], "oauth": ["read", "write"]}],
        {"flows": {"password": {"scopes": {"a": "b"}, "tokenUrl": "https://x/in"}}, "type": "x"},
        {"b": [1, 2.5, None, True, float("nan"), float("-inf"), 10**30], "a": {"ü": 'é\n"\\'}},
        [{"bearer": ["Bearer abcDEF123456789xyz", "ghp_" + "Q" * 36]}],
        [{"oauth": ["s" * 2_000]}],
        [],
        {},
        "",
    ],
)
def test_a_value_of_names_alone_reads_as_its_json_did(value: Any) -> None:
    """What an operation requires of its callers holds names alone, which tell nothing to
    withhold: its JSON was written whole and then cut and redacted, and it reads as it did."""
    whole = redact_text(f"security: {_json(value)}"[:MAX_READ_CHARS], max_chars=MAX_SHOWN_CHARS)
    assert shown("security", value, NAMES_ALONE) == whole


def test_a_value_of_names_alone_is_written_no_further_than_it_is_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Aliases repeat a value without repeating its text: a security requirement that repeats a
    scope of 100,000 characters 1,000 times was written whole, 100 MB, before it was cut."""
    encoder, written = withheld._JSON, 0

    class Spy:
        @staticmethod
        def encode(value: Any) -> str:
            nonlocal written
            written += 1
            return encoder.encode(value)

    monkeypatch.setattr(withheld, "_JSON", Spy)
    aliased = [{"oauth": [[["s" * 100_000] * 10] * 10] * 10}]
    text = shown("security", aliased, NAMES_ALONE)
    assert text == 'security: [{"oauth": [[["' + "s" * (MAX_SHOWN_CHARS - 25)
    assert 0 < written < 10


def _changed(old: Any, new: Any, kind: str = "openapi") -> list[StructuralDelta]:
    found, truncated = compare_documents("api.yaml", old, new, kind)
    assert truncated is False
    return found


def _api(**root: Any) -> dict[str, Any]:
    return {"openapi": "3.0.3", "info": {"title": "Shop", "version": "1"}, "paths": {}, **root}


def _named(name: str, schema: Any) -> dict[str, Any]:
    return _api(components={"schemas": {name: schema}})


def _operation(**fields: Any) -> dict[str, Any]:
    return _api(paths={"/password/reset": {"post": fields}})


@pytest.mark.parametrize("name", ["Password", "DbCredentials.api_key", "x" * 300 + ".password"])
def test_a_schema_s_own_name_is_on_the_way_to_what_it_holds(name: str) -> None:
    old, new = ({"type": "string", "default": value} for value in ("purple", "orange"))
    (delta,) = _changed(_named(name, old), _named(name, new))
    assert (delta.old, delta.new) == (f'default: "{MARK}"', f'default: "{MARK}"')
    assert len(delta.symbol) <= MAX_SYMBOL_CHARS
    (delta,) = _changed(_api(), _named(name, new))
    assert delta.new == f'schema: {{"default": "{MARK}", "type": "string"}}'


def test_a_standalone_schema_s_definitions_have_names_too() -> None:
    old, new = (
        {"$schema": "…", "$defs": {"password": {"default": value}}, "default": value}
        for value in ("purple", "orange")
    )
    root, definition = _changed(old, new, "json_schema")
    assert (root.symbol, root.new) == ("<root>", 'default: "orange"')
    assert (definition.symbol, definition.new) == ("password", f'default: "{MARK}"')


def test_an_operation_s_route_is_not_the_name_of_what_it_takes() -> None:
    def document(value: str) -> dict[str, Any]:
        limit = {"name": "limit", "in": "query", "schema": {"default": value}}
        return _operation(parameters=[limit], responses={})

    (delta,) = _changed(document("ten"), document("twenty"))
    assert delta.symbol == "POST /password/reset"
    assert (delta.old, delta.new) == (
        'parameter query limit default: "ten"',
        'parameter query limit default: "twenty"',
    )


def test_what_an_operation_requires_of_its_callers_is_shown() -> None:
    """It names schemes and scopes: `password` is a way to log in there, and `api_key` the name a
    document gives a scheme. The patterns redact what is right beside such a name, as they did."""
    flows = {"password": {"tokenUrl": "https://shop.example/in", "x-who": "staff"}}
    required, scheme = _changed(
        _api(),
        _api(
            security=[{"api_key": ["read", "write"]}],
            components={"securitySchemes": {"oauth": {"flows": flows, "type": "oauth2"}}},
        ),
    )
    assert required.kind == scheme.kind == "api_security_change"
    assert required.new == f'global security: [{{"api_key": {MARK}, "write"]}}]'
    assert scheme.new == (
        f'security scheme oauth: {{"flows": {{"password": {MARK} "https://shop.example/in", '
        '"x-who": "staff"}}, "type": "oauth2"}'
    )
    (long,) = _changed(_api(), _api(security=[{"oauth": ["read everything"] * 99}]))
    assert long.new is not None and len(long.new) == MAX_SHOWN_CHARS


def test_the_properties_a_secret_must_have_are_named() -> None:
    schema = {"type": "object", "required": ["user"]}
    old = _named("Login", {"properties": {"credentials": schema}})
    new = _named("Login", {"properties": {"credentials": {**schema, "required": ["user", "key"]}}})
    (delta,) = _changed(old, new)
    assert delta.new == f"credentials required: {_json(['key', 'user'])}"
    assert delta.metadata["became_required"] == ["key"]


def _enum(old: Any, new: Any, name: str = "password") -> dict[str, Any]:
    """What the delta of one `enum` tells beside its two texts."""
    (delta,) = _changed(
        _named("Login", {"properties": {name: {"enum": old}}}),
        _named("Login", {"properties": {name: {"enum": new}}}),
    )
    return {key: value for key, value in delta.metadata.items() if key in {"gained", "lost"}}


def test_an_enum_of_secrets_counts_the_values_each_side_lacks() -> None:
    assert _enum(["a", None, 7], ["b", "c", True]) == {
        "gained": [MARK, MARK, "true"],
        "lost": [MARK, "null", MARK],
    }
    # Where a number is none, it is named, and an object never is.
    assert _enum([7, {"a": 1}], [8], "credentials.port") == {"gained": ["8"], "lost": ["7", MARK]}
    # The texts of any other name tell its values, so nothing is told beside them.
    assert _enum(["a"], ["b"], "status") == {}
    # And neither a value that is no list, nor more values than any text shows.
    assert _enum("a", ["b"]) == {}
    many = [f"key {index}" for index in range(100)]
    assert _enum(many, many[1:]) == {"gained": [], "lost": [MARK]}
    assert _enum([*many, "a"], many) == {}


def test_an_enum_whose_examples_read_alike_once_redacted_tells_which_each_side_lacks() -> None:
    def example(password: str) -> str:
        return f'{{"password": "{password}"}}'

    told = _json(example("SECRET")).replace(_json(_json("SECRET"))[1:-1], MARK)
    old, new = ([example(password), "kept", 7] for password in ("purple", "orange falcon"))
    assert _enum(old, new, "login") == {"gained": [told], "lost": [told]}
    assert _enum([7, "kept"], [example("purple"), "kept"], "login") == {
        "gained": [told],
        "lost": ["7"],
    }
    # Nor does one past what is shown go untold, since a mark can take more room than its secret.
    many = [example("x")] * 11
    assert len(_json([*many, "owl"])) < MAX_SHOWN_CHARS and "owl" not in _text("e", [*many, "owl"])
    assert _enum([*many, "owl"], many, "login") == {"gained": [], "lost": ['"owl"']}
    # Not where a side is cut before its list ends, or is no list, as for any other name.
    assert _enum([example("purple"), "x" * MAX_READ_CHARS], old, "login") == {}
    assert _enum(example("purple"), old, "login") == {}
    # Nor where the patterns read on past a value, and what is left is no list.
    assert _enum(["token='", "'orange'"], old, "login") == {}


def test_a_setting_under_a_sensitive_key_is_a_finding_without_its_value() -> None:
    """Both sides read alike, as those of `password` itself always have."""
    old = {"credentials": {"value": "purple", "port": 1}, "passwords": ["tiger", "owl"]}
    new = {"credentials": {"value": "orange", "port": 2}, "passwords": ["tiger"], "db": {}}
    found, _ = compare_settings("config/app.yaml", old, new)
    # Only a scenario that names an `enum`'s values needs to be told how many are withheld.
    assert not any("gained" in item.metadata for item in found)
    assert [(item.symbol, item.kind, item.old, item.new) for item in found] == [
        ("credentials.port", "config_value_change", "credentials.port: 1", "credentials.port: 2"),
        (
            "credentials.value",
            "config_value_change",
            f'credentials.value: "{MARK}"',
            f'credentials.value: "{MARK}"',
        ),
        ("db", "config_key_added", None, "db: {}"),
        (
            "passwords",
            "config_value_change",
            f'passwords: ["{MARK}", "{MARK}"]',
            f'passwords: ["{MARK}"]',
        ),
    ]
