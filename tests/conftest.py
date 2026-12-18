from __future__ import annotations

import os
import shutil
import subprocess
import time
from collections.abc import Callable, Iterable, Mapping
from datetime import datetime
from pathlib import Path

import pytest

from semantic_diff_weaver.ast_diff import limits
from semantic_diff_weaver.path_policy import ALLOWED_ROOTS_ENV

# Identity supplied through the environment so repositories need no `git config` child processes.
GIT_ENVIRONMENT = {
    "GIT_AUTHOR_NAME": "Semantic Diff Tests",
    "GIT_AUTHOR_EMAIL": "tests@example.invalid",
    "GIT_COMMITTER_NAME": "Semantic Diff Tests",
    "GIT_COMMITTER_EMAIL": "tests@example.invalid",
}
# Written straight into the repository config so the analyzer's own Git calls inherit it too.
REPOSITORY_CONFIG = "[core]\n\tautocrlf = false\n"


@pytest.fixture(autouse=True)
def authorized_test_roots(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Authorize the workspace plus the whole pytest temp root, including shared corpora."""
    roots = os.pathsep.join(
        (str(Path.cwd().resolve()), str(tmp_path_factory.getbasetemp().resolve()))
    )
    monkeypatch.setenv(ALLOWED_ROOTS_ENV, roots)


def git(repo: Path, *arguments: str) -> str:
    executable = shutil.which("git")
    if executable is None:
        pytest.skip("Git is unavailable")
    completed = subprocess.run(
        # A commit or a merge would otherwise start Git's maintenance as a process of its own,
        # which finds nothing to do in a repository this small.
        [executable, "-c", "maintenance.auto=false", *arguments],
        cwd=repo,
        capture_output=True,
        check=True,
        encoding="utf-8",
        errors="strict",
        shell=False,
        env={**os.environ, **GIT_ENVIRONMENT},
    )
    return completed.stdout.strip()


def _quoted(path: str) -> str:
    """A path as `git fast-import` reads it whatever it holds: C-style, in double quotes."""
    escaped = path.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def _import_commits(
    repo: Path,
    old_files: Mapping[str, str],
    new_files: Mapping[str, str],
    removed: Iterable[str],
) -> tuple[str, str]:
    """Commit `base` and then `head` on the current branch, with the trees `git add --all` and
    `git commit` would give the files written, and return both commits.

    One `git fast-import` does it all. Committing each revision took four processes: `add`,
    `commit`, the maintenance a commit starts, and `rev-parse`. A Git process costs about 20 ms
    more on CI's macOS runner than on Ubuntu, and about 35 ms more on Windows."""
    executable = shutil.which("git")
    if executable is None:
        pytest.skip("Git is unavailable")
    branch = (repo / ".git" / "HEAD").read_text(encoding="utf-8").removeprefix("ref: ").strip()
    when = f"{int(time.time())} {datetime.now().astimezone().strftime('%z')}"
    stream = bytearray()

    def line(text: str) -> None:
        stream.extend(f"{text}\n".encode())

    def data(content: bytes) -> None:
        stream.extend(b"data %d\n%s\n" % (len(content), content))

    revisions = ((1, "base", old_files, ()), (2, "head", new_files, removed))
    for mark, message, files, deleted in revisions:
        line(f"commit {branch}")
        line(f"mark :{mark}")
        for role in ("AUTHOR", "COMMITTER"):
            name, email = GIT_ENVIRONMENT[f"GIT_{role}_NAME"], GIT_ENVIRONMENT[f"GIT_{role}_EMAIL"]
            line(f"{role.lower()} {name} <{email}> {when}")
        data(f"{message}\n".encode())
        if mark == 2:
            line("from :1")
        for relative in deleted:
            line(f"D {_quoted(relative)}")
        for relative, text in files.items():
            line(f"M 100644 inline {_quoted(relative)}")
            data(text.encode("utf-8"))
    line("get-mark :1")
    line("get-mark :2")
    line("done")
    # Below 100 objects fast-import would unpack its pack into loose objects, in a child process.
    completed = subprocess.run(
        [executable, "-c", "fastimport.unpackLimit=0", "fast-import", "--quiet", "--done"],
        cwd=repo,
        input=bytes(stream),
        capture_output=True,
        check=True,
        shell=False,
        env={**os.environ, **GIT_ENVIRONMENT},
    )
    base, head = completed.stdout.decode("ascii").split()
    return base, head


def _write(repo: Path, files: Mapping[str, str]) -> None:
    for relative, text in files.items():
        path = repo / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="")


def _repository_creator(root: Path, template: Path) -> Callable[..., tuple[Path, str, str]]:
    counter = 0

    def create(
        old_files: dict[str, str],
        new_files: dict[str, str],
        *,
        remove: tuple[str, ...] = (),
    ) -> tuple[Path, str, str]:
        nonlocal counter
        counter += 1
        repo = root / f"repo-{counter}"
        repo.mkdir()
        shutil.copytree(template, repo / ".git")
        _write(repo, old_files)
        removed = []
        for relative in remove:
            path = repo / relative
            if path.exists():
                path.unlink()
                removed.append(relative)
        _write(repo, new_files)
        base, head = _import_commits(repo, old_files, new_files, removed)
        # The index, which fast-import leaves alone, as `git add` would have left it.
        git(repo, "reset", "-q")
        return repo, base, head

    return create


class PassingTime:
    """The clock and the processor time a `Deadline` reads, which pass only as a test says."""

    def __init__(self) -> None:
        self.clock = self.processor = 0.0
        self.processor_reads = 0

    def work(self, seconds: float) -> None:
        """The thread runs for so long."""
        self.processor += seconds
        self.clock += seconds

    def wait(self, seconds: float) -> None:
        """The machine runs something else for so long."""
        self.clock += seconds

    def monotonic(self) -> float:
        return self.clock

    def thread_time(self) -> float:
        self.processor_reads += 1
        return self.processor


@pytest.fixture
def passing_time(monkeypatch: pytest.MonkeyPatch) -> PassingTime:
    stopped = PassingTime()
    monkeypatch.setattr(limits, "time", stopped)
    return stopped


@pytest.fixture(scope="session")
def git_template(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The `.git` of an empty repository, which every repository a factory builds is a copy of,
    so that none needs a `git init` process of its own."""
    root = tmp_path_factory.mktemp("git-template")
    git(root, "init", "-q")
    config = root / ".git" / "config"
    config.write_text(config.read_text(encoding="utf-8") + REPOSITORY_CONFIG, encoding="utf-8")
    return root / ".git"


@pytest.fixture
def repo_factory(tmp_path: Path, git_template: Path) -> Callable[..., tuple[Path, str, str]]:
    return _repository_creator(tmp_path, git_template)


@pytest.fixture(scope="module")
def module_repo_factory(
    tmp_path_factory: pytest.TempPathFactory, git_template: Path
) -> Callable[..., tuple[Path, str, str]]:
    """Build repositories once per module for corpus suites that would otherwise rebuild them."""
    return _repository_creator(tmp_path_factory.mktemp("corpus"), git_template)
