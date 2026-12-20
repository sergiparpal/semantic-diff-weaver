"""A name in a message: read as it is where it is ordinary, and as text alone where it is not."""

from __future__ import annotations

import pytest

from semantic_diff_weaver.textutil import MAX_SHOWN_NAME_CHARS, escape_unprintable, shown_name


@pytest.mark.parametrize(
    "character",
    [
        pytest.param(chr(code), id=f"U+{code:04X}")
        for code in (
            *(0x00, 0x07, 0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x1B, 0x1C, 0x7F, 0x85, 0x9B, 0xA0),
            *(0xAD, 0x200B, 0x200D, 0x2028, 0x2029, 0x202E, 0x2066, 0xD83D, 0xFEFF, 0x10FFFF),
        )
    ],
)
def test_a_character_that_is_not_printable_is_written_as_its_escape(character: str) -> None:
    escaped = escape_unprintable(f"before{character}after")
    assert escaped == f"before{ascii(character)[1:-1]}after"
    assert escaped.isprintable()
    assert shown_name(f"before{character}after") == escaped


@pytest.mark.parametrize(
    "name",
    [
        "src/shop/money.py",
        "paths.include.0",
        "Cart.total.<locals>.limit",
        "docs/Größe, ñandú — 日本語.md",
        "app/[slug]/page.py",
        "C#/notes (2).md",
        'it\'s "quoted" `code` and a \\ backslash',
        "",
    ],
)
def test_an_ordinary_name_is_shown_as_it_is(name: str) -> None:
    assert escape_unprintable(name) == name
    assert shown_name(name) == name


def test_a_long_name_is_cut_as_a_symbol_is() -> None:
    assert shown_name("k" * MAX_SHOWN_NAME_CHARS) == "k" * MAX_SHOWN_NAME_CHARS
    cut = "k" * (MAX_SHOWN_NAME_CHARS - 3) + "..."
    assert shown_name("k" * (MAX_SHOWN_NAME_CHARS + 1)) == cut
    assert shown_name("k" * 1_000_000) == cut
    # An escape counts for the characters it takes.
    assert len(shown_name(chr(0x10FFFF) * MAX_SHOWN_NAME_CHARS)) == MAX_SHOWN_NAME_CHARS


@pytest.mark.parametrize(
    ("name", "shown"),
    [
        ("##[error]x", "##\\[error]x"),
        ("docs/##[error file=a.py]x.md", "docs/##\\[error file=a.py]x.md"),
        ("##vso[task.setvariable variable=x]y", "##vso\\[task.setvariable variable=x]y"),
        ("[a]#b#[error]x[y]", "[a]#b#\\[error]x\\[y]"),
        # Printable, and passed over by a comparison that goes by culture, as .NET's search for
        # the two number signs and the bracket does: a variation selector and a Hebrew accent.
        *(
            (f"#{mark}#{mark}[error]x", f"#{mark}#{mark}\\[error]x")
            for mark in (chr(0xFE0F), chr(0x0591))
        ),
    ],
    ids=["command", "in-a-path", "azure", "brackets-before", "selector", "accent"],
)
def test_no_name_holds_a_command_that_a_runner_obeys_anywhere_in_a_line(
    name: str, shown: str
) -> None:
    assert shown_name(name) == shown
