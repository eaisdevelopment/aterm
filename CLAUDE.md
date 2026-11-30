# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project status

ATerm has a ratified specification and a shipped 0.1.0 release. The repository is public at github.com/eaisdevelopment/aterm: `main` carries the work, `v0.1.0` and `stable` are tags, and CI (`tests` workflow) runs the suite and a launch smoke test on every push. The SpecKit 1.4.2 scaffold and the `specs/` artifacts record what exists and what remains.

- `docs/specification/ATerm_MVP_Specification.md` — the MVP specification and the source of truth for scope, architecture, and acceptance tests. Read it before implementing anything.
- `specs/001-aterm-mvp/` — `spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/`, `quickstart.md`, `tasks.md`.
- `aterm/` — flat Python package; `AGENTS.md` maps each module to its responsibility (keep that map current when adding a module).
- `bin/aterm` — launcher; `bin/setup [--dev] [--acceptance] [--list]` — installs the apt packages (runtime, test, acceptance tooling);
  `bin/install-desktop` — renders `packaging/aterm.desktop.in` and installs it as `io.github.aterm.Aterm.desktop`
  (the filename must equal the app id for Wayland to match the window) plus the `packaging/icons/` mark at 16–512 px
  (small sizes are the A alone, the wordmark needs ≥128 px).
- `tests/unit/` — pytest suite; `tests/acceptance/` — manual A–F checklists, `results.md`, evidence, and `gui_launcher.py`
  (headless Xvfb launcher that calls `do_activate()` directly, because `GApplication.run()` stalls on Xvfb);
  `tests/projects/` — sample project directories for acceptance runs.
- `AGENTS.md` — contributor expectations (layout, commands, commits); update it as the codebase takes shape.
- `CHANGELOG.md`, `docs/verification-report.md` — record each change and what was actually verified.
- `.specify/` — SpecKit tooling: templates, bash scripts, integration state, constitution.
- `.claude/skills/speckit-*/SKILL.md` — the SpecKit commands as Claude Code project skills.
- `.specify/memory/constitution.md` — ratified v2.2.0 with five principles; the plan Constitution Check gates on it.
- `QWEN.md` — empty placeholder; nothing to follow there.

## Product shape

A single-window Ubuntu desktop app for organising terminal work across projects: groups → projects (existing local directories) → independent terminal tabs plus monitored text viewers that can be edited and saved in place. It is explicitly not an IDE, agent orchestrator, or task manager; Claude Code, Codex, and similar tools are ordinary interactive programs running inside the terminals.

Stack (spec §2): Python 3 + PyGObject/GTK 3 for the UI, VTE for GTK 3 (`Vte` 2.91) for real PTYs, a dedicated tmux server for persistent sessions, a JSON config at `$XDG_CONFIG_HOME/aterm/config.json` (window geometry separately in `window.json`), and GIO `GFileMonitor` for open files. No database, daemon, network service, or browser runtime.

`aterm/__main__.py` runs `deps.bootstrap_environment()` before importing any GUI module, so a missing typelib yields a message instead of a traceback; keep `gi`/GTK imports out of modules that load before that check.

## Architecture invariants

Two lifetimes are deliberately separated: the GUI process owns presentation and VTE attachment clients; the tmux server owns terminal sessions. Most non-obvious rules follow from that split.

- Every tmux call addresses the dedicated server (`tmux -L aterm`). Never touch the user's default tmux server or config.
- Session names derive from stable internal terminal IDs, not project names or paths. Address sessions exactly (`-t =<name>`) for destructive operations to defeat tmux prefix matching.
- Session lifetime must not depend on the VTE widget or GUI: never enable destroy-on-last-client-detach, never `kill-server`, never kill sessions on GUI shutdown, crash, or SIGKILL.
- Creation order is fixed: verify directory → persist terminal identity and project association → create the tmux session → attach the VTE client. Persisting first prevents an abrupt GUI death from orphaning a live session.
- Threading: blocking tmux work runs on `tmux.AsyncRunner` (a small thread pool); `AtermApplication._run_background` marshals results back with `GLib.idle_add`. Workers only call tmux — they never touch widgets, mutate `AppState`, or call `save_config`. Terminal creation is split accordingly: `register_terminal` persists on the GTK thread, then `create_session_for` runs in the worker, and a failure removes the persisted entry back on the GTK thread (`tests/unit/test_creation_thread.py` pins this).
- Reconnection attaches to existing sessions and never launches a replacement shell or agent. A dead session is shown as ended, never as "recovered".
- Config is written on change via atomic file replacement, not on exit. An unreadable or invalid config is reported and preserved; never overwrite it with an empty one.
- Project files are written only by an explicit save from an open viewer (`specs/003-file-editing/`, constitution v2.0.0): atomic temp-file replace, permission bits preserved, no write when nothing changed, saves refused for content that did not decode as UTF-8, and unsaved edits are never discarded by an external change. Nothing else may write to a project.
- No indexing or background scanning. Directory contents load on demand and are re-read on navigation; only files open in viewers are monitored. No recursive project watcher, no `subprocess` on the GTK main thread.
- VTE must stay a real terminal: no pipes instead of a PTY, no `capture-pane` polling instead of live attachment, bounded scrollback only.
- Clipboard is an acceptance requirement: Ctrl+C copies only when VTE has a selection and otherwise forwards the control character; Ctrl+V uses VTE's `paste_clipboard` and consumes the accelerator; the right-click Copy/Paste menu lives inside the terminal widget.
- Navigation and group changes are metadata-only: moving a project between groups or removing it never moves/deletes files on disk or restarts sessions.

## Spec-driven workflow (SpecKit 1.4.2, Claude Code integration)

Spec Kit is installed as the Claude Code integration. Each command is a project skill at `.claude/skills/speckit-<name>/SKILL.md` for `analyze`, `checklist`, `clarify`, `constitution`, `converge`, `implement`, `plan`, `specify`, and `tasks`. Invoke them as `speckit-<name>` (for example `speckit-specify`); skills are discovered at session start, so a session that predates the install must be restarted before they appear.

The expected order is constitution → specify → clarify (optional) → plan → tasks → implement, with analyze and checklist as quality gates. `generic` is intentionally not installed: Spec Kit rejects an unsafe multi-integration state, so add a second agent only through its own integration (for example `qwen` or `codex`) rather than reinstalling `generic`. Run `specify integration status` and expect `Integration status: OK`.

Feature artifacts live in `specs/###-feature-name/` (`spec.md`, `plan.md`, `tasks.md`). Create one with:

```sh
.specify/scripts/bash/create-new-feature.sh --json --short-name "short-name" 'feature description'
```

Companion scripts, all executable and supporting `--help`: `setup-plan.sh` (copies the plan template into the feature directory), `setup-tasks.sh`, `check-prerequisites.sh --json [--require-tasks --include-tasks]`, `resolve-template.sh`. The installed `specify` CLI (at `~/.local/bin/specify`) also exposes the bundled "Full SDD Cycle" workflow (`specify workflow list`, `specify workflow run speckit`) with review gates after specify and plan.

The document in `docs/specification/` is an already-completed specification; treat it as input to planning, not as something to re-specify through the workflow.

## Build, test, run

No build or install step: ATerm is a flat `aterm/` package run with the system `/usr/bin/python3`. PEP 668 blocks pip installs and `python3.12-venv` is absent, so do not introduce a venv or editable install.

- Run from the repository root: `python3 -m aterm`
- Run from any directory: `bin/aterm`
- Install dependencies: `bin/setup --dev` (add `--acceptance` for xdotool/ydotool/clipboard/Xvfb tooling)
- Unit tests: `python3 -m pytest -q`; one file or test: `python3 -m pytest -q tests/unit/test_tmux.py` / `... -k <name>`
- `tests/unit/conftest.py` provides opt-in fixtures: `isolated_env` (throwaway `XDG_CONFIG_HOME` and
  `TMUX_TMPDIR`), `tmux_binary` (a visible skip when tmux is absent) and `live_server` (a private
  server killed in teardown). They are not autouse. Each GTK test module still gates itself with
  `pytestmark = pytest.mark.skipif(not _display_available(), ...)` via `Gtk.init_check()`. There is no
  formatter; the linter is `python3 -m pyflakes aterm`, run by CI and by `bin/setup --dev`.
- Reproduce CI locally: `xvfb-run -a -s "-screen 0 1600x1000x24" dbus-run-session -- python3 -m pytest -q`
- Isolated destructive testing: set `XDG_CONFIG_HOME` and `TMUX_TMPDIR` before launch, then clean up with `tmux -L aterm kill-server` **with the same `TMUX_TMPDIR`**.

CI (`.github/workflows/tests.yml`) is stricter than a local run in two ways: the suite runs under Xvfb and **fails if the summary line reports any skipped test** (a skip means the display path broke), and the `launch` job runs `python3 -m aterm` for ten seconds and **fails if the app writes anything to stdout/stderr**. New GTK tests must therefore pass under Xvfb rather than skip, and runtime code must not print, log to the console, or emit GTK/GLib warnings.

Verified on this machine: Python 3.12.3, PyGObject 3.48.2, GTK 3.24.41, VTE 0.76.0 (namespace 2.91), GLib 2.80.0, tmux 3.4 (a user-local wrapper at `~/.local/bin/tmux`; `/usr/bin/tmux` is absent). Ubuntu packages: `python3-gi`, `gir1.2-gtk-3.0`, `gir1.2-vte-2.91`.

Testing is acceptance-driven: spec §10 defines tables A–F, run against the real integrated application on an Ubuntu desktop, not mocked units. The unit suite supplements but cannot substitute for those tests. Clipboard tests require real keyboard and mouse input — a successful paste into a GTK entry does not prove terminal paste. Report which display server (X11 or Wayland) was exercised, and report unverified external-agent cases instead of claiming compatibility.

## Scope and conventions

- Do not add features beyond the §1.1 required capabilities. §1.2 lists what is explicitly out of scope; a new product decision needs approval before implementation.
- Owner-approved post-MVP extensions, each with its own spec: `specs/002-saved-sets/` (named
  metadata layouts), `specs/003-file-editing/` (editing with atomic saves; amended principle IV),
  `specs/004-group-deletion/` (delete an empty group), `specs/005-terminal-grid/` (tile a group's
  terminals), `specs/006-tab-menu/` (file-tab context menu and line numbers).
- All project documentation and specifications are written in English (spec §11), and the verification report must separate verified behaviour from assumptions.
- Commit subjects are short and imperative (e.g. `Document local setup`); pull requests state the checks actually run. Work on a branch rather than committing to `main` directly.
