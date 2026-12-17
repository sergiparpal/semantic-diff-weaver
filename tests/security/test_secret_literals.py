"""A literal that a sensitive name is given, or compared with, leaves an analysis nowhere.

Redaction took the first `=` of `password == 'x'` for an assignment's and the second for its value,
and it ended a string at a quote of either kind. So the brief showed the literal whole, or what came
after an apostrophe in it. Each form here is a commit, and the literal is looked for in all that an
analysis gives: the JSON, the Markdown, and what a model is sent.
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
# Those that no changed symbol holds whole: an added module, a line no test ran, and a README.
STATEMENTS = (
    "PASSWORD: str = SECRET",
    "CREDENTIALS = {'password': SECRET}",
    "VALID = PASSWORD == SECRET",
    "os.environ['PASSWORD'] = SECRET",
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


# Each changes the literal, or something beside it that a finding quotes the literal's place for. A
# default keeps its literal: one that changes is quoted in its obligations without the parameter's
# name, and no pattern can tell what such a literal is.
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
        "def run(password=KEPT, tries=1):\n    return password\n",
        "def run(password=KEPT, tries=2):\n    return password\n",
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
}


@pytest.mark.parametrize(("before", "after"), FORMS.values(), ids=FORMS)
def test_a_changed_literal_is_shown_nowhere(repo_factory, before: str, after: str) -> None:
    left = _leaves(
        repo_factory,
        {"app.py": before.replace("SECRET", OLD).replace("KEPT", NEW)},
        {"app.py": after.replace("SECRET", NEW).replace("KEPT", NEW)},
    )
    assert "[REDACTED]" in left
    assert not [word for word in WORDS if word in left]


def test_an_added_module_shows_no_literal(repo_factory) -> None:
    module = "\n".join(("import os", "", *STATEMENTS, "")).replace("SECRET", NEW)
    left = _leaves(repo_factory, {"app.py": "TRIES = 1\n"}, {"settings.py": module})
    assert "settings" in left
    assert not [word for word in WORDS if word in left]


@pytest.mark.parametrize("secret", [NEW, f'""{NEW[:-1]}\n"""'], ids=["whole", "opened"])
def test_a_line_no_test_ran_shows_no_literal(repo_factory, tmp_path: Path, secret: str) -> None:
    """It is quoted as it was written, and on its own, without the line that closes its string."""
    body = "".join(f"    {statement}\n" for statement in STATEMENTS[:3]).replace("SECRET", secret)
    added = f"def run(client):\n{body}    return client\n"
    report = tmp_path / "coverage.json"
    first = [n for n, line in enumerate(added.split("\n"), start=1) if line.startswith("    ")]
    files = {"app.py": {"executed_lines": [1], "missing_lines": first}}
    report.write_text(
        json.dumps({"meta": {"version": "7.15.2"}, "files": files, "totals": {}}), encoding="utf-8"
    )
    left = _leaves(
        repo_factory,
        {"app.py": "def run(client):\n    return client\n"},
        {"app.py": added},
        coverage_report=str(report),
    )
    assert "no test ran the changed line" in left and "PASSWORD: [REDACTED]" in left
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
