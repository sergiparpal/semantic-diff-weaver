"""The inverse-mutant measurement, end to end on small repositories: what each changed function's
old code does to the tests, and what a commit whose tests do not all run says instead."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pytest

from scripts.inverse_mutants import Bench, check_arguments, main, plan

# Each commit's suites run once, and once a mutant, in child processes a Windows runner starts
# slowly.
pytestmark = pytest.mark.timeout(180)

OLD_SHOP = {
    "shop/__init__.py": "",
    "shop/money.py": (
        "def total(items):\n    return sum(items)\n\n\n"
        "def label(value):\n    return f'{value} EUR'\n\n\n"
        "def described():\n    'Old words.'\n    return 1\n\n\n"
        "def same(a):\n    return a+1\n"
    ),
    "shop/early.py": "NAME = 'a'\n\n\ndef names():\n    return [NAME]\n\n\nALL = names()\n",
    "shop/unread.py": "def lonely():\n    return 1\n",
    "tests/test_money.py": (
        "import pytest\n\nfrom shop.money import described, total\n\n\n"
        "def test_total():\n    assert total([1, 2]) == 3\n\n\n"
        "def test_described():\n    assert described() == 1\n\n\n"
        "@pytest.mark.skip(reason='needs a printer')\ndef test_label():\n    raise SystemExit\n"
    ),
    "tests/test_early.py": "from shop import early\n\n\ndef test_all():\n    assert early.ALL\n",
    "tools/test_tool.py": "def test_tool():\n    assert True\n",
}
NEW_SHOP = {
    "shop/money.py": (
        "def total(items):\n    return sum(items) + 1\n\n\n"
        "def label(value):\n    return f'{value:.2f} EUR'\n\n\n"
        "def described():\n    'New words.'\n    return 1\n\n\n"
        "def same(a):\n    return a + 1\n\n\n"
        "def fresh():\n    return 2\n\n\n"
        "def unrun():\n    return 3\n"
    ),
    "shop/early.py": "def names():\n    return ['a']\n\n\nALL = names()\n",
    "shop/unread.py": "def lonely():\n    return 2\n",
    "tests/test_money.py": (
        OLD_SHOP["tests/test_money.py"].replace("== 3", "== 4").replace("total\n", "fresh, total\n")
        + "\n\ndef test_fresh():\n    assert fresh() == 2\n"
    ),
}


def _records(tmp_path: Path) -> list[dict]:
    text = (tmp_path / "out.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines()]


def _run(repo: Path, tmp_path: Path, *arguments: str) -> int:
    paths = ["--out", str(tmp_path / "out.jsonl"), "--scratch", str(tmp_path / "scratch")]
    return main(["run", "--repo", str(repo), "--mutants", "0", *paths, *arguments])


def _outcomes(record: dict) -> dict[str, str]:
    return {mutant["qualname"]: mutant["outcome"] for mutant in record["mutants"]}


def test_each_function_a_commit_changed_is_put_back_under_its_tests(
    repo_factory, tmp_path: Path, capsys
) -> None:
    repo, base, head = repo_factory(OLD_SHOP, NEW_SHOP)
    assert _run(repo, tmp_path, "--suite", "tests", "HEAD", head) == 0
    (record,) = _records(tmp_path)
    assert (record["commit"], record["parent"], record["set_aside"]) == (head, base, None)
    mutants = {mutant["qualname"]: mutant for mutant in record["mutants"]}
    assert _outcomes(record) == {
        "names": "broken",
        "total": "killed",
        "label": "survived",
        "described": "survived",
        "fresh": "killed",
        "unrun": "survived",
        "lonely": "not loaded",
    }
    assert mutants["total"]["killed_by"] == ["tests/test_money.py::test_total"]
    assert mutants["fresh"]["killed_by"] == ["tests/test_money.py::test_fresh"]
    assert mutants["fresh"]["killed_in"] == ["tests/test_money.py"]
    assert [name for name, mutant in mutants.items() if mutant["docstring_only"]] == ["described"]
    assert [name for name, mutant in mutants.items() if mutant["kind"] == "added"] == [
        "fresh",
        "unrun",
    ]
    # The analysis is of the commit itself, so a change no test catches has its obligation.
    assert record["analysis_error"] is None
    assert mutants["label"]["obligations"] and mutants["total"]["obligations"]
    assert mutants["total"]["candidate_files"] == ["tests/test_money.py"]
    assert mutants["described"]["obligations"] == []
    run = record["base"]
    assert (run["status"], run["tests"], run["failed"]) == ("ok", 4, [])
    assert run["skipped"] == {"tests/test_money.py::test_label": "needs a printer"}
    assert run["test_files_not_run"] == ["tools/test_tool.py"]
    # The clone goes, and a second run measures no commit again.
    assert list((tmp_path / "scratch").iterdir()) == [] or sys.platform == "win32"
    assert _run(repo, tmp_path, "--suite", "tests", head) == 0
    assert len(_records(tmp_path)) == 1
    capsys.readouterr()
    assert main(["summary", str(tmp_path / "out.jsonl")]) == 0
    summary = capsys.readouterr().out
    assert summary.startswith(f"{repo.name}: 1 commits, 0 set aside\n  code changed: 4, 1 caught")
    assert "shop/money.py::label, line 5: no test caught it" in summary


ONE = {
    "mod.py": "def f():\n    return 1\n",
    "tests/test_mod.py": (
        "import sys\nfrom pathlib import Path\n\nROOT = Path(__file__).resolve().parents[1]\n"
        "sys.path.insert(0, str(ROOT))\nimport mod\n\n\ndef test_f():\n    assert mod.f() == 1\n"
    ),
}
TWO = {
    "mod.py": "def f():\n    return 2\n",
    "tests/test_mod.py": ONE["tests/test_mod.py"].replace("== 1", "== 2"),
}


def test_a_commit_whose_tests_already_fail_says_nothing_until_the_failure_is_known(
    repo_factory, tmp_path: Path
) -> None:
    # The test reads a file Git does not track, as a virtual environment is.
    needs = (
        "\n\ndef test_needs():\n    assert (ROOT / 'local' / 'kept.txt').read_text() == 'here'\n"
        "    assert mod.f() == 2\n"
    )
    new = {**TWO, "tests/test_mod.py": TWO["tests/test_mod.py"] + needs}
    repo, _, _ = repo_factory({**ONE, ".gitignore": "local/\n"}, new)
    (repo / "local").mkdir()
    (repo / "local" / "kept.txt").write_text("here", encoding="utf-8")
    assert _run(repo, tmp_path, "HEAD") == 0
    (aside,) = _records(tmp_path)
    failure = "tests/test_mod.py::test_needs"
    assert aside["set_aside"] == f"1 failed before any mutant: {failure}"
    assert (aside["base"]["failed"], aside["mutants"]) == ([failure], [])
    # Set aside, it is measured again: without the test that cannot pass here, and with its file.
    assert _run(repo, tmp_path, "--known-failure", failure, "HEAD") == 0
    (_, known) = _records(tmp_path)
    assert known["mutants"][0]["killed_by"] == ["tests/test_mod.py::test_f"]
    (tmp_path / "out.jsonl").unlink()
    assert _run(repo, tmp_path, "--copy", "./local", "HEAD") == 0
    (whole,) = _records(tmp_path)
    assert whole["base"]["failed"] == []
    assert whole["mutants"][0]["killed_by"] == ["tests/test_mod.py::test_f", failure]


def test_each_suite_runs_in_a_process_of_its_own_from_a_clean_checkout(
    repo_factory, tmp_path: Path
) -> None:
    # Two files of one name, which a single pytest process would not collect together, and a
    # second suite that fails where a run left its file behind.
    hooks = (
        "from pathlib import Path\n\nROOT = Path(__file__).resolve().parents[2]\n\n\n"
        "def test_text():\n    assert 'return 2' in (ROOT / 'mod.py').read_text()\n\n\n"
        "def test_leaves_a_file():\n    with (ROOT / 'left.txt').open('x') as left:\n"
        "        left.write('x')\n"
    )
    old = {**ONE, "tests/test_mod.py": "def test_nothing():\n    assert True\n"}
    new = {"mod.py": TWO["mod.py"], "hooks/tests/test_mod.py": hooks}
    repo, _, _ = repo_factory(old, new)
    assert _run(repo, tmp_path, "--suite", "tests", "HEAD") == 0
    (alone,) = _records(tmp_path)
    # With one suite the change looks untested, and the record names the file that was left out.
    assert _outcomes(alone) == {"f": "not loaded"}
    assert alone["base"]["test_files_not_run"] == ["hooks/tests/test_mod.py"]
    (tmp_path / "out.jsonl").unlink()
    # A suite that the commit does not have yet is in no run of it.
    (repo / "later").mkdir()
    suites = ["--suite", "tests", "--suite", "hooks/tests", "--suite", "later"]
    assert _run(repo, tmp_path, *suites, "HEAD") == 0
    (both,) = _records(tmp_path)
    assert both["mutants"][0]["killed_by"] == ["hooks/tests/test_mod.py::test_text"]
    assert (both["base"]["tests"], both["base"]["test_files_not_run"]) == (3, [])


def test_a_suite_of_scripts_runs_each_one_as_a_test(repo_factory, tmp_path: Path) -> None:
    script = "from mod import f\n\nassert f() == {}\n"
    repo, _, _ = repo_factory(
        {**ONE, "check_mod.py": script.format(1)}, {**TWO, "check_mod.py": script.format(2)}
    )
    arguments = ["--runner", "script", "--suite", "check_mod.py"]
    assert _run(repo, tmp_path, *arguments, "HEAD") == 0
    (record,) = _records(tmp_path)
    assert record["base"]["tests"] == 1
    assert record["mutants"][0]["killed_by"] == ["check_mod.py"]


def test_a_commit_s_mutants_come_from_the_product_files_it_adds_changes_or_renames(
    repo_factory,
) -> None:
    body = "".join(f"def f{number}():\n    return {number}\n" for number in range(9))
    old = {
        "shop/old.py": body,
        "shop/gone.py": "def gone(): pass\n",
        "shop/odd.py": "def odd(): return 1\n",
        "checks/helper.py": "def helper(): return 1\n",
        "notes.txt": "def f(): pass\n",
    }
    new = {
        "shop/new.py": body.replace("return 4", "return 40"),
        "shop/odd.py": "def odd(: return 1\n",
        "shop/added.py": "class A:\n    def f(self): return 1\n",
        "checks/helper.py": "def helper(): return 2\n",
        "shop/test_new.py": "def test_new(): pass\n",
        "notes.txt": "def f(): return 1\n",
    }
    repo, base, head = repo_factory(old, new, remove=("shop/old.py", "shop/gone.py"))
    made, unbuilt = plan(repo, base, head, ["checks"])
    # A renamed file keeps its functions, so only the one that changed is put back.
    assert [(mutant.path, mutant.qualname, mutant.kind) for mutant, _ in made] == [
        ("shop/added.py", "A.f", "added"),
        ("shop/new.py", "f4", "changed"),
    ]
    assert made[1][1] == body
    # A file that does not parse makes none, and the record says so.
    assert unbuilt == ["shop/odd.py"]
    assert "checks/helper.py" in {mutant.path for mutant, _ in plan(repo, base, head, ["t"])[0]}


def test_a_root_commit_has_no_old_code(repo_factory, tmp_path: Path, capsys) -> None:
    repo, base, _ = repo_factory(ONE, TWO)
    assert _run(repo, tmp_path, base) == 0
    assert f"{base[:12]}: no parent, so no old code" in capsys.readouterr().err
    assert not (tmp_path / "out.jsonl").exists()


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (["nowhere"], "nowhere names no commit of"),
        # A revision is never read as one of Git's own options.
        (["--", "--all"], "--all names no commit of"),
        (["--suite", "test", "HEAD"], "holds no test"),
        (["--copy", ".venv", "HEAD"], "holds no .venv"),
        (["--path", "../other", "HEAD"], "../other must be a path inside the repository"),
        (["--python", "no-such-python", "HEAD"], "no-such-python cannot import pytest"),
    ],
)
def test_a_measurement_that_could_not_run_stops_before_it_clones(
    repo_factory, tmp_path: Path, monkeypatch, arguments: list[str], message: str
) -> None:
    def cloned(*_: object) -> None:
        raise AssertionError("cloned")

    monkeypatch.setattr(Bench, "__init__", cloned)
    repo, _, _ = repo_factory(ONE, TWO)
    with pytest.raises(SystemExit) as stopped:
        _run(repo, tmp_path, *arguments)
    assert message in str(stopped.value)


def test_the_clone_is_never_inside_a_repository(repo_factory, tmp_path: Path) -> None:
    repo, _, _ = repo_factory(ONE, TWO)
    out = ["--out", str(tmp_path / "out.jsonl"), "--scratch", str(repo / "scratch")]
    with pytest.raises(SystemExit, match="--scratch must be outside the repositories"):
        main(["run", "--repo", str(repo), *out, "HEAD"])
    assert not (repo / "scratch").exists()


def test_a_suite_that_has_moved_is_still_one_of_an_older_commit(
    repo_factory, tmp_path: Path
) -> None:
    moved = {"checks/test_mod.py": ONE["tests/test_mod.py"]}
    repo, base, head = repo_factory(ONE, moved, remove=("tests/test_mod.py",))
    # Git tracks no folder, so `tests` is only at the commit that still has a file in it.
    (repo / "tests").rmdir()
    arguments = argparse.Namespace(
        copy=[], path=[], suite=["tests"], runner="pytest", python=sys.executable
    )
    check_arguments(arguments, repo, tmp_path, [head, base])
    with pytest.raises(SystemExit, match="holds no tests"):
        check_arguments(arguments, repo, tmp_path, [head])
