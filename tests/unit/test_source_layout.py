"""Where a repository keeps its packages, found in what its tests import."""

from __future__ import annotations

import pytest

import semantic_diff_weaver.source_layout as source_layout
from semantic_diff_weaver.call_graph import is_product_module
from semantic_diff_weaver.models import WeaverConfig
from semantic_diff_weaver.source_layout import SourceLayout, in_own_package

CONFIG = WeaverConfig()
# burgess keeps its package in `scripts`, which has no `__init__.py`, beside its other programs.
BURGESS = {
    "scripts/bootstrap.py",
    "scripts/kg_engine/__init__.py",
    "scripts/kg_engine/gate.py",
    "scripts/kg_engine/server.py",
    "hooks/precontext.py",
    "tests/conftest.py",
    "tests/test_server.py",
}


def layout_of(files: set[str], imports: dict[str, set[str]]) -> SourceLayout:
    return SourceLayout.of(
        {*files, *imports}, imports, lambda path: is_product_module(path, CONFIG)
    )


def test_the_directory_tests_import_a_package_from_is_found() -> None:
    """No file is `kg_engine.server` from burgess's root, and one is from `scripts`."""
    layout = layout_of(
        BURGESS, {"tests/test_server.py": {"json", "kg_engine.server.KGEngine", "pytest"}}
    )
    assert layout.found == {("scripts", "kg_engine")}
    assert not layout.incomplete
    assert layout.full_names(
        "tests/test_server.py", {"json", "kg_engine", "kg_engine.server.KGEngine", "pytest.raises"}
    ) == {
        "kg_engine": "scripts.kg_engine",
        "kg_engine.server.KGEngine": "scripts.kg_engine.server.KGEngine",
    }


def test_a_module_naming_the_found_package_is_read_as_the_tests_are() -> None:
    """The package's own modules and the repository's other programs import it by the same name."""
    layout = layout_of(BURGESS, {"tests/test_server.py": {"kg_engine.server"}})
    for importer in ("scripts/kg_engine/server.py", "scripts/bootstrap.py", "hooks/precontext.py"):
        assert layout.full_names(importer, {"kg_engine.gate.check"}) == {
            "kg_engine.gate.check": "scripts.kg_engine.gate.check"
        }
    # Only what some test imports is found: no test shows how `bootstrap` is imported.
    assert layout.full_names("scripts/kg_engine/server.py", {"bootstrap.main"}) == {}


def test_a_file_s_home_is_the_directory_it_is_imported_from() -> None:
    layout = layout_of(BURGESS, {"tests/test_server.py": {"kg_engine.server", "bootstrap"}})
    assert layout.found == {("scripts", "kg_engine"), ("scripts", "bootstrap")}
    assert layout.home_of("scripts/kg_engine/server.py") == "scripts"
    assert layout.home_of("scripts/bootstrap.py") == "scripts"
    assert layout.home_of("scripts/other.py") == ""
    assert layout.home_of("hooks/precontext.py") == ""


@pytest.mark.parametrize(
    "path",
    [
        pytest.param("shop/cart.py", id="at-the-root"),
        pytest.param("src/shop/cart.py", id="in-src"),
        pytest.param("lib/shop/cart.py", id="in-lib"),
    ],
)
def test_a_name_the_root_src_or_lib_explains_is_looked_for_no_further(path: str) -> None:
    """Another copy of the package, an example's or a vendored one, changes no name."""
    layout = layout_of(
        {path, "examples/shop/cart.py"}, {"examples/tests/test_cart.py": {"shop.cart.total"}}
    )
    assert layout.found == frozenset()
    assert layout.full_names("examples/tests/test_cart.py", {"shop.cart.total"}) == {}


@pytest.mark.parametrize("package", ["src", "shop"])
def test_a_directory_that_is_a_package_holds_none(package: str) -> None:
    """`meal-manager`'s `src` has an `__init__.py`: its modules are `src.dish`, whatever puts the
    directory on a test's path, and any other package directory is read the same."""
    files = {f"{package}/__init__.py", f"{package}/dish.py", f"{package}/repos/json_dish.py"}
    layout = layout_of(files, {"tests/test_dish.py": {"dish.Dish", "repos.json_dish"}})
    assert layout.found == frozenset()
    assert layout.full_names("tests/test_dish.py", {"dish.Dish"}) == {}


def test_a_package_below_a_directory_of_its_own_is_found() -> None:
    """A repository of several packages, each with a `src`."""
    files = {
        "packages/core/src/core/__init__.py",
        "packages/core/src/core/gate.py",
        "packages/web/src/web/routes.py",
        "packages/web/setup.py",
    }
    layout = layout_of(
        files,
        {
            "packages/core/tests/test_gate.py": {"core.gate.check"},
            "packages/web/tests/test_routes.py": {"core.gate", "web.routes"},
        },
    )
    assert layout.found == {("packages/core/src", "core"), ("packages/web/src", "web")}
    assert layout.full_names("packages/web/src/web/routes.py", {"core.gate.check"}) == {
        "core.gate.check": "packages.core.src.core.gate.check"
    }
    assert layout.home_of("packages/core/src/core/gate.py") == "packages/core/src"


SERVICES = {
    "services/billing/app/__init__.py",
    "services/billing/app/main.py",
    "services/search/app/__init__.py",
    "services/search/app/db.py",
    "services/search/app/main.py",
}


def test_a_service_s_tests_import_their_own_service() -> None:
    """Two services name their package `app`, and each one's tests and modules mean its own."""
    layout = layout_of(
        SERVICES,
        {
            "services/billing/tests/test_main.py": {"app.main.run"},
            "services/search/tests/test_main.py": {"app.main.run"},
        },
    )
    assert layout.found == {("services/billing", "app"), ("services/search", "app")}
    for service in ("billing", "search"):
        for importer in ("tests/test_main.py", "app/main.py"):
            assert layout.full_names(f"services/{service}/{importer}", {"app.main.run"}) == {
                "app.main.run": f"services.{service}.app.main.run"
            }


def test_a_name_several_directories_explain_is_left_alone() -> None:
    """From the root, nothing says which service's `app.main` a test imports, and only one
    service has an `app.db`."""
    importer = "tests/test_services.py"
    layout = layout_of(SERVICES, {importer: {"app.main.run", "app.db.connect"}})
    assert layout.found == {("services/search", "app")}
    assert layout.full_names(importer, {"app.main.run", "app.db.connect"}) == {
        "app.db.connect": "services.search.app.db.connect"
    }


def test_a_name_a_service_s_own_package_binds_is_no_other_service_s_module() -> None:
    """`from app import db` in billing's tests is what billing's `app/__init__.py` binds."""
    importer = "services/billing/tests/test_db.py"
    layout = layout_of(SERVICES, {importer: {"app.db"}})
    assert layout.found == {("services/billing", "app")}
    assert layout.full_names(importer, {"app.db"}) == {"app.db": "services.billing.app.db"}


@pytest.mark.parametrize("tests", ["tests", "packages/core/tests"])
def test_the_tests_own_helper_is_no_package_of_the_product(tests: str) -> None:
    """`helpers`, beside the test that imports it, is not the product's module of that name."""
    importer = f"{tests}/test_gate.py"
    layout = layout_of({f"{tests}/helpers.py", "scripts/helpers.py"}, {importer: {"helpers.make"}})
    assert layout.found == frozenset()


@pytest.mark.parametrize("marker", [set(), {"tests/__init__.py"}])
def test_tests_laid_out_as_the_package_do_not_hide_it(marker: set[str]) -> None:
    """`tests/kg_engine/__init__.py` is a `kg_engine` too, and has no `server`."""
    importer = "tests/kg_engine/test_server.py"
    files = {*BURGESS, *marker, "tests/kg_engine/__init__.py", "tests/kg_engine/helpers.py"}
    layout = layout_of(files, {importer: {"kg_engine.server.KGEngine", "kg_engine.helpers"}})
    assert layout.found == {("scripts", "kg_engine")}
    assert layout.full_names(importer, {"kg_engine.server", "kg_engine.helpers.make"}) == {
        "kg_engine.server": "scripts.kg_engine.server"
    }


def test_a_standard_library_name_is_the_standard_library_s() -> None:
    """Python finds `json` there first, whatever `scripts/json.py` holds."""
    layout = layout_of({"scripts/json.py"}, {"tests/test_json.py": {"json.loads"}})
    assert layout.found == frozenset()


def test_one_file_imports_a_module_by_a_single_name() -> None:
    """A plugin for `redis` imports the installed package beside its own module, whose path ends
    in that name: what it calls `redis` is not `telemetry.instrumentation.redis`."""
    plugin = "plugins/redis/src/telemetry/instrumentation/redis"
    files = {f"{plugin}/__init__.py", f"{plugin}/version.py"}
    both = {"plugins/redis/tests/test_redis.py": {"redis.Redis", "telemetry.instrumentation.redis"}}
    layout = layout_of(files, both)
    assert layout.found == {("plugins/redis/src", "telemetry")}
    # Nor is it in a file that imports `redis` alone.
    alone = {**both, "plugins/redis/tests/test_client.py": {"redis.Redis"}}
    assert layout_of(files, alone).found == {("plugins/redis/src", "telemetry")}


def test_a_name_no_file_explains_finds_nothing() -> None:
    """A directory named after an installed package holds no module of the name imported."""
    files = {"integrations/django/middleware.py", "integrations/django/settings.py"}
    layout = layout_of(files, {"tests/test_middleware.py": {"django.conf.settings", "pytest"}})
    assert layout.found == frozenset()


def test_the_order_files_come_in_changes_nothing() -> None:
    imports = {
        "services/billing/tests/test_main.py": {"app.main"},
        "services/search/tests/test_main.py": {"app.db"},
        "tests/test_services.py": {"app.db", "app.main"},
    }
    expected = layout_of(SERVICES, imports)
    for files in (sorted(SERVICES), sorted(SERVICES, reverse=True)):
        for paths in (sorted(imports), sorted(imports, reverse=True)):
            layout = SourceLayout.of(
                files, {path: imports[path] for path in paths}, lambda path: True
            )
            assert layout.found == expected.found


def test_a_search_past_its_bound_finds_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Half a search could name one directory where two have the module."""
    monkeypatch.setattr(source_layout, "MAX_PLACES", 4)
    layout = layout_of(BURGESS, {"tests/test_server.py": {"kg_engine.server"}})
    assert layout.incomplete
    assert layout.found == frozenset()
    assert layout.full_names("tests/test_server.py", {"kg_engine.server"}) == {}


def test_directories_and_names_are_read_down_to_a_depth() -> None:
    home = "/".join("abcdefgh")
    importer = "tests/test_gate.py"
    assert layout_of({f"{home}/core/gate.py"}, {importer: {"core.gate"}}).found == {(home, "core")}
    assert layout_of({f"{home}/i/core/gate.py"}, {importer: {"core.gate"}}).found == frozenset()
    layout = layout_of({"scripts/core.py"}, {importer: {"core" + ".a" * 5000}})
    assert layout.found == {("scripts", "core")}


@pytest.mark.parametrize(
    ("path", "name", "own"),
    [
        pytest.param("scripts/kg_engine/server.py", "kg_engine.gate.check", True, id="a-symbol"),
        pytest.param("scripts/kg_engine/server.py", "kg_engine.gate", True, id="a-module"),
        pytest.param("scripts/kg_engine/ops/run.py", "kg_engine.gate", True, id="from-deeper"),
        pytest.param("scripts/kg_engine/server.py", "kg_engine.absent", False, id="no-module"),
        pytest.param("scripts/kg_engine/server.py", "bootstrap.main", False, id="beside-it"),
        pytest.param("hooks/precontext.py", "kg_engine.gate.check", False, id="from-elsewhere"),
        pytest.param("billing/core/run.py", "core.gate.check", False, id="inside-a-package"),
        pytest.param("core.py", "core.gate", False, id="in-no-directory"),
    ],
)
def test_a_module_s_own_package_is_the_one_its_path_goes_through(
    path: str, name: str, own: bool
) -> None:
    files = frozenset({*BURGESS, "billing/__init__.py", "billing/core/gate.py"})
    assert in_own_package(path, name, files) is own
