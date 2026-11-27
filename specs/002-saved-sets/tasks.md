# Tasks — Saved sets (002)

- [x] T001 Define the set store, ID rule, and atomic JSON format in `aterm/sets.py`.
- [x] T002 Implement save/overwrite, list, load, and delete with validation.
- [x] T003 Reject path traversal and invalid names; skip corrupt files when listing.
- [x] T004 Add `Workspace.reset()` to destroy tabs and notebooks without tmux calls.
- [x] T005 Add `save_current_set`, `load_named_set`, and `delete_named_set` to `aterm/app.py`; persist before resetting the UI.
- [x] T006 Add the **Sets** menu with Save, Load, and Delete, with confirmations.
- [x] T007 Ensure loading reconciles live sessions and never creates a replacement; missing sessions stay ended.
- [x] T008 Unit tests: store round-trip, overwrite, corrupt files, path safety, app actions, workspace reset, no tmux during load.
- [x] T009 Integrated GUI check: save, load, reattach the same session, delete; screenshots recorded.
- [x] T010 Document the feature, storage, decisions, and acceptance in `specs/002-saved-sets/spec.md`, `README.md`, and the verification report.
