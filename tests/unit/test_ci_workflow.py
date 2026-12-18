"""Invariants of the CI workflow that nothing else would notice drifting."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"


def _jobs() -> dict[str, Any]:
    jobs: dict[str, Any] = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]
    return jobs


def _pytest_steps(test: dict[str, Any]) -> list[dict[str, Any]]:
    """The test job's pytest steps, in order: the test files in parallel, then the ceilings."""
    return [step for step in test["steps"] if "pytest" in str(step.get("run"))]


def test_ci_complete_needs_every_other_job() -> None:
    """The ruleset requires `ci-complete` alone, so a job left out of its needs gates nothing."""
    jobs = _jobs()

    assert sorted(jobs["ci-complete"]["needs"]) == sorted(set(jobs) - {"ci-complete"})


def test_the_current_hermes_is_pinned_to_a_release_tag_and_its_commit() -> None:
    """A tag can be moved; the job checks the commit it names, as actions are pinned to theirs."""
    environment = _jobs()["hermes-current"]["env"]

    assert re.fullmatch(r"v\d+\.\d+\.\d+", environment["HERMES_TAG"])
    assert re.fullmatch(r"[0-9a-f]{40}", environment["HERMES_COMMIT"])


def test_only_the_macos_leg_leaves_out_the_performance_ceilings() -> None:
    """Every other leg still times them, so a complexity regression still fails CI, and times
    them alone, after the other tests, which would otherwise load the processors meanwhile."""
    test = _jobs()["test"]
    legs = test["strategy"]["matrix"]["include"]
    parallel, performance = _pytest_steps(test)

    assert '-m "not performance"' in parallel["run"]
    assert "-m performance" in performance["run"]
    assert not re.search(r"\s(-n|--numprocesses|--dist)\b", performance["run"])
    assert performance["if"] == "runner.os != 'macOS'"
    assert [leg["os"] for leg in legs if leg["os"].startswith("macos")] == ["macos-26-intel"]
    assert sum(1 for leg in legs if not leg["os"].startswith("macos")) >= 2


def test_the_test_files_run_in_four_workers_and_a_dead_one_ends_the_run() -> None:
    """A worker that faulthandler or pytest-timeout ends would otherwise leave its test to a new
    worker, up to four times per worker, each with a session clock started over, so the
    session's bound would no longer hold, nor would the run end as one process's did."""
    arguments = _pytest_steps(_jobs()["test"])[0]["run"].split()

    assert arguments[arguments.index("-n") + 1] == "4"
    assert arguments[arguments.index("--dist") + 1] == "loadfile"
    assert "--max-worker-restart=0" in arguments


def test_a_stall_ends_the_pytest_step_before_the_job_s_timeout() -> None:
    """A job cancelled at its timeout kept no log, twice on the macOS leg (2026-11-08 and -09).

    Each bound sits inside the next: a test's, where faulthandler's outlasts pytest-timeout's
    and every mark's; the session's, with the longest test after it; the step's; and the job's,
    after every pytest step has run to its own.
    """
    test = _jobs()["test"]
    steps = _pytest_steps(test)
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    options = pyproject["tool"]["pytest"]["ini_options"]
    marks = [
        int(limit)
        for path in (ROOT / "tests").rglob("*.py")
        for limit in re.findall(r"mark\.timeout\((\d+)\)", path.read_text(encoding="utf-8"))
    ]

    assert options["faulthandler_exit_on_timeout"] is True
    assert int(options["faulthandler_timeout"]) > max([int(options["timeout"]), *marks])
    assert len(steps) == 2
    for step in steps:
        session = re.search(r"--session-timeout=(\d+)", step["run"])
        assert session is not None
        test_bound = int(session.group(1)) + int(options["faulthandler_timeout"])
        assert test_bound < 60 * step["timeout-minutes"]
    assert sum(step["timeout-minutes"] for step in steps) < test["timeout-minutes"]


def test_the_bounds_are_stated_as_the_workflow_sets_them() -> None:
    """AGENTS.md and the job's own comment tell a contributor each bound in minutes, and nothing
    else would notice either falling behind when one moves."""
    test = _jobs()["test"]
    steps = _pytest_steps(test)
    sessions = [re.search(r"--session-timeout=(\d+)", step["run"]) for step in steps]
    seconds = [int(session.group(1)) for session in sessions if session is not None]
    assert len(seconds) == len(steps) == 2
    assert all(value % 60 == 0 for value in seconds)
    minutes = [
        *(value // 60 for value in seconds),
        *(step["timeout-minutes"] for step in steps),
        test["timeout-minutes"],
    ]
    comment = re.sub(r"\n\s*# ", " ", WORKFLOW.read_text(encoding="utf-8"))
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")

    stated = re.search(
        r"once (\d+) minutes have passed, and the performance tests' once (\d+) minutes have; the"
        r" steps stop at (\d+) and (\d+) minutes, and the job at (\d+),",
        comment,
    )
    told = re.search(
        r"the session stops at (\d+) minutes \(`--session-timeout`\) and the performance tests' at"
        r" (\d+), the steps at (\d+) and (\d+), and the job at (\d+)\.",
        agents,
    )
    assert stated is not None
    assert told is not None
    assert [int(value) for value in stated.groups()] == minutes
    assert [int(value) for value in told.groups()] == minutes
