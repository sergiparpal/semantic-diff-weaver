"""Where a repository keeps its packages is read from its paths and its tests' imports, both
untrusted: they are compared with each other, and never opened, imported, or run."""

from __future__ import annotations

import builtins
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

import semantic_diff_weaver.source_layout as source_layout
from semantic_diff_weaver.service import analyze
from semantic_diff_weaver.source_layout import SourceLayout

Factory = Callable[..., tuple[Path, str, str]]

TEST = "from ledger.gate import check\n\n\ndef test_check():\n    assert check(1)\n"


def _request(repo: Path, base: str, head: str) -> dict[str, Any]:
    return {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}


@pytest.mark.parametrize(
    "name",
    [
        "",
        ".",
        "..",
        "...ledger.gate",
        "ledger..gate",
        "/etc/passwd",
        "../../etc/passwd",
        "scripts/ledger/gate",
        "ledger.gate\x00.check",
        "ledger\ngate",
        "{home}.ledger",
        "a" * 1_000_000,
        ".".join("a" * 200_000),
    ],
)
def test_a_name_that_is_no_module_s_finds_nothing_and_opens_nothing(
    name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`importlib.import_module` takes any string, so a test file can import any."""

    def refuse(*arguments: object, **options: object) -> None:
        raise AssertionError(f"read the file system: {arguments!r:.80}")

    files = ["scripts/ledger/gate.py", "scripts/a.py", "tests/test_gate.py"]
    with monkeypatch.context() as patched:
        patched.setattr(builtins, "open", refuse)
        for function in ("open", "stat", "lstat", "scandir", "listdir"):
            patched.setattr(os, function, refuse)
        layout = SourceLayout.of(files, {"tests/test_gate.py": {name}}, lambda path: True)
        full = layout.full_names("tests/test_gate.py", {name})
    # `a.a.a...` starts with the module `scripts/a.py` is from `scripts`.
    assert layout.found == ({("scripts", "a")} if name.startswith("a.a") else frozenset())
    assert set(full) == ({name} if layout.found else set())


def test_a_package_found_below_a_directory_is_parsed_and_never_run(
    repo_factory: Factory, tmp_path: Path
) -> None:
    marker = tmp_path / "ran"
    module = f"open({str(marker)!r}, 'w').close()\n\n\ndef check(value):\n    return value > {{}}\n"
    unchanged = {"scripts/ledger/__init__.py": f"open({str(marker)!r}, 'w').close()\n"}
    repo, base, head = repo_factory(
        {**unchanged, "scripts/ledger/gate.py": module.format(0), "tests/test_gate.py": TEST},
        {**unchanged, "scripts/ledger/gate.py": module.format(1)},
    )
    result = analyze(_request(repo, base, head))
    [reasons] = {
        tuple(test["match_reasons"])
        for obligation in result["test_obligations"]
        for test in obligation["candidate_existing_tests"]
    }
    assert "changed symbol reached through calls" in reasons
    assert not marker.exists()
    assert "ledger" not in sys.modules


def test_a_repository_past_the_bound_is_analyzed_without_the_directories(
    repo_factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Paths repeating one name at every depth fill the search, which says it stopped."""
    monkeypatch.setattr(source_layout, "MAX_PLACES", 4)
    gate = "def check(value):\n    return value > {}\n"
    repeated = {f"scripts/{'ledger/' * depth}x{depth}.py": "" for depth in range(1, 6)}
    repo, base, head = repo_factory(
        {**repeated, "scripts/ledger/gate.py": gate.format(0), "tests/test_gate.py": TEST},
        {**repeated, "scripts/ledger/gate.py": gate.format(1)},
    )
    result = analyze(_request(repo, base, head))
    assert result["behavior_changes"]
    assert result["warnings"] == [
        "Finding the directories that tests import from exceeded its bound; mapping is incomplete."
    ]
