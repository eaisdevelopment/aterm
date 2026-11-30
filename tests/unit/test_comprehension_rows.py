"""The four comprehension rows exist and stay four (QLT-50, decision D-08)."""

from __future__ import annotations

import pathlib

ROWS = pathlib.Path(__file__).resolve().parents[1] / "acceptance" / "comprehension.md"


def test_the_four_comprehension_questions_are_recorded():
    text = ROWS.read_text(encoding="utf-8")

    for marker in ("C-01", "C-02", "C-03", "C-04"):
        assert f"## {marker}" in text, marker
    assert text.count("**Ask") == 4
    assert text.count("**Right answer:**") == 4
    assert "Owner | Date" in text, "each row needs an owner sign-off column"


def test_the_rows_name_the_behaviour_this_release_built():
    text = ROWS.read_text(encoding="utf-8")
    # The rows wrap, so the assertions run on the flattened text.
    flat = " ".join(text.split())

    # C-01 is the UI-01 focus rule, in the words the row now uses: the cursor
    # is not a choice, and it names both halves of the behaviour rather than
    # only the slogan - an arrow key leaves the keyboard in the tree, a click
    # on a different project hands it over.
    assert "the cursor is not a choice" in flat
    assert "moving the cursor with the arrow keys does not" in flat
    assert "Clicking a *different* project hands the keyboard" in flat
    assert "+ in Billing API" in flat
    # C-02 must not blur Detached into Ended.
    assert "It is not Ended, which means the session is gone" in flat
