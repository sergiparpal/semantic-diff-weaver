"""Repository containment, path filtering, and secret redaction policy."""

from __future__ import annotations

import fnmatch
import os
import re
from collections.abc import Callable, Iterable, Sequence
from functools import lru_cache
from itertools import groupby
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Protocol

from .errors import ErrorCode, WeaverError


class WeightedPattern(Protocol):
    """A configured glob and its weight.

    Structural rather than concrete so this policy module stays independent of ``models``,
    which deliberately reimplements its own path validation to avoid the reverse dependency.
    Read-only members keep the protocol covariant, so ``list[CriticalPath]`` is accepted.
    """

    @property
    def pattern(self) -> str: ...

    @property
    def weight(self) -> int: ...


ALLOWED_ROOTS_ENV = "SEMANTIC_DIFF_WEAVER_ALLOWED_ROOTS"
CONTROL_PARTS = {".git", ".hg", ".svn", ".bzr"}
CACHE_PARTS = {
    ".cache",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".tox",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
}
SECRET_NAMES = {
    ".authinfo",
    ".authinfo.gpg",
    ".env",
    ".git-credentials",
    ".netrc",
    ".npmrc",
    ".pypirc",
    "accesstokens.json",
    "application_default_credentials.json",
    "azureprofile.json",
    "credentials",
    "credentials.json",
    "git-credentials",
    "id_dsa",
    "id_ecdsa",
    "id_ed25519",
    "id_rsa",
    "secrets.yml",
    "secrets.yaml",
    "service-account.json",
    "service_account.json",
}
SECRET_SUFFIXES = {
    ".cer",
    ".crt",
    ".der",
    ".jks",
    ".key",
    ".keystore",
    ".p12",
    ".p7b",
    ".p7c",
    ".pem",
    ".pfx",
}
SECRET_DIRECTORY_PARTS = {".aws", ".azure", ".gnupg", ".ssh"}
WINDOWS_RESERVED = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}
# What is written for a secret.
_MARK = "[REDACTED]"
# Where some characters of a text start and where they end.
Span = tuple[int, int]
# The analyzed repository writes the text these patterns search, so each has to take time linear in
# its length: none may read the same characters again from every point where a match could start.
# Four did, and one string of 6 KB, `pass_` repeated, held an analysis for minutes inside `re`,
# where no deadline can stop it. A possessive quantifier would be shorter, but before Python 3.11.5
# one over a group, as the label's below, matches what it should not.
#
# The words that make a label a secret's, each whole between the label's `_` and `-`. Each starts
# with a plain letter, which no quantifier follows, so a capital can tell which words it starts.
SENSITIVE_WORDS = (
    "api[_-]?key",
    "access[_-]?token",
    "auth(?:entication|orization)?[_-]?token",
    "authorization",
    "client[_-]?secret",
    "credential(?:s)?",
    "pass(?:word|wd)?",
    "private[_-]?key",
    "secret",
    "token",
)
SENSITIVE_WORD = f"(?:{'|'.join(SENSITIVE_WORDS)})"
# A quote of either kind and what a string holds after it in its line, past escaped quotes and those
# of the other kind.
SINGLE = r"'[^'\\\r\n]*(?:\\.[^'\\\r\n]*)*"
DOUBLE = r"\"[^\"\\\r\n]*(?:\\.[^\"\\\r\n]*)*"
# A string as far as its own closing quote: within its line, unless it is triple-quoted.
STRING = rf"""[rubf]*(?:
            '{{3}}[\s\S]*?(?<!\\)(?:\\\\)*'{{3}}
            | \"{{3}}[\s\S]*?(?<!\\)(?:\\\\)*\"{{3}}
            | (?!'{{3}}){SINGLE}'
            | (?!\"{{3}}){DOUBLE}\"
        )"""
# The same, or where nothing closes it and a word starts it, as far as its line: a line can be quoted
# on its own, without the one that closes its string.
OPENED = rf"""(?:{STRING} | [rubf]*[\"']+[\w\\][^\r\n]*)"""
# One as far as its first letter or digit.
WORD_IN_STRING = r"""[rubf]*(?:
            '(?:'')?[^'\\\w]*(?:\\.[^'\\\w]*)*\w
            | \"(?:\"\")?[^\"\\\w]*(?:\\.[^\"\\\w]*)*\w
        )"""
# A type, with the brackets of the types within it. Here and in a value, a group is repeated a bounded
# number of times: each time takes memory, and a text can hold a million brackets.
ANNOTATION = r"[\w.]*(?:\[[^\[\]\r\n]*(?:\[[^\[\]\r\n]*\][^\[\]\r\n]*){0,9}\])?"
# A label is kept as it is, so a match starts at its last sensitive word, and nothing before that is
# read. From an earlier one the label is followed only as far as the next.
LABEL = rf"""(?<![A-Za-z0-9])
            {SENSITIVE_WORD}
            (?:[_-](?!{SENSITIVE_WORD}(?![A-Za-z0-9]))[A-Za-z0-9]+)*"""
# A label in camel case is one whose last word is sensitive, as in `dbPassword` or `refreshToken`. A
# word starts at a capital after a small letter or a digit, or at the last capital of a run that a
# small letter follows, as `Password` does in `DBPassword`. Where another word follows the sensitive
# one, the name says something of a secret and holds none, as `tokenUrl`, `authorizationMethods`,
# and `StemmerTokenFilterLanguage` do.
#
# A match starts with the capital it takes, and what that capital is tells which words can follow
# it. `re` looks quickly for where a pattern's first character is, and tries one that starts by
# looking back at every position of the text, which made this the costliest of the labels.
_AFTER_CAPITAL = "|".join(
    rf"(?<={first.upper()})(?:{'|'.join(word[1:] for word in words)})"
    for first, words in groupby(SENSITIVE_WORDS, key=lambda word: word[0])
)
_CAPITALS = "".join(sorted({word[0].upper() for word in SENSITIVE_WORDS}))
CAMEL_LABEL = rf"""(?-i:[{_CAPITALS}](?:(?<=[a-z0-9].)|(?<=[A-Z].)(?=[a-z])))
            (?:{_AFTER_CAPITAL})
            (?![A-Za-z0-9])"""
# One such word, wherever it is.
CAMEL_CASE_WORD = re.compile(rf"(?ix){CAMEL_LABEL}")
# The end of one that can tell a secret: `token_type` names a kind of token and tells none.
NO_KIND = r"(?<![_-]type)(?<!type_hint)"


def _labeled(label: str) -> re.Pattern[str]:
    """A label as far as where its value starts: after a `:` or a `=` that is no part of an
    operator, whatever the value is, and after `==`, `!=` or `:=`, or the bracket of a label that is
    a key, `config['password'] =`, where the value is a string with a letter or a digit in it. So
    `token == 0`, `token == expected`, `token == ')'` and `token_type == 'bearer'` stay as they
    are."""
    return re.compile(
        rf"""(?ix)
        {label}
        (?:
            (?P<assigned>[\"']?\s*[:=](?!=+(?:\s|\Z))\s*)(?=[^\s,}}\]])
            | {NO_KIND}
            (?:[\"'][\])]\s*=(?!=) | (?:[\"'][\])])?\s*[!:=]=+)
            \s*(?={WORD_IN_STRING})
        )
        """
    )


SENSITIVE_LABEL = _labeled(LABEL)
# Those in camel case are found apart, so the others are read as they were before these were known:
# a value read for one of these, which can hold a label of the other kind, leaves that label's own
# value to be read as well.
CAMEL_CASE_LABEL = _labeled(CAMEL_LABEL)
SENSITIVE_LABELS = (SENSITIVE_LABEL, CAMEL_CASE_LABEL)
# An annotation, or another target, as far as the value after it: `str | None = `.
ANNOTATED = rf"""(?:(?<=\w:)|(?<=\w:[ ])|(?<=\w[ ]=[ ]))
            {ANNOTATION}(?:[ ]*\|[ ]*{ANNOTATION}){{0,9}}[ ]*=[ ]*"""
# A string that nothing closes, as far as its line, whatever follows its quotes: `password = ' purple
# tiger` on a line of its own, or cut short. A label takes the first sign of `password==' purple`, so
# the other can come before it. Its quote can close the string that holds the label instead, as in
# `'token=' in url`, and then nothing after it is the label's: `_left_open_to` tells the two apart.
LEFT_OPEN = rf"""(?:=* | {ANNOTATED})[rubf]*(?=[\"'])(?!{STRING})(?P<open>[\"'][^\r\n]*)"""
# What a label's value is, each alternative read where those before it are not found:
# - the string that follows an annotation, or another target, with it: `str | None = 'a b'`;
# - a string;
# - anything else as far as a blank, a comma or a closing bracket, the strings that open in it whole,
#   such as that of `Secret('a b')`. An apostrophe, as in `don't`, opens none.
# The same search finds a string left open: few values hold one, and a search apart would be one more
# for each of them all.
OPENERS = r"=(\[{:"
SENSITIVE_VALUE = re.compile(
    rf"""(?ix)
    (?: (?={LEFT_OPEN}) | )
    (?:
        {ANNOTATED}{OPENED}
        | {OPENED}
        | [^\s,}}\]{OPENERS}]*(?:[{OPENERS}]+(?:{STRING})?[^\s,}}\]{OPENERS}]*){{0,99}}
    )
    """
)
# The string alone, for a label within a value that was read already.
LEFT_OPEN_VALUE = re.compile(rf"(?ix){LEFT_OPEN}")
# The same as it was read through 0.35.2, when a string ended at the next quote of any kind. The value
# of an assigned label is read so as well, and what either reading takes is redacted: a quote may have
# no pair, or close a string, as in `'token=' + salt + '…'`, and what was hidden there stays hidden.
PLAIN_VALUE = re.compile(r"""(?i)[rubf]*["'][^"'\r\n]+["']|[^\s,}\]]+""")
# The strings of a line, each as far as its own closing quote or the line's end. A quote right after
# a word opens none, as that of `don't` does not, but after a prefix: `b'…'`.
QUOTED = re.compile(
    rf"""(?ix)(?<!\w)[rubft]{{0,2}}(?:{SINGLE}(?P<single>')? | {DOUBLE}(?P<double>\")?)"""
)
# The calls that look a value up by its name, or set it under one, and each told at its bracket.
LOOKUPS = ("get", "getattr", "getenv", "get_env", "pop", "set", "setattr", "setdefault", "setenv")
LOOKUP_BRACKET = "|".join(rf"(?<=(?<![A-Za-z0-9]){name}\()" for name in LOOKUPS)
# What comes before an argument of a call, its strings and brackets whole. A text fits it in one way
# only, since a search that fails tries every way there is: a triple-quoted string could end at any of
# the quotes after it, so it is read as three.
IN_LINE = rf"""(?:{SINGLE}' | {DOUBLE}\")"""
ARGUMENTS = rf"""[^()\[\]{{}}\"'\\]*
            (?:
                (?:{IN_LINE} | \([^()]*\) | \[[^\[\]]*\] | \{{[^{{}}]*\}})
                [^()\[\]{{}}\"'\\]*
            ){{0,9}}"""


def _looked_up(label: str) -> re.Pattern[str]:
    """The value that a call falls back on, or sets, for a sensitive name, a string with a letter or
    a digit in it:
    - in a lookup, the argument after the name, or what `or` gives after the call:
      `getenv('PASSWORD', 'x')`, `getenv('PASSWORD') or 'x'`;
    - in any call, the `default` or the `fallback` after the name: `env('SECRET_KEY', default='x')`.
    Elsewhere a comma between two strings tells nothing, as in `['password', 'username']` or
    `replace('token', 'x')`, and neither does an `or` before what is looked for, `or 'token' in
    names`. Only the call's bracket is matched, so a lookup within the arguments of another is found
    as well."""
    name = rf"""[\"'][^\"'\\\r\n]*?{label}{NO_KIND}[\"']"""
    return re.compile(
        rf"""(?ix)
        \(
        (?=
            (?:
                (?:{LOOKUP_BRACKET}){ARGUMENTS}{name}\s*
                (?:
                    ,
                    | (?:,[^()\"']*(?:''|\"\")?)?\)\s*or
                    (?!\s*[rubf]*{IN_LINE}\s+(?:not\s+)?in\b)
                )
                | {ARGUMENTS}(?<!=){name}\s*,(?:{ARGUMENTS},)?\s*(?:default|fallback)\s*=
            )
            \s*(?P<value>(?={WORD_IN_STRING})(?:{STRING} | [rubf]*[\"'][^\r\n]*))
        )
        """
    )


SENSITIVE_LOOKUP = _looked_up(LABEL)
# Apart too: one call can look up names of both kinds, and of all its arguments the search takes the
# last name it can.
CAMEL_CASE_LOOKUP = _looked_up(CAMEL_LABEL)
SENSITIVE_LOOKUPS = (SENSITIVE_LOOKUP, CAMEL_CASE_LOOKUP)
# The scheme is kept as well: it is read once, from the start of its run of characters, where a
# letter has to start a word.
CREDENTIAL_URI = re.compile(
    r"(?i)(?P<label>(?<![a-z0-9+.-])(?=[a-z0-9+.-]*?\b[a-z])[a-z0-9+.-]+://[^\s/@:]+:)"
    r"[^\s/@]+(?=@)"
)
# The blanks after the separator are taken whole, so those after the scheme cannot share them out.
AUTHORIZATION_VALUE = re.compile(
    r"(?i)(?P<label>\b(?:authorization|proxy-authorization)\b\s*[:=](?!=+(?:\s|\Z))\s*(?!\s)"
    r"[\"']?(?:basic|bearer)?\s*)[A-Za-z0-9+/_.=-]+"
)
BEARER_VALUE = re.compile(r"(?i)(?P<label>\bbearer\s+)[A-Za-z0-9._~+/=-]+")
PRIVATE_KEY = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----(?:.*?-----END [A-Z ]*PRIVATE KEY-----|.*\Z)", re.S
)
REDACTIONS = (
    re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9_-]{20,})\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\b(?:xox[baprs]-[A-Za-z0-9-]{20,}|AIza[0-9A-Za-z_-]{30,})\b"),
)
# A run that opens as a token and is none is matched too, as `other`, and kept: the search then
# resumes past it. Where the run's first `eyJ` starts no token, a later one, with less of the run
# after it, starts none either.
JSON_WEB_TOKEN = re.compile(
    r"\b(?:eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"
    r"|(?P<other>eyJ[A-Za-z0-9_-]*))"
)


REPOSITORY_PATH_REMEDIATION = (
    "Use a repository-relative path that remains inside the resolved Git repository."
)
# An authorization failure is not fixed by a better repository-relative path, which is all the
# remediation used to say: the remedy is a path inside the workspace, or a change to which roots
# are authorized — and only an operator can make that change. Same error code either way.
# Says what an operator needs to act without reading the docs: the separator, and that setting
# the variable replaces the default root. "Add its directory" alone led straight into that trap —
# set to only the new directory, the variable de-authorizes the project it used to default to.
OUTSIDE_ROOTS_REMEDIATION = (
    "Choose a path inside an authorized workspace root, or have the operator list its directory "
    f"in {ALLOWED_ROOTS_ENV}, entries separated by '{os.pathsep}'. If the variable is unset, "
    "setting it replaces the default root, the working directory, so list that directory too."
)
INACCESSIBLE_PATH_REMEDIATION = "Check that the path exists and that the analysis can read it."
ROOT_INACCESSIBLE_REMEDIATION = (
    f"Every {ALLOWED_ROOTS_ENV} entry, or the working directory when it is unset, must be an "
    "existing, readable directory."
)
ROOT_UNBOUNDED_REMEDIATION = (
    f"Name only project directories in {ALLOWED_ROOTS_ENV} — never a file or a filesystem root — "
    "or, when it is unset, start the analysis from inside the project."
)
NO_ROOT_REMEDIATION = (
    f"Set {ALLOWED_ROOTS_ENV} to at least one directory, or unset it to authorize the working "
    "directory."
)


def path_error(message: str, remediation: str = REPOSITORY_PATH_REMEDIATION) -> WeaverError:
    return WeaverError(ErrorCode.PATH_OUTSIDE_REPOSITORY, message, remediation)


def normalize_repo_path(value: str) -> str:
    """Validate an untrusted repository-relative path and normalize it to POSIX form."""
    if not value or "\x00" in value:
        raise path_error("Git returned an empty or invalid repository path.")
    normalized = value.replace("\\", "/")
    posix = PurePosixPath(normalized)
    windows = PureWindowsPath(value)
    if posix.is_absolute() or windows.is_absolute() or windows.drive:
        raise path_error("An absolute or drive-relative repository path was rejected.")
    if ".." in posix.parts or any(part in {"", "."} for part in posix.parts):
        raise path_error("A repository path containing traversal was rejected.")
    if any(part.casefold() in CONTROL_PARTS for part in posix.parts):
        raise path_error("A version-control metadata path was rejected.")
    if os.name == "nt" and any(
        part.rstrip(". ").split(".", 1)[0].upper() in WINDOWS_RESERVED for part in posix.parts
    ):
        raise path_error("A reserved Windows device path was rejected.")
    return posix.as_posix()


def ensure_contained(root: Path, candidate: Path) -> Path:
    """Resolve a path and require it to remain within root (case-aware by platform)."""
    resolved_root = root.resolve(strict=True)
    resolved_candidate = candidate.resolve(strict=True)
    try:
        resolved_candidate.relative_to(resolved_root)
    except ValueError as exc:
        raise path_error("The resolved path is outside the Git repository.") from exc
    return resolved_candidate


def authorized_roots() -> tuple[Path, ...]:
    """Return host-approved local roots, defaulting securely to the process workspace."""
    configured = os.environ.get(ALLOWED_ROOTS_ENV)
    values = configured.split(os.pathsep) if configured is not None else [str(Path.cwd())]
    roots: list[Path] = []
    for value in values:
        if not value:
            continue
        try:
            root = Path(value).resolve(strict=True)
        except OSError as exc:
            raise path_error(
                "An authorized workspace root is inaccessible.", ROOT_INACCESSIBLE_REMEDIATION
            ) from exc
        if not root.is_dir() or root == Path(root.anchor):
            raise path_error(
                "An authorized workspace root must be a bounded directory.",
                ROOT_UNBOUNDED_REMEDIATION,
            )
        roots.append(root)
    if not roots:
        raise path_error("No authorized workspace root is configured.", NO_ROOT_REMEDIATION)
    return tuple(dict.fromkeys(roots))


def ensure_authorized_path(candidate: Path) -> Path:
    """Resolve a caller-selected path and require host workspace authorization."""
    try:
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise path_error(
            "The requested local path is inaccessible.", INACCESSIBLE_PATH_REMEDIATION
        ) from exc
    for root in authorized_roots():
        try:
            resolved.relative_to(root)
            return resolved
        except ValueError:
            continue
    raise path_error(
        "The requested local path is outside the authorized workspace roots.",
        OUTSIDE_ROOTS_REMEDIATION,
    )


def exclusion_reason(path: str) -> str | None:
    """Return a mandatory exclusion class without echoing a sensitive filename."""
    parts = [part.casefold() for part in PurePosixPath(path).parts]
    if not parts:
        return None
    name = parts[-1]
    suffix = PurePosixPath(name).suffix.casefold()
    if any(part in CONTROL_PARTS for part in parts):
        return "control_directory"
    if any(part in CACHE_PARTS for part in parts):
        return "cache_or_environment"
    if any(part in SECRET_DIRECTORY_PARTS for part in parts):
        return "secret_filename"
    if name == "config.json" and ".docker" in parts:
        return "secret_filename"
    if name == "config" and ".kube" in parts:
        return "secret_filename"
    if name == ".env" or name.startswith(".env."):
        return "secret_filename"
    if name in SECRET_NAMES or suffix in SECRET_SUFFIXES:
        return "secret_filename"
    if any(token in name for token in ("credential", "password", "private_key")):
        return "secret_filename"
    if any(token in name for token in ("secret", "token")) and suffix in {
        ".cfg",
        ".ini",
        ".json",
        ".toml",
        ".yaml",
        ".yml",
    }:
        return "secret_filename"
    return None


@lru_cache(maxsize=16384)
def glob_matches(path: str, pattern: str) -> bool:
    """Match a repository path using segment-aware ``*`` and recursive ``**`` globs.

    Pure and bounded, so the result is memoized: candidate mapping, include/exclude filtering,
    and critical-path weighting all re-ask the same (path, pattern) questions many times.
    """
    normalized_path = path.replace("\\", "/")
    normalized_pattern = pattern.replace("\\", "/")
    while normalized_pattern.startswith("./"):
        normalized_pattern = normalized_pattern[2:]
    if not normalized_path or not normalized_pattern:
        return False
    path_parts = tuple(normalized_path.split("/"))
    pattern_parts = tuple(normalized_pattern.split("/"))
    if "" in path_parts or "" in pattern_parts:
        return False

    pending = [(0, 0)]
    visited: set[tuple[int, int]] = set()
    while pending:
        path_index, pattern_index = pending.pop()
        if (path_index, pattern_index) in visited:
            continue
        visited.add((path_index, pattern_index))
        if pattern_index == len(pattern_parts):
            if path_index == len(path_parts):
                return True
            continue
        segment = pattern_parts[pattern_index]
        if segment == "**":
            pending.append((path_index, pattern_index + 1))
            if path_index < len(path_parts):
                pending.append((path_index + 1, pattern_index))
            continue
        if path_index < len(path_parts) and fnmatch.fnmatchcase(path_parts[path_index], segment):
            pending.append((path_index + 1, pattern_index + 1))

    return False


def is_included(path: str, includes: list[str], excludes: list[str]) -> bool:
    return any(glob_matches(path, item) for item in includes) and not any(
        glob_matches(path, item) for item in excludes
    )


def in_test_root(path: str, roots: Iterable[str]) -> bool:
    """Whether a path lies under a configured test root, whatever kind of file it is."""
    pure = PurePosixPath(path)
    return any(pure == PurePosixPath(root) or PurePosixPath(root) in pure.parents for root in roots)


def is_test_support_path(path: str, roots: Iterable[str]) -> bool:
    """Whether a Python file is test code by its path alone, whatever it defines.

    Everything under a configured test root — tests, helpers, and fixtures alike — and pytest's
    `conftest.py`, a name that nothing but test code uses.
    """
    return path.endswith(".py") and (
        in_test_root(path, roots) or PurePosixPath(path).name == "conftest.py"
    )


def has_test_module_name(path: str) -> bool:
    """Whether a Python file is named the way pytest collects test modules.

    The name alone does not make a file test code — this repository's own `test_mapper.py` is
    production code — so a file named like this counts as a test only once it defines one.
    """
    name = PurePosixPath(path).name
    return path.endswith(".py") and (name.startswith("test_") or name.endswith("_test.py"))


def critical_weight(
    path: str, critical_paths: Sequence[WeightedPattern], *, default: int = 0
) -> int:
    """Return the highest configured critical-path weight matching a repository path."""
    return max(
        (item.weight for item in critical_paths if glob_matches(path, item.pattern)),
        default=default,
    )


def first_exclusion(paths: Iterable[str | None]) -> str | None:
    """Return the first mandatory exclusion reason among candidate paths."""
    for path in paths:
        if path and (reason := exclusion_reason(path)):
            return reason
    return None


def _left_open_to(lines: str, label_at: int, value: re.Match[str]) -> int | None:
    """Where a value that its line leaves open ends, by the string that holds its label, if any:
    - none, where the value's quote closes that string, as the second one of `'token=' in url`
      does, and nothing after it is the label's;
    - that string's closing quote, where it is of the other kind and closes later, as in
      `"if password == ' a b" + c`;
    - the line's end otherwise.

    `lines` is the text with every line ended by a newline. The label's is read from its start, and
    only for a value that it leaves open. A line leaves few: a value's quote follows no backslash,
    so it closes any string of its kind that opens before it in the line, and only a triple quote
    can be left open besides.
    """
    quote_at, line_end = value.span("open")
    for string in QUOTED.finditer(lines, lines.rfind("\n", 0, label_at) + 1, line_end):
        if string.end() > label_at:
            if string.start() >= label_at or string.end() <= quote_at:
                return line_end
            if not (string["single"] or string["double"]):
                return line_end
            return None if string.end() == quote_at + 1 else string.end() - 1
    return line_end


def _labeled_secrets(text: str) -> list[Span]:
    """Where every private key is, the fallback of every lookup by a sensitive name, and the value
    of every sensitive label, one within a value included.

    A value can end in a label, as `{'password':` does, which is all that comes before a blank in
    the value of `CREDENTIALS = {'password': 'x'}`. The label's own value follows it, so the search
    goes on from where a value starts, not from where it ends. No reading of a value starts within
    what it has read, so each takes time linear in the text.

    All are found before any is redacted: the value of `private_key` would take a key's first line,
    and leave the others without what tells them to be a key's. Labels in camel case, and lookups
    by such names, are searched for apart, and add what they find to what the others do. They come
    second, and are searched for only in a text that has a name of that kind, which most do not.
    """
    found = [key.span() for key in PRIVATE_KEY.finditer(text)]
    kinds = 2 if CAMEL_CASE_WORD.search(text) else 1
    for lookups in SENSITIVE_LOOKUPS[:kinds]:
        found += [lookup.span("value") for lookup in lookups.finditer(text)]
    lines = text.replace("\r", "\n")
    for labels in SENSITIVE_LABELS[:kinds]:
        value_to = plain_to = 0
        for label in labels.finditer(text):
            start = label.end()
            if start >= value_to and (value := SENSITIVE_VALUE.match(text, start)):
                value_to = value.end()
                found.append(value.span())
            else:
                value = LEFT_OPEN_VALUE.match(text, start)
            if value and value["open"] and (end := _left_open_to(lines, label.start(), value)):
                found.append((start, end))
            if (
                label["assigned"]
                and label.start() >= plain_to
                and (value := PLAIN_VALUE.match(text, start))
            ):
                plain_to = value.end()
                found.append(value.span())
    return found


def _matches(pattern: re.Pattern[str], text: str) -> Iterable[re.Match[str]]:
    """Each match of the pattern. Most texts have none, and a search says so at less cost."""
    return pattern.finditer(text) if pattern.search(text) else ()


def _after_label(pattern: re.Pattern[str]) -> Callable[[str], list[Span]]:
    return lambda text: [(it.end("label"), it.end()) for it in _matches(pattern, text)]


def _whole(pattern: re.Pattern[str]) -> Callable[[str], list[Span]]:
    return lambda text: [it.span() for it in _matches(pattern, text)]


def _web_tokens(text: str) -> list[Span]:
    return [it.span() for it in _matches(JSON_WEB_TOKEN, text) if not it["other"]]


# What finds the secrets of a text, in order: each reads the text as those before it leave it.
_READINGS: tuple[Callable[[str], list[Span]], ...] = (
    *map(_after_label, (CREDENTIAL_URI, AUTHORIZATION_VALUE, BEARER_VALUE)),
    _labeled_secrets,
    *map(_whole, REDACTIONS),
    _web_tokens,
)


def _united(spans: Iterable[Span]) -> list[Span]:
    """The spans in order, those that overlap as one."""
    united: list[Span] = []
    for span in sorted(spans):
        if united and span[0] < united[-1][1]:
            united[-1] = united[-1][0], max(united[-1][1], span[1])
        else:
            united.append(span)
    return united


def redact_spans(text: str, secrets: Iterable[Span]) -> str:
    """The text with a mark in place of each of these secrets, and one for those that overlap."""
    parts: list[str] = []
    redacted_to = 0
    for start, end in _united(secrets):
        parts += (text[redacted_to:start], _MARK)
        redacted_to = end
    return "".join((*parts, text[redacted_to:]))


@lru_cache(maxsize=1024)
def secret_spans(text: str) -> tuple[Span, ...]:
    """Where each secret is that `redact_text` redacts.

    All but the first reading can be of a text with marks in it. So each character that is read is
    followed back to what it stands for: one of the text's own or, in a mark, a whole secret. The
    cache is bounded as that of `redact_text` is, and for the same reasons.
    """
    secrets: list[Span] = []
    stands_for: list[Span] = []
    for reading in _READINGS:
        if not (found := _united(reading(text))):
            continue
        read, stands_for = stands_for or [(at, at + 1) for at in range(len(text))], []
        read_to = 0
        for start, end in found:
            secrets.append((read[start][0], read[end - 1][1]))
            stands_for += read[read_to:start] + secrets[-1:] * len(_MARK)
            read_to = end
        stands_for += read[read_to:]
        text = redact_spans(text, found)
    return tuple(secrets)


@lru_cache(maxsize=1024)
def redact_text(text: str, *, max_chars: int = 2000) -> str:
    """Bound and redact obvious credentials before evidence leaves preprocessing.

    The text is cut only once it is redacted: cut first, a secret could lose the end its pattern
    looks for and leave its start.

    Memoized rather than simplified: every pattern here is load-bearing even for short
    identifier-shaped text (a name like ``ghp_…`` or a JWT-shaped attribute chain still
    redacts), so the eight passes cannot be skipped by inspecting the input. Extraction
    redacts each AST feature of both the old and new version of a file, which are nearly
    identical, so the repeat rate is high and the cache is where the saving comes from.
    Repeats are temporally local, so a small cache reaches the same ~90% hit rate as a
    large one while retaining far less untrusted source text in memory.

    Note that the cache *key* is the pre-redaction text, so up to ``maxsize`` unredacted
    fragments stay resident for the life of the process. That is the reason the bound is small
    rather than generous, and the reason it must stay bounded.
    """
    for reading in _READINGS:
        if secrets := reading(text):
            text = redact_spans(text, secrets)
    return text[:max_chars]
