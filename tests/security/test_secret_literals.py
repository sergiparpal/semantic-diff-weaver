"""A literal that a sensitive name is given, or compared with, leaves an analysis nowhere.

Redaction took the first `=` of `password == 'x'` for an assignment's and the second for its value,
and it ended a string at a quote of either kind. So the brief showed the literal whole, or what came
after an apostrophe in it. And the analysis quoted some literals without the name beside which
redaction finds them: a call within the argument it is passed as, a default, the value of two
targets, a line of several. Nor did redaction read a comma between a name and its literal, as in
`os.getenv('PASSWORD', 'x')`, nor take a name in camel case, `dbPassword` or `refreshToken`, for a
sensitive one. A document keeps the two apart as well: the `default` of a property `password`, or
what a configuration file nests under `credentials`. And one that keeps them together, in a JSON
example that a description shows, is quoted as JSON, whose escapes redaction read no name past. Each
form here is a commit, and the literal is looked for in all that an analysis gives: the JSON, the
Markdown, and what a model is sent.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from semantic_diff_weaver.service import analyze

# Each holds a quote of the other kind and a blank, and words that nothing else here holds.
OLD, NEW = '"purple\'tiger twentytwo"', '"orange\'falcon thirtyseven"'
WORDS = re.findall(r"\w+", OLD + NEW)
# Two others, of other lengths, which sort the other way.
OTHERS = '"amber\'owl one"', '"scarlet\'salamander seventyseven"'
# A string that a text is cut within, and a text cut short ends with a digest of all of it.
LONG = f"'{'a' * 300}'"
# Two that are shown whole, and make any call they are passed to a long one.
PATHS = f"'{'b' * 98}', '{'c' * 98}'"
# Those that no changed symbol holds whole: an added module, a line no test ran, and a README.
STATEMENTS = (
    "PASSWORD: str = SECRET",
    "CREDENTIALS = {'password': SECRET}",
    "VALID = PASSWORD == SECRET",
    "os.environ['PASSWORD'] = SECRET",
    "KEY = os.getenv('API_KEY', SECRET)",
    "KEY = os.getenv('API_KEY') or SECRET",
)
# Those whose literal only the syntax tree gives its name: a README's lines are read without one.
PARTED = (
    "TOKEN = Secret(SECRET)",
    "USER, PASSWORD = 'admin', SECRET",
    "VALID = PASSWORD == (\n        SECRET\n    )",
    "KEY = os.getenv(\n        'API_KEY',\n        SECRET,\n    )",
    "client.add_argument(\n        '--password',\n        default=SECRET,\n    )",
)


class Listener:
    """A model that keeps what it is sent and answers nothing, so the findings stay as they are."""

    def __init__(self) -> None:
        self.heard: list[str] = []

    def complete_structured(self, **request: Any) -> Any:
        self.heard.append(json.dumps(request["input"], default=str, ensure_ascii=False))
        raise TimeoutError("This model never answers.")


def _leaves(repo_factory, old: dict[str, str], new: dict[str, str], **arguments: str) -> str:
    """Everything the analysis of one commit gives, and everything it sends a model."""
    repo, base, head = repo_factory(old, new)
    request = {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "both"}
    listener = Listener()
    envelope = analyze({**request, **arguments}, llm=listener)
    assert envelope["success"] is True
    assert listener.heard
    given = json.dumps(envelope["analysis"], ensure_ascii=False)
    return "\n".join((given, envelope["markdown"], *listener.heard))


def _function(statement: str) -> str:
    return f"def run(password, config, client):\n    {statement}\n    return client\n"


# Each changes the literal, or something beside it that a finding quotes the literal's place for:
# SECRET is another on each side, and KEPT the same on both.
FORMS = {
    "comparison": (
        _function("client.valid = password == SECRET"),
        _function("client.valid = password != SECRET"),
    ),
    "returned comparison": (
        "def valid(password):\n    return password == SECRET\n",
        "def valid(password):\n    return password != SECRET\n",
    ),
    "guard": (
        _function("if password == SECRET:\n        client.open()"),
        _function("if password != SECRET:\n        client.open()"),
    ),
    "guard of a key": (
        _function("if config['password'] == SECRET:\n        client.open()"),
        _function("if config['password'] != SECRET:\n        client.open()"),
    ),
    "walrus": (
        _function("if (password := SECRET):\n        client.open()"),
        _function("if (password := SECRET) and config:\n        client.open()"),
    ),
    "assignment": (_function("password = SECRET"), _function("password = SECRET")),
    "annotated assignment": (
        "PASSWORD: str | None = SECRET\nTRIES = 1\n",
        "PASSWORD: str | None = SECRET\nTRIES = 2\n",
    ),
    "assignment to a key": (
        _function("config['password'] = SECRET"),
        _function("config['password'] = SECRET"),
    ),
    "default": (
        "def run(password=SECRET, tries=1):\n    return password\n",
        "def run(password=SECRET, tries=2):\n    return password\n",
    ),
    "default alone": (
        "def run(password=SECRET):\n    return password\n",
        "def run(password=SECRET):\n    return password\n",
    ),
    "keyword-only default": (
        "def run(*, password=Secret(SECRET), tries=1):\n    return password\n",
        "def run(*, password=Secret(SECRET), tries=2):\n    return password\n",
    ),
    "default gained": (
        "def run(password, tries=1):\n    return password\n",
        "def run(password=SECRET, tries=2):\n    return password\n",
    ),
    "default lost": (
        "def run(password=SECRET, tries=1):\n    return password\n",
        "def run(password, tries=2):\n    return password\n",
    ),
    "annotated default": (
        "def run(password: str | None = KEPT, tries: int = 1):\n    return password\n",
        "def run(password: str | None = KEPT, tries: int = 2):\n    return password\n",
    ),
    "argument": (
        _function("client.open(password=SECRET, tries=1)"),
        _function("client.open(password=SECRET, tries=2)"),
    ),
    "entry": (
        _function("client.open({'password': SECRET}, tries=1)"),
        _function("client.open({'password': SECRET}, tries=2)"),
    ),
    "entry of a sensitive name": (
        _function("credentials = {'password': SECRET, 'tries': 1}"),
        _function("credentials = {'password': SECRET, 'tries': 2}"),
    ),
    # A name in camel case is sensitive where its last word is.
    "comparison in camel case": (
        _function("client.valid = adminPassword == SECRET"),
        _function("client.valid = adminPassword != SECRET"),
    ),
    "default in camel case": (
        "def run(dbPassword=SECRET, tries=1):\n    return dbPassword\n",
        "def run(dbPassword=SECRET, tries=2):\n    return dbPassword\n",
    ),
    "annotated assignment in camel case": (
        "DbPassword: str | None = SECRET\nTRIES = 1\n",
        "DbPassword: str | None = SECRET\nTRIES = 2\n",
    ),
    "argument in camel case": (
        _function("client.open(refreshToken=SECRET, tries=1)"),
        _function("client.open(refreshToken=SECRET, tries=2)"),
    ),
    "entry in camel case": (
        _function("client.open({'DBPassword': SECRET}, tries=1)"),
        _function("client.open({'DBPassword': SECRET}, tries=2)"),
    ),
    **{
        name: (_function(statement), _function(statement))
        for name, statement in {
            "call within an argument": "client.open(password=Secret(SECRET))",
            "call within an entry": "client.open({'password': Secret(SECRET)})",
            "call given to a name": "client.password = Secret(SECRET)",
            "call compared": "client.valid = password == Secret(SECRET)",
            "call raised": "raise Denied(password=Secret(SECRET))",
            "call returned": "return Login(password=Secret(SECRET))",
            "call entered": "with Login(password=Secret(SECRET)) as client:\n        client.open()",
            "concatenation": "client.password = config.salt + SECRET",
            "chained targets": "client.password = client.saved = SECRET",
            "chained targets, the name last": "client.saved = client.password = SECRET",
            "pair of targets": "client.user, client.password = 'admin', SECRET",
            "loop": "for password in ('admin', SECRET):\n        client.open(password)",
            "membership": "if password in ('admin', SECRET):\n        client.open()",
            "case": "match password:\n        case SECRET:\n            return 1",
            "name on another line": "if password == (\n        SECRET\n    ):\n        client.open()",
            "call cut short": f"client.open(password=Secret(SECRET, {LONG}), name={LONG})",
            "value cut short": f"client.login = User(password=config.salt + SECRET, name={LONG})",
            "fallback": "client.open(config.get('password', SECRET))",
            "fallback returned": "return getattr(config, 'password', SECRET)",
            "fallback by name": "client.key = config.get('db', 'password', fallback=SECRET)",
            "fallback after `or`": "client.key = config.get('password') or SECRET",
            "default of an option": "client.add_argument('-p', '--password', default=SECRET)",
            "attribute set by its name": "setattr(client, 'password', SECRET)",
            "call given to a name in camel case": "client.sshPrivateKey = Secret(SECRET)",
            "fallback in camel case": "client.open(config.get('refreshToken', SECRET))",
            "chained targets in camel case": "client.githubAPIToken = client.saved = SECRET",
            "fallback on another line": "client.open(config.get(\n        'password',\n        SECRET,\n    ))",
            "fallback cut short": f"client.open(config.get('password', {'SECRET ' * 5}))",
            "fallback after one cut short": f"getattr(config.read({LONG}), 'password', SECRET)",
            "default after a help cut short": (
                f"client.add_argument('--password', help={LONG}, default=SECRET)"
            ),
            # Only its end differs, and a long call is quoted from shortly before what differs in it.
            "end of a fallback in a long call": (
                f"config.get({PATHS}, 'password', '{'a' * 40}' SECRET + config.salt)"
            ),
        }.items()
    },
}


def _assert_shown_nowhere(repo_factory, path: str, before: str, after: str, **files: str) -> None:
    """Nor does what is shown depend on it. The same change of two other secrets gives the same but
    for the ids of the analysis and the commits, so nothing tells a digest or a length, which a
    guess could be checked against."""
    first, second = (
        _leaves(
            repo_factory,
            {**files, path: before.replace("SECRET", old).replace("KEPT", new)},
            {**files, path: after.replace("SECRET", new).replace("KEPT", new)},
        )
        for old, new in ((OLD, NEW), OTHERS)
    )
    assert "[REDACTED]" in first
    assert not [word for word in WORDS if word in first]
    first, second = (
        re.sub(r"\bsdw_[0-9a-f]{32}\b|\b[0-9a-f]{40}\b", "", left) for left in (first, second)
    )
    assert first == second


@pytest.mark.parametrize(("before", "after"), FORMS.values(), ids=FORMS)
def test_a_changed_literal_is_shown_nowhere(repo_factory, before: str, after: str) -> None:
    _assert_shown_nowhere(repo_factory, "app.py", before, after)


def test_an_added_module_shows_no_literal(repo_factory) -> None:
    module = "\n".join(("import os", "", *STATEMENTS, *PARTED, "")).replace("SECRET", NEW)
    left = _leaves(repo_factory, {"app.py": "TRIES = 1\n"}, {"settings.py": module})
    assert "settings" in left
    assert not [word for word in WORDS if word in left]


def test_an_added_callable_shows_no_literal(repo_factory) -> None:
    """Its obligations say what it returns, raises, prints, and leaves on its instance, and what
    the local variables it returns are assigned."""
    added = (
        "\n\ndef login(client, password=SECRET):\n"
        "    secret = Secret(SECRET)\n"
        "    if password == Secret(SECRET):\n"
        "        raise Denied(password=Secret(SECRET))\n"
        "    print(Login(password=Secret(SECRET)))\n"
        "    client.password = client.saved = SECRET\n"
        "    return secret\n"
    )
    left = _leaves(
        repo_factory,
        {"app.py": "TRIES = 1\n"},
        {"app.py": f"TRIES = 1\n{added}".replace("SECRET", NEW)},
    )
    assert "`secret`" in left and "[REDACTED]" in left
    assert not [word for word in WORDS if word in left]


def test_a_secret_default_that_changes_alone_is_a_finding_without_its_value(repo_factory) -> None:
    """Both sides read alike, so nothing said that callers who omit it now get another."""
    source = "def run(password=SECRET):\n    return password\n"
    old, new = ({"app.py": source.replace("SECRET", secret)} for secret in (OLD, NEW))
    repo, base, head = repo_factory(old, new)
    analysis = analyze({"repo_path": str(repo), "base_ref": base, "head_ref": head})["analysis"]
    (finding,) = analysis["behavior_changes"]
    assert finding["category"] == "default_behavior_change"
    assert [item["title"] for item in analysis["test_obligations"]] == [
        "Verify omitted-input behavior of `run` without `password`",
        "Verify `run` with `password` passed as its former default",
    ]


def _leaves_unrun(repo_factory, tmp_path: Path, body: str) -> str:
    """What the analysis gives of `run` given this body, which a coverage report says no test ran
    any line of. It quotes those lines."""
    added = f"def run(client):\n{body}    return client\n"
    report = tmp_path / "coverage.json"
    first = [n for n, line in enumerate(added.split("\n"), start=1) if line.startswith("    ")]
    files = {"app.py": {"executed_lines": [1], "missing_lines": first}}
    report.write_text(
        json.dumps({"meta": {"version": "7.15.2"}, "files": files, "totals": {}}), encoding="utf-8"
    )
    return _leaves(
        repo_factory,
        {"app.py": "def run(client):\n    return client\n"},
        {"app.py": added},
        coverage_report=str(report),
    )


@pytest.mark.parametrize("secret", [NEW, f'""{NEW[:-1]}\n"""'], ids=["whole", "opened"])
# An obligation quotes three lines at most.
@pytest.mark.parametrize(
    "statements", [STATEMENTS[:3], STATEMENTS[3:], *((statement,) for statement in PARTED)]
)
def test_a_line_no_test_ran_shows_no_literal(
    repo_factory, tmp_path: Path, statements: tuple[str, ...], secret: str
) -> None:
    """It is quoted as it was written, and on its own, without the line that closes its string."""
    body = "".join(f"    {statement}\n" for statement in statements).replace("SECRET", secret)
    left = _leaves_unrun(repo_factory, tmp_path, body)
    quoted = re.findall(r"no test ran the changed lines? [\d, -]+ of `app\.py`: ([^\"\n]*)", left)
    assert quoted and all("[REDACTED]" in lines for lines in quoted)
    assert not [word for word in WORDS if word in left]


@pytest.mark.parametrize(
    "text",
    [
        '    client.help = """\n    password = \' VALUE\n    """\n',
        '    client.help = """ password = \' VALUE\n    """\n',
    ],
    ids=["line of its own", "first line"],
)
def test_a_line_of_a_text_no_test_ran_shows_no_value(
    repo_factory, tmp_path: Path, text: str
) -> None:
    """A text that code writes can hold a setting, and each of its lines is quoted on its own:
    the value's string opens there and nothing closes it. A blank after its quote left it shown."""
    left = _leaves_unrun(repo_factory, tmp_path, text.replace("VALUE", NEW[1:-1].replace("'", " ")))
    assert "no test ran the changed lines" in left and "password = [REDACTED]" in left
    assert not [word for word in WORDS if word in left]


def test_a_readme_sends_a_model_no_literal(repo_factory) -> None:
    code = "\n".join(STATEMENTS).replace("SECRET", NEW)
    key = "-----BEGIN PRIVATE KEY-----\norange\nfalcon\n-----END PRIVATE KEY-----"
    readme = (
        f"# Greeter\n\n```python\n{code}\n```\n\n```yaml\npassword:\n  secret: orange\n```\n\n"
        f'```sh\nPRIVATE_KEY="{key}"\n```\n'
    )
    left = _leaves(
        repo_factory,
        {"README.md": readme, "app.py": "def run(tries):\n    return tries < 1\n"},
        {"app.py": "def run(tries):\n    return tries <= 1\n"},
    )
    assert "# Greeter" in left and "PRIVATE_KEY=[REDACTED]" in left
    assert not [word for word in WORDS if word in left]


def _api(body: str = "{}", *, operation: str = "", root: str = "") -> str:
    """An OpenAPI document whose one operation takes a login with these properties."""
    return (
        f"openapi: 3.0.3\ninfo: {{title: Shop, version: '1'}}\n{root}paths:\n  /login:\n    post:\n"
        "      requestBody:\n        content:\n          application/json:\n"
        f"            schema: {{type: object, properties: {body}}}\n"
        f"      {operation or 'responses: {default: {description: ok}}'}\n"
    )


def _responding(headers: str) -> str:
    return f"responses: {{default: {{description: ok, headers: {headers}}}}}"


def _swagger(default: str) -> str:
    parameter = f"{{name: password, in: formData, type: string, default: {default}}}"
    return (
        "swagger: '2.0'\ninfo: {title: Shop, version: '1'}\npaths:\n  /login:\n    post:\n"
        f"      parameters: [{parameter}]\n      responses: {{default: {{description: ok}}}}\n"
    )


def _json_schema(properties: str) -> str:
    schema = "https://json-schema.org/draft/2020-12/schema"
    return f'{{"$schema": "{schema}", "type": "object", "properties": {properties}}}'


# A text that a document holds as a string of its own: a command, which escapes the quotes of the
# JSON it sends, and a JSON example, whose names and values stand between quotes of the string's.
TEXT = (
    "|\n{indent}Log in with\n{indent}password: SECRET\n"
    '{indent}or send {{"user": "deploy", "password": SECRET}}:\n'
    "{indent}curl -d '{{\"token\": SECRET}}' https://shop.example/login\n"
)


def _login(keyword: str) -> str:
    """An OpenAPI document with a reusable schema whose `keyword` holds that text."""
    held = TEXT.format(indent=" " * 10)
    return _api(root=f"components:\n  schemas:\n    Login:\n      {keyword} {held}")


SETTINGS = "version: 1\npaths:\n  config_files: ['config/**']\n"
# What an API schema and a configuration file that the repository names give a sensitive name, each
# with the path it is committed to: SECRET and KEPT as in `FORMS`.
DOCUMENTS = {
    "default": ("api.yaml", *[_api("{password: {type: string, default: SECRET}}")] * 2),
    "const": ("api.yaml", *[_api("{password: {const: SECRET}}")] * 2),
    "enum": ("api.yaml", *[_api("{password: {enum: [SECRET, null]}}")] * 2),
    "enum that lost one": (
        "api.yaml",
        _api("{password: {enum: [SECRET, KEPT]}}"),
        _api("{password: {enum: [KEPT]}}"),
    ),
    "enum that gained one": (
        "api.yaml",
        _api("{password: {enum: [null]}}"),
        _api("{password: {enum: [null, SECRET]}}"),
    ),
    "property of a sensitive object": (
        "api.yaml",
        *[_api("{credentials: {type: object, properties: {user: {default: SECRET}}}}")] * 2,
    ),
    "items of a list": ("api.yaml", *[_api("{api_keys: {items: {default: SECRET}}}")] * 2),
    "any of several": ("api.yaml", *[_api("{password: {anyOf: [{const: SECRET}]}}")] * 2),
    "property added": (
        "api.yaml",
        _api(),
        _api("{password: {type: string, example: SECRET}}"),
    ),
    "property removed": (
        "api.yaml",
        _api("{login: {properties: {token: {examples: [SECRET]}}}}"),
        _api(),
    ),
    "parameter": (
        "api.yaml",
        *[
            _api(
                operation="parameters: [{name: api_key, in: query, schema: {default: SECRET}}]",
            )
        ]
        * 2,
    ),
    "parameter added": (
        "api.yaml",
        _api(),
        _api(operation="parameters: [{example: SECRET, name: X-Api-Key, in: header}]"),
    ),
    "response header": (
        "api.yaml",
        *[_api(operation=_responding("{X-Auth-Token: {example: SECRET}}"))] * 2,
    ),
    "server variable": (
        "api.yaml",
        *[_api(root="servers: [{url: /, variables: {password: {default: SECRET}}}]\n")] * 2,
    ),
    "reusable schema": (
        "api.yaml",
        *[_api(root="components: {schemas: {Password: {default: SECRET}}}\n")] * 2,
    ),
    "reusable schema added": (
        "api.yaml",
        _api(),
        _api(root="components: {schemas: {Password: {type: string, default: SECRET}}}\n"),
    ),
    "Swagger parameter": ("api.yaml", *[_swagger("SECRET")] * 2),
    "JSON Schema": ("login.json", *[_json_schema('{"password": {"default": SECRET}}')] * 2),
    "setting under a sensitive key": ("config/app.yaml", *["credentials: {value: SECRET}\n"] * 2),
    "setting of any name under one": (
        "config/app.yaml",
        *["db: {credentials: {primary: {user: SECRET}}}\n"] * 2,
    ),
    "list of settings": ("config/app.yaml", *["passwords: [SECRET, KEPT]\n"] * 2),
    "setting added": ("config/app.yaml", "tries: 1\n", "credentials: {value: SECRET}\n"),
    "setting named beside its value": (
        "config/app.yaml",
        *["env: [{name: DB_PASSWORD, value: SECRET}]\n"] * 2,
    ),
    "setting of a table": ("config/app.toml", *["[credentials]\nvalue = SECRET\n"] * 2),
    "setting in JSON": ("config/app.json", *['{"credentials": {"value": SECRET}}'] * 2),
    "default in camel case": (
        "api.yaml",
        *[_api("{dbPassword: {type: string, default: SECRET}}")] * 2,
    ),
    "parameter in camel case": (
        "api.yaml",
        *[
            _api(
                operation="parameters: [{name: refreshToken, in: query, schema: {default: SECRET}}]",
            )
        ]
        * 2,
    ),
    "setting in camel case": (
        "config/app.yaml",
        *["spring: {datasource: {adminPassword: SECRET}}\n"] * 2,
    ),
    "list of settings in camel case": ("config/app.yaml", *["refreshTokens: [SECRET, KEPT]\n"] * 2),
    "setting in camel case in JSON": ("config/app.json", *['{"DBPassword": SECRET}'] * 2),
    # A string of the document's own can hold both.
    "example in a description": ("api.yaml", _api(), _login("description:")),
    "example in an example": ("api.yaml", _login("example:"), _api()),
    "example in a default": ("api.yaml", *[_login("default:")] * 2),
    "example in a constant": ("api.yaml", *[_login("const:")] * 2),
    "example in a list": ("api.yaml", *[_login(f"enum:\n{' ' * 8}-")] * 2),
    "example in a security scheme's description": (
        "api.yaml",
        _api(),
        _login("description:").replace("schemas:", "securitySchemes:"),
    ),
    "example in a setting": ("config/app.yaml", *[f"usage: {TEXT.format(indent='  ')}"] * 2),
}


@pytest.mark.parametrize(("path", "before", "after"), DOCUMENTS.values(), ids=DOCUMENTS)
def test_what_a_document_gives_a_sensitive_name_is_shown_nowhere(
    repo_factory, path: str, before: str, after: str
) -> None:
    _assert_shown_nowhere(
        repo_factory, path, before, after, **{".semantic-diff-weaver.yaml": SETTINGS}
    )


def test_a_value_that_reading_a_document_cuts_short_shows_no_literal(repo_factory) -> None:
    """A document is read as far as `MAX_READ_CHARS`, and the cut can fall within a string, whose
    quote a blank followed: what came after the blank was shown. A withheld password takes the room
    here, and the kind of a token, which names no secret, comes after it."""
    shown = []
    for secret in (NEW, OTHERS[1]):
        example = {"password": "s" * 2000, "token_type": f" {secret[1:-1]} {'a' * 1500}"}
        body = f"{{login: {{type: object, example: {json.dumps(example)}}}}}"
        left = _leaves(repo_factory, {"api.yaml": _api()}, {"api.yaml": _api(body)})
        assert '"token_type": [REDACTED]' in left
        shown.append(re.sub(r"\bsdw_[0-9a-f]{32}\b|\b[0-9a-f]{40}\b", "", left))
    assert not [word for word in WORDS if word in shown[0]]
    assert shown[0] == shown[1]


def test_a_name_in_camel_case_whose_last_word_is_not_sensitive_shows_its_value(
    repo_factory,
) -> None:
    """`tokenUrl` names where a token is asked for and holds none: a test needs the address, in
    code as in a document."""
    authorize, token = "https://login.example.com/authorize", "https://login.example.com/token"
    flows = (
        "components: {securitySchemes: {oauth: {type: oauth2, flows: {authorizationCode: {"
        f"authorizationUrl: '{authorize}', tokenUrl: '{token}', scopes: {{}}" + "}" * 5 + "\n"
    )
    call = f"client.open(tokenUrl='{token}', refreshTokenUrl='{token}', tries=TRIES)"
    left = _leaves(
        repo_factory,
        {"app.py": _function(call.replace("TRIES", "1")), "api.yaml": _api()},
        {"app.py": _function(call.replace("TRIES", "2")), "api.yaml": _api(root=flows)},
    )
    assert f"tokenUrl='{token}', refreshTokenUrl='{token}'" in left
    assert authorize in left and "security scheme oauth" in left
    assert "[REDACTED]" not in left
