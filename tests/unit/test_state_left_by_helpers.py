"""A private callable added that returns nothing, but changes state that outlives the call, keeps an
obligation of its own.

The out-of-sample judgment of 2026-12-08 found two such helpers joined to another symbol's
obligation, which a test could pass while the helper did its own work wrong: burgess's
`KGEngine._record_reads_after_write`, which notes in `self._reads_recorded` the sections it
records as read, and adaptive-policy-compilation's `Builder._keep`, which clears a cache its
callers hand it from their own instance once it is full. A helper filling a list its caller makes
and returns, as `Builder._decide` does, stays with that caller's obligation, which was judged right.
"""

from __future__ import annotations

import ast

import pytest

from semantic_diff_weaver.ast_diff import analyze_ast, limits, module_references
from semantic_diff_weaver.ast_diff.extract import callable_exits, extract_symbols
from semantic_diff_weaver.call_graph import CallGraph
from semantic_diff_weaver.config import WeaverConfig
from semantic_diff_weaver.evidence_scenarios import (
    Change,
    _left,
    _left_parameters,
    _left_text,
    changes_by_evidence,
    contexts_of,
)
from semantic_diff_weaver.models import (
    BehaviorChange,
    Origin,
    Presentation,
    RiskLabel,
    ScoreExplanation,
)
from semantic_diff_weaver.obligations import generate_obligations
from semantic_diff_weaver.semantic_candidates import build_candidates
from semantic_diff_weaver.source import SourceHunk, SourceRevisionPair
from semantic_diff_weaver.source_layout import package_of, source_roots

WIDE_HUNK = SourceHunk(id="hunk-001", old_start=1, old_count=400, new_start=1, new_count=400)


def _left_by(source: str):
    function = ast.parse(source).body[0]
    assert isinstance(function, ast.FunctionDef)
    found = callable_exits(function)
    return found.left, found.left_total, found.left_parameters


def test_what_a_method_leaves_on_its_instance_and_its_parameters_is_recorded() -> None:
    source = (
        "def record(self, cache, key, *rest, out=None, **options):\n"
        "    self.count += 1\n"
        "    if key in cache:\n"
        "        del self._items[key]\n"
        "    self._seen.update(rest)\n"
        "    self._queue.items.append(key)\n"
        "    cache[key] = self.count\n"
        "    for item in rest:\n"
        "        out.append(item)\n"
        "    cache.clear()\n"
        "    self.close()\n"
        "    self._log.info('kept')\n"
        "    rest.append(key)\n"
        "    options.pop('x')\n"
        "    def inner(box):\n"
        "        box.clear()\n"
        "    return None\n"
    )
    assert _left_by(source) == (
        (
            ("set", "self.count", "self.count", ()),
            ("delete", "self._items", "self._items[key]", (("if", "key in cache"),)),
            ("call", "self._seen", "self._seen.update(...)", ()),
            ("call", "self._queue", "self._queue.items.append(...)", ()),
            ("set", "cache", "cache[key]", ()),
            ("call", "out", "out.append(...)", (("for", "rest"),)),
        ),
        7,
        (("cache", 0), ("out", -1)),
    )


def test_a_container_method_called_on_the_instance_itself_is_its_own_code() -> None:
    """A class inheriting from a container, as `class Registry(dict)` does, changes itself by
    calling `self.clear()` or `self.update(...)`, which run methods of its own that it may
    override: what they leave is their code's to say. `self._seen.clear()` changes a container
    the instance holds, and is kept."""
    source = (
        "def reset(self, extra):\n"
        "    self.clear()\n"
        "    self.update(extra)\n"
        "    self._seen.clear()\n"
        "    return None\n"
    )
    assert _left_by(source) == ((("call", "self._seen", "self._seen.clear()", ()),), 1, ())


def test_a_parameter_the_code_binds_anew_leaves_nothing_changed() -> None:
    source = (
        "def fill(cache, rows):\n"
        "    cache = dict(cache)\n"
        "    cache['n'] = len(rows)\n"
        "    rows.sort()\n"
        "    return cache\n"
    )
    assert _left_by(source) == ((("call", "rows", "rows.sort()", ()),), 1, (("rows", 1),))


def test_a_function_without_an_instance_and_a_generator_leave_only_what_they_are_handed() -> None:
    assert _left_by("def show(x):\n    self.y = x\n    return x\n") == ((), 0, ())
    assert _left_by("def rows(self):\n    self.n = 1\n    yield 1\n") == ((), 0, ())
    # A class method's class outlives the call as an instance does.
    assert _left_by("def register(cls, name):\n    cls.names[name] = 1\n") == (
        (("set", "cls.names", "cls.names[name]", ()),),
        1,
        (),
    )


def test_at_most_a_bounded_number_of_changes_is_kept_and_all_are_counted() -> None:
    count = limits.MAX_LEFT_CHANGES + 3
    body = "".join(f"    self.items.append({index})\n" for index in range(count))
    left, total, _ = _left_by(f"def many(self):\n{body}")
    assert len(left) == limits.MAX_LEFT_CHANGES
    assert total == count


def test_a_method_s_snapshot_keeps_what_it_leaves() -> None:
    symbols = {
        item.qualified_name: item
        for item in extract_symbols(
            "class Box:\n    def _keep(self, cache, key):\n        cache[key] = 1\n"
        )
    }
    assert symbols["Box._keep"].left == (("set", "cache", "cache[key]", ()),)
    assert symbols["Box._keep"].left_total == 1
    assert symbols["Box._keep"].left_parameters == (("cache", 0),)
    assert symbols["Box"].left == ()


def _added_delta(added: str):
    base = '"""Tools."""\n'
    (delta,) = [
        delta
        for delta in analyze_ast(
            [
                SourceRevisionPair(
                    path="m.py",
                    old_path="m.py",
                    new_path="m.py",
                    hunks=(WIDE_HUNK,),
                    old_text=base,
                    new_text=base + added,
                )
            ]
        ).deltas
        if delta.kind == "symbol_added"
    ]
    return delta


def test_an_added_callable_s_delta_says_what_it_leaves_only_when_it_leaves_something() -> None:
    delta = _added_delta("def keep(cache, key):\n    if key:\n        cache[key] = 1\n")
    assert delta.metadata["left"] == [["set", "cache", "cache[key]", [["if", "key"]]]]
    assert delta.metadata["left_total"] == 1
    assert delta.metadata["left_parameters"] == [["cache", 0]]
    assert "left" not in _added_delta("def quiet(x):\n    return x\n").metadata


def test_a_change_left_out_of_shape_is_dropped() -> None:
    assert _left("not a list") == ()
    assert _left(
        [
            ["set", "cache", "cache[key]", [["if", "key"]]],
            ["sets", "cache", "cache[key]", []],
            ["set", "", "cache[key]", []],
            ["set", "cache", "cache[key]", "no path"],
            ["set", "cache"],
            "junk",
        ]
    ) == (("set", "cache", "cache[key]", (("if", "key"),)),)
    assert _left_parameters("junk") == ()
    assert _left_parameters([["cache", 0], ["out", -1], ["x", -2], ["y", True], [1, 0]]) == (
        ("cache", 0),
        ("out", -1),
    )


def test_a_method_records_the_arguments_that_hand_on_its_own_instance() -> None:
    source = (
        "class Builder:\n"
        "    def decisions(self, n, out):\n"
        "        self._keep(self._dec, n, out, cache=self._caches[n], other=out)\n"
        "        _fill(self, *self.rows, self.tail)\n"
        "        return _plain(n)\n"
        "def free(self):\n"
        "    return _keep(self._dec)\n"
    )
    symbols = module_references(source, package="pkg").symbols
    assert symbols["Builder.decisions"].state_arguments == {
        ("_keep", "0"),
        ("_keep", "cache"),
        ("_fill", "0"),
    }
    assert symbols["free"].state_arguments == frozenset()


def _graph(sources: dict[str, str]) -> CallGraph:
    roots = source_roots(sources)
    modules = {
        path: module_references(source, package_of(path, roots)) for path, source in sources.items()
    }
    return CallGraph(modules, incomplete=False, roots=roots)


BUILDER = (
    "class Builder:\n"
    "    def __init__(self, cap):\n"
    "        self.cap = cap\n"
    "        self._dec = {}\n\n"
    "    def _keep(self, cache, key, value):\n"
    "        if len(cache) >= self.cap:\n"
    "            cache.clear()\n"
    "        cache[key] = value\n\n"
    "    def _decide(self, cells, out):\n"
    "        for cell in cells:\n"
    "            out[cell] = cell * 2\n\n"
    "    def decisions(self, n):\n"
    "        got = self._dec.get(n)\n"
    "        if got is None:\n"
    "            out = bytearray(n)\n"
    "            self._decide(range(n), out)\n"
    "            got = bytes(out)\n"
    "            self._keep(self._dec, n, got)\n"
    "        return got\n"
)


def test_the_code_handing_its_own_instance_to_a_callable_is_known_by_position_or_keyword() -> None:
    graph = _graph({"m.py": BUILDER})
    keep, decide = ("m.py", "Builder._keep"), ("m.py", "Builder._decide")
    decisions = ("m.py", "Builder.decisions")
    assert graph.handing_state(keep, frozenset({"cache", "0"})) == {decisions}
    assert graph.handing_state(keep, frozenset({"value", "2"})) == frozenset()
    assert graph.handing_state(decide, frozenset({"out", "1"})) == frozenset()


def _obligations(old: str, new: str) -> list[tuple[str, str, str, str, tuple[str, ...]]]:
    """The obligations of a change of `m.py` from `old` to `new`, each as its title, given, when,
    then, and the symbols of the findings it covers."""
    deltas = analyze_ast(
        [
            SourceRevisionPair(
                path="m.py",
                old_path="m.py",
                new_path="m.py",
                hunks=(WIDE_HUNK,),
                old_text=old,
                new_text=new,
            )
        ]
    ).deltas
    behaviors = [
        BehaviorChange(
            id=f"bc-{index:03d}",
            category=candidate.category,
            summary=candidate.summary,
            observable_impact=candidate.observable_impact,
            risk=RiskLabel.MEDIUM,
            risk_score=50,
            confidence=0.8,
            evidence=list(candidate.evidence),
            assumptions=list(candidate.assumptions),
            presentation=Presentation.FINDING,
            origin=Origin.DETERMINISTIC,
            score_explanation=ScoreExplanation(
                behavioral_impact=50,
                critical_path_weight=0,
                test_gap_weight=90,
                change_surface_weight=10,
            ),
        )
        for index, candidate in enumerate(build_candidates(deltas), start=1)
    ]
    changes = changes_by_evidence(deltas)
    obligations, _ = generate_obligations(
        behaviors,
        {},
        False,
        WeaverConfig().rules,
        changes=changes,
        contexts=contexts_of(behaviors, changes, _graph({"m.py": new})),
    )
    symbols = {item.id: item.evidence[0].symbol or "" for item in behaviors}
    return [
        (
            item.title,
            item.given,
            item.when,
            item.then,
            tuple(symbols[behavior] for behavior in item.behavior_change_ids),
        )
        for item in obligations
    ]


def _covering(obligations, symbol: str) -> list[tuple[str, str, str, str, tuple[str, ...]]]:
    return [item for item in obligations if symbol in item[4]]


def test_a_cache_a_caller_hands_from_its_own_instance_keeps_the_helper_s_own_obligation() -> None:
    obligations = _obligations('"""Tools."""\n', '"""Tools."""\n' + BUILDER)
    assert _covering(obligations, "Builder._keep") == [
        (
            "Exercise the new `Builder._keep` through `Builder.decisions`",
            "`Builder._keep` is new: `(self, cache, key, value)`, and `Builder.decisions` calls "
            "it; it calls `cache.clear()` when `len(cache) >= self.cap`, and sets `cache[key]`",
            "`Builder.decisions` runs with input that reaches `Builder._keep`",
            "What `Builder._keep` leaves in `cache`, through `Builder.decisions`, is asserted",
            ("Builder._keep",),
        )
    ]
    # A list its caller makes and returns is what the caller's obligation asserts.
    (decide,) = _covering(obligations, "Builder._decide")
    assert "Builder.decisions" in decide[4]


ENGINE = (
    "class Engine:\n"
    "    def __init__(self):\n"
    "        self._seen = set()\n\n"
    "    def write(self, items):\n"
    "        return len(items)\n"
)
ENGINE_RECORDING = (
    "class Engine:\n"
    "    def __init__(self):\n"
    "        self._seen = set()\n\n"
    "    def write(self, items):\n"
    "        self._record(items)\n"
    "        return len(items)\n\n"
    "    def _record(self, items):\n"
    "        if items:\n"
    "            self._seen.update(items)\n"
)


def test_a_method_changing_the_instance_of_a_class_there_before_keeps_its_own_obligation() -> None:
    assert _covering(_obligations(ENGINE, ENGINE_RECORDING), "Engine._record") == [
        (
            "Exercise the new `Engine._record` through `Engine.write`",
            "`Engine._record` is new: `(self, items)`, and `Engine.write` calls it; it calls "
            "`self._seen.update(...)` when `items`",
            "`Engine.write` runs with input that reaches `Engine._record`",
            "What `Engine._record` leaves in `self._seen`, through `Engine.write`, is asserted",
            ("Engine._record",),
        )
    ]


def test_a_method_no_code_calls_is_asserted_by_what_it_leaves() -> None:
    new = ENGINE + "\n    def _forget(self, item):\n        self._seen.discard(item)\n"
    assert _covering(_obligations(ENGINE, new), "Engine._forget") == [
        (
            "Assert what the new `Engine._forget` leaves in `self._seen`",
            "`Engine._forget` is new: `(self, item)`; it calls `self._seen.discard(...)`",
            "`Engine._forget` is called with a representative input",
            "What it leaves in `self._seen` is asserted",
            ("Engine._forget",),
        )
    ]


@pytest.mark.parametrize(
    ("case", "old", "new", "helper"),
    [
        (
            "a method of a class the change adds",
            '"""Tools."""\n',
            '"""Tools."""\n' + ENGINE_RECORDING,
            "Engine._record",
        ),
        (
            "a constructor",
            "class _Box:\n    pass\n\n\ndef make():\n    return _Box()\n",
            "class _Box:\n    def __init__(self):\n        self.items = []\n\n\n"
            "def make():\n    return _Box()\n",
            "_Box.__init__",
        ),
    ],
)
def test_a_helper_changing_state_no_code_had_before_joins_another_obligation(
    case: str, old: str, new: str, helper: str
) -> None:
    covering = _covering(_obligations(old, new), helper)
    assert covering, case
    assert all(len(item[4]) > 1 for item in covering), case


def test_what_it_leaves_names_fewer_changes_where_all_would_not_fit() -> None:
    path = (("if", "verbose and " + "y" * 40), ("for", "rows"))
    change = Change(
        kind="symbol_added",
        left=(("call", "self._seen", "self._seen.update(...)", path),) * 4,
        left_total=6,
    )
    every = _left_text(change, 10_000)
    assert every.startswith("it calls `self._seen.update(...)` for an item of `rows` when `verb")
    assert every.endswith(", and 2 more")
    fewer = _left_text(change, 120)
    assert fewer == "it calls `self._seen.update(...)` on a path through 2 conditions, and 5 more"
    assert _left_text(change, 10) == _left_text(change, 0)
