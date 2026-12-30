"""A callable that gains an optional parameter is also asked for the call that passes it.

The call that omits the parameter gives what it gave before, so the code before the change passes its
test, and so does code that takes the parameter and ignores it. It was all that was asked where no
other finding of the callable read the parameter. The call that passes it is asked for there, unless a
test passes it already.
"""

from __future__ import annotations

import textwrap
from collections.abc import Callable
from pathlib import Path

import pytest

from semantic_diff_weaver import evidence_scenarios, service
from semantic_diff_weaver.ast_diff.withheld import REDACTED
from semantic_diff_weaver.call_graph import CallGraph
from semantic_diff_weaver.evidence_scenarios import MAX_QUOTE_CHARS, _names_it, _reading
from semantic_diff_weaver.models import MAX_OBLIGATION_TEXT_CHARS, MAX_OBLIGATION_TITLE_CHARS
from semantic_diff_weaver.service import analyze

Factory = Callable[..., tuple[Path, str, str]]
BEFORE = "def f(a):\n    return a\n"
AFTER = "def f(a, b=None):\n    return a\n"


def _analysis(
    repo_factory: Factory, old: str, new: str, tests: str = "", old_tests: str = ""
) -> dict:
    files = [{"app.py": textwrap.dedent(source)} for source in (old, new)]
    for changed, source in zip(files, (old_tests, tests or old_tests), strict=True):
        if source:
            changed["tests/test_app.py"] = textwrap.dedent(source)
    repo, base, head = repo_factory(*files)
    return analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}
    )


def _asked(result: dict) -> list[dict]:
    return [
        obligation
        for obligation in result["test_obligations"]
        if obligation["title"].startswith("Assert what passing ")
    ]


def test_the_call_that_passes_the_parameter_is_asked_for_second(repo_factory: Factory) -> None:
    omitted, passed = _analysis(repo_factory, BEFORE, AFTER)["test_obligations"]
    assert omitted["title"] == "Verify omitted-input behavior of `f` without `b`"
    assert passed["type"] == "positive"
    assert passed["title"] == "Assert what passing `b` to `f` changes"
    assert passed["given"] == (
        "`b` is passed a value other than its default `None`, which no call written before the "
        "change does"
    )
    assert passed["when"] == "`f` is called"
    assert passed["then"].startswith("What it returns, raises, or leaves is asserted")
    assert passed["behavior_change_ids"] == omitted["behavior_change_ids"]
    assert passed["priority"] < omitted["priority"]


def test_it_quotes_the_changed_code_that_reads_the_parameter(repo_factory: Factory) -> None:
    old = "class C:\n    def __init__(self, a):\n        self.kws = {'a': a}\n"
    new = "class C:\n    def __init__(self, a, name='x'):\n        self.kws = {'a': a, 'name': name}\n"
    [passed] = _asked(_analysis(repo_factory, old, new))
    assert passed["title"] == "Assert what passing `name` to `C.__init__` changes"
    assert passed["given"].endswith(
        "`C.__init__` reads `name` in `self.kws = {'a': a, 'name': name}`"
    )
    assert passed["when"] == "`C` is instantiated"


def test_several_parameters_share_one_obligation(repo_factory: Factory) -> None:
    [passed] = _asked(_analysis(repo_factory, BEFORE, "def f(a, b=None, *, c=0):\n    return a\n"))
    assert passed["title"] == "Assert what passing `b` and `c` to `f` changes"
    assert passed["given"].startswith("`b` and `c` are each passed a value other than its default")


def test_a_default_that_is_withheld_is_not_quoted(repo_factory: Factory) -> None:
    secret = "hunter2-correct-horse"
    new = f"def f(a, password={secret!r}):\n    return a\n"
    result = _analysis(repo_factory, BEFORE, new)
    [passed] = _asked(result)
    assert passed["given"].startswith("`password` is passed a value of its own, which no call")
    assert REDACTED not in passed["given"]
    assert secret not in str(result)


@pytest.mark.parametrize(
    "new",
    [
        pytest.param(
            "def f(a, b=None):\n    if b is None:\n        return a\n    return b\n",
            id="a-condition-tells-it",
        ),
        pytest.param(
            "def f(a, b=()):\n    for item in (*a, *b):\n        yield item\n",
            id="a-loop-runs-over-it",
        ),
        pytest.param(
            "def f(a, b=None):\n    def g(c):\n        if b:\n            return c\n        "
            "return a\n    return a\n",
            id="a-function-nested-in-it-tells-it",
        ),
    ],
)
def test_what_another_obligation_reads_is_not_asked_again(repo_factory: Factory, new: str) -> None:
    old = "def f(a):\n    def g(c):\n        return a\n    return a\n" if "def g" in new else BEFORE
    if "yield" in new:
        old = "def f(a):\n    for item in a:\n        yield item\n"
    result = _analysis(repo_factory, old, new)
    assert any("without `b`" in item["title"] for item in result["test_obligations"])
    assert _asked(result) == []


@pytest.mark.parametrize(
    "signature",
    [
        pytest.param("(a, *rest, **options)", id="only-gathers"),
        pytest.param("(a, b)", id="required"),
        pytest.param("(a: int)", id="only-an-annotation"),
    ],
)
def test_a_signature_that_gained_no_named_optional_parameter_asks_nothing(
    repo_factory: Factory, signature: str
) -> None:
    assert _asked(_analysis(repo_factory, BEFORE, f"def f{signature}:\n    return a\n")) == []


FORWARDED = """
def inner(a{0}):
    return a


def middle(a, **options):
    return inner(a, **options)


def outer(a, **options):
    return middle(a, **options)
"""
CLASSES = """
class Field:
    def __init__(self, a{0}):
        self.a = a

    def load(self, a{0}):
        return a

    @staticmethod
    def made(a{0}):
        return a


class Int(Field):
    pass
"""
# `f` is called by a constructor, whose class a function builds, and by two functions, one of which
# calls the other.
BUILT = """
def f(a{0}):
    return a


class Box:
    def __init__(self, **given):
        self.a = f(1, **given)


def build(**given):
    return Box(**given)


def middle(**given):
    return f(1, **given)


def outer(**given):
    return middle(**given) or f(1, **given)
"""
NESTED = """
class Engine:
    def section(self, a, b=None):
        return a


def register(tools, engine):
    def section(a{0}):
        return a

    tools.append(section)
"""


@pytest.mark.parametrize(
    ("source", "test", "passes"),
    [
        pytest.param(AFTER, "from app import f\ndef test_f():\n    f(1, b=2)\n", True, id="named"),
        pytest.param(AFTER, "from app import f\ndef test_f():\n    f(1, 2)\n", True, id="placed"),
        pytest.param(AFTER, "import app\ndef test_f():\n    app.f(1, b=2)\n", True, id="attribute"),
        pytest.param(
            AFTER, "from app import f as g\ndef test_f():\n    g(1, b=2)\n", True, id="renamed"
        ),
        pytest.param(
            AFTER,
            "from app import f\ndef run(**given):\n    return f(1, b=2)\ndef test_f():\n    run()\n",
            True,
            id="in-a-helper-of-the-file",
        ),
        pytest.param(AFTER, "from app import f\ndef test_f():\n    f(1)\n", False, id="omitted"),
        pytest.param(
            AFTER, "from app import f\ndef test_f():\n    f(*[1], 2)\n", False, id="unpacked"
        ),
        pytest.param(
            AFTER,
            "from app import f\ndef test_f():\n    f(1, **{'b': 2})\n",
            False,
            id="unpacked-by-name",
        ),
        pytest.param(
            AFTER,
            "from app import f\ndef test_f():\n    f(1)\n    print(1, b=2)\n",
            False,
            id="to-something-else",
        ),
        pytest.param(
            "def f(a, *, b=None):\n    return a\n",
            "from app import f\ndef test_f():\n    f(1, 2)\n",
            False,
            id="placed-where-only-a-keyword-passes",
        ),
        pytest.param(
            FORWARDED, "import app\ndef test_f():\n    app.middle(1, b=2)\n", True, id="to-a-caller"
        ),
        pytest.param(
            FORWARDED,
            "import app\ndef test_f():\n    app.outer(1, b=2)\n",
            True,
            id="to-a-caller-s-caller",
        ),
        pytest.param(
            FORWARDED,
            "import app\ndef test_f():\n    app.outer(1, 2)\n",
            False,
            id="placed-in-a-call-to-a-caller",
        ),
        pytest.param(
            BUILT,
            "import app\ndef test_f():\n    app.build(b=2)\n",
            True,
            id="to-what-builds-a-class-that-calls-it",
        ),
        pytest.param(
            BUILT,
            "import app\ndef test_f():\n    app.outer(b=2)\n",
            True,
            id="to-a-caller-reached-by-two-ways",
        ),
        pytest.param(
            AFTER,
            "import pytest\nfrom app import f\n@pytest.mark.parametrize('call', [f])\n"
            "def test_f(call):\n    call(1, b=2)\n",
            True,
            id="to-what-the-test-is-parametrized-with",
        ),
        pytest.param(
            NESTED,
            "from app import Engine\ndef test_f():\n    Engine().section(1, b=2)\n",
            False,
            id="to-a-namesake-of-a-nested-function",
        ),
    ],
)
def test_a_parameter_a_test_passes_is_not_asked_for(
    repo_factory: Factory, source: str, test: str, passes: bool
) -> None:
    old, new = (
        (BEFORE, source) if "{0}" not in source else (source.format(""), source.format(", b=None"))
    )
    result = _analysis(repo_factory, old, new, test)
    assert any("without `b`" in item["title"] for item in result["test_obligations"])
    assert bool(_asked(result)) is not passes


@pytest.mark.parametrize(
    ("call", "left"),
    [
        ("Field(1, b=2)", {"Field.load", "Field.made"}),
        ("Field(1, 2)", {"Field.load", "Field.made"}),
        ("Int(1, b=2)", {"Field.load", "Field.made"}),
        ("Int(1).load(1, 2)", {"Field.__init__", "Field.made"}),
        ("Field.made(1, 2)", {"Field.__init__", "Field.load"}),
        ("Field.made(1)", {"Field.__init__", "Field.load", "Field.made"}),
    ],
)
def test_a_class_s_callables_are_told_apart(
    repo_factory: Factory, call: str, left: set[str]
) -> None:
    """A constructor is called by its class's name, or by an heir's, and a method's receiver takes no
    place among the arguments of a call, as a static method has none."""
    old, new = CLASSES.format(""), CLASSES.format(", b=None")
    test = f"from app import Field, Int\ndef test_f():\n    {call}\n"
    asked = {
        item["title"].split("`")[3] for item in _asked(_analysis(repo_factory, old, new, test))
    }
    assert asked == left


def test_only_the_change_s_own_tests_speak_for_what_they_are_handed(repo_factory: Factory) -> None:
    """A fixture's name says not what it makes: an old test's `client(b=2)` is of something else."""
    test = "from app import f\ndef test_f(client):\n    client(1, b=2)\n"
    assert _asked(_analysis(repo_factory, BEFORE, AFTER, test)) == []
    [_] = _asked(_analysis(repo_factory, BEFORE, AFTER, old_tests=test))


def test_no_call_of_the_tests_is_read_where_no_callable_gained_one(
    repo_factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refused(*_: object) -> None:
        raise AssertionError("the tests' calls were read")

    monkeypatch.setattr(service, "passed_in", refused)
    test = "from app import f\ndef test_f():\n    f(1)\n"
    assert _analysis(repo_factory, BEFORE, "def f(a):\n    return a + 1\n", test)["success"]


def test_the_walk_to_what_hands_an_argument_on_is_bounded(
    repo_factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A hostile module may hold thousands of callables that gained a parameter, and thousands more
    that call them all: the graph is asked of each symbol once, and each takes in a few callers."""
    count = 12
    callables = "".join(f"def f{n}(a{{0}}):\n    return a\n" for n in range(count))
    every = "".join(f"    f{n}(a)\n" for n in range(count))
    callers = "".join(f"def user{n}(a, **k):\n    hub(a)\n" for n in range(40))
    source = f"{callables}def hub(a):\n{every}{callers}"
    test = "import app\ndef test_f():\n    app.user39(1, b=2)\n"
    asked: list[tuple[str, str]] = []
    calling = CallGraph.calling

    def counting(self: CallGraph, node: tuple[str, str]) -> frozenset[tuple[str, str]]:
        asked.append(node)
        return calling(self, node)

    monkeypatch.setattr(CallGraph, "calling", counting)
    old, new = source.format(""), source.format(", b=None")
    assert _asked(_analysis(repo_factory, old, new, test)) == []
    assert len(asked) == len(set(asked)) == count + 1 + 40

    asked.clear()
    monkeypatch.setattr(evidence_scenarios, "MAX_FORWARDING_SYMBOLS", 5)
    assert len(_asked(_analysis(repo_factory, old, new, test))) == count
    assert len(asked) == len(set(asked)) <= count + 5


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("self.kws = {'b': b}", "self.kws = {'b': b}"),
        ("for item in b", "for item in b"),
        ("get(a, b=1)", None),
        ("a.b", None),
        ("b = 1", None),
        ("get(b", None),
        ("(" * 5_000 + "b" + ")" * 5_000, None),
    ],
)
def test_only_code_that_reads_the_parameter_is_quoted(text: str, shown: str | None) -> None:
    assert _reading(text, "b") == shown


def test_long_code_is_cut_around_the_parameter() -> None:
    text = f"get({', '.join(f'argument_{n}' for n in range(40))}, b)"
    shown = _reading(text, "b")
    assert shown is not None
    assert shown.startswith("…")
    assert shown.endswith(", b)")
    assert len(shown) <= MAX_QUOTE_CHARS


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("`f` now tests `b is None`", True),
        ("`f` now calls `get(a, b=b)`", True),
        ("`f` now tests `b == 1`", True),
        ("`f` now calls `get(a, b=1)`", False),
        ("`f` now returns `a.b`", False),
        ("`f` now returns `'b'`", False),
        ("`f` runs b", False),
    ],
)
def test_an_obligation_names_a_parameter_only_in_code_that_reads_it(text: str, names: bool) -> None:
    assert _names_it(text, "b") is names


@pytest.mark.parametrize(
    ("count", "width"),
    [
        pytest.param(300, 5, id="many"),
        pytest.param(60, 900, id="many-and-long"),
        pytest.param(1, 6_000, id="one-past-every-limit"),
    ],
)
def test_names_past_the_obligation_s_lengths_do_not_end_the_analysis(
    repo_factory: Factory, count: int, width: int
) -> None:
    names = [f"{'p' * width}{index}" for index in range(count)]
    old = "class C:\n    def __init__(self, a):\n        self.kws = {'a': a}\n"
    new = (
        f"class C:\n    def __init__(self, a, {', '.join(f'{name}=None' for name in names)}):\n"
        f"        self.kws = {{'a': a, 'z': {names[0]}}}\n"
    )
    [passed] = _asked(_analysis(repo_factory, old, new))
    assert len(passed["title"]) <= MAX_OBLIGATION_TITLE_CHARS
    assert len(passed["given"]) <= MAX_OBLIGATION_TEXT_CHARS
