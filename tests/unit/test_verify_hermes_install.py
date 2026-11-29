"""Offline checks of `scripts/verify_hermes_install.py`'s judgments.

CI's `hermes-current` job runs the script against a real Hermes, which only ever proves that the
current plugin installs. These prove the other half without Hermes: each result the script exists
to refuse is refused, with a message that names it.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from scripts.verify_hermes_install import (
    VerificationError,
    dependency_python,
    enable_conflict,
    enable_problem,
    load_problems,
    print_output,
    unacceptable_findings,
)

HOSTILE_FIXTURE = "tests/security/test_hidden_changes.py"


def _finding(severity: str, file: str) -> SimpleNamespace:
    return SimpleNamespace(
        pattern_id="echo_pipe_exec", severity=severity, category="obfuscation", file=file, line=112
    )


def test_a_caution_verdict_whose_high_findings_lie_in_the_tests_is_accepted() -> None:
    findings = [_finding("high", HOSTILE_FIXTURE), _finding("medium", "README.md")]

    assert unacceptable_findings("caution", findings) == []


@pytest.mark.parametrize("severity", ["high", "critical"])
def test_a_high_or_critical_finding_outside_the_tests_is_refused(severity: str) -> None:
    problems = unacceptable_findings("caution", [_finding(severity, "semantic_diff_weaver/x.py")])

    assert problems == [
        f"a {severity} obfuscation finding outside tests/: semantic_diff_weaver/x.py:112 "
        "(echo_pipe_exec)"
    ]


def test_a_directory_named_like_the_test_tree_is_not_the_test_tree() -> None:
    assert unacceptable_findings("caution", [_finding("high", "tests_data/fixture.py")])


def test_a_dangerous_verdict_is_refused_whatever_its_findings() -> None:
    assert unacceptable_findings("dangerous", [_finding("high", HOSTILE_FIXTURE)]) == [
        "the verdict is dangerous, which no Hermes install can accept"
    ]


# Rows shaped like those `hermes plugins list --json` printed on Hermes v0.23.0 on 2026-11-08,
# after an install that exited 0 although downloading a dependency failed: a bundled plugin, and
# this one, installed but not enabled.
BUNDLED_ROW: dict[str, Any] = {
    "name": "chronos",
    "status": "not enabled",
    "version": "1.0.0",
    "description": "Chronos",
    "source": "bundled",
    "removed": None,
}
PLUGIN_ROW: dict[str, Any] = {
    "name": "semantic-diff-weaver",
    "status": "not enabled",
    "version": "0.19.0",
    "description": "Analyze Git diffs and produce evidence-backed, risk-ranked test obligations.",
    "source": "git",
    "removed": None,
}


def _listing(*rows: dict[str, Any]) -> str:
    return json.dumps(list(rows), indent=2)


def test_a_plugin_the_listing_shows_enabled_passes() -> None:
    assert enable_problem(_listing(BUNDLED_ROW, {**PLUGIN_ROW, "status": "enabled"})) is None


@pytest.mark.parametrize("status", ["not enabled", "disabled"])
def test_a_plugin_the_install_left_unenabled_is_named(status: str) -> None:
    problem = enable_problem(_listing(BUNDLED_ROW, {**PLUGIN_ROW, "status": status}))

    assert problem == f"Hermes lists the plugin as {status!r} although the install passed --enable"


@pytest.mark.parametrize(
    ("listing", "named"),
    [
        pytest.param(
            "Warning: the catalog host did not answer\n[]",
            "not JSON: it starts 'Warning: the catalog host did not answer\\n[]'",
            id="not-json",
        ),
        pytest.param(_listing(BUNDLED_ROW), "has 0 rows", id="not-listed"),
        pytest.param(_listing(PLUGIN_ROW, PLUGIN_ROW), "has 2 rows", id="listed-twice"),
        pytest.param(json.dumps({**PLUGIN_ROW, "status": "enabled"}), "has 0 rows", id="no-list"),
    ],
)
def test_a_listing_without_one_row_for_the_plugin_is_refused(listing: str, named: str) -> None:
    problem = enable_problem(listing)

    assert problem is not None
    assert named in problem


INSTALL = "f880aab2"


def _environment_python(home: Path, name: str) -> Path:
    python = home / "installs" / INSTALL / "environments" / name / "venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.touch()
    return python


def test_the_plugin_runs_with_the_dependency_environment_hermes_made(tmp_path: Path) -> None:
    python = _environment_python(tmp_path, "bd70299c")

    assert dependency_python(tmp_path) == python


def test_without_a_dependency_environment_the_plugin_runs_in_hermes_own(tmp_path: Path) -> None:
    assert dependency_python(tmp_path) == Path(sys.executable)


def test_two_dependency_environments_without_an_install_record_are_refused(tmp_path: Path) -> None:
    _environment_python(tmp_path, "first")
    _environment_python(tmp_path, "second")

    with pytest.raises(VerificationError, match="expected one dependency environment"):
        dependency_python(tmp_path)


def _generation(home: Path, name: str) -> Path:
    """A generation of Hermes's dependency environment, laid out as v0.23.4 lays one out."""
    venv = home / "installs" / INSTALL / "environments" / name / "venv"
    (venv / "bin").mkdir(parents=True)
    (venv / "bin" / "python").touch()
    (venv / "pyvenv.cfg").write_text("home = /usr/bin\n", encoding="utf-8")
    return venv


def _record(home: Path, text: str) -> None:
    """Hermes's install record, which names the generation it committed."""
    record = home / "installs" / INSTALL / "facts.json"
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(text, encoding="utf-8")


def _committed(environment: Path | str) -> str:
    fact = {"environment": str(environment), "extras": [], "stamp": "5d41"}
    return json.dumps({"packages": {"venv": fact}})


def test_the_plugin_runs_in_the_generation_hermes_recorded_as_committed(tmp_path: Path) -> None:
    # One install on Hermes v0.23.4 left three generations in a fresh home in CI on 2026-11-28.
    _generation(tmp_path, "48849836")
    committed = _generation(tmp_path, "bf56d508")
    _generation(tmp_path, "cacea42b")
    _record(tmp_path, _committed(committed))

    assert dependency_python(tmp_path) == committed.resolve() / "bin" / "python"


def test_a_record_that_names_no_generation_leaves_the_plugin_in_hermes_own(tmp_path: Path) -> None:
    _generation(tmp_path, "48849836")
    _record(tmp_path, json.dumps({"packages": {"uv": {"stamp": "5d41"}}}))

    assert dependency_python(tmp_path) == Path(sys.executable)


@pytest.mark.parametrize(
    ("record", "named"),
    [
        pytest.param("{", "does not read", id="not-json"),
        pytest.param("[]", "not shaped as it reads it", id="not-an-object"),
        pytest.param('{"packages": []}', "not shaped as it reads it", id="packages-not-an-object"),
        pytest.param(
            '{"packages": {"venv": {"environment": 7}}}',
            "names 7 as its environment",
            id="not-a-path",
        ),
    ],
)
def test_a_record_hermes_could_not_read_is_refused(tmp_path: Path, record: str, named: str) -> None:
    _generation(tmp_path, "48849836")
    _record(tmp_path, record)

    with pytest.raises(VerificationError, match=named):
        dependency_python(tmp_path)


@pytest.mark.parametrize(
    "named",
    [
        pytest.param("elsewhere/venv", id="another-directory"),
        pytest.param(f"installs/{INSTALL}/environments/../../../elsewhere/venv", id="climbs-out"),
    ],
)
def test_a_recorded_environment_outside_the_install_generations_is_refused(
    tmp_path: Path, named: str
) -> None:
    elsewhere = tmp_path / "elsewhere" / "venv"
    (elsewhere / "bin").mkdir(parents=True)
    (elsewhere / "bin" / "python").touch()
    (elsewhere / "pyvenv.cfg").write_text("home = /usr/bin\n", encoding="utf-8")
    _generation(tmp_path, "48849836")
    _record(tmp_path, _committed(tmp_path / named))

    with pytest.raises(VerificationError, match="not one of its generations"):
        dependency_python(tmp_path)


def test_a_recorded_generation_without_its_pyvenv_cfg_is_refused(tmp_path: Path) -> None:
    committed = _generation(tmp_path, "bf56d508")
    (committed / "pyvenv.cfg").unlink()
    _record(tmp_path, _committed(committed))

    with pytest.raises(VerificationError, match="not one of its generations"):
        dependency_python(tmp_path)


def test_a_recorded_generation_without_an_interpreter_is_refused(tmp_path: Path) -> None:
    committed = _generation(tmp_path, "bf56d508")
    (committed / "bin" / "python").unlink()
    _record(tmp_path, _committed(committed))

    with pytest.raises(VerificationError, match="has no interpreter"):
        dependency_python(tmp_path)


def test_two_install_records_in_a_fresh_home_are_refused(tmp_path: Path) -> None:
    for install in (INSTALL, "0c1d2e3f"):
        record = tmp_path / "installs" / install / "facts.json"
        record.parent.mkdir(parents=True)
        record.write_text("{}", encoding="utf-8")

    with pytest.raises(VerificationError, match="expected one install record"):
        dependency_python(tmp_path)


# The end of `hermes plugins install --enable --yes-deps --force` on Hermes v0.23.4 in CI on
# 2026-11-28, when the configuration changed while Hermes enabled the plugin. Its console wraps
# lines at 80 columns.
REFUSED_ENABLE = (
    "✗ Enable 'semantic-diff-weaver' refused: Plugin configuration changed since this\n"
    "selection was read; retry.\n"
    "config.yaml and the active environment are unchanged. Run `hermes pm install` to\n"
    "resolve dependencies, then retry.\n"
    "The plugin stays installed but disabled; re-enable after resolving the conflict.\n"
)


def test_an_enable_refused_because_its_selection_changed_is_retried() -> None:
    assert enable_conflict(REFUSED_ENABLE) == (
        "Plugin configuration changed since this selection was read; retry"
    )


@pytest.mark.parametrize(
    "reason",
    [
        "Dependency inputs changed while preparing publication; retry.",
        "plugin configuration changed while preparing publication; retry",
        "Plugin install metadata changed while preparing the update; retry.",
    ],
)
def test_each_refusal_hermes_says_to_retry_is_retried(reason: str) -> None:
    output = f"✗ Enable 'semantic-diff-weaver' refused: {reason}\n"

    assert enable_conflict(output) == reason.removesuffix(".")


@pytest.mark.parametrize(
    "output",
    [
        pytest.param(
            "✗ Enable 'semantic-diff-weaver' refused: venv: downloading kittentts-0.8.1-py3-none-"
            "any.whl failed: HTTP status 504\nconfig.yaml and the active environment are "
            "unchanged. Run `hermes pm install` to\nresolve dependencies, then retry.\n",
            id="failed-download",
        ),
        pytest.param(
            "✗ Plugin 'semantic-diff-weaver' conflicts with the dependencies pinned by Hermes core "
            "or an enabled plugin, so it was not admitted. Resolver: no solution found\n"
            "config.yaml and the active environment are unchanged.\n",
            id="dependency-conflict",
        ),
        pytest.param(REFUSED_ENABLE.replace("semantic-diff-weaver", "chronos"), id="another"),
        pytest.param("✓ Plugin semantic-diff-weaver enabled.\n", id="enabled"),
    ],
)
def test_every_other_outcome_of_the_install_is_not_retried(output: str) -> None:
    assert enable_conflict(output) is None


def test_hermes_output_prints_folded_with_workflow_commands_off(
    capsys: pytest.CaptureFixture[str],
) -> None:
    forged = "::error file=README.md::an annotation Hermes's output must not raise"
    completed = subprocess.CompletedProcess(
        ["hermes"], 0, stdout=f"Installed.\n{forged}\n", stderr="warning: slow index\n"
    )

    print_output("hermes plugins install", completed)

    lines = capsys.readouterr().out.splitlines()
    token = lines[1].removeprefix("::stop-commands::")
    assert lines[0] == "::group::hermes plugins install"
    assert len(token) == 32
    assert lines[2:-2] == ["Installed.", forged, "warning: slow index"]
    assert lines[-2:] == [f"::{token}::", "::endgroup::"]


LOADED: dict[str, Any] = {
    "entries": [{"enabled": True, "error": None, "tools": 2}],
    "analysis": {"error": None, "behavior_changes": 1},
    "versions": {"pydantic": "2.14.1", "PyYAML": "6.0.3"},
}


def test_a_plugin_loaded_with_both_tools_that_analyzes_a_change_passes() -> None:
    assert load_problems(LOADED) == []


@pytest.mark.parametrize(
    ("fault", "named"),
    [
        pytest.param({"entries": []}, "found []", id="not-listed"),
        pytest.param(
            {"entries": [{"enabled": False, "error": None, "tools": 2}]},
            "did not load cleanly",
            id="disabled",
        ),
        pytest.param(
            {"entries": [{"enabled": True, "error": "No module named 'yaml'", "tools": 0}]},
            "did not load cleanly",
            id="load-error",
        ),
        pytest.param(
            {"entries": [{"enabled": True, "error": None, "tools": 1}]},
            "did not register exactly",
            id="one-tool",
        ),
        pytest.param(
            {"analysis": {"error": {"code": "path_outside_repository"}}},
            "the analysis failed",
            id="analysis-error",
        ),
        pytest.param(
            {"analysis": {"error": None, "behavior_changes": 0}},
            "no behavior change",
            id="nothing-found",
        ),
    ],
)
def test_each_fault_of_the_installed_plugin_is_named(fault: dict[str, Any], named: str) -> None:
    problems = load_problems({**LOADED, **fault})

    assert len(problems) == 1
    assert named in problems[0]
