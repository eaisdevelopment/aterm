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

    # C-01 is the UI-01 focus rule, C-04 is STB-05's named target.
    assert "moving the cursor is not choosing a" in text
    assert "+ in Billing API" in text
    # C-02 must not blur Detached into Ended.
    assert "not the same as Ended" in text
