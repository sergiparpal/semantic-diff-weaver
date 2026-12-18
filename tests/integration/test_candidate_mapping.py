from __future__ import annotations

import pytest

from semantic_diff_weaver.ast_diff import StructuralDelta
from semantic_diff_weaver.git_diff import GitRepository, changed_files
from semantic_diff_weaver.models import LineRange, WeaverConfig
from semantic_diff_weaver.semantic_candidates import build_candidates
from semantic_diff_weaver.service import analyze
from semantic_diff_weaver.test_mapper import (
    build_test_index,
    changed_tests,
    map_candidate_tests,
)


def test_committed_test_index_maps_import_name_and_path(repo_factory) -> None:
    tests = """
from src.api import allowed

def test_allowed_boundary():
    assert allowed(5)
"""
    repo_path, _, head = repo_factory(
        {
            "src/api.py": "def allowed(x):\n    return x < 5\n",
            "tests/test_api.py": tests,
        },
        {
            "src/api.py": "def allowed(x):\n    return x <= 5\n",
            "tests/test_api.py": tests,
        },
    )
    candidate = build_candidates(
        [
            StructuralDelta(
                path="src/api.py",
                symbol="allowed",
                kind="comparison_change",
                old="x < 5",
                new="x <= 5",
                old_lines=LineRange(start=2, end=2),
                new_lines=LineRange(start=2, end=2),
                hunk_id="src/api.py#hunk-001",
            )
        ]
    )[0]
    config = WeaverConfig()
    index = build_test_index(GitRepository.open(str(repo_path)), head, config)
    mapped = map_candidate_tests([candidate], index, config)[0]
    assert mapped[0].path == "tests/test_api.py"
    assert mapped[0].symbol == "test_allowed_boundary"
    assert mapped[0].match_score >= 0.7
    assert mapped[0].verified is False


def _candidate_tests(result: dict) -> list[str]:
    return [
        test["path"]
        for obligation in result["test_obligations"]
        for test in obligation["candidate_existing_tests"]
    ]


def test_include_narrows_the_analysis_but_not_candidate_test_discovery(repo_factory) -> None:
    """The Claude Code skill narrows large diffs with `include` and never with `exclude`.

    That advice rests on this asymmetry: `include` limits only which *changed* files are
    analyzed, while `exclude` also hides matching files from candidate-test discovery, so
    excluding a tests directory silently drops every candidate test.
    """
    tests = "from src.api import allowed\n\ndef test_allowed_boundary():\n    assert allowed(5)\n"
    repo, base, head = repo_factory(
        {
            "src/api.py": "def allowed(x):\n    return x < 5\n",
            "tools/report.py": "def limit():\n    return 1\n",
            "tests/test_api.py": tests,
        },
        {
            "src/api.py": "def allowed(x):\n    return x <= 5\n",
            "tools/report.py": "def limit():\n    return 2\n",
            "tests/test_api.py": tests,
        },
    )
    request = {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}

    narrowed = analyze({**request, "include": ["src/**"]})
    assert narrowed["scope"]["analyzed_files"] == ["src/api.py"]
    assert "tests/test_api.py" in _candidate_tests(narrowed)

    excluded = analyze({**request, "exclude": ["tests/**"]})
    assert "src/api.py" in excluded["scope"]["analyzed_files"]
    assert excluded["test_obligations"]
    assert _candidate_tests(excluded) == []


def test_an_include_that_covers_only_tests_analyzes_nothing(repo_factory) -> None:
    """The Claude Code skill warns that `include` cannot bring changed tests into the analysis.

    A session kept from reading `src/` narrowed its call to `tests/**` to review only the tests.
    Changed tests are set aside before `include` applies, so such a call analyzes no file at all,
    and its low overall risk says nothing about the change.
    """
    tests = "from src.api import allowed\n\ndef test_allowed_boundary():\n    assert allowed(5)\n"
    repo, base, head = repo_factory(
        {"src/api.py": "def allowed(x):\n    return x < 5\n"},
        {"src/api.py": "def allowed(x):\n    return x <= 5\n", "tests/test_api.py": tests},
    )
    request = {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}

    result = analyze({**request, "include": ["tests/**"]})
    assert result["scope"]["analyzed_files"] == []
    assert result["scope"]["excluded_counts"] == {"path_filter": 1, "test_file": 1}
    assert result["behavior_changes"] == []
    assert result["test_obligations"] == []
    assert any("no included changed Python" in item for item in result["limitations"])


def test_a_test_changed_with_its_code_is_a_candidate_and_not_a_finding(repo_factory) -> None:
    """Analyzed as product code, every changed test became a finding of its own.

    A branch that added a module and its tests reported each test function as a medium-risk
    behavior change with an obligation to test it, and those findings set the overall risk.
    """
    tests = "from src.api import allowed\n\ndef test_allowed_boundary():\n    assert allowed(5)\n"
    opt_in = "version: 1\nrules:\n  analyze_test_files: true\n"
    repo, base, head = repo_factory(
        {"src/api.py": "def allowed(x):\n    return x < 5\n"},
        {"src/api.py": "def allowed(x):\n    return x <= 5\n", "tests/test_api.py": tests},
    )
    request = {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}

    result = analyze(request)
    assert result["scope"]["analyzed_files"] == ["src/api.py"]
    assert result["scope"]["excluded_counts"] == {"test_file": 1}
    assert {item["evidence"][0]["path"] for item in result["behavior_changes"]} == {"src/api.py"}
    assert "tests/test_api.py" in _candidate_tests(result)

    repo, base, head = repo_factory(
        {"src/api.py": "def allowed(x):\n    return x < 5\n", ".semantic-diff-weaver.yaml": opt_in},
        {
            "src/api.py": "def allowed(x):\n    return x <= 5\n",
            "tests/test_api.py": tests,
            ".semantic-diff-weaver.yaml": opt_in,
        },
    )
    opted_in = analyze({**request, "repo_path": str(repo), "base_ref": base, "head_ref": head})
    assert opted_in["scope"]["analyzed_files"] == ["src/api.py", "tests/test_api.py"]


def test_an_untested_change_is_never_shown_another_changes_tests(repo_factory) -> None:
    """Two boundary changes in different modules, of which only one has a test.

    Their obligations used to merge on the template's wording alone, so the untested
    `free_shipping` was listed under `test_discount_above_threshold` as having a candidate.
    """
    tests = (
        "from app.pricing import discount\n\n"
        "def test_discount_above_threshold():\n    assert discount(150) == 10\n"
    )
    repo, base, head = repo_factory(
        {
            "app/pricing.py": "def discount(total):\n    return 10 if total > 100 else 0\n",
            "app/shipping.py": "def free_shipping(weight):\n    return weight < 5\n",
            "tests/test_pricing.py": tests,
        },
        {
            "app/pricing.py": "def discount(total):\n    return 10 if total >= 100 else 0\n",
            "app/shipping.py": "def free_shipping(weight):\n    return weight <= 5\n",
            "tests/test_pricing.py": tests,
        },
    )
    result = analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}
    )
    symbols = {item["id"]: item["evidence"][0]["symbol"] for item in result["behavior_changes"]}
    assert sorted(symbols.values()) == ["discount", "free_shipping"]
    for obligation in result["test_obligations"]:
        covered = {symbols[item] for item in obligation["behavior_change_ids"]}
        if covered == {"free_shipping"}:
            assert obligation["candidate_existing_tests"] == []
            assert obligation["coverage_status"] == "no_candidate_found"
        else:
            assert covered == {"discount"}
            assert obligation["coverage_status"] == "candidate_exists_unverified"


def test_a_brief_names_the_test_file_when_none_of_its_tests_names_the_change(
    repo_factory,
) -> None:
    tests = (
        "import cli\n\n"
        "def test_a_command_line_is_parsed():\n    assert cli.main([])\n\n"
        "def test_an_unknown_option_exits_with_two():\n    assert cli.main(['-x'])\n"
    )
    repo, base, head = repo_factory(
        {"src/cli.py": "def accepts(x):\n    return x < 5\n", "tests/test_cli.py": tests},
        {"src/cli.py": "def accepts(x):\n    return x <= 5\n", "tests/test_cli.py": tests},
    )
    envelope = analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "both"}
    )
    assert {
        (test["path"], test["symbol"])
        for obligation in envelope["analysis"]["test_obligations"]
        for test in obligation["candidate_existing_tests"]
    } == {("tests/test_cli.py", "<module>")}
    assert (
        "Candidate existing tests (unverified): `tests/test_cli.py` (whole file; 0.50; "
        "mirrored source/test path, direct module or symbol import)"
    ) in envelope["markdown"]


def test_a_helper_the_tests_reach_is_told_apart_from_one_nothing_calls(repo_factory) -> None:
    """Both used to get the module's test file; only `_parser` is reached through `main`."""
    tests = (
        "import cli\n\n"
        "def invoke(argv):\n    return cli.main(argv)\n\n"
        "def test_a_command_line_is_parsed():\n    assert invoke(['x']) == 2\n\n"
        "def test_no_arguments_parse_to_one():\n    assert invoke([]) == 1\n"
    )
    module = "def main(argv):\n    return _parser(argv)\n\n\ndef _parser(argv):\n    return {}\n"
    unused = "\n\ndef _describe(argv):\n    return str(argv)\n"
    repo, base, head = repo_factory(
        {"src/cli.py": module.format("len(argv)"), "tests/test_cli.py": tests},
        {"src/cli.py": module.format("len(argv) + 1") + unused, "tests/test_cli.py": tests},
    )
    result = analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}
    )
    symbols = {item["id"]: item["evidence"][0]["symbol"] for item in result["behavior_changes"]}
    reasons = {
        (symbols[behavior_id], test["symbol"]): test["match_reasons"]
        for obligation in result["test_obligations"]
        for behavior_id in obligation["behavior_change_ids"]
        for test in obligation["candidate_existing_tests"]
    }
    assert (
        "changed symbol reached through calls"
        in reasons[("_parser", "test_a_command_line_is_parsed")]
    )
    assert {
        obligation["coverage_status"]
        for obligation in result["test_obligations"]
        if any(symbols[item] == "_describe" for item in obligation["behavior_change_ids"])
    } == {"no_candidate_found"}


def test_a_test_reaches_a_change_through_a_module_the_diff_leaves_alone(repo_factory) -> None:
    """`test_api.py` calls `api.handle`, unchanged, which calls the changed `utils._normalize`."""
    api = "from shop import utils\n\n\ndef handle(order):\n    return utils._normalize(order)\n"
    tests = (
        "import shop.api\n\ndef test_an_order_is_handled():\n    assert shop.api.handle({}) == {}\n"
    )
    unchanged = {"src/shop/__init__.py": "", "src/shop/api.py": api, "tests/test_api.py": tests}
    repo, base, head = repo_factory(
        {**unchanged, "src/shop/utils.py": "def _normalize(order):\n    return order\n"},
        {**unchanged, "src/shop/utils.py": "def _normalize(order):\n    return dict(order)\n"},
    )
    result = analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}
    )
    assert result["scope"]["analyzed_files"] == ["src/shop/utils.py"]
    candidates = {
        (test["path"], test["symbol"]): test["match_reasons"]
        for obligation in result["test_obligations"]
        for test in obligation["candidate_existing_tests"]
    }
    assert candidates == {
        ("tests/test_api.py", "test_an_order_is_handled"): [
            "changed symbol reached through another module's calls"
        ]
    }


def test_a_test_reaches_a_changed_method_through_an_instance_another_module_makes(
    repo_factory,
) -> None:
    """`checkout` makes a `Cart` from another module and calls `cart.total()`, which changed."""
    checkout = (
        "from shop import Cart\n\n\ndef checkout():\n    cart = Cart()\n    return cart.total()\n"
    )
    tests = "from shop import checkout\n\ndef test_an_empty_order_costs_nothing():\n"
    tests += "    assert checkout.checkout() == 0\n"
    unchanged = {
        "src/shop/__init__.py": "from .cart import Cart\n",
        "src/shop/checkout.py": checkout,
        "tests/test_checkout.py": tests,
    }
    cart = "class Cart:\n    def total(self):\n        return {}\n"
    repo, base, head = repo_factory(
        {**unchanged, "src/shop/cart.py": cart.format(0)},
        {**unchanged, "src/shop/cart.py": cart.format("sum([])")},
    )
    result = analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}
    )
    assert result["scope"]["analyzed_files"] == ["src/shop/cart.py"]
    candidates = {
        (test["path"], test["symbol"]): test["match_reasons"]
        for obligation in result["test_obligations"]
        for test in obligation["candidate_existing_tests"]
    }
    assert candidates == {
        ("tests/test_checkout.py", "test_an_empty_order_costs_nothing"): [
            "changed symbol reached through another module's calls"
        ]
    }


def test_a_test_reaches_a_changed_method_through_an_instance_another_module_holds(
    repo_factory,
) -> None:
    """`handlers.list_items` calls `pantry.load()` on the instance `stores.py` makes on import."""
    handlers = (
        "from kitchen.stores import pantry\n\n\ndef list_items():\n    return pantry.load()\n"
    )
    tests = "from kitchen import handlers\n\ndef test_an_empty_pantry_lists_nothing():\n"
    tests += "    assert not handlers.list_items()\n"
    unchanged = {
        "src/kitchen/__init__.py": "",
        "src/kitchen/stores.py": "from kitchen.storage import JsonPantry\n\npantry = JsonPantry()\n",
        "src/kitchen/handlers.py": handlers,
        "tests/test_handlers.py": tests,
    }
    storage = "class JsonPantry:\n    def load(self):\n        return {}\n"
    repo, base, head = repo_factory(
        {**unchanged, "src/kitchen/storage.py": storage.format("[]")},
        {**unchanged, "src/kitchen/storage.py": storage.format("list()")},
    )
    result = analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}
    )
    assert result["scope"]["analyzed_files"] == ["src/kitchen/storage.py"]
    candidates = {
        (test["path"], test["symbol"]): test["match_reasons"]
        for obligation in result["test_obligations"]
        for test in obligation["candidate_existing_tests"]
    }
    assert candidates == {
        ("tests/test_handlers.py", "test_an_empty_pantry_lists_nothing"): [
            "changed symbol reached through another module's calls"
        ]
    }


def test_a_test_running_a_table_of_functions_comes_first_for_a_changed_one(repo_factory) -> None:
    """`rules.classify` runs each function `CLASSIFIERS` holds, though no call names them, and
    loading `rules.py` names `_classify_condition` without running it."""
    rules = (
        "def _classify_condition(delta):\n    return delta {} 1\n\n\n"
        "CLASSIFIERS = (_classify_condition,)\n\n\n"
        "def classify(delta):\n    return [rule(delta) for rule in CLASSIFIERS]\n\n\n"
        "def symbols(text):\n    return text.split()\n"
    )
    tests = (
        "from checks import rules\n\n"
        "def test_a_text_is_split_into_symbols():\n    assert rules.symbols('a b')\n\n"
        "def test_each_rule_judges_a_delta():\n    assert rules.classify(0)\n"
    )
    unchanged = {"src/checks/__init__.py": "", "tests/test_checks.py": tests}
    repo, base, head = repo_factory(
        {**unchanged, "src/checks/rules.py": rules.format("<")},
        {**unchanged, "src/checks/rules.py": rules.format("<=")},
    )
    result = analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}
    )
    assert result["scope"]["analyzed_files"] == ["src/checks/rules.py"]
    candidates = [
        [(test["symbol"], test["match_reasons"]) for test in obligation["candidate_existing_tests"]]
        for obligation in result["test_obligations"]
    ]
    reasons = ["direct module or symbol import", "changed symbol reached through calls"]
    assert candidates
    assert all(
        found
        == [
            ("test_each_rule_judges_a_delta", reasons),
            ("test_a_text_is_split_into_symbols", reasons),
        ]
        for found in candidates
    )


def test_a_test_reaches_a_change_in_a_module_it_loads_with_importlib(repo_factory) -> None:
    """`meal-manager`'s integration tests load each handler with `importlib` through a helper."""
    tests = (
        "import importlib\nfrom pathlib import Path\n\n"
        "_PLUGIN_DIR = Path(__file__).resolve().parent\n\n\n"
        "def _load_handler(module_suffix):\n"
        "    mod = importlib.import_module(f'.src.handlers.{module_suffix}', _PLUGIN_DIR.name)\n"
        "    return mod.HANDLER\n\n\n"
        "add_dish = _load_handler('add_dish')\n"
        "list_dishes = _load_handler('list_dishes')\n\n\n"
        "def test_a_dish_is_added():\n    assert add_dish({'name': ' x '}) == 'x'\n\n\n"
        "def test_no_dish_is_listed():\n    assert list_dishes({}) == []\n"
    )
    add_dish = "def _normalize(name):\n    return name.{}()\n\n\n"
    add_dish += "def HANDLER(args):\n    return _normalize(args['name'])\n"
    unchanged = {
        "__init__.py": "",
        "src/__init__.py": "",
        "src/handlers/__init__.py": "",
        "src/handlers/list_dishes.py": "def HANDLER(args):\n    return []\n",
        "test_integration.py": tests,
    }
    repo, base, head = repo_factory(
        {**unchanged, "src/handlers/add_dish.py": add_dish.format("strip")},
        {**unchanged, "src/handlers/add_dish.py": add_dish.format("lstrip")},
    )
    result = analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}
    )
    candidates = {
        (test["path"], test["symbol"]): test["match_reasons"]
        for obligation in result["test_obligations"]
        for test in obligation["candidate_existing_tests"]
    }
    assert candidates == {
        ("test_integration.py", "test_a_dish_is_added"): [
            "direct module or symbol import",
            "changed symbol reached through calls",
        ]
    }


def test_a_test_reaches_a_change_through_the_package_it_lives_in(repo_factory) -> None:
    """`meal-manager`'s tests load the plugin's root package by their directory's name."""
    tests = (
        "import importlib\nfrom pathlib import Path\n\n"
        "_PLUGIN_DIR = Path(__file__).resolve().parent\n"
        "_pkg = importlib.import_module(_PLUGIN_DIR.name)\n\n\n"
        "def test_registering_sets_up_the_context():\n    assert _pkg.register({}) == {}\n"
    )
    unchanged = {
        "__init__.py": (
            "from .src.setup import prepare\n\n\ndef register(ctx):\n    return prepare(ctx)\n"
        ),
        "src/__init__.py": "",
        "test_plugin.py": tests,
    }
    setup = "def prepare(ctx):\n    return {}\n"
    repo, base, head = repo_factory(
        {**unchanged, "src/setup.py": setup.format("dict(ctx)")},
        {**unchanged, "src/setup.py": setup.format("{**ctx}")},
    )
    result = analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}
    )
    candidates = {
        (test["path"], test["symbol"]): test["match_reasons"]
        for obligation in result["test_obligations"]
        for test in obligation["candidate_existing_tests"]
    }
    assert candidates == {
        ("test_plugin.py", "test_registering_sets_up_the_context"): [
            "changed symbol reached through another module's calls"
        ]
    }


def test_a_change_to_the_root_init_reaches_the_test_that_loads_the_root_package(
    repo_factory,
) -> None:
    """The plugin's own `__init__.py` is the package `meal-manager`'s tests load by name."""
    tests = (
        "import importlib\nfrom pathlib import Path\n\n"
        "_PLUGIN_DIR = Path(__file__).resolve().parent\n"
        "_pkg = importlib.import_module(_PLUGIN_DIR.name)\n\n\n"
        "def test_wiring_hands_back_the_context():\n    assert _pkg.register({}) == {}\n"
    )
    plugin = "def register(ctx):\n    return {}\n"
    unchanged = {"src/__init__.py": "", "test_plugin.py": tests}
    repo, base, head = repo_factory(
        {**unchanged, "__init__.py": plugin.format("ctx")},
        {**unchanged, "__init__.py": plugin.format("dict(ctx)")},
    )
    result = analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}
    )
    assert result["scope"]["analyzed_files"] == ["__init__.py"]
    candidates = {
        (test["path"], test["symbol"]): test["match_reasons"]
        for obligation in result["test_obligations"]
        for test in obligation["candidate_existing_tests"]
    }
    assert candidates == {
        ("test_plugin.py", "test_wiring_hands_back_the_context"): [
            "direct module or symbol import",
            "changed symbol reached through calls",
        ]
    }


def test_a_test_that_runs_the_package_covers_its_changed_main_module(repo_factory) -> None:
    """`python -m pkg` is how a test reaches `pkg/__main__.py`; nothing imports it."""
    test_main = (
        "import subprocess\nimport sys\n\n"
        "def test_the_program_exits_with_what_main_returns():\n"
        "    subprocess.run([sys.executable, '-P', '-m', 'pkg'], check=False)\n"
    )
    repo, base, head = repo_factory(
        {
            "src/pkg/__init__.py": "",
            "src/pkg/__main__.py": "raise SystemExit(0)\n",
            "tests/test_main.py": test_main,
        },
        {
            "src/pkg/__init__.py": "",
            "src/pkg/__main__.py": "raise SystemExit(1)\n",
            "tests/test_main.py": test_main,
        },
    )
    result = analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}
    )
    assert {item["evidence"][0]["path"] for item in result["behavior_changes"]} == {
        "src/pkg/__main__.py"
    }
    assert set(_candidate_tests(result)) == {"tests/test_main.py"}


def test_a_file_named_like_a_test_is_left_out_only_when_it_defines_one(repo_factory) -> None:
    """The name alone would have hidden this repository's own `test_mapper.py` from review."""
    repo, base, head = repo_factory(
        {"src/test_mapper.py": "def threshold():\n    return 0.35\n"},
        {
            "src/test_mapper.py": "def threshold():\n    return 0.45\n",
            "test_unit.py": "def test_threshold():\n    assert True\n",
        },
    )
    result = analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}
    )
    assert result["scope"]["analyzed_files"] == ["src/test_mapper.py"]
    assert result["scope"]["excluded_counts"] == {"test_file": 1}
    assert result["behavior_changes"]


# `import handlers` gives every test here the package-import signal for every handler module,
# as importing `semantic_diff_weaver` does in this repository's own suite: a module mention in
# a body must not tip such a test over the threshold.
HANDLER_TESTS = """import importlib

import handlers

register_cooked_meal = importlib.import_module("src.handlers.register_cooked_meal").HANDLER
delete_dish = importlib.import_module("src.handlers.delete_dish").HANDLER


def test_register_cooked_meal_rejects_too_many_portions():
    assert register_cooked_meal({"portions": 4})


def test_every_tool_answers():
    assert register_cooked_meal({"portions": 1})
    assert delete_dish({"name": "x"})


def test_delete_dish_returns_the_name():
    assert delete_dish({"name": "x"}) == "x"
"""


def test_a_test_named_after_a_handler_module_is_its_candidate(repo_factory) -> None:
    """One module per tool, each exporting `HANDLER`, loaded dynamically by the tests.

    The changed symbol is the generic `HANDLER` and nothing is imported statically, so no
    earlier signal reached the module's own tests; they are found by the module's name.
    """
    handler = "def HANDLER(args):\n    return args['portions'] {} 5\n"
    unchanged = {
        "src/handlers/delete_dish.py": "def HANDLER(args):\n    return args['name']\n",
        "test_integration.py": HANDLER_TESTS,
    }
    repo, base, head = repo_factory(
        {"src/handlers/register_cooked_meal.py": handler.format("<"), **unchanged},
        {"src/handlers/register_cooked_meal.py": handler.format("<="), **unchanged},
    )
    result = analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}
    )
    candidates = {
        test["symbol"]: test["match_reasons"]
        for obligation in result["test_obligations"]
        for test in obligation["candidate_existing_tests"]
    }
    assert "changed module named in test name" in candidates.get(
        "test_register_cooked_meal_rejects_too_many_portions", []
    )
    # A mention in the body alone is not evidence, and a test named after another module
    # is that module's.
    assert "test_every_tool_answers" not in candidates
    assert "test_delete_dish_returns_the_name" not in candidates


def test_a_test_reading_a_changed_module_variable_is_named_as_its_candidate(
    repo_factory,
) -> None:
    """A module constant that gains an entry changes the module's top-level code.

    Its tests used to stand only as their file, although two of them read the constant, as
    with a real project's `CODE_ROOTS`. Each test reading it is now named, the rest of its file
    stays one entry, and a test reading a constant of that name from elsewhere is none.
    """
    module = (
        "from pathlib import Path\n\n"
        "REPO = Path('.')\n"
        "CODE_ROOTS = {}\n"
        "DIGEST_CHARS = 16\n\n\n"
        "def source_files():\n    return [REPO / root for root in CODE_ROOTS]\n"
    )
    tests = (
        "from harness import provenance\n"
        "from harness.provenance import CODE_ROOTS\n\n"
        "def test_does_not_include_the_tests():\n"
        "    assert 'tests' not in provenance.CODE_ROOTS\n\n"
        "def test_every_root_is_named():\n"
        "    assert all(CODE_ROOTS)\n\n"
        "def test_the_digest_has_its_length():\n"
        "    assert provenance.DIGEST_CHARS == 16\n\n"
        "def test_the_repository_is_found():\n"
        "    assert provenance.REPO\n"
    )
    elsewhere = "CODE_ROOTS = ('other',)\n\n\ndef test_other_roots():\n    assert CODE_ROOTS\n"
    files = {
        "harness/__init__.py": "",
        "tests/test_provenance.py": tests,
        "tests/test_other.py": elsewhere,
    }
    repo, base, head = repo_factory(
        {**files, "harness/provenance.py": module.format("('harness', 'rung2')")},
        {**files, "harness/provenance.py": module.format("('harness', 'rung2', 'escalations')")},
    )
    result = analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}
    )
    reasons = {
        (test["path"], test["symbol"]): test["match_reasons"]
        for obligation in result["test_obligations"]
        for test in obligation["candidate_existing_tests"]
    }
    variable = "changed module variable in bounded test body"
    assert variable in reasons[("tests/test_provenance.py", "test_does_not_include_the_tests")]
    assert variable in reasons[("tests/test_provenance.py", "test_every_root_is_named")]
    assert set(reasons) == {
        ("tests/test_provenance.py", "test_does_not_include_the_tests"),
        ("tests/test_provenance.py", "test_every_root_is_named"),
        ("tests/test_provenance.py", "<module>"),
    }


def test_a_change_owns_the_tests_it_adds_or_edits_and_not_one_it_only_moves(repo_factory) -> None:
    kept = "def test_kept():\n    assert True\n"
    edited = "def test_edited():\n    assert len([]) == {}\n"
    renamed = "def test_in_a_renamed_file():\n    assert True\n"
    repo, base, head = repo_factory(
        {
            "src/app.py": "def f():\n    return 1\n",
            "tests/test_app.py": f"{kept}\n\n{edited.format(0)}",
            "tests/test_old.py": renamed,
        },
        {
            "src/app.py": "def f():\n    return 2\n",
            "tests/test_app.py": (
                f"import os\n\n\n{kept}\n\n{edited.format(1)}\n\ndef test_added():\n    assert os\n"
            ),
            "tests/test_new.py": "class NewTest:\n    def test_method(self):\n        assert True\n",
            "tests/test_moved.py": renamed,
        },
        remove=("tests/test_old.py",),
    )
    git_repo = GitRepository.open(str(repo))
    config = WeaverConfig()
    index = build_test_index(git_repo, head, config)
    own = changed_tests(git_repo, base, head, index, changed_files(git_repo, base, head), config)
    assert own == {
        ("tests/test_app.py", "test_edited"): False,
        ("tests/test_app.py", "test_added"): False,
        # Its whole file is new.
        ("tests/test_new.py", "NewTest.test_method"): True,
    }


def test_a_test_file_whose_base_cannot_be_read_or_parsed_owns_none_of_its_tests(
    repo_factory,
) -> None:
    """Its tests may be old ones: the base that does not parse, or exceeds the file bound, is
    never taken for an empty one, and a base commit that cannot be read leaves new files alone."""
    test = "def test_one():\n    assert {}\n"
    repo, base, head = repo_factory(
        {
            "tests/test_broken.py": "def test_one(:\n",
            "tests/test_large.py": test.format(1) + "#" * 2048 + "\n",
            "tests/test_fine.py": test.format(1),
        },
        {
            "tests/test_broken.py": test.format(2),
            "tests/test_large.py": test.format(2),
            "tests/test_fine.py": test.format(2),
            "tests/test_new.py": test.format(3),
        },
    )
    git_repo = GitRepository.open(str(repo))
    config = WeaverConfig.model_validate({"rules": {"max_file_bytes": 1024}})
    index = build_test_index(git_repo, head, config)
    changed = changed_files(git_repo, base, head)
    assert {test.path for test in index.tests} == {
        "tests/test_broken.py",
        "tests/test_large.py",
        "tests/test_fine.py",
        "tests/test_new.py",
    }
    assert changed_tests(git_repo, base, head, index, changed, config) == {
        ("tests/test_fine.py", "test_one"): False,
        ("tests/test_new.py", "test_one"): True,
    }
    assert changed_tests(git_repo, "not-a-commit", head, index, changed, config) == {
        ("tests/test_new.py", "test_one"): True
    }


def test_a_test_the_change_adds_comes_before_an_older_one_reaching_the_symbol_too(
    repo_factory,
) -> None:
    """At equal scores, a test the change adds takes the place of an older one that reaches the
    symbol through `main` too, while one whose body names the symbol keeps its place first."""
    module = (
        "def main(argv):\n    return tally(argv)\n\n\ndef tally(argv):\n    return len(argv){}\n"
    )
    older = (
        "from src.cli import main, tally\n\n"
        "def test_direct_call():\n    assert tally([]) == 0\n\n"
        "def test_main_empty():\n    assert main([]) == 0\n"
    )
    added = "\n\ndef test_main_one():\n    assert main(['a']) == 2\n"
    settings = "rules:\n  max_candidate_tests_per_obligation: 2\n"
    repo, base, head = repo_factory(
        {
            "src/cli.py": module.format(""),
            "tests/test_cli.py": older,
            ".semantic-diff-weaver.yaml": settings,
        },
        {
            "src/cli.py": module.format(" + 1"),
            "tests/test_cli.py": older + added,
            ".semantic-diff-weaver.yaml": settings,
        },
    )
    result = analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}
    )
    lists = [
        [test["symbol"] for test in obligation["candidate_existing_tests"]]
        for obligation in result["test_obligations"]
    ]
    scores = {
        test["match_score"]
        for obligation in result["test_obligations"]
        for test in obligation["candidate_existing_tests"]
    }
    assert lists
    assert all(found == ["test_direct_call", "test_main_one"] for found in lists)
    assert len(scores) == 1


def test_a_name_in_another_case_puts_no_older_test_before_the_changes_own(repo_factory) -> None:
    """A test names `HANDLER` by spelling it. Folded, a loop variable `handler` and a subclass of
    `logging.Handler` read as the function too, as in meal-manager's pull request 75, and they put
    the older tests ahead of the one the change adds, all at one score."""
    handler = "def HANDLER(args):\n    return {}\n"
    older = (
        "import logging\n\n"
        "from src.handlers import fridge\n\n\n"
        "def _call(args):\n    return fridge.HANDLER(args)\n\n\n"
        "def test_a_session_from_another_folder():\n"
        "    for name, handler in (('fridge', _call),):\n"
        "        assert handler({'session_id': '../x'}), name\n\n\n"
        "def test_a_warning_is_collected():\n"
        "    class _Collect(logging.Handler):\n"
        "        def emit(self, record):\n"
        "            pass\n\n"
        "    assert _call({'x': 1}) and _Collect\n\n\n"
        "def test_the_fridge_answers():\n    assert fridge.HANDLER({'x': 1})\n"
    )
    added = "\n\ndef test_a_name_in_another_form():\n    assert _call({'name': 'x'})\n"
    files = {"src/__init__.py": "", "src/handlers/__init__.py": ""}
    repo, base, head = repo_factory(
        {
            **files,
            "src/handlers/fridge.py": handler.format("bool(args)"),
            "tests/test_fridge.py": older,
        },
        {
            **files,
            "src/handlers/fridge.py": handler.format("bool(args) and 'name' in args"),
            "tests/test_fridge.py": older + added,
        },
    )
    result = analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}
    )
    lists = [
        [test["symbol"] for test in obligation["candidate_existing_tests"]]
        for obligation in result["test_obligations"]
    ]
    scores = {
        test["match_score"]
        for obligation in result["test_obligations"]
        for test in obligation["candidate_existing_tests"]
    }
    assert lists
    assert all(
        found[:2] == ["test_the_fridge_answers", "test_a_name_in_another_form"] for found in lists
    )
    assert all(len(found) == 4 for found in lists)
    assert len(scores) == 1


def test_a_changed_constant_named_in_another_case_keeps_its_test(repo_factory) -> None:
    """`labels` does not spell `LABELS`, but a test passing `--labels` exercises it, as
    claim-ledger's tests of `_hand_labels` do: the mention still names the test as the constant's
    candidate, where the rest of its file stands as one entry."""
    module = (
        "LABELS = {}\n\n\ndef main(argv):\n    return [word for word in argv if word in LABELS]\n"
    )
    tests = (
        "from tools import daily\n\n\n"
        "def test_the_labels_option_is_read():\n"
        "    assert daily.main(['--labels', 'ok']) == ['ok']\n\n\n"
        "def test_nothing_comes_from_nothing():\n"
        "    assert daily.main([]) == []\n\n\n"
        "def test_an_unknown_word_is_left_out():\n"
        "    assert daily.main(['x']) == []\n"
    )
    files = {"tools/__init__.py": "", "tests/test_daily.py": tests}
    repo, base, head = repo_factory(
        {**files, "tools/daily.py": module.format("('ok', 'plan')")},
        {**files, "tools/daily.py": module.format("('ok', 'plan', 'desc')")},
    )
    result = analyze(
        {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}
    )
    reasons = {
        (test["path"], test["symbol"]): test["match_reasons"]
        for obligation in result["test_obligations"]
        for test in obligation["candidate_existing_tests"]
    }
    named = reasons[("tests/test_daily.py", "test_the_labels_option_is_read")]
    assert "changed module variable in test name" in named
    assert "changed module variable in bounded test body" in named
    assert set(reasons) == {
        ("tests/test_daily.py", "test_the_labels_option_is_read"),
        ("tests/test_daily.py", "<module>"),
    }


def test_a_test_defined_twice_is_compared_by_the_definition_python_keeps(repo_factory) -> None:
    """Only a name's last definition runs: editing the first, shadowed one adds no test."""
    twice = "def test_twice():\n    assert {}\n\n\ndef test_twice():\n    assert True\n"
    repo, base, head = repo_factory(
        {"tests/test_twice.py": twice.format(1)}, {"tests/test_twice.py": twice.format(2)}
    )
    git_repo = GitRepository.open(str(repo))
    config = WeaverConfig()
    index = build_test_index(git_repo, head, config)
    changed = changed_files(git_repo, base, head)
    assert changed_tests(git_repo, base, head, index, changed, config) == {}


def _matches(result: dict) -> dict[tuple[str, str], list[str]]:
    return {
        (test["path"], test["symbol"]): test["match_reasons"]
        for obligation in result["test_obligations"]
        for test in obligation["candidate_existing_tests"]
    }


def _request(repo: object, base: str, head: str) -> dict[str, str]:
    return {"repo_path": str(repo), "base_ref": base, "head_ref": head, "output_format": "json"}


ENGINE = {
    "__init__.py": "",
    "gate.py": "def check(request):\n    return request{condition}\n",
    "server.py": (
        "from {package}.gate import check\n\n\n"
        "def answer(request):\n    return 1 if check(request) else 0\n"
    ),
}
ENGINE_TESTS = {
    "test_gate.py": (
        "from {package} import gate\n\n\n"
        "def test_a_full_request_passes():\n    assert gate.check({{'id': 1}})\n"
    ),
    "test_server.py": (
        "from {package}.server import answer\n\n\n"
        "def test_an_empty_request_gets_nothing():\n    assert answer({{}}) == 0\n"
    ),
}


def _engine(directory: str, tests: str, package: str, condition: str) -> dict[str, str]:
    """A package kept in `directory`, with the tests that import it by its own name."""
    return {
        f"{folder}/{name}": text.format(package=package, condition=condition)
        for folder, files in ((f"{directory}/{package}", ENGINE), (tests, ENGINE_TESTS))
        for name, text in files.items()
    }


@pytest.mark.parametrize(
    ("directory", "tests"),
    [
        pytest.param("src", "tests", id="src"),
        pytest.param("scripts", "tests", id="another-directory"),
        pytest.param("plugins/search/scripts", "tests", id="a-deeper-one"),
        pytest.param("packages/engine/src", "packages/engine/tests", id="one-package-of-several"),
    ],
)
def test_a_package_is_matched_to_its_tests_wherever_the_repository_keeps_it(
    repo_factory, directory: str, tests: str
) -> None:
    """burgess keeps its package in `scripts/kg_engine`, and its tests import `kg_engine.server`.
    Named only `scripts.kg_engine.server`, the module was one that no test imported or reached
    through calls, the two signals that tie most changes to their tests."""
    repo, base, head = repo_factory(
        _engine(directory, tests, "engine", ""),
        _engine(directory, tests, "engine", " is not None"),
    )
    result = analyze(_request(repo, base, head))
    assert {item["evidence"][0]["symbol"] for item in result["behavior_changes"]} == {"check"}
    assert _matches(result) == {
        (f"{tests}/test_gate.py", "test_a_full_request_passes"): [
            "mirrored source/test path",
            "direct module or symbol import",
            "changed symbol reached through calls",
        ],
        (f"{tests}/test_server.py", "test_an_empty_request_gets_nothing"): [
            "changed symbol reached through another module's calls"
        ],
    }


def test_each_service_s_tests_are_matched_to_their_own_service(repo_factory) -> None:
    """Two services name their package `app`, and only billing's tests reach billing's `check`."""
    before = {
        path: text
        for service in ("billing", "search")
        for path, text in _engine(
            f"services/{service}", f"services/{service}/tests", "app", ""
        ).items()
    }
    changed = "services/billing/app/gate.py"
    after = {**before, changed: before[changed].replace("request\n", "request is not None\n")}
    repo, base, head = repo_factory(before, after)
    matches = _matches(analyze(_request(repo, base, head)))
    reaching = {path for (path, _), reasons in matches.items() if "reached" in " ".join(reasons)}
    assert reaching == {
        "services/billing/tests/test_gate.py",
        "services/billing/tests/test_server.py",
    }


def test_a_call_into_a_package_kept_below_another_directory_is_its_own(repo_factory) -> None:
    """A changed call to the package's other module is the package's own logic, as it is for one
    in `src`, and not an interaction with a dependency."""
    server = (
        "from engine.gate import check\n\n\n"
        "def answer(request):\n    ready = check(request{argument})\n    return 1 if ready else 0\n"
    )
    unchanged = {
        "{directory}/engine/__init__.py": "",
        "{directory}/engine/gate.py": "def check(request, strict=False):\n    return bool(request)\n",
        "tests/test_server.py": ENGINE_TESTS["test_server.py"].format(package="engine"),
    }
    categories = []
    for directory in ("src", "scripts"):
        files = {path.format(directory=directory): text for path, text in unchanged.items()}
        path = f"{directory}/engine/server.py"
        repo, base, head = repo_factory(
            {**files, path: server.format(argument="")},
            {**files, path: server.format(argument=", strict=True")},
        )
        result = analyze(_request(repo, base, head))
        categories.append([item["category"] for item in result["behavior_changes"]])
    assert categories[0] == categories[1]
    assert "dependency_interaction_change" not in categories[1]
