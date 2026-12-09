"""Decision D-02: named saved snapshots retain the Layout vocabulary.

The menu, the dialogs and the README used to call the same thing a Session, a
Set and a saved layout. This test is the cheap guard the plan asked for: it
looks for the old words in user-facing strings, not in the module names, the
sets/ directory or the JSON schema, which keep their internal names.
WM-08 explicitly adds two differently scoped chosen-path session-file actions.
"""

from __future__ import annotations

import pathlib
import re

SOURCE = pathlib.Path(__file__).resolve().parents[2]
USER_FACING = [SOURCE / "aterm" / name for name in ("app.py", "dialogs.py")] + [
    SOURCE / "README.md"
]

FORBIDDEN = (
    "Save Session",
    "Load Session",
    "Delete Session",
    "No saved sessions",
    "Save Current Set",
    "Load Set",
    "Delete Set",
    "Cannot save set",
    "Cannot load set",
    "Cannot delete set",
    # Caught by acodex on PR #7: the confirmations and one error still said Set.
    "Overwrite set",
    "Load set",
    "Delete set",
    "Save set",
    "saved set",
)

# WM-08 uses these exact owner-requested labels for portable metadata files;
# the old generic Save/Load Session wording remains forbidden everywhere else.
SESSION_FILE_LABELS = ("Save Session As…", "Load Session…")


def test_no_user_facing_old_vocabulary_remains():
    offenders = []
    for path in USER_FACING:
        text = path.read_text(encoding="utf-8")
        for label in SESSION_FILE_LABELS:
            text = text.replace(label, "")
        for phrase in FORBIDDEN:
            if phrase in text:
                offenders.append(f"{path.name}: {phrase}")
    assert offenders == [], offenders


def test_the_internal_names_are_untouched():
    """Sets stay sets on disk: the rename is copy, not a migration."""
    assert (SOURCE / "aterm" / "sets.py").exists()
    text = (SOURCE / "aterm" / "sets.py").read_text(encoding="utf-8")
    assert re.search(r"def save_set\(|def load_set\(", text)
