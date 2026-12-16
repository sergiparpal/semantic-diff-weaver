"""Measure whether a test pins a change: the changed function's old code, under the new tests.

For each commit, every function it changed is put back to its text at the commit's parent, one at
a time, with everything else of the commit kept, its tests included. A test that fails then tells
the new code from the old. When none does, no test pins the change, or nothing a caller can pass
tells the two apart, which only a reader can say. A function the commit added raises as soon as
its body runs instead, which asks whether a test runs it at all. One it removed makes no mutant, nor
does a change outside any function.

A mutant that nothing catches means something only where the tests that would catch it ran. So a
commit is set aside when a test fails before any mutant, since its environment lacks what the tests
need or its tests wait for a later commit, unless that test is named as a known failure. Each record
names the tests that skipped and the test files no suite ran. And where every mutant of a file
survives, the file is replaced by one that raises as it loads. When nothing notices that either, no
test loads the file, or the tests load another copy of it, such as an installed one: its mutants are
counted apart, and the summary names the file, for a reader to say which.

A test can also catch a mutant because the old code no longer fits the rest, as when it calls what
the commit removed, so a caught change is one a test runs, not one whose every effect is tested. And
nothing runs twice, so a test that fails now and then seems to catch the mutant it failed under.

Each mutant is matched with this checkout's analysis of its commit, made without a model: the
findings on its lines, their obligations, and the test files those name as candidates.

This runs the analyzed repository's tests, so it stays out of the package, which never executes
analyzed code. The tests run without the environment's credentials and must not need the network.
Each commit is appended to a JSONL file, and a run skips the commits the file already holds, but
for those set aside, which it measures again:

    python scripts/inverse_mutants.py run --repo ~/code/shop --python ~/code/shop/.venv/bin/python \\
        --suite tests --suite tools/tests --copy .venv --out ~/mutants/shop.jsonl HEAD HEAD~1
    python scripts/inverse_mutants.py summary ~/mutants/*.jsonl
"""

from __future__ import annotations

import argparse
import ast
import copy
import io
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from xml.etree import ElementTree

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT))

from scripts.mutate_select import (  # noqa: E402
    TIMEOUT_FACTOR,
    TIMEOUT_FLOOR_SECONDS,
    git,
    git_executable,
    is_test_path,
    run_bounded,
    run_environment,
    run_scripts,
)

DEFAULT_SEED = 20261216
DEFAULT_MUTANTS = 6
DEFAULT_TIMEOUT_SECONDS = 1800
ANALYSIS_TIMEOUT_SECONDS = 600
# What an added function's body starts with, and what a whole file holds when its mutants survive.
STUB = 'raise NotImplementedError("inverse mutant")'
CONTROL = 'raise RuntimeError("inverse mutant control")\n'
# A record names at most this many of the tests that failed, and counts them all.
MAX_NAMED_TESTS = 50

FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", re.MULTILINE)
DESELECTED_RE = re.compile(r"\b(\d+) deselected\b")
# The names pytest collects by default, wherever they are.
TEST_FILE_RE = re.compile(r"(?:^|/)(?:test_[^/]*|[^/]*_test)\.py$")


@dataclass(frozen=True)
class Function:
    """A function of a file: its qualified name and its lines, decorators included."""

    qualname: str
    start: int
    end: int
    node: ast.FunctionDef | ast.AsyncFunctionDef


@dataclass
class Mutant:
    """One function of a commit put back to its old code, and which tests caught it."""

    path: str
    qualname: str
    # `changed`, with the text it had at the parent, or `added`, with a body that raises at once.
    kind: str
    # Whether the change was to docstrings alone, which a test can still read.
    docstring_only: bool
    lines: tuple[int, int]
    old_lines: tuple[int, int] | None
    # `killed`, `survived`, `not loaded`, `broken`, or `timeout`.
    outcome: str = ""
    killed_by: list[str] = field(default_factory=list)
    killed_by_count: int = 0
    killed_in: list[str] = field(default_factory=list)
    seconds: float = 0.0
    findings: list[dict[str, str]] = field(default_factory=list)
    obligations: list[str] = field(default_factory=list)
    candidate_files: list[str] = field(default_factory=list)


@dataclass
class SuiteRun:
    """What one run of a commit's suites said, all of them taken together."""

    # `ok`, `timeout`, `no test ran`, or the exit code and the last lines of a run that broke.
    status: str = "ok"
    failed: set[str] = field(default_factory=set)
    # Test files that did not import, or did not collect.
    uncollected: set[str] = field(default_factory=set)
    skipped: dict[str, str] = field(default_factory=dict)
    # Test files with a test that ran, skipped, or did not collect.
    files: set[str] = field(default_factory=set)
    tests: int = 0
    deselected: int = 0
    seconds: float = 0.0


def functions(tree: ast.AST) -> list[Function]:
    """Every function of a file, nested ones and methods included, in the order they appear."""
    found: list[Function] = []

    def walk(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, FUNCTIONS):
                start = min([child.lineno, *(item.lineno for item in child.decorator_list)])
                end = child.end_lineno or child.lineno
                found.append(Function(f"{prefix}{child.name}", start, end, child))
                walk(child, f"{prefix}{child.name}.<locals>.")
            elif isinstance(child, ast.ClassDef):
                walk(child, f"{prefix}{child.name}.")
            else:
                walk(child, prefix)

    walk(tree, "")
    return found


def innermost(found: Iterable[Function], line: int) -> Function | None:
    """The smallest function that holds a line."""
    holding = [item for item in found if item.start <= line <= item.end]
    return min(holding, key=lambda item: item.end - item.start, default=None)


def counterpart(
    function: Function, siblings: Sequence[Function], others: Sequence[Function]
) -> Function | None:
    """The function of `others`, the file's other version, that `function`, one of `siblings`, is.

    One name can define several functions, as a property's getter and setter do: their decorators
    tell those apart, and then their order.
    """
    mine = [item for item in siblings if item.qualname == function.qualname]
    theirs = [item for item in others if item.qualname == function.qualname]
    if len(mine) == 1 and len(theirs) <= 1:
        return theirs[0] if theirs else None

    def alike(items: Iterable[Function]) -> list[Function]:
        wanted = [ast.dump(item) for item in function.node.decorator_list]
        return [
            item
            for item in items
            if [ast.dump(decorator) for decorator in item.node.decorator_list] == wanted
        ]

    place = alike(mine).index(function)
    twins = alike(theirs)
    return twins[place] if place < len(twins) else None


def _documented(node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) -> bool:
    return ast.get_docstring(node, clean=False) is not None


def same_code(old: ast.AST, new: ast.AST, *, docstrings: bool = True) -> bool:
    """Whether two functions differ in nothing but layout and comments, and, with `docstrings`
    false, their docstrings."""

    def dumped(node: ast.AST) -> str:
        if docstrings:
            return ast.dump(node)
        node = copy.deepcopy(node)
        for item in ast.walk(node):
            if isinstance(item, (*FUNCTIONS, ast.ClassDef)) and _documented(item):
                item.body = item.body[1:] or [ast.Pass()]
        return ast.dump(node)

    return dumped(old) == dumped(new)


def source_lines(source: str) -> list[str]:
    """A source's lines with their ends, counted at `\\n` as `ast` and `git diff` count them,
    where `str.splitlines` also ends one at a form feed."""
    return list(io.StringIO(source, newline="\n"))


def changed_lines(diff: str) -> set[int]:
    """The lines a `git diff -U0` adds to or changes in the new file, and those on both sides of
    each place where it only deletes."""
    lines: set[int] = set()
    for match in HUNK_RE.finditer(diff):
        start, count = int(match[1]), int(match[2] or 1)
        lines.update(range(start, start + count) if count else (start, start + 1))
    return lines


class _Replace(ast.NodeTransformer):
    """Puts another function in the place of the one at a line and column."""

    def __init__(self, function: Function, replacement: ast.AST) -> None:
        self._place = (function.node.lineno, function.node.col_offset)
        self._replacement = replacement

    def visit(self, node: ast.AST) -> ast.AST:
        if isinstance(node, FUNCTIONS) and (node.lineno, node.col_offset) == self._place:
            return self._replacement
        return super().visit(node)


def _raising(function: Function) -> ast.AST:
    """The function with `STUB` before its body, after its docstring."""
    node = copy.deepcopy(function.node)
    node.body.insert(int(_documented(node)), ast.parse(STUB).body[0])
    return node


def _with_old_code(source: str, function: Function, old_source: str, old: Function) -> str:
    lines = source_lines(source)
    text = source_lines(old_source)[old.start - 1 : old.end]
    if not text[-1].endswith("\n"):
        text[-1] += "\n"

    def indentation(line: str) -> str:
        return line[: len(line) - len(line.lstrip(" \t"))]

    indent = indentation(lines[function.start - 1])
    if indentation(text[0]) != indent:
        text = [textwrap.indent(textwrap.dedent("".join(text)), indent)]
    return "".join([*lines[: function.start - 1], *text, *lines[function.end :]])


def _with_stub(source: str, function: Function) -> str:
    lines = source_lines(source)
    first = function.node.body[0]
    if _documented(function.node):
        # On the docstring's last line, so it stays the docstring. `ast` counts columns in bytes.
        number, column = first.end_lineno or first.lineno, first.end_col_offset or 0
        line = lines[number - 1].encode("utf-8")
        added = line[:column] + f"; {STUB}".encode() + line[column:]
    else:
        decorators = first.decorator_list if isinstance(first, (*FUNCTIONS, ast.ClassDef)) else []
        number = min([first.lineno, *(item.lineno for item in decorators)])
        line = lines[number - 1].encode("utf-8")
        before = line[: first.col_offset]
        # A body on the `def` line takes one more statement there; another takes a line of its own.
        end = b"; " if before.strip() else b"\n" + before
        added = before + STUB.encode() + end + line[first.col_offset :]
    lines[number - 1] = added.decode("utf-8")
    return "".join(lines)


def mutated_source(
    source: str, function: Function, old_source: str = "", old: Function | None = None
) -> str | None:
    """A file with one function's old code in its place, or with a body that raises when it had
    none: None when the text does not parse to exactly that.

    The text is edited rather than written from its tree, since a test can read a file's layout
    and comments, and then checked against the tree, since a multi-line string can keep a function
    that moved from taking its new indentation.
    """
    if old is None:
        text, wanted = _with_stub(source, function), _raising(function)
    else:
        text, wanted = _with_old_code(source, function, old_source, old), old.node
    expected = _Replace(function, wanted).visit(ast.parse(source))
    try:
        return text if ast.dump(ast.parse(text)) == ast.dump(expected) else None
    except (SyntaxError, ValueError):
        return None


def mutants_of(
    path: str, source: str, old_source: str, lines: set[int]
) -> tuple[list[tuple[Mutant, str]], list[str]]:
    """The mutants of one file, each with the file's text under it, and the functions that make
    none because the text could not be built. A function whose code is the same makes none either:
    nothing would tell it from itself."""
    found, old_found = functions(ast.parse(source)), functions(ast.parse(old_source))
    touched: list[Function] = []
    for line in sorted(lines):
        function = innermost(found, line)
        if function is not None and function not in touched:
            touched.append(function)
    made: list[tuple[Mutant, str]] = []
    unbuilt: list[str] = []
    for function in touched:
        old = counterpart(function, found, old_found)
        if old is not None and same_code(old.node, function.node):
            continue
        text = mutated_source(source, function, old_source, old)
        if text is None:
            unbuilt.append(f"{path}::{function.qualname}")
            continue
        made.append(
            (
                Mutant(
                    path=path,
                    qualname=function.qualname,
                    kind="changed" if old else "added",
                    docstring_only=old is not None
                    and same_code(old.node, function.node, docstrings=False),
                    lines=(function.start, function.end),
                    old_lines=(old.start, old.end) if old else None,
                ),
                text,
            )
        )
    return made, unbuilt


def blob(repo: Path, revision: str, path: str) -> str | None:
    """A file's text at a revision, exactly as committed, or None when it is not UTF-8."""
    completed = subprocess.run(
        [git_executable(), "-C", str(repo), "show", f"{revision}:{path}"],
        capture_output=True,
        check=True,
        shell=False,
    )
    try:
        return completed.stdout.decode("utf-8")
    except UnicodeDecodeError:
        return None


def changed_files(repo: Path, parent: str, commit: str) -> list[tuple[str, str | None]]:
    """The Python files a commit adds or changes, each with its path at the parent, if any: a
    renamed file keeps its functions."""
    options = ["--name-status", "-M", "-z", "--diff-filter=AMR"]
    fields = git(repo, "diff", *options, parent, commit, "--", "*.py").split("\0")
    found: list[tuple[str, str | None]] = []
    while len(fields) > 1:
        status, path = fields.pop(0), fields.pop(0)
        if status.startswith("R"):
            found.append((fields.pop(0), path))
        else:
            found.append((path, None if status == "A" else path))
    return sorted(found)


def plan(
    repo: Path, parent: str, commit: str, test_roots: Sequence[str]
) -> tuple[list[tuple[Mutant, str]], list[str]]:
    """Every mutant of a commit's product code, and what made none: a function whose text could not
    be built, or a file this Python cannot parse."""
    made: list[tuple[Mutant, str]] = []
    unbuilt: list[str] = []
    for path, old_path in changed_files(repo, parent, commit):
        if is_test_path(path, test_roots):
            continue
        source = blob(repo, commit, path)
        old_source = blob(repo, parent, old_path) if old_path else ""
        if source is None or old_source is None:
            unbuilt.append(path)
            continue
        if old_path:
            options = ["-U0", "--no-color", "--no-ext-diff", "--no-textconv"]
            diff = git(repo, "diff", *options, f"{parent}:{old_path}", f"{commit}:{path}")
            lines = changed_lines(diff)
        else:
            lines = set(range(1, len(source_lines(source)) + 1))
        try:
            mine, without = mutants_of(path, source, old_source, lines)
        except (SyntaxError, ValueError, RecursionError):
            unbuilt.append(path)
            continue
        made += mine
        unbuilt += without
    return made, unbuilt


def dotted_names(paths: Iterable[str]) -> dict[str, str]:
    """Each Python file by its dotted name, as `tests.test_a` for `tests/test_a.py`, and by what is
    left of it under each of its folders, where one file alone has that name: a folder that holds
    pytest's settings is the root its node IDs start from."""
    parts = {path: path.removesuffix(".py").split("/") for path in paths}
    shorter: dict[str, set[str]] = {}
    for path, names in parts.items():
        for start in range(1, len(names)):
            shorter.setdefault(".".join(names[start:]), set()).add(path)
    alone = {name: min(found) for name, found in shorter.items() if len(found) == 1}
    return {**alone, **{".".join(names): path for path, names in parts.items()}}


def node_id(classname: str, name: str, files: Mapping[str, str]) -> tuple[str, str | None]:
    """A case of pytest's JUnit report as its node ID, and its file.

    The report writes `tests/test_a.py::TestB::test_c[1]` as `tests.test_a.TestB` and `test_c[1]`,
    and a file that did not collect as a name alone. `files` gives each file by its dotted name.
    """
    if not classname:
        return files.get(name, name), files.get(name)
    parts = classname.split(".")
    for end in range(len(parts), 0, -1):
        path = files.get(".".join(parts[:end]))
        if path is not None:
            return "::".join([path, *parts[end:], name]), path
    return f"{classname}::{name}", None


def _why_skipped(skipped: ElementTree.Element) -> str:
    """Why a case was skipped. One whole file is skipped as it loads, with a message that says only
    that, and a text that holds the reason: `(path, line, 'Skipped: the reason')`."""
    try:
        _, _, why = ast.literal_eval(skipped.text or "")
    except (SyntaxError, ValueError, TypeError):
        why = skipped.get("message") or ""
    return str(why).removeprefix("Skipped: ").strip()


def read_report(report: Path, files: Mapping[str, str], run: SuiteRun) -> None:
    """Add to `run` what a JUnit report says failed, did not collect, skipped, and ran."""
    # pytest wrote the report, in a run that already executed the repository's own code.
    for case in ElementTree.parse(report).getroot().iter("testcase"):  # noqa: S314
        classname = case.get("classname") or ""
        test, path = node_id(classname, case.get("name") or "", files)
        if path is not None:
            run.files.add(path)
        skipped = case.find("skipped")
        if case.find("failure") is not None or case.find("error") is not None:
            (run.failed if classname else run.uncollected).add(test)
        elif skipped is not None and skipped.get("type") != "pytest.xfail":
            run.skipped[test] = _why_skipped(skipped)
            continue
        run.tests += bool(classname)


def tracked_python(clone: Path) -> list[str]:
    return [path for path in git(clone, "ls-files", "-z", "--", "*.py").split("\0") if path]


def run_pytest(
    clone: Path,
    python: str,
    suites: Sequence[str | None],
    *,
    timeout: float,
    env: Mapping[str, str],
    work: Path,
) -> SuiteRun:
    """Run each suite in its own pytest process: a path, or None for what pytest's own settings
    choose. A suite whose path a commit does not have yet is left out of it."""
    started = time.perf_counter()
    run = SuiteRun()
    files = dotted_names(tracked_python(clone))
    for suite in suites:
        if suite is not None and not (clone / suite).exists():
            continue
        with tempfile.TemporaryDirectory(dir=work) as folder:
            report = Path(folder) / "report.xml"
            command = [python, "-m", "pytest", "-p", "no:cacheprovider", "-q", "--tb=no"]
            # A file that no longer imports must not keep the other files from running.
            command += ["--continue-on-collection-errors", f"--junitxml={report}"]
            command += [suite] if suite is not None else []
            completed = run_bounded(command, cwd=clone, env=env, timeout=timeout)
            if completed is None:
                run.status = "timeout"
                break
            tail = completed.stdout.strip().splitlines()[-3:]
            # 0 is all passed, 1 some failed, and 5 none ran. Anything else broke the run itself.
            if completed.returncode not in (0, 1, 5) or not report.exists():
                tail += completed.stderr.strip().splitlines()[-3:]
                run.status = f"error {completed.returncode}: {' | '.join(tail)}"
                break
            read_report(report, files, run)
            match = DESELECTED_RE.search(" ".join(tail))
            run.deselected += int(match[1]) if match else 0
    if run.status == "ok" and not run.tests and not run.uncollected:
        run.status = "no test ran"
    run.seconds = time.perf_counter() - started
    return run


def outcome_of(run: SuiteRun, base: SuiteRun, known: Iterable[str]) -> tuple[str, list[str]]:
    """What a mutant's run says of it, and the tests that caught it: those that fail with it and
    did not without it. When only files no longer import, or the run itself breaks, the old code
    does not fit the rest, and the run is `broken`."""
    ignored = base.failed | base.uncollected | set(known)
    if killed := sorted(run.failed - ignored):
        return "killed", killed
    if run.status == "timeout":
        return "timeout", []
    return "broken" if run.status != "ok" or run.uncollected - ignored else "survived", []


def set_aside(base: SuiteRun, known: Iterable[str]) -> str | None:
    """Why a commit's mutants would say nothing, from its suites' run before any of them."""
    if base.status != "ok":
        return f"its suites did not run: {base.status}"
    failing = sorted((base.failed | base.uncollected) - set(known))
    if not failing:
        return None
    named = ", ".join(failing[:3]) + (", ..." if len(failing) > 3 else "")
    return f"{len(failing)} failed before any mutant: {named}"


def analyze(clone: Path, parent: str, commit: str, *, work: Path) -> tuple[dict, str | None]:
    """This checkout's analysis of a commit's Python, without a model, or why there is none."""
    command = [sys.executable, "-m", "semantic_diff_weaver", "--repo", str(clone)]
    command += ["--base", parent, "--head", commit, "--no-llm", "--format", "json"]
    # Not only the files the repository's configuration includes: a mutant may be in any other.
    command += ["--include", "**/*.py"]
    env = {**os.environ, "SEMANTIC_DIFF_WEAVER_ALLOWED_ROOTS": str(work)}
    completed = run_bounded(command, cwd=REPOSITORY_ROOT, env=env, timeout=ANALYSIS_TIMEOUT_SECONDS)
    if completed is None:
        return {}, "timed out"
    if completed.returncode != 0:
        return {}, completed.stderr.strip()[-400:]
    return json.loads(completed.stdout), None


def add_analysis(mutant: Mutant, analysis: Mapping) -> None:
    """Give a mutant the findings whose evidence lies on its lines, before or after the change,
    their obligations, and the test files those name as candidates."""

    def on(lines: tuple[int, int] | None, span: Mapping | None) -> bool:
        return bool(lines and span and span["start"] <= lines[1] and lines[0] <= span["end"])

    findings = [
        finding
        for finding in analysis.get("behavior_changes", ())
        if any(
            evidence.get("path") == mutant.path
            and (
                on(mutant.lines, evidence.get("new_lines"))
                or on(mutant.old_lines, evidence.get("old_lines"))
            )
            for evidence in finding["evidence"]
        )
    ]
    chosen = {finding["id"] for finding in findings}
    obligations = [
        item
        for item in analysis.get("test_obligations", ())
        if chosen & set(item["behavior_change_ids"])
    ]
    mutant.findings = [{"id": item["id"], "category": item["category"]} for item in findings]
    mutant.obligations = [item["id"] for item in obligations]
    mutant.candidate_files = sorted(
        {test["path"] for item in obligations for test in item["candidate_existing_tests"]}
    )


def read_records(paths: Iterable[Path]) -> list[dict]:
    """The records of JSONL files, the last one of each commit."""
    latest: dict[tuple[str, str], dict] = {}
    for path in paths:
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                record = json.loads(line)
                latest[record["repository"], record["commit"]] = record
    return list(latest.values())


class Bench:
    """A clone of a repository, and how its suites run there."""

    def __init__(self, arguments: argparse.Namespace, repo: Path, work: Path) -> None:
        self.repository = repo.name
        self.clone = work / "clone"
        self._arguments = arguments
        self._work = work
        subprocess.run(
            [git_executable(), "clone", "--quiet", "--no-hardlinks", str(repo), str(self.clone)],
            check=True,
            shell=False,
        )
        for name in arguments.copy:
            source, target = repo / name, self.clone / name
            target.parent.mkdir(parents=True, exist_ok=True)
            if source.is_dir():
                shutil.copytree(source, target, symlinks=True)
            else:
                shutil.copy2(source, target)
        environment = {name: value for name, value in os.environ.items() if name != "PYTHONPATH"}
        if arguments.path:
            environment["PYTHONPATH"] = os.pathsep.join(
                str(self.clone / name) for name in arguments.path
            )
        self._env = run_environment(environment, work / "no-bytecode")

    def run(self, commit: str, timeout: float, changed: tuple[str, str] | None = None) -> SuiteRun:
        """Run every suite at a commit, with one file's text replaced when `changed` gives it.

        Each run starts from a clean checkout, so nothing a run leaves behind reaches the next.
        """
        git(self.clone, "checkout", "--quiet", "--force", "--detach", commit)
        kept = [
            option
            for name in self._arguments.copy
            for option in ("-e", f"/{Path(name).as_posix()}")
        ]
        git(self.clone, "clean", "--quiet", "-ffdx", *kept)
        if changed is not None:
            path, text = changed
            (self.clone / path).write_bytes(text.encode("utf-8"))
        python, suites = self._arguments.python, self._arguments.suite
        if self._arguments.runner == "pytest":
            return run_pytest(
                self.clone,
                python,
                suites or [None],
                timeout=timeout,
                env=self._env,
                work=self._work,
            )
        # Each script is one test, as meal-manager's suite is written.
        files = [name for name in suites if (self.clone / name).exists()]
        status, failed, seconds = run_scripts(
            self.clone, python, files, timeout=timeout, env=self._env
        )
        if status != "timeout":
            status = "ok" if files else "no test ran"
        return SuiteRun(status, failed, files=set(files), tests=len(files), seconds=seconds)

    def measure(self, commit: str, parent: str) -> dict:
        """A commit's record: how its suites ran without a mutant, and what each mutant did."""
        arguments = self._arguments
        record: dict = {
            "measured_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "repository": self.repository,
            "commit": commit,
            "parent": parent,
            "seed": arguments.seed,
            "suites": arguments.suite,
            "known_failures": arguments.known_failure,
            "set_aside": None,
            "mutants": [],
        }
        planned, record["unbuilt"] = plan(self.clone, parent, commit, arguments.test_root)
        record["mutants_total"] = len(planned)
        if not planned:
            return record
        if arguments.mutants and len(planned) > arguments.mutants:
            rng = random.Random(  # noqa: S311 - draws mutants, not secrets
                f"{arguments.seed}:{self.repository}:{commit}"
            )
            planned = sorted(
                rng.sample(planned, arguments.mutants),
                key=lambda item: (item[0].path, item[0].lines),
            )
        known = set(arguments.known_failure)
        base = self.run(commit, arguments.timeout)
        record["set_aside"] = set_aside(base, known)
        record["base"] = {
            "status": base.status,
            "tests": base.tests,
            "seconds": round(base.seconds, 1),
            "failed": sorted(base.failed | base.uncollected),
            "skipped": dict(sorted(base.skipped.items())),
            "deselected": base.deselected,
            "test_files_not_run": sorted(
                path
                for path in tracked_python(self.clone)
                if TEST_FILE_RE.search(path) and path not in base.files
            ),
        }
        if record["set_aside"]:
            return record
        analysis, record["analysis_error"] = analyze(self.clone, parent, commit, work=self._work)
        timeout = min(arguments.timeout, max(TIMEOUT_FLOOR_SECONDS, TIMEOUT_FACTOR * base.seconds))
        mutants = [mutant for mutant, _ in planned]
        for mutant, text in planned:
            run = self.run(commit, timeout, (mutant.path, text))
            mutant.outcome, killed = outcome_of(run, base, known)
            mutant.killed_by, mutant.killed_by_count = killed[:MAX_NAMED_TESTS], len(killed)
            mutant.killed_in = sorted({test.split("::", 1)[0] for test in killed})
            mutant.seconds = round(run.seconds, 1)
            add_analysis(mutant, analysis)
            print(
                f"  {commit[:12]} {mutant.path}::{mutant.qualname}: {mutant.outcome}",
                file=sys.stderr,
            )
        for path in sorted({mutant.path for mutant in mutants}):
            mine = [mutant for mutant in mutants if mutant.path == path]
            if all(mutant.outcome == "survived" for mutant in mine):
                run = self.run(commit, timeout, (path, CONTROL))
                if outcome_of(run, base, known)[0] == "survived":
                    for mutant in mine:
                        mutant.outcome = "not loaded"
        record["mutants"] = [asdict(mutant) for mutant in mutants]
        return record


def resolve(repo: Path, revision: str) -> tuple[str, str | None]:
    """The commit a revision names, and its first parent."""
    try:
        commit = git(repo, "rev-parse", "--verify", "--end-of-options", f"{revision}^{{commit}}")
    except subprocess.CalledProcessError:
        raise SystemExit(f"inverse_mutants: {revision} names no commit of {repo.name}") from None
    parents = git(repo, "rev-list", "--parents", "-n", "1", commit).split()[1:]
    return commit, parents[0] if parents else None


def check_arguments(
    arguments: argparse.Namespace, repo: Path, scratch: Path, commits: Iterable[str]
) -> None:
    """Stop before any clone when the measurement could not run, or not where it should."""
    for root in (REPOSITORY_ROOT, repo):
        if scratch == root or root in scratch.parents:
            raise SystemExit("inverse_mutants: --scratch must be outside the repositories")
    for name in (*arguments.copy, *arguments.path, *arguments.suite):
        if Path(name).is_absolute() or ".." in Path(name).parts:
            raise SystemExit(f"inverse_mutants: {name} must be a path inside the repository")
        # A suite misspelled would leave its tests out of every run, and say so nowhere. One that
        # has moved since is still at the commits it is measured on.
        at_commits = () if name in arguments.copy else commits
        if not (repo / name).exists() and not any(
            git(repo, "ls-tree", "--name-only", commit, "--", name) for commit in at_commits
        ):
            raise SystemExit(f"inverse_mutants: {repo.name} holds no {name}")
    needed = "pytest" if arguments.runner == "pytest" else "sys"
    probe = [arguments.python, "-c", f"import {needed}"]
    try:
        completed = subprocess.run(probe, capture_output=True, check=False, shell=False)
    except OSError:
        completed = None
    if completed is None or completed.returncode != 0:
        raise SystemExit(f"inverse_mutants: {arguments.python} cannot import {needed}")


def measure(arguments: argparse.Namespace) -> int:
    repo = Path(arguments.repo).resolve()
    scratch = Path(arguments.scratch or tempfile.gettempdir()).resolve()
    if Path(arguments.python).exists():
        # The tests run in the clone. A link is kept, since a virtual environment's is one.
        arguments.python = str(Path(arguments.python).absolute())
    commits = [resolve(repo, revision) for revision in arguments.commits]
    check_arguments(arguments, repo, scratch, [commit for commit, _ in commits])
    out = Path(arguments.out).resolve()
    records = read_records([out] if out.exists() else [])
    done = {
        record["commit"]
        for record in records
        if record["repository"] == repo.name and not record["set_aside"]
    }
    scratch.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="sdw-inverse-", dir=scratch))
    try:
        bench = Bench(arguments, repo, work)
        for commit, parent in commits:
            if commit in done:
                continue
            done.add(commit)
            if parent is None:
                print(f"{commit[:12]}: no parent, so no old code", file=sys.stderr)
                continue
            record = bench.measure(commit, parent)
            out.parent.mkdir(parents=True, exist_ok=True)
            with out.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            counted = Counter(mutant["outcome"] for mutant in record["mutants"])
            said = ", ".join(f"{count} {outcome}" for outcome, count in sorted(counted.items()))
            print(
                f"{commit[:12]}: {record['set_aside'] or said or 'changes no function'}",
                file=sys.stderr,
            )
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return 0


# Each outcome, as a summary says it of some functions.
OUTCOMES = {
    "killed": "caught by a test",
    "survived": "by none",
    "not loaded": "in a file no test loads",
    "timeout": "timed out",
    "broken": "broke the test run",
}


def _group(mutant: Mapping) -> str:
    if mutant["kind"] == "added":
        return "functions added"
    return "docstrings alone changed" if mutant["docstring_only"] else "code changed"


def summarize(paths: Sequence[Path]) -> str:
    """The commits of JSONL files in a few lines a repository: what no test caught, how the
    analysis's obligations and candidate tests fit, and what did not run."""
    records = read_records(paths)
    lines: list[str] = []
    for repository in sorted({item["repository"] for item in records}):
        mine = [item for item in records if item["repository"] == repository]
        aside = [item for item in mine if item["set_aside"]]
        mutants = [(item["commit"], mutant) for item in mine for mutant in item["mutants"]]
        lines.append(f"{repository}: {len(mine)} commits, {len(aside)} set aside")
        for group in ("code changed", "docstrings alone changed", "functions added"):
            counted = Counter(item["outcome"] for _, item in mutants if _group(item) == group)
            said = ", ".join(f"{counted[key]} {name}" for key, name in OUTCOMES.items())
            lines.append(f"  {group}: {counted.total()}, {said}")
        unpinned = [
            (commit, item)
            for commit, item in mutants
            if item["outcome"] == "survived" and _group(item) == "code changed"
        ]
        obliged = sum(bool(item["obligations"]) for _, item in unpinned)
        caught = [item for _, item in mutants if item["outcome"] == "killed"]
        named = [item for item in caught if item["candidate_files"]]
        hits = sum(bool({*item["candidate_files"]} & {*item["killed_in"]}) for item in named)
        lines += [
            f"  an obligation asks about {obliged} of the {len(unpinned)} code changes no test "
            "caught",
            f"  candidate tests name a file that caught the mutant for {hits} of the {len(named)} "
            f"that have any, of {len(caught)} caught",
        ]
        lines += [
            f"    {commit[:12]} {item['path']}::{item['qualname']}, line {item['lines'][0]}: no "
            f"test caught it, {len(item['obligations'])} obligations"
            for commit, item in unpinned
        ]
        lines += [f"    {item['commit'][:12]} set aside: {item['set_aside']}" for item in aside]
        lines += _not_run(mine)
    return "\n".join(lines)


def _not_run(records: Sequence[Mapping]) -> list[str]:
    """What the suites left out at any of the commits: a mutant none of them could catch."""
    bases = [item["base"] for item in records if item.get("base")]
    skipped = {test: why for base in bases for test, why in base["skipped"].items()}
    reasons = Counter(skipped.values()).most_common()
    files = sorted({path for base in bases for path in base["test_files_not_run"]})
    known = {test for item in records for test in item["known_failures"]}
    failed = sorted(known & {test for base in bases for test in base["failed"]})
    errors = [item for item in records if item.get("analysis_error")]
    unbuilt = sorted({name for item in records for name in item["unbuilt"]})
    unloaded = sorted(
        {
            mutant["path"]
            for item in records
            for mutant in item["mutants"]
            if mutant["outcome"] == "not loaded"
        }
    )
    lines = []
    if reasons:
        said = "; ".join(f"{count}: {why or 'no reason'}" for why, count in reasons)
        lines.append(f"  skipped tests: {said}")
    if most := max((base["deselected"] for base in bases), default=0):
        lines.append(f"  deselected tests: up to {most} a run")
    if files:
        lines.append(f"  test files no suite ran: {', '.join(files)}")
    if unloaded:
        lines.append(f"  files no test loads, unless another copy: {', '.join(unloaded)}")
    if failed:
        lines.append(f"  known failures left out: {', '.join(failed)}")
    if unbuilt:
        lines.append(f"  functions with no mutant built: {', '.join(unbuilt)}")
    lines += [
        f"  {item['commit'][:12]} has no analysis: {item['analysis_error']}" for item in errors
    ]
    return lines


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="measure commits and append them to a JSONL file")
    run.add_argument("commits", nargs="+", metavar="COMMIT", help="revision to measure")
    run.add_argument("--repo", default=".", help="repository of the commits, cloned first")
    run.add_argument("--out", required=True, help="JSONL file each commit is appended to")
    run.add_argument(
        "--suite",
        action="append",
        default=[],
        metavar="PATH",
        help="a test suite, run in a process of its own: name every one the repository has, or "
        "none for what pytest's own settings choose",
    )
    run.add_argument(
        "--runner",
        choices=("pytest", "script"),
        default="pytest",
        help="run each suite with pytest, or as a plain script that exits nonzero when it fails",
    )
    run.add_argument(
        "--python",
        default=sys.executable,
        help="interpreter with the repository's test needs, pytest included",
    )
    run.add_argument(
        "--path",
        action="append",
        default=[],
        metavar="DIR",
        help="directory the tests import the product from, put on PYTHONPATH: needed when the "
        "interpreter has the repository itself installed, or the tests run that copy",
    )
    run.add_argument(
        "--copy",
        action="append",
        default=[],
        metavar="PATH",
        help="path Git does not track that the tests need, such as .venv, copied to the clone",
    )
    run.add_argument(
        "--known-failure",
        action="append",
        default=[],
        metavar="TEST",
        help="test that fails here for a reason of its own, left out of every result",
    )
    run.add_argument("--test-root", action="append", default=None, help="test directory")
    run.add_argument(
        "--mutants",
        type=int,
        default=DEFAULT_MUTANTS,
        help="mutants a commit at most, drawn with the seed, or 0 for every one",
    )
    run.add_argument("--seed", type=int, default=DEFAULT_SEED)
    run.add_argument("--scratch", help="directory for the clone, outside the repositories")
    run.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT_SECONDS,
        help="seconds a run of the suites may take without a mutant",
    )
    report = commands.add_parser("summary", help="summarize JSONL files of commits")
    report.add_argument("paths", nargs="+", type=Path)
    arguments = parser.parse_args(argv)
    if arguments.command == "summary":
        print(summarize(arguments.paths))
        return 0
    arguments.test_root = arguments.test_root or ["tests"]
    if arguments.runner == "script" and not arguments.suite:
        parser.error("--runner script needs at least one --suite")
    return measure(arguments)


if __name__ == "__main__":
    raise SystemExit(main())
