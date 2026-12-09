"""A symbol added joins the card of the code that names it, and keeps its own where it leaves state
that outlives the call.

The out-of-sample judgment of 2026-12-08 read twelve cards that symbols added or removed joined,
and four joined unrelated changes. In burgess, `EvidenceError.__init__` calls
`super().__init__(...)`, which the call graph took for a call to the `__init__` of the HTML parser
`_Extractor`, and the dataclass `Copy` has a field `extractor`, which reads like `_Extractor`: the
parser and its methods joined both. And two helpers that return nothing but change state beyond the
call, burgess's `_record_reads_after_write` and adaptive-policy-compilation's `Builder._keep`,
joined obligations a test could pass while the helper did its own work wrong.

The judgment of that fix, on 2026-12-09, found one more: burgess's `KGEngine` gained
`_take_passage` and `_annotate_passages`, and the first, whose caller had a candidate test it had
not, joined the second's obligation as one more symbol of its class. The judgment of the fix of
that, the same day, found one more: distiller's `run` gained a handler and stopped calling
`_evaluated_runs` among calls that now print its report, and the removed function joined the
handler's card, the first of `run`'s findings, which says nothing of what it did.
"""

from __future__ import annotations

from semantic_diff_weaver.models import AnalysisResult
from semantic_diff_weaver.renderer import render_markdown
from semantic_diff_weaver.service import analyze


def _analysis(repo_factory, old: str, new: str) -> AnalysisResult:
    repo, base, head = repo_factory({"src/tools.py": old}, {"src/tools.py": new})
    envelope = analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}
    )
    return AnalysisResult.model_validate(envelope)


def _ids(result: AnalysisResult, symbol: str) -> set[str]:
    return {item.id for item in result.behavior_changes if item.evidence[0].symbol == symbol}


def _obligations(result: AnalysisResult, symbol: str) -> set[str]:
    ids = _ids(result, symbol)
    return {item.id for item in result.test_obligations if ids & set(item.behavior_change_ids)}


def _card(result: AnalysisResult, symbol: str) -> str:
    """The brief's card that names the finding on `symbol`."""
    (behavior,) = _ids(result, symbol)
    section = render_markdown(result).split("### Inferred behavior changes")[1].split("### ")[0]
    (card,) = [
        line for line in section.splitlines() if line.startswith("- **") and f"`{behavior}`" in line
    ]
    return card


PARSER = (
    "from dataclasses import dataclass\n"
    "from html.parser import HTMLParser\n\n\n"
    "class EvidenceError(Exception):\n"
    "    def __init__(self, code, detail=''):\n"
    "        super().__init__(f'{code}: {detail}' if detail else code)\n"
    "        self.code = code\n\n\n"
    "class _Extractor(HTMLParser):\n"
    "    def __init__(self):\n"
    "        super().__init__(convert_charrefs=True)\n"
    "        self.parts = []\n\n"
    "    def handle_data(self, data):\n"
    "        self.parts.append(data)\n\n\n"
    "def html_text(markup):\n"
    "    parser = _Extractor()\n"
    "    parser.feed(markup)\n"
    "    return ' '.join(parser.parts)\n\n\n"
    "@dataclass\n"
    "class Copy:\n"
    "    text: str\n"
    "    extractor: str = ''\n"
)


def test_a_class_joins_neither_super_init_elsewhere_nor_a_field_that_reads_like_it(
    repo_factory,
) -> None:
    result = _analysis(repo_factory, '"""Evidence."""\n', '"""Evidence."""\n' + PARSER)
    parser = _obligations(result, "_Extractor") | _obligations(result, "_Extractor.__init__")
    assert parser
    assert not parser & _obligations(result, "EvidenceError.__init__")
    assert not parser & _obligations(result, "Copy")
    # The parser's methods share its obligation, which runs it through `html_text`.
    assert _obligations(result, "_Extractor.handle_data") == _obligations(result, "_Extractor")
    card = _card(result, "_Extractor")
    for symbol in ("_Extractor.__init__", "_Extractor.handle_data"):
        assert f"`{next(iter(_ids(result, symbol)))}`" in card
    for symbol in ("EvidenceError.__init__", "Copy"):
        assert f"`{next(iter(_ids(result, symbol)))}`" not in card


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


def test_a_helper_changing_a_cache_its_caller_holds_keeps_its_own_card(repo_factory) -> None:
    result = _analysis(repo_factory, '"""Decisions."""\n', '"""Decisions."""\n' + BUILDER)
    (keep,) = [
        item
        for item in result.test_obligations
        if set(item.behavior_change_ids) == _ids(result, "Builder._keep")
    ]
    assert keep.title == "Exercise the new `Builder._keep` through `Builder.decisions`"
    assert keep.then == (
        "What `Builder._keep` leaves in `cache`, through `Builder.decisions`, is asserted"
    )
    assert _card(result, "Builder._keep") != _card(result, "Builder.decisions")
    # The bytes its caller returns show what `_decide` writes in them.
    assert _card(result, "Builder._decide") == _card(result, "Builder.decisions")


def test_a_helper_changing_an_instance_of_a_class_there_before_keeps_its_own_card(
    repo_factory,
) -> None:
    old = (
        "class Engine:\n"
        "    def __init__(self):\n"
        "        self._seen = set()\n\n"
        "    def write(self, items):\n"
        "        return len(items)\n\n"
        "    def _append(self, lines):\n"
        "        return bool(lines)\n"
    )
    new = (
        "class Engine:\n"
        "    def __init__(self):\n"
        "        self._seen = set()\n\n"
        "    def write(self, items):\n"
        "        self._record(items)\n"
        "        return len(items)\n\n"
        "    def _append(self, lines):\n"
        "        return bool(lines)\n\n"
        "    def _record(self, items):\n"
        "        if items:\n"
        "            self._seen.update(items)\n"
    )
    result = _analysis(repo_factory, old, new)
    (record,) = [
        item
        for item in result.test_obligations
        if set(item.behavior_change_ids) == _ids(result, "Engine._record")
    ]
    assert record.then == (
        "What `Engine._record` leaves in `self._seen`, through `Engine.write`, is asserted"
    )
    assert _card(result, "Engine._record") != _card(result, "Engine.write")


ENGINE = (
    "class Engine:\n"
    "    def __init__(self, sources):\n"
    "        self.sources = sources\n\n"
    "    def propose(self, items):\n"
    "        passages = {'recorded': [], 'not_recorded': []}\n"
    "        for item in items:\n"
    "            item['notes'] = ''\n"
    "        return passages\n\n"
    "    def generate(self, candidates):\n"
    "        return {'candidates': candidates}\n"
)
ENGINE_WITH_PASSAGES = (
    "class Engine:\n"
    "    def __init__(self, sources):\n"
    "        self.sources = sources\n\n"
    "    def propose(self, items):\n"
    "        passages = {'recorded': [], 'not_recorded': []}\n"
    "        for item in items:\n"
    "            if item.get('passage'):\n"
    "                self._take(item, item['passage'], passages)\n"
    "        return passages\n\n"
    "    def generate(self, candidates):\n"
    "        counts = self._annotate(candidates)\n"
    "        return {'candidates': candidates, 'passages': counts}\n\n"
    "    def _take(self, item, passage, passages):\n"
    "        if passage not in self.sources:\n"
    "            passages['not_recorded'].append(item['id'])\n"
    "            return\n"
    "        item['notes'] = passage\n"
    "        passages['recorded'].append(item['id'])\n\n"
    "    def _annotate(self, candidates):\n"
    "        counts = {'in_source': 0, 'outside_source': 0}\n"
    "        for candidate in candidates:\n"
    "            held = candidate.get('passage') in self.sources\n"
    "            counts['in_source' if held else 'outside_source'] += 1\n"
    "        return counts if any(counts.values()) else None\n"
)
# The test reaches `propose` by its name alone, as burgess's tools are reached: `propose`'s finding
# has a candidate test, and `_take`, which no test is seen to run, has none.
ENGINE_TEST = (
    "from engine import Engine\n\n\n"
    "def test_propose_records_nothing_without_passages():\n"
    "    tool = getattr(Engine([]), 'propose')\n"
    "    assert tool([{'id': 1}]) == {'recorded': [], 'not_recorded': []}\n"
)


def test_a_method_added_to_a_class_there_before_joins_no_other_new_method(repo_factory) -> None:
    repo, base, head = repo_factory(
        {"src/engine.py": ENGINE, "tests/test_engine.py": ENGINE_TEST},
        {"src/engine.py": ENGINE_WITH_PASSAGES, "tests/test_engine.py": ENGINE_TEST},
    )
    envelope = analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}
    )
    result = AnalysisResult.model_validate(envelope)
    (take,) = [
        item
        for item in result.test_obligations
        if set(item.behavior_change_ids) == _ids(result, "Engine._take")
    ]
    assert take.title == "Exercise the new `Engine._take` through `Engine.propose`"
    assert not _obligations(result, "Engine._take") & _obligations(result, "Engine._annotate")
    assert _card(result, "Engine._take") != _card(result, "Engine._annotate")


REPORT = (
    "import sys\n\n\n"
    "def run(paths):\n"
    "    recorded = _read_records(paths)\n"
    "    runs = _evaluated_runs(recorded)\n"
    "    for line in [_count_line(runs)]:\n"
    "        print(line)\n"
    "    return 0\n\n\n"
    "def _read_records(paths):\n"
    "    recorded = []\n"
    "    for path in paths:\n"
    "        recorded.extend(_records_in(path))\n"
    "    return recorded\n\n\n"
    "def _records_in(path):\n"
    "    with open(path, encoding='utf-8') as handle:\n"
    "        return [line.strip() for line in handle if line.strip()]\n\n\n"
    "def _evaluated_runs(recorded):\n"
    "    by_key = {}\n"
    "    for record in recorded:\n"
    "        if not record.startswith('rejected'):\n"
    "            by_key.setdefault(record.split(':')[0], set()).add(record)\n"
    "    return [min(records) for records in by_key.values()]\n\n\n"
    "def _count_line(runs):\n"
    "    return f'{len(runs)} runs'\n"
)
# `run` reads the files itself, under a new handler, and prints what a new function builds: both
# functions it called are gone.
REPORT_WITH_HANDLER = (
    "import sys\n\n\n"
    "class NotARecord(Exception):\n"
    "    pass\n\n\n"
    "def run(paths):\n"
    "    lines = []\n"
    "    for path in paths:\n"
    "        try:\n"
    "            lines_of_file = _records_in(path)\n"
    "        except NotARecord as error:\n"
    "            print(f'not a record: {error}', file=sys.stderr)\n"
    "            return 1\n"
    "        lines.extend(lines_of_file)\n"
    "    for line in _report_lines(lines):\n"
    "        print(line)\n"
    "    return 0\n\n\n"
    "def _records_in(path):\n"
    "    with open(path, encoding='utf-8') as handle:\n"
    "        records = [line.strip() for line in handle if line.strip()]\n"
    "    if any(':' not in record for record in records):\n"
    "        raise NotARecord(path)\n"
    "    return records\n\n\n"
    "def _report_lines(lines):\n"
    "    kept = [record for record in lines if not record.startswith('rejected')]\n"
    "    keys = {record.split(':')[0] for record in kept}\n"
    "    return [_count_line(sorted(keys))]\n\n\n"
    "def _count_line(runs):\n"
    "    return f'{len(runs)} runs'\n"
)


def test_a_removed_function_joins_the_call_that_stopped_calling_it(repo_factory) -> None:
    result = _analysis(repo_factory, REPORT, REPORT_WITH_HANDLER)
    by_title = {item.title: set(item.behavior_change_ids) for item in result.test_obligations}
    removed = _ids(result, "_evaluated_runs") | _ids(result, "_read_records")
    assert len(removed) == 2
    assert removed < by_title["Assert what `run` now prints"]
    (handling,) = by_title["Verify recovery or propagation through the changed handler of `run`"]
    assert f"`{handling}`" not in _card(result, "_evaluated_runs")
    assert _card(result, "_evaluated_runs") == _card(result, "_read_records")
