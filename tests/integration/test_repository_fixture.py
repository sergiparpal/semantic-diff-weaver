"""The repository fixture builds its two commits in one `git fast-import`, not with `git add` and
`git commit`, which took four processes a commit. What it leaves must be what those would have."""

from __future__ import annotations

from tests.conftest import git


def test_the_fixture_commits_what_it_writes_as_committing_it_would(repo_factory) -> None:
    repo, base, head = repo_factory(
        {"kept.py": "a = 1\r\n", "gone.py": "b = 1\n", "dir/año 'one'.py": "c = 1\n"},
        {"kept.py": "a = 2\r\n", "new/empty.py": "", "gone.py.bak": "b = 1\n"},
        remove=("gone.py",),
    )
    assert git(repo, "rev-parse", f"{head}^") == base
    assert git(repo, "log", "--format=%s %an <%ae>").splitlines() == [
        "head Semantic Diff Tests <tests@example.invalid>",
        "base Semantic Diff Tests <tests@example.invalid>",
    ]
    listed = {
        commit: git(repo, "ls-tree", "-r", "-z", "--name-only", commit).split("\0")[:-1]
        for commit in (base, head)
    }
    assert listed[base] == ["dir/año 'one'.py", "gone.py", "kept.py"]
    assert listed[head] == ["dir/año 'one'.py", "gone.py.bak", "kept.py", "new/empty.py"]
    # Each blob is the bytes written, line endings included, and so is the working tree.
    for path in listed[head]:
        assert git(repo, "rev-parse", f"{head}:{path}") == git(repo, "hash-object", "--", path)
    assert not (repo / "gone.py").exists()
    # The index is the head's, as `git add` leaves it: nothing staged, changed, or untracked.
    assert git(repo, "status", "--porcelain", "--untracked-files=all") == ""
