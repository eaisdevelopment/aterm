# Repository Guidelines

ATerm is a Python 3 + GTK 3 desktop application. The repository is public at github.com/eaisdevelopment/aterm; `main` is the working branch and `stable` marks the last checkpoint the owner would roll back to.

## Project Structure & Module Organization

The package is flat at the repository root so `python3 -m aterm` runs without installation:

- `aterm/__main__.py` — entry point; dependency bootstrap runs before GUI imports.
- `aterm/model.py` — persisted entities (`Group`, `Project`, `Terminal`) and runtime state.
- `aterm/config.py` — XDG path, validation, and atomic JSON replacement.
- `aterm/tmux.py` — dedicated-server argv construction and bounded metadata execution.
- `aterm/terminal.py` — terminal creation order and the VTE attachment tab.
- `aterm/navigator.py` — groups/projects tree; only projects are selectable.
- `aterm/workspace.py` — one notebook per project in a `Gtk.Stack`.
- `aterm/viewer.py` — text viewer, its GIO monitor, and atomic saves (`specs/003-file-editing/`).
- `aterm/viewer_find.py` — find next/previous, go-to-line and the Ln/Col readout inside one viewer buffer (BL-D3); moves marks only, never edits.
- `aterm/sets.py`, `aterm/files.py` — saved-set store and the on-demand file tree.
- `aterm/deps.py`, `aterm/dialogs.py`, `aterm/app.py` — startup checks, dialogs, application shell.
- `aterm/icons.py`, `packaging/icons/` — the app mark (16–512 px) and the GTK default-icon wiring.
- `bin/aterm` — launcher; `packaging/aterm.desktop.in` — desktop entry template.
- `tests/unit/` — pytest suite; `tests/acceptance/` — manual A–F checklists and results.
  `tests/unit/conftest.py` holds the opt-in isolation fixtures (`isolated_env`, `tmux_binary`,
  `live_server`); `tests/unit/test_live_tmux.py` is the real-tmux gate that uses them.

Keep configuration/model/tmux logic separate from widget code. Do not add abstractions for hypothetical platforms.

## Build, Test, and Development Commands

- Run: `python3 -m aterm` from the repository root, or `bin/aterm` **by path** from anywhere
  (`/path/to/aterm/bin/aterm`) - a bare `bin/aterm` is a relative path and fails outside the
  checkout, which is how acodex reproduced an exit 127 against an earlier wording.
- Test: `python3 -m pytest -q`. Any isolated or destructive manual run goes through
  `dbus-run-session --` with a private `XDG_CONFIG_HOME` and `TMUX_TMPDIR`: the app's
  `GtkApplication` id is fixed, so without a bus of its own a second run only activates the
  first instance - it does not test anything, and under Xvfb it can stall before a window exists.
- No build or install: use `/usr/bin/python3`; PEP 668 and the missing `python3.12-venv` rule out pip/venv workflows.
- Isolate destructive tests with `XDG_CONFIG_HOME` and `TMUX_TMPDIR` set before launch.

## Coding Style & Naming Conventions

Python 3.12, standard library plus PyGObject. Use 4-space indentation, type hints on public functions, and module/class docstrings that state the invariant being protected. Keep tmux subprocess calls as argument arrays (never `shell=True`) and run blocking work off the GTK main thread. Follow the conventions in adjacent modules.

## Testing Guidelines

Use pytest for display-free logic (model invariants, config atomicity/preservation, tmux argv/parsing, dependency messages, monitor filtering). GTK widget tests may run on a live display and must skip cleanly when none is available. The specification's §10 tables A–F remain manual acceptance on the real integrated application; unit tests supplement but never replace them. Report the display server exercised (X11 or Wayland).

## Commit & Pull Request Guidelines

Use short, imperative commit subjects such as `Document local setup`. In pull requests, summarize the change and report the checks you ran. Link the issue when one exists and attach screenshots or sample output when they help reviewers verify a visible change.
