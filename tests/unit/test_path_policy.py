from __future__ import annotations

import random
import re
from pathlib import Path

import pytest

import semantic_diff_weaver.path_policy as path_policy
from semantic_diff_weaver.errors import ErrorCode, WeaverError
from semantic_diff_weaver.path_policy import (
    ALLOWED_ROOTS_ENV,
    CAMEL_CASE_LABEL,
    CAMEL_CASE_LOOKUP,
    CAMEL_CASE_WORD,
    SENSITIVE_WORD,
    SENSITIVE_WORDS,
    ensure_authorized_path,
    ensure_contained,
    exclusion_reason,
    glob_matches,
    has_test_module_name,
    is_test_support_path,
    normalize_repo_path,
    redact_spans,
    redact_text,
    secret_spans,
)


@pytest.mark.parametrize(
    "path",
    ["../escape.py", "/etc/passwd", "C:\\outside\\file.py", ".git/config", "nul\x00.py"],
)
def test_untrusted_paths_are_rejected(path: str) -> None:
    with pytest.raises(WeaverError):
        normalize_repo_path(path)


def test_paths_normalize_and_globs_match_root() -> None:
    assert normalize_repo_path("src\\api.py") == "src/api.py"
    assert normalize_repo_path("line\nbreak.py") == "line\nbreak.py"
    assert glob_matches("api.py", "**/*.py")
    assert glob_matches("src/api.py", "**/*.py")


def test_globs_preserve_hidden_segments_and_do_not_cross_directories() -> None:
    assert glob_matches(".hidden.py", ".hidden.py")
    assert glob_matches(".github/workflows/check.py", ".github/**/*.py")
    assert glob_matches("src/api.py", "src/*.py")
    assert not glob_matches("src/nested/api.py", "src/*.py")
    assert glob_matches("src/nested/api.py", "src/**/*.py")
    assert glob_matches("/".join(["segment"] * 1500) + "/api.py", "**/*.py")


@pytest.mark.parametrize(
    ("path", "reason"),
    [
        (".env.production", "secret_filename"),
        ("keys/id_rsa", "secret_filename"),
        ("certs/client.pem", "secret_filename"),
        (".venv/lib.py", "cache_or_environment"),
        (".git/config", "control_directory"),
        ("config/access_token.json", "secret_filename"),
        ("config/passwords.toml", "secret_filename"),
        (".git-credentials", "secret_filename"),
        (".docker/config.json", "secret_filename"),
        (".kube/config", "secret_filename"),
        (".ssh/config", "secret_filename"),
        ("certs/client.crt", "secret_filename"),
        ("cloud/service-account.json", "secret_filename"),
    ],
)
def test_mandatory_exclusions(path: str, reason: str) -> None:
    assert exclusion_reason(path) == reason


@pytest.mark.parametrize(
    ("path", "roots", "expected"),
    [
        ("tests/helpers.py", ["tests"], True),
        ("tests/unit/test_api.py", ["tests"], True),
        ("conftest.py", ["tests"], True),
        ("src/pkg/conftest.py", ["tests"], True),
        ("backend/tests/helpers.py", ["backend/tests"], True),
        ("backend/tests/helpers.py", ["tests"], False),
        ("tests_data/api.py", ["tests"], False),
        ("tests/fixture.json", ["tests"], False),
        ("src/test_api.py", ["tests"], False),
    ],
)
def test_a_test_root_or_a_conftest_is_test_code_by_its_path(
    path: str, roots: list[str], expected: bool
) -> None:
    assert is_test_support_path(path, roots) is expected


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("test_unit.py", True),
        ("src/pkg/test_api.py", True),
        ("src/pkg/api_test.py", True),
        ("semantic_diff_weaver/test_mapper.py", True),
        ("src/testing.py", False),
        ("src/contest.py", False),
        ("test_data.json", False),
    ],
)
def test_a_test_module_name_is_only_the_name_pytest_collects(path: str, expected: bool) -> None:
    assert has_test_module_name(path) is expected


def test_inline_secrets_are_redacted_and_bounded() -> None:
    source = (
        "api_key = 'abcdefghijklmnopqrstuvwxyz123456'\n"
        "CLIENT_SECRET = 'client-secret-value-1234'\n"
        "AWS_SECRET_ACCESS_KEY = 'aws-secret-value-5678'\n"
        "PASSWORD = 'abc'\n"
        "database_url = 'postgres://user:database-password@db/internal'\n"
        "Authorization: Bearer authorization-token-9012\n"
        "Proxy-Authorization: Bearer xyz\n"
        "sk-abcdefghijklmnopqrstuvwxyz"
    )
    redacted = redact_text(source, max_chars=1000)
    assert "abcdefghijklmnopqrstuvwxyz" not in redacted
    assert "client-secret-value" not in redacted
    assert "aws-secret-value" not in redacted
    assert "abc" not in redacted
    assert "database-password" not in redacted
    assert "authorization-token" not in redacted
    assert "xyz" not in redacted
    assert "[REDACTED]" in redacted
    assert len(redact_text("x" * 100, max_chars=12)) == 12


# A secret as code can write it. Each ends where its own closing quote does.
SECRETS = {
    "plain": "'purple-tiger-22'",
    "blanks": "'purple tiger 22'",
    "apostrophe": '"purple\'tiger 22"',
    "double-quote": "'purple\"tiger 22'",
    "both-quotes": "\"'purple' tiger 22\"",
    "escaped-quote": r"'purple\'tiger 22'",
    "escaped-double-quote": r'"purple\"tiger 22"',
    "escaped-backslash-last": r"'purple tiger 22\\'",
    "label-within": '"it\'s token=purple tiger 22"',
    "bytes": "rb'purple tiger 22'",
    "f-string": "f'purple {tiger} 22'",
    "triple-quoted": '"""purple \\"""tiger\n"22" """',
    "triple-quoted-single": "'''purple \\'''tiger\n'22'\\\\'''",
}


@pytest.mark.parametrize("secret", SECRETS.values(), ids=SECRETS)
@pytest.mark.parametrize(
    ("code", "redacted"),
    [
        # What a label is given.
        ("PASSWORD = SECRET", "PASSWORD = [REDACTED]"),
        ("PASSWORD: str = SECRET", "PASSWORD: [REDACTED]"),
        ("PASSWORD: str | None = SECRET", "PASSWORD: [REDACTED]"),
        ("PASSWORD: Final[Optional[str]] = SECRET", "PASSWORD: [REDACTED]"),
        ("self.password = self.saved = SECRET", "self.password = [REDACTED]"),
        ("(password=SECRET, tries=3)", "(password=[REDACTED], tries=3)"),
        ("(password: str=SECRET, tries=3)", "(password: [REDACTED], tries=3)"),
        ("(password:str = SECRET, tries=3)", "(password:[REDACTED], tries=3)"),
        ("(password: str | None=SECRET, tries=3)", "(password: [REDACTED], tries=3)"),
        ("{'password': SECRET, 'tries': 3}", "{'password': [REDACTED], 'tries': 3}"),
        ("password = SecretStr(SECRET) or ask()", "password = [REDACTED] or ask()"),
        ("password = SecretStr(value=SECRET) or ask()", "password = [REDACTED] or ask()"),
        ("password = [SECRET] or ask()", "password = [REDACTED]] or ask()"),
        ("password = {SECRET} or ask()", "password = [REDACTED]} or ask()"),
        ("{'password':{'old':SECRET}}", "{'password':[REDACTED]}}"),
        ("config['password'] = SECRET", "config['password'] = [REDACTED]"),
        ("print(password := SECRET, end='')", "print(password := [REDACTED], end='')"),
        ("authorization: str | None = SECRET", "authorization: [REDACTED]"),
        # What it is compared with.
        ("if password == SECRET or debug", "if password == [REDACTED] or debug"),
        ("return self.password != SECRET", "return self.password != [REDACTED]"),
        ("form['password'] == SECRET or debug", "form['password'] == [REDACTED] or debug"),
        ("form.get('password') != SECRET", "form.get('password') != [REDACTED]"),
        ("authorization == SECRET", "authorization == [REDACTED]"),
        # As JavaScript compares it, which a README can quote.
        ("if (password === SECRET || debug", "if (password === [REDACTED] || debug"),
        # What stands in for it where it is not set, and what a call sets.
        ("os.getenv('PASSWORD', SECRET)", "os.getenv('PASSWORD', [REDACTED])"),
        ('os.environ.get("PASSWORD", SECRET)', 'os.environ.get("PASSWORD", [REDACTED])'),
        ("get_env(f'{prefix}_TOKEN' , SECRET)", "get_env(f'{prefix}_TOKEN' , [REDACTED])"),
        ("getEnv('API_KEY', SECRET)", "getEnv('API_KEY', [REDACTED])"),
        ("env.pop(b'API_KEY',SECRET, )", "env.pop(b'API_KEY',[REDACTED], )"),
        ("getattr(user, 'password', SECRET)", "getattr(user, 'password', [REDACTED])"),
        ("setattr(user, 'password', SECRET)", "setattr(user, 'password', [REDACTED])"),
        ("env.setdefault('TOKEN', SECRET)", "env.setdefault('TOKEN', [REDACTED])"),
        ("env.setenv('TOKEN', SECRET)", "env.setenv('TOKEN', [REDACTED])"),
        ("config.set('db', 'password', SECRET)", "config.set('db', 'password', [REDACTED])"),
        (
            "getattr(find(a[1])['b'], 'pass', SECRET)",
            "getattr(find(a[1])['b'], 'pass', [REDACTED])",
        ),
        ("get('password', get('token', SECRET))", "get('password', get('token', [REDACTED]))"),
        (
            "getattr(get('password', SECRET), 'token', SECRET)",
            "getattr(get('password', [REDACTED]), 'token', [REDACTED])",
        ),
        ("os.getenv('PASSWORD') or SECRET", "os.getenv('PASSWORD') or [REDACTED]"),
        ("os.getenv('PASSWORD', '') or SECRET", "os.getenv('PASSWORD', '') or [REDACTED]"),
        ('os.getenv("PASSWORD", "") or SECRET', 'os.getenv("PASSWORD", "") or [REDACTED]'),
        ("getattr(user, 'pass', None) or SECRET", "getattr(user, 'pass', None) or [REDACTED]"),
        ("env('API_KEY', default=SECRET)", "env('API_KEY', default=[REDACTED])"),
        (
            "config.get('db', 'password', fallback=SECRET)",
            "config.get('db', 'password', fallback=[REDACTED])",
        ),
        (
            "option('-p', '--password', help=\"it's a (b\", type=f(1), default=SECRET)",
            "option('-p', '--password', help=\"it's a (b\", type=f(1), default=[REDACTED])",
        ),
        (r"get(r'\'', {'a': 1}, 'token', SECRET)", r"get(r'\'', {'a': 1}, 'token', [REDACTED])"),
        ("PASSWORD = os.getenv('PASSWORD', SECRET)", "PASSWORD = [REDACTED], [REDACTED])"),
        # What a label is given or compared with within the value of another.
        ("CREDENTIALS = {'password': SECRET}", "CREDENTIALS = [REDACTED] [REDACTED]}"),
        ("valid_token = password == SECRET", "valid_token = [REDACTED] == [REDACTED]"),
        ("if not token:\n    token = SECRET", "if not token:\n    [REDACTED] = [REDACTED]"),
    ],
)
def test_a_literal_beside_a_sensitive_label_is_redacted_whole(
    code: str, redacted: str, secret: str
) -> None:
    assert redact_text(code.replace("SECRET", secret)) == redacted


@pytest.mark.parametrize(
    "text",
    [
        "token == expected",
        "self.token != expected",
        "if (token := next(tokens)) is None",
        "token == 0",
        "token != -1",
        "token == ')'",
        "token != '\\n'",
        "password == ''",
        "config['password'] = ask()",
        "config['password'] == password",
        "token ==",
        "authorization ==",
        "token_type == 'bearer'",
        "token_type_hint != 'access_token'",
        "kind == 'password'",
        "tokens == 'a b'",
    ],
)
def test_a_comparison_that_tells_no_secret_stays(text: str) -> None:
    """A finding's evidence can rest on one, and `token == expected` used to read
    `token =[REDACTED] expected`."""
    assert redact_text(text) == text


@pytest.mark.parametrize(
    "text",
    [
        "['password', 'username']",
        "{'token', 'key'}",
        "name.replace('token', 'key')",
        "name.startswith(('token', 'key'))",
        "widget('token', 'key')",
        "option('--password', help='the password')",
        "os.getenv('PASSWORD')",
        "os.getenv('PASSWORD', '')",
        "os.getenv('PASSWORD', '-')",
        "os.getenv('PASSWORD', DEFAULT)",
        "os.getenv('PASSWORD') or DEFAULT",
        "env('PASSWORD', default=DEFAULT)",
        "getattr(token, 'claims', 'none')",
        "config.get('user', 'password')",
        "get(['token', 'key'], 'none')",
        "get('token', 1)['key'], 'none'",
        "get(names)('token', 'key')",
        "get('a\npassword', 'key')",
        # It names a kind of token and tells none.
        "claims.get('token_type', 'bearer')",
        "claims.get('token_type') or 'bearer'",
        "option('--token-type', default='bearer')",
        # What is looked for, and what the name of a field tells.
        "headers.get('token') or 'token' in names",
        "headers.get('token') or \"token's\" not in names",
        "headers.get('token') or b'token' in names",
        "field(name='api_key', default='header')",
        "password in ('a b', 'c d')",
    ],
)
def test_a_string_that_is_no_value_of_a_sensitive_name_stays(text: str) -> None:
    """Most strings that follow a sensitive one are names too, and a finding can rest on them."""
    assert redact_text(text) == text


# Names in camel case whose last word is sensitive. A word starts at a capital after a small letter or
# a digit, or at the last capital of a run that a small letter follows, as in `DBPassword`.
CAMEL_CASE_NAMES = (
    "dbPassword",
    "DbPassword",
    "adminPassword",
    "refreshToken",
    "DBPassword",
    "githubAPIToken",
    "oauth2Token",
    "awsCredentials",
    "webhookSecret",
    "sshPrivateKey",
    "openaiApiKey",
    "proxyAuthorization",
)


@pytest.mark.parametrize("name", CAMEL_CASE_NAMES)
@pytest.mark.parametrize(
    ("code", "redacted"),
    [
        ("NAME = SECRET", "NAME = [REDACTED]"),
        ("self.NAME: str | None = SECRET", "self.NAME: [REDACTED]"),
        ("NAME: SECRET", "NAME: [REDACTED]"),
        ('{"NAME": SECRET, "tries": 3}', '{"NAME": [REDACTED], "tries": 3}'),
        ("(NAME=SECRET, tries=3)", "(NAME=[REDACTED], tries=3)"),
        ("config['NAME'] = SECRET", "config['NAME'] = [REDACTED]"),
        ("if NAME == SECRET or debug", "if NAME == [REDACTED] or debug"),
        ("return self.NAME != SECRET", "return self.NAME != [REDACTED]"),
        ("os.getenv('NAME', SECRET)", "os.getenv('NAME', [REDACTED])"),
        ("config.get('NAME') or SECRET", "config.get('NAME') or [REDACTED]"),
        ("env('NAME', default=SECRET)", "env('NAME', default=[REDACTED])"),
    ],
)
def test_a_literal_beside_a_name_in_camel_case_is_redacted_whole(
    code: str, redacted: str, name: str
) -> None:
    """`dbPassword = '…'` and `refreshToken: '…'` reached the brief as they were written."""
    text = code.replace("NAME", name).replace("SECRET", SECRETS["apostrophe"])
    assert redact_text(text) == redacted.replace("NAME", name)


@pytest.mark.parametrize(
    "name",
    [
        # Another word follows the sensitive one: the name says something of a secret.
        "tokenUrl",
        "authorizationUrl",
        "refreshTokenUrl",
        "authorizationMethods",
        "bearerTokenSendingMethods",
        "StemmerTokenFilterLanguage",
        "SharedAccessSignatureAuthorizationRule",
        "passwordPolicy",
        "tokenType",
        "Password1",
        # No word of it starts at the sensitive one.
        "dbpassword",
        "DBPASSWORD",
        "bypassToken2",
        "Passwords",
    ],
)
def test_a_name_in_camel_case_whose_last_word_is_not_sensitive_tells_no_secret(name: str) -> None:
    for text in (
        f"{name} = 'https://login.example.com/oauth2/token'",
        f"{name}: purple",
        f"if {name} == 'purple tiger':",
        f"os.getenv('{name}', 'purple')",
    ):
        assert redact_text(text) == text


def test_a_value_read_for_a_name_in_camel_case_leaves_the_others_to_be_read() -> None:
    """Each other is read as it was before names in camel case were known. The value of `dbToken`
    ends at the blank, and that of `password`, which starts within it, at the end of the line."""
    assert redact_text("dbToken = f(password='purple tiger") == "dbToken = [REDACTED]"


def test_each_sensitive_word_starts_with_a_plain_letter() -> None:
    """A name in camel case is found from the capital that starts its last word, and what can
    follow that capital is the rest of each word that starts with its letter."""
    for word in SENSITIVE_WORDS:
        assert word[0] in "abcdefghijklmnopqrstuvwxyz"
        assert word[1] not in "?*+{|)"
        re.compile(word[1:])


def test_a_name_in_camel_case_is_found_where_a_plain_statement_of_it_finds_one() -> None:
    """The plain statement looks back at every character for where a word starts. Texts are made
    at random of the words' pieces in each case, and of letters that only some foldings read as
    theirs."""
    plain = rf"""(?-i:(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z]))
            {SENSITIVE_WORD}
            (?![A-Za-z0-9])"""
    patterns = [
        (CAMEL_CASE_WORD, re.compile(rf"(?ix){plain}")),
        (CAMEL_CASE_LABEL, path_policy._labeled(plain)),
        (CAMEL_CASE_LOOKUP, path_policy._looked_up(plain)),
    ]
    pieces = [
        *("password", "Password", "PASSWORD", "Pass", "wd", "Wd", "token", "Token", "TOKEN"),
        *("api", "Api", "API", "key", "Key", "access", "Access", "auth", "Auth", "AUTH"),
        *("Authorization", "entication", "orization", "client", "Client", "secret", "Secret"),
        *("SECRET", "Credential", "Credentials", "s", "Private", "db", "DB", "x", "X", "9", "a"),
        *("A", "I", "i", "S", "T", "P", "C", "Url", "Type", "_type", "_", "-", " ", "=", ":"),
        *("==", "'", '"', "(", ")", ".", ",", "get(", "getenv(", "default=", "'a b'", "\n"),
        *(chr(0x212A), chr(0x17F), chr(0x131), chr(0x130)),
    ]
    rng = random.Random(20261218)  # noqa: S311 - draws texts, not secrets
    found = 0
    for _ in range(5_000):
        text = "".join(rng.choice(pieces) for _ in range(rng.randint(1, 30)))
        for fast, slow in patterns:
            assert [(match.span(), match.groupdict()) for match in fast.finditer(text)] == [
                (match.span(), match.groupdict()) for match in slow.finditer(text)
            ], text
        found += CAMEL_CASE_WORD.search(text) is not None
    assert found >= 1_000


@pytest.mark.parametrize(
    ("text", "redacted"),
    [
        # Without the line that closes it, as a line no test ran is quoted: the rest of its line is
        # its own.
        ("password = 'purple tiger", "password = [REDACTED]"),
        ("password = 'purple tiger\ntries = '3'", "password = [REDACTED]\ntries = '3'"),
        ("password = '\\tpurple tiger", "password = [REDACTED]"),
        ("password == 'purple tiger", "password == [REDACTED]"),
        ("password: str = 'purple tiger", "password: [REDACTED]"),
        ('password = """purple tiger', "password = [REDACTED]"),
        ("password: str = '''purple tiger", "password: [REDACTED]"),
        ('password: str = """purple tiger', "password: [REDACTED]"),
        ("os.getenv('PASSWORD', 'purple tiger", "os.getenv('PASSWORD', [REDACTED]"),
        ("os.getenv('PASSWORD', '$ purple tiger", "os.getenv('PASSWORD', [REDACTED]"),
        ("os.getenv('PASSWORD', rb'purple tiger", "os.getenv('PASSWORD', [REDACTED]"),
        ("getenv('PASSWORD') or 'a b' instead", "getenv('PASSWORD') or [REDACTED] instead"),
        # Whatever follows its quote: a blank, a sign, or nothing at all. Only a word or a backslash
        # did, and the rest of the line was read as far as its first blank.
        ("password = ' purple tiger", "password = [REDACTED]"),
        ("password = ' purple tiger\ntries = '3'", "password = [REDACTED]\ntries = '3'"),
        ("password = ' purple tiger\r\ntries = '3'", "password = [REDACTED]\r\ntries = '3'"),
        ("password = '\tpurple tiger", "password = [REDACTED]"),
        ("password = '$ecret pass phrase", "password = [REDACTED]"),
        ("password = b' purple tiger", "password = [REDACTED]"),
        # A prefix that no string has, so no string is found on its line.
        ("password = brf' purple tiger", "password = [REDACTED]"),
        ("password = ' ", "password = [REDACTED]"),
        ('token: " zq1x aaa', "token: [REDACTED]"),
        ("password == ' purple tiger", "password == [REDACTED]"),
        # With no blank after its signs, the value is read from the second of them.
        ("if(password==' purple tiger", "if(password=[REDACTED]"),
        ("if(password=='purple tiger", "if(password=[REDACTED]"),
        ('if(password==="purple tiger', "if(password=[REDACTED]"),
        ("config['password'] = ' purple tiger", "config['password'] = [REDACTED]"),
        ("connect(password=' purple tiger", "connect(password=[REDACTED]"),
        ("password: str = ''' purple tiger", "password: [REDACTED]"),
        ('PASSWORD: str = """ orange\'falcon', "PASSWORD: [REDACTED]"),
        ("description: Set the token=' abc def", "description: Set the token=[REDACTED]"),
        # After strings that close before the label, and apostrophes, which open none.
        ("x = 'a'; password = ' purple tiger", "x = 'a'; password = [REDACTED]"),
        ("print(\"it's\"); password = ' purple tiger", 'print("it\'s"); password = [REDACTED]'),
        ("Don't set password = ' purple tiger", "Don't set password = [REDACTED]"),
        ("the users' password = ' purple tiger", "the users' password = [REDACTED]"),
        # Within a string of the other kind, as far as that string's closing quote, or the line's
        # end where it has none.
        ('"if password == \' a b" + c', '"if password == [REDACTED]" + c'),
        ("'if password == \" a b' + c", "'if password == [REDACTED]' + c"),
        ('"if(password==\' a b" + c', '"if(password=[REDACTED]" + c'),
        ("\"if password == ' a b + c", '"if password == [REDACTED]'),
        # A name in camel case whose last word is sensitive, as any other.
        ("dbPassword = ' purple tiger", "dbPassword = [REDACTED]"),
        ('refreshToken: " zq1x aaa', "refreshToken: [REDACTED]"),
        ("x = 'a'; DBPassword = ' purple tiger", "x = 'a'; DBPassword = [REDACTED]"),
        # Over several lines.
        ("env('PASSWORD',\n  default='a b',\n)", "env('PASSWORD',\n  default=[REDACTED],\n)"),
        # The quote after the label closes a string, so nothing after it is the label's.
        ("assert 'token=' in url", "assert 'token=[REDACTED] in url"),
        # An apostrophe opens no string.
        ("password: don't share it, it's mine", "password: [REDACTED] share it, it's mine"),
        ("credentials:\n  password: purple\n", "credentials:\n  [REDACTED] [REDACTED]\n"),
        ("password==purple", "password=[REDACTED]"),
    ],
)
def test_a_value_is_redacted_in_text_that_is_not_whole_code(text: str, redacted: str) -> None:
    assert redact_text(text) == redacted


@pytest.mark.parametrize(
    ("text", "redacted"),
    [
        ("url = base + '?access_token=' + token", "url = base + '?access_token=[REDACTED] + token"),
        ('print("Password: " + password)', 'print("Password: [REDACTED] + password)'),
        (
            "def getpass(prompt='Password: ', stream=None):",
            "def getpass(prompt='Password: [REDACTED], stream=None):",
        ),
        ("x = b'token=' + y", "x = b'token=[REDACTED] + y"),
        ("'''token=''' in url", "'''token=[REDACTED] in url"),
        ('"token=\'" + x', '"token=[REDACTED] + x'),
        ("print('dbPassword: ' + x)", "print('dbPassword: [REDACTED] + x)"),
        ("query = 'token==' + y", "query = 'token=[REDACTED] + y"),
    ],
)
def test_a_quote_that_closes_the_string_of_its_label_opens_none(text: str, redacted: str) -> None:
    """Nothing after it is the label's, so only the quote is redacted, as before. Real code holds
    these: a prompt, a message, or a query string that a value is joined to."""
    assert redact_text(text) == redacted


def test_incomplete_private_key_is_redacted_before_truncation() -> None:
    text = "prefix -----BEGIN PRIVATE KEY-----\nsecret-material-without-end-marker"
    redacted = redact_text(text, max_chars=50)
    assert "secret-material" not in redacted
    assert "PRIVATE KEY" not in redacted
    assert "[REDACTED]" in redacted


@pytest.mark.parametrize(
    "form",
    [
        "private_key=KEY",
        'private_key = "KEY"',
        "config['private_key'] = \"KEY\"",
        "config['password'] = \"x KEY\"",
        'if private_key == "KEY":',
        "{'secret': \"KEY\"}",
        "os.getenv('PRIVATE_KEY', \"KEY\")",
        "os.getenv('PASSWORD') or \"x KEY\"",
    ],
)
def test_a_private_key_beside_a_sensitive_label_is_redacted_whole(form: str) -> None:
    """The value of a label took the key's first word, and the rest no longer told what it was."""
    key = "-----BEGIN PRIVATE KEY-----\nfirst-line\nsecond-line\n-----END PRIVATE KEY-----"
    for text in (form.replace("KEY", key), form.replace("KEY", key[:50])):
        shown = redact_text(text)
        assert not {"BEGIN", "first", "second", "END"} & set(re.findall(r"\w+", shown)), shown


TOKEN = "ghp_" + "a1" * 10


@pytest.mark.parametrize(
    ("text", "secrets"),
    [
        ("tries = 3", []),
        ('password = "purple tiger" or None', ['"purple tiger"']),
        # Each reading but the first is of what those before it left, marks included.
        (
            f"x://u:purple@h token='tiger' {TOKEN} Bearer orange {TOKEN}",
            ["purple", "'tiger'", TOKEN, "orange", TOKEN],
        ),
        # One takes the mark of another for a type, and the secret after it for what it is given.
        ("Authorization: str = 'purple tiger', 3", ["str = 'purple tiger'"]),
        # Or within what it takes for a value.
        ("password='Bearer purple, tiger' and 3", ["'Bearer purple, tiger'"]),
        ("password='x' token='purple'", ["'x'", "'purple'"]),
    ],
)
def test_a_text_s_secrets_are_told_by_where_they_are(text: str, secrets: list[str]) -> None:
    united = redact_spans(text, secret_spans(text))
    rest = re.escape(text)
    for secret in secrets:
        rest = rest.replace(re.escape(secret), re.escape("[REDACTED]"), 1)
    assert re.fullmatch(rest, united)
    # A mark that a later reading takes in part leaves its bracket in what `redact_text` gives.
    assert united == re.sub(r"\]{2,}", "]", redact_text(text))


def test_one_mark_stands_for_secrets_that_overlap() -> None:
    text = "0123456789"
    assert redact_spans(text, []) == text
    assert redact_spans(text, [(6, 8), (1, 3), (2, 5)]) == "0[REDACTED]5[REDACTED]89"
    # One within another, the same one twice, and two that only touch.
    assert redact_spans(text, [(1, 9), (2, 3), (1, 9)]) == "0[REDACTED]9"
    assert redact_spans(text, [(3, 5), (1, 3)]) == "0[REDACTED][REDACTED]56789"


def test_resolved_containment_accepts_inside_and_rejects_outside(tmp_path: Path) -> None:
    inside = tmp_path / "inside.py"
    inside.write_text("x = 1\n", encoding="utf-8")
    assert ensure_contained(tmp_path, inside) == inside.resolve()
    outside = tmp_path.parent / "outside.py"
    outside.write_text("x = 2\n", encoding="utf-8")
    with pytest.raises(WeaverError):
        ensure_contained(tmp_path, outside)


def test_caller_selected_paths_require_host_authorization(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    inside = allowed / "profile.yaml"
    inside.write_text("version: 1\n", encoding="utf-8")
    outside = tmp_path / "outside.yaml"
    outside.write_text("version: 1\n", encoding="utf-8")
    monkeypatch.setenv(ALLOWED_ROOTS_ENV, str(allowed))
    assert ensure_authorized_path(inside) == inside.resolve()
    with pytest.raises(WeaverError):
        ensure_authorized_path(outside)


def test_invalid_authorized_root_configuration_fails_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for configured in (
        path_policy.os.pathsep,
        str(Path(tmp_path.anchor)),
        str(tmp_path / "missing-workspace-root"),
    ):
        monkeypatch.setenv(ALLOWED_ROOTS_ENV, configured)
        with pytest.raises(WeaverError):
            path_policy.authorized_roots()


def test_non_secret_token_source_and_windows_devices_are_handled(
    monkeypatch,
) -> None:
    assert exclusion_reason("src/token.py") is None
    monkeypatch.setattr(path_policy.os, "name", "nt")
    with pytest.raises(WeaverError):
        normalize_repo_path("CON.py")


def _raised(action) -> WeaverError:
    with pytest.raises(WeaverError) as raised:
        action()
    return raised.value


@pytest.mark.parametrize(
    ("configured", "remedy"),
    [
        pytest.param(lambda tmp: path_policy.os.pathsep, "at least one directory", id="no-root"),
        pytest.param(
            lambda tmp: str(Path(tmp.anchor)), "never a file or a filesystem root", id="fs-root"
        ),
        pytest.param(
            lambda tmp: str(tmp / "missing"), "existing, readable directory", id="missing"
        ),
    ],
)
def test_a_bad_root_configuration_says_how_to_fix_the_variable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, configured, remedy: str
) -> None:
    monkeypatch.setenv(ALLOWED_ROOTS_ENV, configured(tmp_path))
    error = _raised(path_policy.authorized_roots)
    assert error.code is ErrorCode.PATH_OUTSIDE_REPOSITORY
    assert ALLOWED_ROOTS_ENV in error.remediation
    assert remedy in error.remediation


def test_a_path_outside_the_roots_names_the_operator_remedy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Refusing a repository outside the workspace used to say "use a repository-relative path".

    That cannot help: the repository itself is outside. The remedies are a path inside the
    workspace, or an operator widening it — the error code is unchanged.
    """
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    monkeypatch.setenv(ALLOWED_ROOTS_ENV, str(allowed))
    error = _raised(lambda: ensure_authorized_path(tmp_path))
    assert error.code is ErrorCode.PATH_OUTSIDE_REPOSITORY
    assert error.remediation == path_policy.OUTSIDE_ROOTS_REMEDIATION
    assert ALLOWED_ROOTS_ENV in error.remediation
    # Enough to act on without the docs: the separator, and the default root that setting the
    # variable replaces — set to only the new directory, it de-authorizes the old default.
    assert f"'{path_policy.os.pathsep}'" in error.remediation
    assert "replaces the default root" in error.remediation


def test_following_the_remediation_authorizes_both_directories(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Listing the outside directory and the old default keeps both authorized."""
    project = tmp_path / "project"
    outside = tmp_path / "outside"
    project.mkdir()
    outside.mkdir()
    monkeypatch.setenv(ALLOWED_ROOTS_ENV, path_policy.os.pathsep.join((str(project), str(outside))))
    assert ensure_authorized_path(project) == project.resolve()
    assert ensure_authorized_path(outside) == outside.resolve()


def test_a_missing_path_says_to_check_that_it_exists(tmp_path: Path) -> None:
    error = _raised(lambda: ensure_authorized_path(tmp_path / "missing"))
    assert error.remediation == path_policy.INACCESSIBLE_PATH_REMEDIATION


def test_repository_path_errors_keep_the_repository_remedy(tmp_path: Path) -> None:
    inner = tmp_path / "inner"
    inner.mkdir()
    for action in (
        lambda: normalize_repo_path("../escape.py"),
        lambda: ensure_contained(inner, tmp_path),
    ):
        assert _raised(action).remediation == path_policy.REPOSITORY_PATH_REMEDIATION


def test_every_path_remediation_is_a_single_line() -> None:
    """The CLI prints a public error as exactly two lines: message, then remediation."""
    for name in dir(path_policy):
        if name.endswith("_REMEDIATION"):
            assert "\n" not in getattr(path_policy, name)
