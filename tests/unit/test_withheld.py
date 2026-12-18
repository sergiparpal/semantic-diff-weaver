"""The literals extraction withholds: those a sensitive name is given, or compared with.

The patterns of `path_policy` redact a literal beside its name. The analysis lists a call by itself
and a default by itself, and quotes the lines that changed one by one, so `Secret('…')` reached the
brief without the `password=` it was passed as, and so did a changed default of `password`.
"""

from __future__ import annotations

import ast
import copy
import dataclasses
import random
import re
from collections.abc import Iterator
from typing import Any

import pytest

from semantic_diff_weaver.ast_diff import compare, extract
from semantic_diff_weaver.ast_diff.analyze import analyze_ast
from semantic_diff_weaver.ast_diff.compare import changed_value_metadata, is_reordering
from semantic_diff_weaver.ast_diff.extract import extract_symbols
from semantic_diff_weaver.ast_diff.limits import MAX_CHANGED_VALUES
from semantic_diff_weaver.ast_diff.types import AstAnalysis, StructuralDelta, SymbolSnapshot
from semantic_diff_weaver.ast_diff.withheld import (
    _MENTION,
    Withheld,
    _mentioning_lines,
    compared,
    composed,
    names_a_secret,
    redacted_source,
    unparsed,
    withhold,
)
from semantic_diff_weaver.evidence_scenarios import changes_by_evidence, evidence_scenarios
from semantic_diff_weaver.models import (
    BehaviorChange,
    Origin,
    RiskLabel,
    ScoreExplanation,
)
from semantic_diff_weaver.path_policy import CAMEL_CASE_WORD, redact_text
from semantic_diff_weaver.semantic_candidates import build_candidates
from semantic_diff_weaver.source import SourceHunk, SourceRevisionPair
from semantic_diff_weaver.taxonomy import Scenario

# Every line of both sides.
WHOLE = SourceHunk(id="hunk-001", old_start=1, old_count=400, new_start=1, new_count=400)

# What a comparison of two revisions reads of each symbol's code as text.
COMPARED = (
    "signature",
    "parameters",
    "default_map",
    "features",
    "statement_order",
    "keys",
    "items",
    "dispatches",
)

# Statements that give a sensitive name a literal, or compare one with it, apart from it.
GIVEN = (
    # The call, the conversion, or the operation the value is made by.
    "client.open(password=Secret('purple'))",
    "client.open(password=Secret(str('purple')).lower())",
    "client.open({'password': Secret('purple')})",
    "client.open({client.PASSWORD: Secret('purple')})",
    "client.open(**{'password': Secret('purple')})",
    "password = Secret('purple')",
    "client.password = Secret('purple')",
    "config['password'] = Secret('purple')",
    "login = {'password': Secret('purple')}",
    "password: Secret = Secret('purple')",
    "password += 'purple'",
    "password = salt\n    password += 'purple'\n    return password",
    "client.close() if (password := Secret('purple')) else None",
    "password = client.password or Secret('purple')",
    "password = Secret('purple') if config else None",
    "password = client.password if config else Secret('purple')",
    "password = salt + 'purple'",
    "password = f'{salt}purple'",
    "password = lambda: Secret('purple')",
    "password = [Secret('purple') for _ in config]",
    "password = {Secret(b'purple')}",
    "password = Secret('purple')[1:]",
    "password = await_(Secret(value='purple'))",
    "client.open(password=(saved := Secret('purple')))",
    # Beside other targets, on either side, and where each target has an item of its own.
    "client.password = client.saved = Secret('purple')",
    "client.saved = client.password = Secret('purple')",
    "client.user, client.password = 'admin', Secret('purple')",
    "client.user, (client.name, client.password) = 'admin', ('Ann', 'purple')",
    "client.user, *client.password = 'admin', 'purple'",
    "*client.users, client.password = 'purple', *config",
    "for password in ('purple', 'purple'):\n        client.open(password)",
    "for user, password in [('admin', 'purple')]:\n        client.open(password)",
    "client.all = [client.open(password) for password in ('purple', 'purple')]",
    # Compared with, in either order, and in the collection it is looked for in.
    "client.valid = password == Secret('purple')",
    "client.valid = Secret('purple') != config['password']",
    "client.valid = client.get('password') == Secret('purple')",
    "client.valid = config.pop('password', None) == Secret('purple')",
    "client.valid = (password := client.read()) == Secret('purple')",
    "client.valid = await client.password == Secret('purple')",
    "client.valid = password == Secret('purple') == salt",
    "client.valid = password in ('purple', 'purple')",
    "client.valid = password not in {'purple', 'purple'}",
    "match password:\n        case 'purple' | ['purple', 'purple']:\n            return 1",
    # Handed on by other statements.
    "raise Denied(password=Secret('purple'))",
    "return Login(password=Secret('purple'))",
    "with client.login(password=Secret('purple')):\n        client.open()",
    "print(Login(password=Secret('purple')))",
    "def login(password=Secret('purple')):\n        return password",
    "def login(password=Secret('purple'), /):\n        return password",
)

# Statements where a string is what a call falls back on for a sensitive name, or sets under one. The
# patterns redact each too, but for the last, where the text has the call whole.
LOOKED_UP = (
    "client.open(config.get('password', 'purple'))",
    "client.open(config.get('db', 'password', 'purple', salt))",
    "client.open(getattr(client, 'password', f'{salt}purple'))",
    "client.open(os.getEnv(f'{salt}_TOKEN', b'purple'))",
    "client.open(config.get(salt, config.pop('password', 'purple')))",
    "config.set('db', 'password', 'purple')",
    "setattr(client, 'password', 'purple')",
    "client.open(env('password', default='purple'))",
    "client.open(config.get('db', 'password', fallback='purple'))",
    "client.add_argument('-p', '--password', type=str, default='purple')",
    "client.open(config.get('password') or 'purple')",
    "client.open(getattr(client, 'password', None) or 'purple')",
    "client.open(salt or config.get(f'{salt}_password', '') or 'purple')",
    "client.open(config.get('password') or salt or 'purple')",
)


# The same where the name is in camel case, and its last word is sensitive.
IN_CAMEL_CASE = (
    "client.open(dbPassword=Secret('purple'))",
    "client.adminPassword = client.saved = Secret('purple')",
    "client.user, client.DbPassword = 'admin', Secret('purple')",
    "client.valid = config['refreshToken'] == Secret('purple')",
    "client.valid = client.DBPassword in ('purple', 'purple')",
    "client.open(sshPrivateKey=f'{salt}purple')",
    "client.open(config.get('refreshToken', 'purple'))",
    "client.open(getattr(client, 'adminPassword', None) or 'purple')",
)


def _run(statement: str) -> str:
    return f"def run(client, config, password, salt):\n    {statement}\n    return client\n"


def _texts(value: Any) -> Iterator[str]:
    """Every text a snapshot holds that the analysis may quote: the probes only pick a category."""
    if isinstance(value, str):
        yield value
    elif dataclasses.is_dataclass(value):
        for item in dataclasses.fields(value):
            if item.name not in {"probe", "probes"}:
                yield from _texts(getattr(value, item.name))
    elif isinstance(value, dict):
        for item in value.items():
            yield from _texts(item)
    elif isinstance(value, (list, tuple, set, frozenset)):
        for item in value:
            yield from _texts(item)


def _shown(source: str) -> str:
    """All that extraction records of a module, as it is shown."""
    return "\n".join(map(str, _texts(extract_symbols(source))))


def _symbol(source: str, name: str = "run") -> SymbolSnapshot:
    (symbol,) = [item for item in extract_symbols(source) if item.qualified_name == name]
    return symbol


def _analysis(old: str, new: str, hunk: SourceHunk = WHOLE) -> AstAnalysis:
    pair = SourceRevisionPair(
        path="m.py", old_path="m.py", new_path="m.py", hunks=(hunk,), old_text=old, new_text=new
    )
    return analyze_ast([pair])


def _deltas(old: str, new: str, hunk: SourceHunk = WHOLE) -> list[StructuralDelta]:
    return _analysis(old, new, hunk).deltas


def _scenarios(old: str, new: str, hunk: SourceHunk = WHOLE) -> list[Scenario]:
    """What the evidence of each finding of a change asks for."""
    deltas = _deltas(old, new, hunk)
    changes = changes_by_evidence(deltas)
    found: list[Scenario] = []
    for index, candidate in enumerate(build_candidates(deltas), start=1):
        behavior = BehaviorChange(
            id=f"bc-{index:03d}",
            category=candidate.category,
            summary=candidate.summary,
            observable_impact=candidate.observable_impact,
            risk=RiskLabel.MEDIUM,
            risk_score=50,
            confidence=0.8,
            evidence=list(candidate.evidence),
            origin=Origin.DETERMINISTIC,
            score_explanation=ScoreExplanation(
                behavioral_impact=50,
                critical_path_weight=0,
                test_gap_weight=90,
                change_surface_weight=10,
            ),
        )
        found.extend(evidence_scenarios(behavior, changes))
    return found


@pytest.mark.parametrize("statement", GIVEN)
def test_a_literal_given_to_a_sensitive_name_is_shown_nowhere(statement: str) -> None:
    """Whatever the analysis lists apart from the name: the call, the target, or the line."""
    source = _run(statement)
    shown = _shown(source)
    assert "purple" not in shown
    assert "[REDACTED]" in shown
    assert "purple" not in redacted_source(source, _symbol(source, "<module>").withheld)


@pytest.mark.parametrize("statement", IN_CAMEL_CASE)
def test_a_literal_given_to_a_name_in_camel_case_is_shown_nowhere(statement: str) -> None:
    source = _run(statement)
    shown = _shown(source)
    assert "purple" not in shown
    assert "[REDACTED]" in shown
    assert "purple" not in redacted_source(source, _symbol(source, "<module>").withheld)


@pytest.mark.parametrize("statement", LOOKED_UP)
def test_what_a_lookup_by_a_sensitive_name_falls_back_on_is_shown_nowhere(statement: str) -> None:
    """Nor does the digest tell it that a call ends with where one of its arguments is cut."""
    source = _run(statement)
    assert "purple" not in redacted_source(source, _symbol(source, "<module>").withheld)
    long = _run(statement.replace("(", f"('{'a' * 120}', ", 1))
    first, second = (
        [str(text) for text in _texts(_symbol(long.replace("purple", secret)).features)]
        for secret in ("purple", "orange")
    )
    assert any("[REDACTED]" in text and "…" in text for text in first)
    assert first == second


@pytest.mark.parametrize("statement", GIVEN)
def test_what_is_withheld_changes_no_finding(
    statement: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A literal is compared as it is written, so one that changed is the change it was."""
    old = _run(statement)

    def kinds() -> list[tuple[str, str | None]]:
        return [
            (item.kind, item.symbol)
            for new in (old.replace("purple", "orange"), old.replace("client", "server"))
            for item in _deltas(old, new)
        ]

    found = kinds()
    assert found
    monkeypatch.setattr(extract, "withhold", lambda tree, source: ())
    assert "purple" in _shown(old)
    assert kinds() == found


@pytest.mark.parametrize(
    "statement",
    [
        *GIVEN,
        # In what a statement is told from another by: its targets, its test, what it raises.
        "client[password == salt + 'purple'] = client.saved = 1",
        "client[password == salt + 'purple']: int = 1",
        "client[password == salt + 'purple'] += 1",
        "if password == salt + Secret('purple'):\n        raise Denied(password=salt or 'purple')",
        "while password != salt + Secret('purple'):\n        client.open()",
        "with client.login(password=salt or Secret('purple')):\n        client.open()",
        "def login(password=salt or Secret('purple')):\n        return password",
        "class Login(made(password=salt or Secret('purple'))):\n        user = 1",
        "return {'a': client, 'b': config}[password == salt + 'purple'](password=salt or 'purple')",
    ],
)
def test_every_text_is_compared_as_the_code_is_written(
    statement: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """So two that read alike once redacted are told apart wherever they were before."""
    source = _run(statement)
    withheld = extract_symbols(source)
    monkeypatch.setattr(extract, "withhold", lambda tree, source: ())
    for symbol, written in zip(withheld, extract_symbols(source), strict=True):
        for field in COMPARED:
            assert [compared(text) for text in _texts(getattr(symbol, field))] == list(
                _texts(getattr(written, field))
            )


@pytest.mark.skipif(not hasattr(ast, "TemplateStr"), reason="t-strings came with Python 3.14")
def test_a_literal_in_a_template_string_is_shown_nowhere() -> None:
    source = _run("client.open(password=Secret(t'purple {salt} tiger'))")
    shown = _shown(source)
    assert "Secret(t'[REDACTED]{salt}[REDACTED]')" in shown
    assert not [word for word in ("purple", "tiger") if word in shown]


def test_what_belongs_to_a_nearer_name_stays_shown() -> None:
    """The name of a keyword or a key says what it holds, and that is no secret: the key a call looks
    up, a charset, an environment variable's name, and a regular expression are none either."""
    source = _run(
        "password = Field('purple', title='Password', default='tiger', encoding='ascii')\n"
        "    token = jwt.encode({'sub': 'ann', 'token': 'falcon'}, algorithm='HS256')\n"
        "    password = client.get('user', 'orange') + env('DB_PASSWORD') + getpass('Your word')\n"
        "    password = salt.decode('utf-8') + config['first']\n"
        "    token_re = re.compile('[a-f0-9]+')"
    )
    shown = _shown(source)
    assert not [word for word in ("purple", "tiger", "falcon", "orange") if word in shown]
    for text in (
        "Field('[REDACTED]', title='Password', default='[REDACTED]', encoding='ascii')",
        "jwt.encode({'sub': 'ann', 'token': [REDACTED]}, algorithm='HS256')",
        "client.get('user', '[REDACTED]')",
        "env('DB_PASSWORD')",
        "getpass('Your word')",
        "salt.decode('utf-8')",
        "re.compile('[a-f0-9]+')",
    ):
        assert text in shown


@pytest.mark.parametrize(
    "statement",
    [
        # Another target, another item, or another side has the literal, and no sensitive name does.
        "client.user, client.password = 'purple', config",
        "client.user = Name('purple')",
        "client.open(user=Name('purple'), password=password)",
        "client.valid = password < Name('purple')",
        "client.valid = Name('purple') in password",
        "client.valid = password in client.read('purple')",
        "for password, user in [(config, 'purple')]:\n        client.open(password)",
        "client.users['purple'].password = config",
        "password = config if client.kind == 'purple' else None",
        "password = config if client.has('purple') else None",
        "password = not client.has('purple')",
        "password = client.read(config['purple'])",
        # The kind of a secret is none, as the patterns read it.
        "client.token_type = Name('purple')",
        "client.open(config.get('token_type', 'purple'))",
        "client.open(config.get('token_type') or 'purple')",
        # A lookup falls back on the string after the name, where that is all of the argument.
        "client.open(config.read('password', 'purple'))",
        "client.open(config.widget('password', 'purple'))",
        "client.open(config.getter('password', 'purple'))",
        "client.open(config.get('purple', 'password'))",
        "client.open(config.get('password', Name('purple')))",
        "client.open(config.get(password, 'purple'))",
        "client.open(password, config.get(f'', 'purple'))",
        "client.open(config.get('password') or Name('purple'))",
        "client.open(config.get('password') and 'purple')",
        "client.open(config.get('password') or 'purple' in salt)",
        "client.open(config.read('password') or 'purple')",
        "client.add_argument('--password', help='purple')",
        "client.add_argument('--password', example='purple')",
        "client.add_argument('--user', default='purple')",
        "client.add_argument(name='password', default='purple')",
        # In camel case, a name whose last word is not sensitive tells something of a secret.
        "client.open(tokenUrl=Name('purple'))",
        "client.authorizationMethods = ['purple']",
        "client.open(config.get('tokenUrl', 'purple'))",
    ],
)
def test_a_literal_no_sensitive_name_is_given_stays_shown(statement: str) -> None:
    assert "purple" in _shown(_run(statement))


def test_a_name_holds_a_secret_as_the_patterns_read_it() -> None:
    assert all(map(names_a_secret, ("password", "DB_PASSWORD", "accessToken", "token_limit")))
    assert not any(map(names_a_secret, ("token_type", "token_type_hint", "passwords", "bypass")))
    # In camel case, where its last word is sensitive.
    assert all(map(names_a_secret, ("dbPassword", "DbPassword", "DBPassword", "refreshToken")))
    assert not any(map(names_a_secret, ("tokenUrl", "authorizationMethods", "dbpassword")))


def test_a_number_is_withheld_where_the_name_holds_a_secret_itself() -> None:
    defaults = _symbol(
        "def run(password=90210, secret_key=7431, token_limit=4096, api_key=0.5, pin=1234,\n"
        "        token=None, *, secret=True, password_min_length=8, secret_access_key=7,\n"
        "        dbPassword=2718, tokenLimit=1024): ...\n"
    ).default_map
    assert {name: str(text) for name, text in defaults.items()} == {
        "password": "'[REDACTED]'",
        "secret_key": "'[REDACTED]'",
        "token_limit": "4096",
        "api_key": "'[REDACTED]'",
        "pin": "1234",
        "token": "None",
        "secret": "True",
        "password_min_length": "8",
        "secret_access_key": "'[REDACTED]'",
        "dbPassword": "'[REDACTED]'",
        "tokenLimit": "1024",
    }
    # What a lookup falls back on is one only where it is a string.
    for looked_up in ("config.get('password', 90210)", "env('password', default=90210)"):
        assert looked_up in _shown(_run(f"client.open({looked_up})"))


def test_what_a_lookup_falls_back_on_is_withheld_whatever_it_reads_as() -> None:
    """Elsewhere a charset is none, and neither is the name of an environment variable."""
    shown = _shown(_run("client.open(config.get('password', 'ascii'), get('token', 'API_KEY'))"))
    assert not [word for word in ("ascii", "API_KEY") if word in shown]


def test_a_string_without_a_letter_or_a_digit_tells_nothing() -> None:
    shown = _shown(_run("client.open(password=Secret('', b'--', ' '), token=Secret('ñ'))"))
    assert "Secret('', b'--', ' ')" in shown
    assert "Secret('[REDACTED]')" in shown


def test_a_text_without_its_literals_is_compared_as_it_was_written() -> None:
    one, same, other = (Withheld("f('[REDACTED]')", f"f('{word}')") for word in "aab")
    assert one == same and hash(one) == hash(same)
    assert one != other
    assert one != Withheld("[REDACTED]", "f('a')")
    # Never equal to a plain text, or a cache filled with one would answer for the other.
    assert one != "f('[REDACTED]')" and one != "f('a')"
    assert redact_text("f('a')", max_chars=99) == "f('a')"
    assert redact_text(one, max_chars=99) == "f('[REDACTED]')"
    for copied in (copy.copy(one), copy.deepcopy(one)):
        assert copied == one and compared(copied) == "f('a')"
    # What is built from it any other way keeps only what it shows.
    assert {type(text) for text in (f"{one}", one + "", one[:3], "".join([one]))} == {str}


def test_a_text_is_composed_of_both_what_its_parts_show_and_what_they_are_compared_as() -> None:
    part = Withheld("'[REDACTED]'", "'a'")
    whole = composed(" = ".join, ["x", part])
    assert isinstance(whole, Withheld)
    assert (str(whole), whole.compared) == ("x = '[REDACTED]'", "x = 'a'")
    assert type(composed(" = ".join, ["x", "1"])) is str
    # Cut before the literal, it withholds nothing.
    assert type(composed(lambda parts: parts[0], ["x", part])) is str


def test_the_tree_is_left_as_it_was_written() -> None:
    source = _run("password = Secret('purple', b'tiger', 7)")
    tree = ast.parse(source)
    written = ast.dump(tree, include_attributes=True)
    assert withhold(tree, source)
    text = unparsed(tree, str)
    assert isinstance(text, Withheld)
    assert "Secret('[REDACTED]', b'[REDACTED]', 7)" in str(text)
    assert "Secret('purple', b'tiger', 7)" in text.compared
    with pytest.raises(ValueError, match="too long"):
        unparsed(tree, _refuse_a_redacted_text)
    assert ast.dump(tree, include_attributes=True) == written


def _refuse_a_redacted_text(text: str) -> str:
    if "[REDACTED]" in text:
        raise ValueError("too long")
    return text


@pytest.mark.parametrize("end", ["\n", "\r\n", "\r"])
def test_a_literal_is_withheld_on_every_line_it_takes(end: str) -> None:
    """Whatever stands before it on its line, however the file ends a line, and with as many lines
    as `str.splitlines` counts, which ends one at a form feed too."""
    lines = [
        "é = 'ñ'; password = 'purple'; x = 1",
        "if password == (",
        "    # Why.",
        "    'purple'",
        "    f'tiger{x}'",
        "):",
        '    token = """purple \x0c tiger',
        "",
        '  orange"""; y = 2',
        "client.open(password=90210, b=b'shown')",
    ]
    source = end.join([*lines, ""])
    spans = withhold(ast.parse(source), source)
    assert redacted_source(source, spans).splitlines() == [
        "é = 'ñ'; password = '[REDACTED]'; x = 1",
        "if password == (",
        "    # Why.",
        # One literal in two pieces, and the comment between them is none of it.
        "    '[REDACTED]'",
        "'[REDACTED]'",
        "):",
        "    token = '[REDACTED]' ",
        "'[REDACTED]'",
        "",
        "'[REDACTED]'; y = 2",
        "client.open(password='[REDACTED]', b=b'shown')",
    ]
    assert len(source.splitlines()) == len(redacted_source(source, spans).splitlines())


@pytest.mark.parametrize(
    ("source", "lines"),
    [
        # Above the line its function is placed at.
        ("@app.route(\n    '/',\n    password='purple',\n)\ndef run():\n    return 1\n", [3]),
        # Parameters have no place in the tree, and a `# type: ignore` there has no end.
        (
            "import os  # type: ignore\ndef run(\n    password=(\n        'purple'\n    ),\n): ...\n",
            [4],
        ),
        # On the last line the value takes, on its first, and at the end of one.
        ("valid = (\n    'purple'\n    ==\n    password\n)\n", [2]),
        ("password = Secret(\n    'purple'\n)\n", [2]),
        ("if valid:\n    pass\nvalid = 'purple' == client.user_pass\n", [3]),
        # An f-string is withheld whole on its lines, and its pieces stand in it.
        ("client.open(f'''\n  {Secret(password='purple')}\n''')\n", [1]),
        ("client.open(f'{salt}', f'{Secret(password=f\"{salt}purple\")}')\n", [1]),
        # A name in camel case is told by its capitals, which a source folded to one case has not.
        ("user = 'ann'\nclient.dbPassword = Secret(\n    'purple'\n)\n", [3]),
        ("valid = (\n    'purple'\n    !=\n    client.DBPassword\n)\n", [2]),
        # Only a line with a sensitive word anywhere is searched, here for the one in `bypass`
        # first. Ignoring case, `re` reads a dotless `i` and a capital one with a dot as an `i`.
        ("x = 'bypass'; client.dbPassword = make(\n    'purple'\n)\n", [2]),
        (f"client.dbCredent{chr(0x131)}al = make(\n    'purple'\n)\n", [2]),
        (f"client.dbAuthor{chr(0x130)}zation = make(\n    'purple'\n)\n", [2]),
    ],
)
def test_a_literal_is_found_wherever_its_name_stands(source: str, lines: list[int]) -> None:
    """The tree is read only where a line has a sensitive word."""
    spans = withhold(ast.parse(source, type_comments=True), source)
    assert [span.line for span in spans] == lines
    assert "purple" not in redacted_source(source, spans)


@pytest.mark.parametrize("statement", [*GIVEN, *LOOKED_UP])
def test_a_literal_is_found_however_far_from_its_name(statement: str) -> None:
    """With each piece of the statement on a line of its own."""
    together, apart = _run(statement), _run(re.sub(r"(?<=\S) |(?<=[(\[])", r" \\\n", statement))
    spans = withhold(ast.parse(apart), apart)
    assert len(spans) == len(withhold(ast.parse(together), together))
    assert "purple" not in redacted_source(apart, spans)


def _searched_whole(source: str) -> list[int]:
    """The lines on which either search finds a word, searching the whole source."""
    text = source.replace("\r\n", "\n").replace("\r", "\n")
    found = set()
    for words, read in ((_MENTION, text.casefold()), (CAMEL_CASE_WORD, text)):
        found.update(read.count("\n", 0, word.start()) + 1 for word in words.finditer(read))
    return sorted(found)


def test_the_lines_searched_are_all_that_have_a_sensitive_word() -> None:
    """Texts are made at random of the words' pieces in each case, of letters that only some
    foldings read as theirs, and of every end of a line."""
    pieces = [
        *("password", "Password", "PASSWORD", "pass", "Pass", "wd", "token", "Token", "TOKEN"),
        *("api", "Api", "API", "key", "Key", "access", "Access", "auth", "Auth", "orization"),
        *("Authorization", "entication", "client", "secret", "Secret", "credential", "Credent"),
        *("al", "s", "private", "Private", "db", "DB", "x", "X", "9", "a", "A", "Url", "_", "-"),
        *(" ", "=", "'", "(", ".", "\n", "\r", "\r\n", "\x0c", "i", "I", "S", "k", "ss"),
        *(chr(code) for code in (0x131, 0x130, 0x17F, 0x212A, 0xDF, 0x307, 0x85, 0x2028)),
        *(f"Credent{chr(0x131)}al", f"Author{chr(0x130)}zation", f"Ap{chr(0x131)}Key"),
    ]
    rng = random.Random(20261218)  # noqa: S311 - draws texts, not secrets
    for _ in range(3_000):
        text = "".join(rng.choice(pieces) for _ in range(rng.randint(1, 40)))
        assert _mentioning_lines(text) == _searched_whole(text), repr(text)


def test_a_source_without_a_sensitive_name_holds_nothing_to_withhold() -> None:
    source = "def run():\n    return open(user='purple')\n"
    tree = ast.parse(source)
    assert withhold(tree, source) == ()
    assert redacted_source(source, ()) == source


def test_a_signature_compared_without_its_annotations_shows_no_secret() -> None:
    source = "def run(user: str, password: Secret = salt + 'purple', *, tries: int = 2): ...\n"
    assert "purple" not in _shown(source)
    assert _symbol(source).parameters == Withheld(
        "(user, password=[REDACTED] + '[REDACTED]', *, tries=2)",
        "(user, password=[REDACTED] + 'purple', *, tries=2)",
    )


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("password='purple'", "password='orange'"),
        ("password=Secret('purple')", "password=Secret('orange')"),
        ("*, password='purple'", "*, password='orange'"),
        ("password=90210", "password=90211"),
        ("user=User(password='purple')", "user=User(password='orange')"),
    ],
)
def test_a_secret_default_that_changes_alone_is_a_changed_default(old: str, new: str) -> None:
    """Both sides read alike once redacted, and the signature was compared as it is shown, so no
    finding said that a caller who omits the parameter now gets another value."""
    deltas = _deltas(*(f"def run({text}):\n    return 1\n" for text in (old, new)))
    (delta,) = deltas
    assert (delta.kind, delta.metadata["default_changed"]) == ("signature_change", True)
    assert delta.metadata["annotations_only"] is False
    assert delta.old == delta.new
    omitted, explicit = _scenarios(*(f"def run({text}):\n    return 1\n" for text in (old, new)))
    name = old.lstrip("*, ").partition("=")[0]
    assert omitted.title == f"Verify omitted-input behavior of `run` without `{name}`"
    assert omitted.given.startswith(f"`{name}` is omitted, so its new default `")
    assert omitted.given.endswith(
        "` applies, which differs from its former one only in what is redacted"
    )
    assert omitted.then == "The result is the one the new default gives, not the former one"
    assert explicit.title == f"Verify `run` with `{name}` passed as its former default"
    assert explicit.then == "The result is the one that default gave before the change"
    texts = "\n".join(_texts([deltas, omitted, explicit]))
    assert not [secret for secret in ("purple", "orange", "9021") if secret in texts]


@pytest.mark.parametrize(
    "beside",
    [
        # Each is read as a change without behavior when it is all that changed.
        (
            "def run(a: int, password={}):\n    return a\n",
            "def run(a: str, password={}):\n    return a\n",
        ),
        (
            "def run(a, password={}):\n    b = a\n    return b\n",
            "def run(a, password={}):\n    c = a\n    return c\n",
        ),
    ],
    ids=["annotation", "renamed local"],
)
def test_a_secret_default_that_changes_is_no_refactor(beside: tuple[str, str]) -> None:
    old, new = beside
    alone = _deltas(old.format("'purple'"), new.format("'purple'"))
    assert not [item for item in alone if item.metadata.get("default_changed")]
    deltas = _deltas(old.format("'purple'"), new.format("'orange'"))
    (signature,) = [item for item in deltas if item.kind == "signature_change"]
    assert signature.metadata["default_changed"] is True
    assert signature.metadata["annotations_only"] is False


def test_a_default_no_part_of_which_is_redacted_is_compared_as_it_is_shown() -> None:
    default = _symbol("def run(limit=10): ...\n").default_map["limit"]
    assert type(default) is str


def _changed_calls(old: str, new: str) -> list[str]:
    """The calls `run` makes anew once `new` takes the place of `old` in it."""
    sources = [f"def run(self):\n    {text}\n    return self.x\n" for text in (old, new)]
    calls = [item for item in _deltas(*sources) if item.kind == "call_change"]
    return [str(value) for item in calls for value in item.metadata["added"]]


def test_a_call_given_another_secret_is_another_call() -> None:
    old = "self.token = Secret('purple')"
    assert _changed_calls(old, old) == []
    assert _changed_calls(old, old.replace("purple", "orange")) == ["Secret('[REDACTED]')"]


def test_a_call_given_another_secret_beside_a_renamed_variable_is_another_call() -> None:
    """With the variable named alike on both sides, the two calls read alike."""
    old = _run("first = 1\n    client.open(first, password=Secret('purple'))")
    renamed = old.replace("first", "second")
    assert [item.kind for item in _deltas(old, renamed)] == ["structural_refactor"]
    changed = _deltas(old, renamed.replace("purple", "orange"))
    assert [item.kind for item in changed] == ["call_change"]


def test_a_call_given_the_same_secret_under_a_new_name_is_the_same_call() -> None:
    """Only the new name tells that it is a secret, so only one side is withheld."""
    for kept in ("self.{} = Secret('purple')", "{} = Secret('purple'); self.x = {}"):
        assert _changed_calls(kept.replace("{}", "key"), kept.replace("{}", "token")) == []
    (opened,) = _changed_calls("f(key=Secret('purple'))", "f(token=Secret('purple'))")
    assert opened.startswith("f(token=[REDACTED]")


@pytest.mark.parametrize(
    ("statement", "kinds"),
    [
        ("client.open(password=Secret('purple'))", ["call_order_change"]),
        (
            "if password == salt + 'purple':\n        pass",
            ["comparison_change", "condition_order_change"],
        ),
    ],
)
def test_two_that_read_alike_in_another_order_are_only_that(
    statement: str, kinds: list[str]
) -> None:
    first, second = statement, statement.replace("purple", "orange")
    old, new = _run(f"{first}\n    {second}"), _run(f"{second}\n    {first}")
    deltas = _deltas(old, new)
    assert [item.kind for item in deltas] == kinds
    assert not any("redacted_only" in item.metadata for item in deltas)


def test_statements_that_read_alike_are_put_in_another_order() -> None:
    one, other = (Withheld("return:f('[REDACTED]')", f"return:f('{word}')") for word in "ab")
    assert is_reordering([one, other], [other, one])
    assert not is_reordering([one, one], [one, other])


def test_a_call_is_shown_on_both_sides_as_the_one_that_withholds_more_shows_it() -> None:
    """One side gives it to a sensitive name, and what it holds tells each side of a secret."""
    made = "made('purple', token=salt + 'tiger')"
    given, alone = _run(f"client.password = {made}\n    salt(1)"), _run(f"{made}\n    salt(2)")
    for old, new in ((given, alone), (alone, given)):
        (calls,) = [item for item in _deltas(old, new) if item.kind == "call_change"]
        for side in (calls.old, calls.new):
            assert str(side).startswith(
                "made('[REDACTED]', token=[REDACTED] + '[REDACTED]'); salt("
            )


def test_values_that_read_alike_are_said_to_differ_in_what_is_redacted() -> None:
    """Each sentence said "now calls `Secret('[REDACTED]')` where it called `Secret('[REDACTED]')`"."""
    old = _run("client.open(password=Secret('purple'))")
    (call,) = _scenarios(old, old.replace("purple", "orange"))
    assert call.given == (
        "`run` now calls `client.open(password=[REDACTED]` and `Secret('[REDACTED]')` (they differ "
        "from what it called only in what is redacted)"
    )
    old = _run("client.password = client.saved = 'purple'")
    (assigned,) = _scenarios(old, old.replace("purple", "orange"))
    assert assigned.given == (
        "`run` now assigns `client.password, client.saved = '[REDACTED]'` (it differs from what it "
        "assigned only in what is redacted)"
    )


def test_many_values_that_read_alike_are_said_to_differ_in_what_is_redacted() -> None:
    """Each changed secret changes the call it is passed to and the one within."""
    old = _run("\n    ".join(f"client.open(password=Secret('purple{each}'))" for each in range(9)))
    (scenario,) = _scenarios(old, old.replace("purple", "orange"))
    assert scenario.given == (
        "`run` now calls `client.open(password=[REDACTED]`, `Secret('[REDACTED]')`, and 14 more "
        "(they differ from what it called only in what is redacted)"
    )


@pytest.mark.parametrize(("changed", "told"), [(MAX_CHANGED_VALUES, True), (99, None)])
def test_only_a_few_changed_values_are_redacted_again(
    changed: int, told: bool | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Recorded as the file has them, they read alike only once the patterns redact them."""
    redacted: list[str] = []

    def counted(text: str, *, max_chars: int) -> str:
        redacted.append(text)
        return redact_text(text, max_chars=max_chars)

    monkeypatch.setattr(compare, "redact_text", counted)
    removed, added = (
        [f"# token: {word}{each}" for each in range(changed)] for word in ("purple", "orange")
    )
    metadata = changed_value_metadata(removed, added)
    assert metadata.get("redacted_only") is told
    assert len(redacted) <= 4 * MAX_CHANGED_VALUES


def test_a_changed_line_is_quoted_without_a_secret_named_on_another() -> None:
    old = _run("if password == (\n        'purple'\n    ):\n        client.open()")
    new = old.replace("purple", "orange")
    hunk = SourceHunk(id="hunk-001", old_start=3, old_count=1, new_start=3, new_count=1)
    (delta,) = _deltas(old, new, hunk)
    assert delta.kind == "unknown_structure"
    assert (delta.metadata["removed"], delta.metadata["added"]) == (["'[REDACTED]'"],) * 2
    assert delta.metadata["redacted_only"] is True
    (scenario,) = _scenarios(old, new, hunk)
    assert scenario.given == (
        "`run` changed in a way no rule names: it now reads `'[REDACTED]'`, which differs from what "
        "it read only in what is redacted"
    )
    # The lines that changed beside it are quoted as they are.
    (delta,) = _deltas(old, new)
    assert delta.metadata["added"][1:] == ["if password == (", "'[REDACTED]'", "):"]


def test_a_secret_a_list_gained_is_counted_and_not_named() -> None:
    old = "SECRET_KEY_FALLBACKS = ['purple']\n\n\ndef run():\n    return SECRET_KEY_FALLBACKS\n"
    new = old.replace("['purple']", "['purple', 'orange', 'tiger']")
    first = SourceHunk(id="hunk-001", old_start=1, old_count=1, new_start=1, new_count=1)
    (scenario,) = _scenarios(old, new, first)
    assert scenario.when == (
        "Code that reads the new value runs, including each value `SECRET_KEY_FALLBACKS` gained"
    )
    old = "TOKEN_KINDS = (DEFAULT,)\n"
    (scenario,) = _scenarios(old, old.replace(",)", ", 'orange', OTHER, b'tiger')"), first)
    assert scenario.when.endswith("including each value `TOKEN_KINDS` gained, `OTHER` and 2 more")


def test_an_analysis_tells_where_the_secrets_of_each_head_file_stand() -> None:
    old = "PASSWORD = 'purple'\n"
    assert _analysis(old, f"X = 1\n{old}").withheld == {"m.py": ((2, 11, 2, 19),)}
    assert _analysis(old, "X = 1\n").withheld == {}
