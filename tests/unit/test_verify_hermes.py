"""Offline checks of how `scripts/verify_hermes.py` names the Hermes release it verified.

Releases after 0.19.0 exist only as Git tags. A Hermes built from one reported `0.0.0` as its
distribution version up to v1.0.6, and v1.0.7 reports 1.0.6, so for a build from a tag, which is
installed from a directory, the label falls back to the name Hermes gives itself.
"""

from __future__ import annotations

import importlib.metadata
import sys
from types import SimpleNamespace

import pytest

from scripts import verify_hermes
from scripts.verify_hermes import (
    UNKNOWN_SOURCE_BUILD,
    hermes_version_label,
    installed_from_a_directory,
)


def _never_read() -> SimpleNamespace:
    raise AssertionError("a release from PyPI is named by its metadata alone")


def test_a_release_from_pypi_is_named_by_its_metadata(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(verify_hermes, "installed_from_a_directory", lambda: False)

    assert hermes_version_label("0.14.0", version_info=_never_read) == "0.14.0"


def test_a_build_that_declares_another_version_is_named_as_hermes_names_itself(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # v1.0.7's pyproject.toml declares 1.0.6, and Hermes built from the tag names itself 1.0.7.
    monkeypatch.setattr(verify_hermes, "installed_from_a_directory", lambda: True)
    info = SimpleNamespace(base_version="1.0.7", commit="364f6582025d4c9c85690e1030924699f175b02d")

    label = hermes_version_label("1.0.6", version_info=lambda: info)

    assert label == "1.0.7 (source checkout 364f6582025d)"


@pytest.mark.parametrize(
    ("recorded", "from_a_directory"),
    [
        pytest.param(
            '{"url": "file:///src/hermes-agent", "dir_info": {"editable": true}}',
            True,
            id="editable-checkout",
        ),
        pytest.param('{"url": "file:///src/hermes-agent", "dir_info": {}}', True, id="checkout"),
        pytest.param(None, False, id="from-an-index"),
        pytest.param(
            '{"url": "https://example.invalid/hermes_agent-0.14.0-py3-none-any.whl", '
            '"archive_info": {}}',
            False,
            id="archive",
        ),
        pytest.param('{"url": "file:///src", "dir_info": "editable"}', False, id="malformed-info"),
        pytest.param("[]", False, id="not-an-object"),
        pytest.param("{not json", False, id="unreadable"),
    ],
)
def test_an_install_from_a_directory_is_read_from_its_direct_url_record(
    monkeypatch: pytest.MonkeyPatch, recorded: str | None, from_a_directory: bool
) -> None:
    def distribution(name: str) -> SimpleNamespace:
        assert name == "hermes-agent"
        return SimpleNamespace(
            read_text=lambda filename: recorded if filename == "direct_url.json" else None
        )

    monkeypatch.setattr(importlib.metadata, "distribution", distribution)

    assert installed_from_a_directory() is from_a_directory


def test_a_distribution_that_is_not_installed_is_not_from_a_directory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def distribution(name: str) -> SimpleNamespace:
        raise importlib.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(importlib.metadata, "distribution", distribution)

    assert installed_from_a_directory() is False


def test_a_source_build_is_named_as_hermes_names_itself() -> None:
    info = SimpleNamespace(base_version="0.23.0", commit="2bd378ed1b8d6bf2192cb26e0a55ff3091e6bd19")

    label = hermes_version_label("0.0.0", version_info=lambda: info)

    assert label == "0.23.0 (source checkout 2bd378ed1b8d)"


def test_a_source_build_from_an_unstamped_archive_reads_as_unknown() -> None:
    info = SimpleNamespace(base_version="unknown", commit=None)

    assert hermes_version_label("0.0.0", version_info=lambda: info) == UNKNOWN_SOURCE_BUILD


def test_a_failure_to_read_the_version_leaves_it_unknown_rather_than_failing() -> None:
    def broken() -> SimpleNamespace:
        raise RuntimeError("git is not on PATH")

    assert hermes_version_label("0.0.0", version_info=broken) == UNKNOWN_SOURCE_BUILD


def test_a_source_build_without_the_version_module_reads_as_unknown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, "hermes_cli", None)

    assert hermes_version_label("0.0.0") == UNKNOWN_SOURCE_BUILD
