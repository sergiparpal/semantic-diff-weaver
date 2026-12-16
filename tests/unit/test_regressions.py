"""Regressions for defects found by review, each pinned to the behavior that was wrong."""

from __future__ import annotations

import ast
import os
import shutil
import sys
import warnings
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from semantic_diff_weaver.ast_diff import analyze as analyze_module
from semantic_diff_weaver.ast_diff import analyze_ast, limits
from semantic_diff_weaver.ast_diff.extract import extract_symbols, type_parameters
from semantic_diff_weaver.ast_diff.limits import AstBudget, AstResourceLimit
from semantic_diff_weaver.ast_diff.types import StructuralDelta
from semantic_diff_weaver.config import load_config
from semantic_diff_weaver.errors import ErrorCode, WeaverError
from semantic_diff_weaver.git_diff.parse import parse_name_status, parse_numstat
from semantic_diff_weaver.git_diff.process import run_bounded_process
from semantic_diff_weaver.models import AnalyzeRequest, BehaviorCategory, LineRange, RulesConfig
from semantic_diff_weaver.path_policy import exclusion_reason
from semantic_diff_weaver.semantic_candidates import classify_delta
from semantic_diff_weaver.source import SourceHunk, SourceRevisionPair
from semantic_diff_weaver.taxonomy import CATEGORY_PROFILES

REQUIRES_PEP695 = pytest.mark.skipif(
    sys.version_info < (3, 12), reason="PEP 695 type parameter syntax requires Python 3.12"
)


def _condition_delta(symbol: str, old: str, new: str) -> StructuralDelta:
    return StructuralDelta(
        path="src/change.py",
        symbol=symbol,
        kind="condition_change",
        old=old,
        new=new,
        old_lines=LineRange(start=1, end=1),
        new_lines=LineRange(start=1, end=1),
        hunk_id="src/change.py#hunk-001",
    )


@pytest.mark.parametrize("symbol", ["<module>", "<unparsed>", "check_access"])
def test_synthetic_symbol_names_do_not_force_a_comparison_classification(symbol: str) -> None:
    """Angle brackets in ``<module>``/``<unparsed>`` used to read as comparison operators.

    That shadowed every name-based rule, so a module-scope authorization guard was reported as
    a boundary change at impact 64 instead of an authorization change at impact 92.
    """
    result = classify_delta(
        _condition_delta(symbol, "is_admin_user(request)", "has_role(request)"), RulesConfig()
    )
    assert result[0] is BehaviorCategory.AUTHORIZATION


def test_real_comparison_operators_still_classify_as_boundary() -> None:
    result = classify_delta(_condition_delta("<module>", "count < 3", "count < 5"), RulesConfig())
    assert result[0] is BehaviorCategory.BOUNDARY


def test_scalar_language_section_is_a_configuration_error(tmp_path: Path) -> None:
    """``language: python`` used to raise AttributeError and surface as an opaque internal error."""
    (tmp_path / ".semantic-diff-weaver.yaml").write_text("language: python\n", encoding="utf-8")
    request = AnalyzeRequest(repo_path=str(tmp_path), base_ref="HEAD")
    with pytest.raises(WeaverError) as caught:
        load_config(tmp_path, request)
    assert caught.value.code is ErrorCode.CONFIGURATION_ERROR


def test_bounded_process_closes_its_pipes(tmp_path: Path) -> None:
    """Every Git child used to leak a ResourceWarning per stream until refcounting collected it."""
    executable = shutil.which("git")
    if executable is None:  # pragma: no cover - Git is a documented requirement
        pytest.skip("Git is unavailable")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        for _ in range(5):
            run_bounded_process(
                [executable, "--version"],
                cwd=tmp_path,
                env={"PATH": os.environ.get("PATH", "")},
                input_data=None,
                max_bytes=4096,
            )
    assert [item for item in caught if item.category is ResourceWarning] == []


def test_malformed_numstat_counts_are_skipped_not_raised() -> None:
    """Untrusted Git metadata must not escape as a bare ValueError past the error contract."""
    stats, total = parse_numstat(b"x\ty\tbad.py\x001\t2\tgood.py\x00")
    assert stats == {"good.py": (1, 2, False)}
    assert total == 3


def test_truncated_rename_record_is_dropped_not_indexed_past_the_end() -> None:
    files = parse_name_status(b"M\x00kept.py\x00R100\x00only_old_path")
    assert [item.path for item in files] == ["kept.py"]


def test_exclusion_reason_tolerates_an_empty_path() -> None:
    assert exclusion_reason("") is None


@REQUIRES_PEP695
@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("def f[T](x: T) -> T:\n    return x\n", "def f[T, U](x: T) -> T:\n    return x\n"),
        ("def f[T](x: T) -> T:\n    return x\n", "def f[T: int](x: T) -> T:\n    return x\n"),
        ("class C[T]:\n    v = 1\n", "class C[T, U]:\n    v = 1\n"),
    ],
)
def test_type_parameter_changes_are_reported_as_signature_changes(old: str, new: str) -> None:
    """These used to fingerprint identically and be dropped as low-risk refactors."""
    pair = SourceRevisionPair(
        path="m.py",
        old_path="m.py",
        new_path="m.py",
        old_text=old,
        new_text=new,
        hunks=(SourceHunk(id="hunk-001", old_start=1, old_count=20, new_start=1, new_count=20),),
    )
    assert [item.kind for item in analyze_ast([pair]).deltas] == ["signature_change"]


@REQUIRES_PEP695
def test_type_parameters_survive_the_class_shell_rebuild() -> None:
    symbols = {item.qualified_name: item for item in extract_symbols("class C[T]:\n    v = 1\n")}
    assert symbols["C"].signature.startswith("[T]")


def test_type_parameters_are_empty_without_the_field() -> None:
    assert type_parameters(ast.parse("x = 1").body[0]) == ""


def _deadline_files(count: int = 3) -> list[SourceRevisionPair]:
    return [
        SourceRevisionPair(
            path=f"m{index}.py",
            old_path=f"m{index}.py",
            new_path=f"m{index}.py",
            old_text="def f(x):\n    return x\n",
            new_text="def f(x):\n    return x + 1\n",
            hunks=(SourceHunk(id="hunk-001", old_start=1, old_count=5, new_start=1, new_count=5),),
        )
        for index in range(count)
    ]


def _expired_budget() -> AstBudget:
    base = AstBudget.default()
    return AstBudget(
        max_nodes_per_file=base.max_nodes_per_file,
        max_depth=base.max_depth,
        max_symbols_per_file=base.max_symbols_per_file,
        max_source_bytes_per_version=base.max_source_bytes_per_version,
        max_source_bytes_total=base.max_source_bytes_total,
        max_extracted_symbols_total=base.max_extracted_symbols_total,
        analysis_timeout_seconds=0.0,
    )


def test_a_spent_budget_halts_regardless_of_platform_clock_resolution() -> None:
    """A zero timeout must halt even when two clock reads fall inside one tick.

    ``time.monotonic()`` is only as fine as the platform clock — about 15.6ms on Windows before
    Python 3.13 — so a strict ``>`` let an already-spent budget read as live there.
    """
    files = _deadline_files()
    result = analyze_ast(files, _expired_budget())
    assert result.resource_limited_files == len(files)
    assert result.parsed_files == 0
    assert {item.kind for item in result.deltas} == {"parse_incomplete"}


def test_matching_phase_respects_the_analysis_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    """The deadline used to cover parsing only, leaving matching and comparison unbounded.

    Both phases report an incomplete file identically, so the budget is spent deterministically
    after the parse phase rather than by wall clock — otherwise this would silently re-test the
    parse-phase check it is meant to complement.
    """
    files = _deadline_files()
    remaining_parse_checks = len(files)

    def fake_deadline_reached(deadline: float) -> bool:
        nonlocal remaining_parse_checks
        if remaining_parse_checks > 0:
            remaining_parse_checks -= 1
            return False
        return True

    monkeypatch.setattr(analyze_module, "_deadline_reached", fake_deadline_reached)
    result = analyze_ast(files)
    assert remaining_parse_checks == 0
    assert result.resource_limited_files == len(files)
    assert result.parsed_files == 0
    assert {item.kind for item in result.deltas} == {"parse_incomplete"}


def test_a_file_whose_comparison_runs_out_of_time_keeps_none_of_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The symbols compared before the time ended would read as all that changed in the file."""
    (small,) = _deadline_files(1)
    text = "def f(x):\n    return x\n\n\ndef g(x):\n    return x\n"
    large = replace(small, path="a.py", old_path="a.py", new_path="a.py")
    large = replace(large, old_text=text, new_text=text.replace("return x", "return x + 1"))
    compared = 0

    def the_large_file_s_second_symbol_is_late(deadline: float | None) -> None:
        nonlocal compared
        compared += 1
        # After the small file's function and top-level code, and the large one's `f`.
        if compared == 4:
            raise AstResourceLimit("AST analysis deadline exceeded")

    monkeypatch.setattr(analyze_module, "check_deadline", the_large_file_s_second_symbol_is_late)
    result = analyze_ast([large, small])
    assert compared == 4
    assert (result.parsed_files, result.resource_limited_files, result.changed_symbols) == (1, 1, 2)
    # In the order the files came, whichever was compared first.
    assert [(item.path, item.symbol) for item in result.deltas] == [
        ("a.py", "<unparsed>"),
        ("m0.py", "f"),
    ]


def test_a_step_that_outlasts_the_time_to_read_takes_none_of_the_time_to_compare(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Nothing interrupts a step under way, as the parser's on a module at its size budgets: one
    that ran on past the whole budget left every file read before it uncompared."""
    small, large = _deadline_files(2)
    large = replace(large, new_text="def f(x):\n    return x + 100\n")
    clock = SimpleNamespace(now=0.0)
    clock.monotonic = lambda: clock.now
    extract = analyze_module.extract_symbols

    def slow_on_the_large_file(source: str, *args: object, **options: object) -> object:
        if source == large.new_text:
            clock.now += 60.0
        return extract(source, *args, **options)

    monkeypatch.setattr(limits, "time", clock)
    monkeypatch.setattr(analyze_module, "time", clock)
    monkeypatch.setattr(analyze_module, "extract_symbols", slow_on_the_large_file)
    result = analyze_ast([small, large])
    assert [(item.path, item.symbol) for item in result.deltas] == [
        ("m1.py", "<unparsed>"),
        ("m0.py", "f"),
    ]
    assert (result.parsed_files, result.resource_limited_files) == (1, 1)


@pytest.mark.parametrize(
    ("in_time", "unread", "compared"),
    [
        (0, {"a.py", "b.py"}, set()),
        (1, {"a.py", "b.py"}, {"moved"}),
        (2, {"b.py"}, {"moved", "gone"}),
        (3, set(), {"moved", "gone", "came"}),
    ],
)
def test_the_symbols_that_moved_came_or_went_respect_the_deadline(
    in_time: int, unread: set[str], compared: set[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """They are compared once every file was, in loops of their own that nothing timed."""
    moved = "def moved(value):\n    if value > 3:\n        return value\n    return 0\n"
    (wide,) = _deadline_files(1)
    hunks = (SourceHunk(id="hunk-001", old_start=1, old_count=40, new_start=1, new_count=40),)
    old_text = f"LIMIT = 1\n\n\n{moved}\n\ndef gone(a, b, c):\n    return a\n"
    new_text = f"LIMIT = 1\n\n\n{moved.replace('> 3', '>= 3')}\n\ndef came():\n    yield 1\n"
    emptied = replace(wide, path="a.py", old_path="a.py", new_path="a.py", hunks=hunks)
    emptied = replace(emptied, old_text=old_text, new_text="LIMIT = 1\n")
    filled = replace(wide, path="b.py", old_path="b.py", new_path="b.py", hunks=hunks)
    filled = replace(filled, old_text="LIMIT = 1\n", new_text=new_text)
    # Each file is checked before it is read and before it is compared.
    remaining = 2 * 2 + in_time

    def fake_deadline_reached(deadline: float) -> bool:
        nonlocal remaining
        remaining -= 1
        return remaining < 0

    monkeypatch.setattr(analyze_module, "_deadline_reached", fake_deadline_reached)
    result = analyze_ast([emptied, filled])
    assert {item.path for item in result.deltas if item.kind == "parse_incomplete"} == unread
    assert {item.symbol for item in result.deltas if item.kind != "parse_incomplete"} == compared
    assert (result.parsed_files, result.failed_files) == (2 - len(unread), len(unread))
    assert result.resource_limited_files == len(unread)
    assert len(result.warnings) == len(unread)


def test_files_whose_moved_symbols_were_not_matched_in_time_are_reported_unread(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Their symbols would otherwise read as removed from one file and added to the other."""
    late = False

    def stopped(removed: list, added: list, *, deadline: float) -> None:
        nonlocal late
        late = True
        raise AstResourceLimit("AST analysis deadline exceeded")

    monkeypatch.setattr(analyze_module, "match_cross_file_symbols", stopped)
    monkeypatch.setattr(analyze_module, "_deadline_reached", lambda deadline: late)
    (first, second, kept) = _deadline_files()
    result = analyze_ast([replace(first, new_text="\n"), replace(second, old_text="\n"), kept])
    assert [(item.path, item.symbol) for item in result.deltas] == [
        ("m2.py", "f"),
        ("m0.py", "<unparsed>"),
        ("m1.py", "<unparsed>"),
    ]
    assert (result.parsed_files, result.resource_limited_files) == (1, 2)


def test_every_category_has_a_complete_profile() -> None:
    """The registry is built from three tables; a missing entry must fail loudly at import."""
    for category in BehaviorCategory:
        profile = CATEGORY_PROFILES[category]
        assert profile.scenarios and profile.test_terms and profile.impact >= 0


def test_git_subprocess_boundary_never_uses_a_shell() -> None:
    source = Path("semantic_diff_weaver/git_diff/process.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    popen_calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "Popen"
    ]
    assert popen_calls
    for call in popen_calls:
        shell = next(item for item in call.keywords if item.arg == "shell")
        assert isinstance(shell.value, ast.Constant) and shell.value.value is False


def test_no_production_module_enables_a_shell() -> None:
    for path in Path("semantic_diff_weaver").rglob("*.py"):
        assert "shell=True" not in path.read_text(encoding="utf-8")


def test_a_stray_type_comment_does_not_make_valid_source_unparseable() -> None:
    """`type_comments=True` narrows the grammar; it must not decide parseability.

    A module-level `# type:` comment after a function body is a SyntaxError under the flag and
    valid Python without it. Treating that as a parse failure emitted a fabricated
    `parse_incomplete` finding about source Python itself accepts.
    """
    source = "def handler(value):\n    return value\n# type: int\n"
    ast.parse(source)  # the plain grammar accepts it
    with pytest.raises(SyntaxError):
        ast.parse(source, type_comments=True)

    symbols = extract_symbols(source)

    assert {item.qualified_name for item in symbols} == {"handler", "<module>"}


def test_type_comments_are_still_read_when_the_source_allows_them() -> None:
    """The fallback must not silently cost the signal it exists to preserve."""
    source = "def handler(value):\n    # type: (int) -> str\n    return str(value)\n"

    handler = next(item for item in extract_symbols(source) if item.qualified_name == "handler")

    assert "# type: (int) -> str" in handler.signature


# A regular expression written without the `r` prefix: `"\d+"` is an invalid escape sequence,
# which Python warns about while it parses the file, a SyntaxWarning from 3.12 and a
# DeprecationWarning before. The backslash is built with chr, so this file holds no such escape.
_DIGITS = "import re\n\nDIGITS = re.compile(" + '"' + chr(92) + 'd+"' + ")\n"


def _digits_pair() -> SourceRevisionPair:
    return SourceRevisionPair(
        path="digits.py",
        old_path="digits.py",
        new_path="digits.py",
        old_text=_DIGITS,
        new_text=_DIGITS.replace("d+", "d*"),
        hunks=(SourceHunk(id="hunk-001", old_start=1, old_count=20, new_start=1, new_count=20),),
    )


def test_the_analyzed_code_s_invalid_escapes_raise_no_warning() -> None:
    """The warning is about the analyzed code, and it went to the analyzer's stderr."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        analysis = analyze_ast([_digits_pair()])

    assert analysis.failed_files == 0
    assert [item for item in caught if item.filename == "<unknown>"] == []


def test_the_analyzed_code_s_invalid_escapes_parse_where_warnings_are_errors() -> None:
    """Under `-W error` the warning became a SyntaxError about a file Python runs.

    The file was reported as unparsed, a fabricated `parse_incomplete` finding, and its change
    was lost.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        analysis = analyze_ast([_digits_pair()])

    assert analysis.failed_files == 0
    assert analysis.deltas


def test_every_parse_of_a_repository_s_code_goes_through_one_helper() -> None:
    """`parse_python` keeps the analyzed code's warnings out; a bare `ast.parse` would not."""
    callers = sorted(
        path.as_posix()
        for path in Path("semantic_diff_weaver").rglob("*.py")
        if "ast.parse(" in path.read_text(encoding="utf-8")
    )
    assert callers == ["semantic_diff_weaver/ast_diff/extract.py"]


def test_the_declared_version_matches_the_packaging_metadata() -> None:
    """`__version__` drifted from pyproject.toml and plugin.yaml and reported a stale release."""
    import json
    import tomllib

    from semantic_diff_weaver import __version__

    pyproject = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    plugin = Path("plugin.yaml").read_text(encoding="utf-8")
    # The Claude Code manifest names the same release, and nothing else ties it to the package.
    claude_plugin = json.loads(Path(".claude-plugin/plugin.json").read_text(encoding="utf-8"))

    assert __version__ == pyproject["project"]["version"]
    assert f"version: {__version__}" in plugin or f'version: "{__version__}"' in plugin
    assert claude_plugin["version"] == __version__
