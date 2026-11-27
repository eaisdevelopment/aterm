# Tasks: file editing (003)

Format: `- [ ] [TaskID] [P?] Description with file path`

## Phase 1 — Store logic (test-first)

- [x] T001 `tests/unit/test_viewer_edit.py` — dirty tracking, atomic save, mode preservation,
      no-op save, conflict detection, encoding refusal, Save As retarget (write first, watch fail)
- [x] T002 `aterm/viewer.py` — `save_text_atomic(path, text, mode)` helper with temp file,
      flush, `os.replace`, mode preserved
- [x] T003 `aterm/viewer.py` — `SaveConflictError`, `SaveRefusedError`; disk snapshot
      (mtime_ns, size) captured on load and after each save
- [x] T004 `aterm/viewer.py` — `ViewerTab` editable when content decoded; `is_dirty()`,
      `save(force=False)`, `save_as(path)`, `reload()`, dirty callback

## Phase 2 — UI wiring

- [x] T005 `aterm/viewer.py` — Save button in a small toolbar, enabled only when dirty;
      Ctrl+S and Ctrl+Shift+S accelerators scoped to the viewer
- [x] T006 `aterm/viewer.py` — self-save does not reload; external change with dirty buffer
      keeps edits and shows the conflict message; reload ignored while dirty
- [x] T007 `aterm/workspace.py` — tab label shows `●` while dirty; updates on dirty change
- [x] T008 `aterm/app.py` — close-tab, project removal and quit ask Save / Discard / Cancel;
      Save As file chooser; conflict dialog (Overwrite / Reload / Cancel)

## Phase 3 — Documentation and verification

- [x] T009 `tests/unit/` — workspace and app tests for the dirty label and close prompt
- [x] T010 Update `CLAUDE.md`, `AGENTS.md`, `README.md`, `docs/verification-report.md`,
      `tests/acceptance/results.md` (E-table extension)
- [x] T011 Full suite run (300 tests, 298 pass); owner edited and saved a real project file on 2026-11-27
