from __future__ import annotations

import semantic_diff_weaver.git_diff.repository as repository_module
from semantic_diff_weaver.ast_diff import analyze_ast
from semantic_diff_weaver.git_diff import GitRepository, collect_diff
from semantic_diff_weaver.git_diff.process import run_bounded_process
from semantic_diff_weaver.models import WeaverConfig
from semantic_diff_weaver.service import analyze


def test_an_analysis_lists_its_head_commit_once(repo_factory, monkeypatch) -> None:
    """Test selection, the test index, the call graph, and the README lookup each list it, and
    each Git process costs tens of milliseconds on macOS and Windows."""
    repo_path, base, head = repo_factory(
        {
            "README.md": "# Shop\n",
            "shop/__init__.py": "",
            "shop/money.py": "def total(items):\n    return sum(items)\n",
            "tests/test_money.py": (
                "from shop.money import total\n\n\ndef test_total():\n    assert total([1]) == 1\n"
            ),
        },
        {"shop/money.py": "def total(items):\n    return sum(items) + 1\n"},
    )
    commands: list[list[str]] = []

    def spy(*args, **kwargs):
        commands.append(args[0])
        return run_bounded_process(*args, **kwargs)

    monkeypatch.setattr(repository_module, "run_bounded_process", spy)
    envelope = analyze({"repo_path": str(repo_path), "base_ref": base, "head_ref": head})
    assert envelope["success"] is True
    assert [test["path"] for test in envelope["analysis"]["test_selection"]["tests"]] == [
        "tests/test_money.py"
    ]
    listings = [command for command in commands if "ls-tree" in command and "-r" in command]
    assert listings == [listings[0]] and head in listings[0]


def test_add_delete_and_no_change_paths(repo_factory) -> None:
    repo_path, base, head = repo_factory(
        {"old.py": "def old():\n    return 1\n", "README.md": "old\n"},
        {"new.py": "def new():\n    return 2\n", "README.md": "new\n"},
        remove=("old.py",),
    )
    result = collect_diff(GitRepository.open(str(repo_path)), base, head, WeaverConfig())
    assert {item.status[:1] for item in result.files} == {"A", "D"}
    assert result.excluded_counts == {"unsupported_extension": 1}


def test_secret_and_binary_files_are_excluded(repo_factory) -> None:
    repo_path, base, head = repo_factory(
        {"safe.py": "x = 1\n", ".env": "TOKEN=old\n"},
        {"safe.py": "x = 2\n", ".env": "TOKEN=supersecret\n", "binary.py": "x\x00y"},
    )
    result = collect_diff(GitRepository.open(str(repo_path)), base, head, WeaverConfig())
    assert [item.path for item in result.files] == ["safe.py"]
    assert result.excluded_counts["secret_filename"] == 1
    assert result.excluded_counts["binary"] == 1


def test_test_files_are_left_out_of_the_analyzed_scope_unless_asked_for(repo_factory) -> None:
    repo_path, base, head = repo_factory(
        {
            "src/api.py": "def allowed(x):\n    return x < 5\n",
            "tests/helpers.py": "LIMIT = 4\n",
            "conftest.py": "",
        },
        {
            "src/api.py": "def allowed(x):\n    return x <= 5\n",
            "tests/helpers.py": "LIMIT = 5\n",
            "conftest.py": "import pytest\n",
            "src/test_api.py": "def test_allowed():\n    assert True\n",
        },
    )
    repo = GitRepository.open(str(repo_path))
    result = collect_diff(repo, base, head, WeaverConfig())
    # A test root and `conftest.py` settle it by path. A test-module name does not, so that file
    # is collected and left to the service, which reads whether it defines a test.
    assert [item.path for item in result.files] == ["src/api.py", "src/test_api.py"]
    assert result.excluded_counts == {"test_file": 2}

    config = WeaverConfig()
    config.rules.analyze_test_files = True
    opted_in = collect_diff(repo, base, head, config)
    assert sorted(item.path for item in opted_in.files) == [
        "conftest.py",
        "src/api.py",
        "src/test_api.py",
        "tests/helpers.py",
    ]
    assert opted_in.excluded_counts == {}


def test_exact_file_rename_metadata_is_preserved(repo_factory) -> None:
    content = "def renamed(x):\n    return x + 1\n"
    repo_path, base, head = repo_factory(
        {"src/old.py": content}, {"src/new.py": content}, remove=("src/old.py",)
    )
    result = collect_diff(GitRepository.open(str(repo_path)), base, head, WeaverConfig())
    assert len(result.files) == 1
    assert result.files[0].status.startswith("R")
    assert result.files[0].old_path == "src/old.py"
    assert result.files[0].new_path == "src/new.py"


def test_detected_copy_is_analyzed_as_new_surface(repo_factory) -> None:
    original = "def copied():\n    return 1\n"
    repo_path, base, head = repo_factory(
        {"src/original.py": original},
        {
            "src/original.py": "def copied():\n    return 2\n",
            "src/copied.py": original,
        },
    )
    result = collect_diff(GitRepository.open(str(repo_path)), base, head, WeaverConfig())
    copied = next(item for item in result.files if item.path == "src/copied.py")
    assert copied.status.startswith("C")
    assert copied.hunks[0].new_start == 1
    deltas = analyze_ast([copied]).deltas
    assert any(item.kind == "symbol_added" and item.symbol == "copied" for item in deltas)
