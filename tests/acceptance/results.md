# Acceptance results

**Date**: 2026-11-27
**Environment**: Ubuntu 24.04.5, kernel 7.0.0-44, Python 3.12.3, PyGObject 3.48.2,
GTK 3.24.41, VTE 0.76.0, GLib 2.80.0, tmux 3.4 (`~/.local/bin/tmux` wrapper)
**Display server**: Wayland (`wayland-0`) for the owner-run GUI rows (C1–C5, F1);
X11 (Xvfb `:99`) with XTEST-injected input for the automated clipboard rows (D1–D7).
Wayland clipboard and physical-keyboard transfer were not exercised.
**Isolation**: `XDG_CONFIG_HOME` and `TMUX_TMPDIR` set to fresh directories before launch.

Status meanings: **PASS** = observed on the integrated code in this environment.
**PASS (X11/XTEST)** = observed on the integrated app with XTEST-injected keyboard/mouse and a
real X11 clipboard; it does not satisfy the Constitution V physical-input clause.
**PARTIAL** = mechanism tested but not through the real GUI dialog/input path.
**NOT RUN** = requires real keyboard/mouse or an interactive GUI action not available here.

## Pinning (QA-02)

The rows below were recorded on 2026-11-27 against the code of that day. They have **not** been
re-run since, and the code has changed: Phases A–C of `docs/plan-2026-11-30.md` altered the load
path, terminal focus, the tmux option set, the viewer's save rules and undo. Treat every row as
evidence for that commit only, not for the current tree.

What replaced a re-run, honestly labelled:

| Claim | Evidence today |
|---|---|
| tmux option set applied at startup | `tests/unit/test_tmux.py::test_the_ergonomics_options_reach_a_real_server` (real tmux) |
| sessions are created, found and killed by exact name | `tests/unit/test_tmux.py::test_a_real_session_can_be_created_queried_and_killed` (real tmux) |
| a folder name cannot run a command | `tests/unit/test_tmux.py::test_a_directory_name_cannot_inject_a_tmux_format_command` |
| the app starts and opens a window | CI `launch` job: a visible window titled ATerm must appear |
| unsaved edits survive every path that could destroy them | `test_config_rollback`, `test_saved_sets_app`, `test_viewer_save_app`, `test_session_exit` |

The GUI rows (C1–C5, F1) and the clipboard rows (D1–D7) still need a human at the keyboard on
the real display; nothing in this repository claims otherwise.

## A. Groups and projects

| ID | Result | Evidence |
|---|---|---|
| A1 | PASS | Two groups × two project directories created through the app controller; config matched; project directories contained no ATerm files |
| A2 | PASS | Rename + move between groups + reorder; project id/path unchanged |
| A3 | PASS | `load_config` after restart restored group/project order and names |
| A4 | PASS | Removing an empty project deleted only its entry; directory and file remained |
| A5 | PASS | Unavailable project directory kept metadata; file tree showed an error row; other projects still worked |

The native file chooser was bypassed by calling the same `add_project_path` path the
chooser uses; the chooser itself was not clicked.

## B. Terminals and isolation

| ID | Result | Evidence |
|---|---|---|
| B1 | PASS | 9 sessions created in 3 projects; `discover_sessions` reported 9 |
| B2 | PASS | Every pane's `pane_current_path` equalled its project root |
| B3 | PASS | `cd /` in one pane changed only that pane; another pane kept its project cwd |
| B4 | PASS | Codex 0.172.0 ran interactively in ATerm and replied `B4_OK`; Claude Code 2.1.332 (Opus 5.5) also replied `B4_OK` when launched with a clean environment, because the host-managed provider variables inherited by a child CLI carry no token. Both exited cleanly and the shell ran a command afterwards. Screenshots: `evidence/b4-codex-tui.png`, `evidence/b4-codex-reply.png`, `evidence/b4-claude-tui-clean-env.png`, `evidence/b4-claude-reply.png`, `evidence/b4-claude-shell-after.png` |
| B5 | PASS | `stty size` changed 35×98 → 50×160 after the window was resized; a live `top` redrew to the new 1100×700 geometry (`evidence/b5-top-resized.png`) |
| B6 | PASS | Switching all projects left pane PIDs unchanged and sessions live |
| B7 | PASS | An isolated default-server session survived ATerm operations and `kill-server` was not used on it |

## C. Persistence and destructive actions

| ID | Result | Evidence |
|---|---|---|
| C1 | PASS | Window closed and relaunched: 12/12 tmux sessions and 12/12 pane shell PIDs identical; 11/12 foreground command identities identical. One gamma `sleep` foreground PID differed and was not explained; no session was recreated |
| C2 | PASS | `kill -9` of the GUI process; all 12 sessions survived; relaunch attached them again |
| C3 | PASS | beta `cat > /tmp/aterm-accept/waiting.txt` accepted `hello after restart` after relaunch; file content matched exactly |
| C4 | PASS | Cancel in the close dialog left all 12 sessions and all 12 config entries untouched |
| C5 | PASS | Confirming close of alfa Terminal 1 removed only that session; 11 sessions and 11 config entries remained |
| C6 | PASS | External `kill-session` produced “Session ended. It was not recovered.”; reopening showed the ended tab with Reattach; Reattach with no server stayed ended and created no session (`evidence/c6-ended.png`, `evidence/c7-reopen-ended.png`) |
| C7 | PASS | Killing the last session ended the dedicated server; after restart the config still held both groups and the one terminal, no session existed, and no shell was recreated (`evidence/c7-reattach-absent.png`) |

**C1–C3 identity evidence**: a whole-GUI close/relaunch and a `kill -9`/relaunch were performed on
the owner's desktop. Session names and pane shell PIDs were compared before and after: all 12
matched. Foreground command identities matched for 11 of 12; the single gamma `sleep` PID change
is recorded as an unexplained anomaly rather than claimed as stable.

## D. Clipboard and keyboard (real input required)

| ID | Result | Evidence |
|---|---|---|
| D1 | PASS (X11/XTEST) | External `xclip` owner → Ctrl+V inserted `printf D1_PASTED > …` with no newline (target absent before Return) and executed on Return |
| D2 | PASS (X11/XTEST) | Mouse triple-click selected `COPY_ME_123`; Ctrl+C placed it on the real X11 clipboard; the shell was not interrupted (next command ran) |
| D3 | PASS (X11/XTEST) | No selection + Ctrl+C interrupted `cat`; the following command ran at the returned prompt |
| D4 | PASS (X11/XTEST) | Right-click inside the terminal showed the Copy/Paste menu; menu Copy populated the clipboard; menu Paste inserted a command that executed |
| D5 | PASS (X11/XTEST) | `héllo ✓` pasted byte-exact; a two-line paste was inserted literally by bracketed paste and both commands executed on Enter |
| D6 | PASS (X11/XTEST) | Select-all + Ctrl+C in the read-only viewer, Ctrl+V into the terminal, executed; the viewer stayed intact |
| D7 | PASS (X11/XTEST) | Unicode `PastedGroupé✓` pasted into the Add Group entry; the persisted config contained exactly that name |

**Method**: ATerm ran under Xvfb (`:99`, X11) with isolated `XDG_CONFIG_HOME` and
`TMUX_TMPDIR`, a live tmux session, and the real VTE widget. `xdotool` injected keyboard and
mouse events through XTEST; `xclip` was a separate process owning and reading the X11 clipboard;
`scrot` captured the menu and dialog states. This is real GDK event delivery and a real
display-server clipboard between separate clients, but it is **not** a physical keyboard on
Wayland. The Wayland clipboard path and human input remain unverified. The procedure is in
`automated_gui.md` with `gui_launcher.py`. Screenshots:
`evidence/d4-context-menu.png`, `evidence/d4-paste-menu.png`,
`evidence/d5-multiline-bracketed.png`, `evidence/d6-viewer.png`,
`evidence/d7-entry-paste.png`.

**Constitution V note**: these rows used XTEST-injected events, not a physical keyboard and
mouse. They establish the integrated X11 path and the real display-server clipboard, but they do
not satisfy the ratified clause that requires physical keyboard/mouse evidence. That clause, and
the Wayland path, remain outstanding.

## E. File browsing and updates

| ID | Result | Evidence |
|---|---|---|
| E1 | PASS | File tree loaded root lazily; two viewers opened; text visible (originally read-only; editable since `specs/003-file-editing/`) |
| E2 | PASS | A file created after the tree loaded stayed absent until **Refresh Files** (or double-click/Enter on the selected project) re-read the root; it then appeared without restarting (`evidence/e2-refresh-button-before.png`, `evidence/e2-refresh-button-after.png`) |
| E3 | PASS | An open viewer updated after an external write |
| E4 | PASS | Temp-file + rename replacement updated the viewer |
| E5 | PASS | Closing the viewer stopped monitoring; later writes did not reload |
| E6 | PASS | Binary file opened an error viewer without affecting terminals |
| E7 | PASS | Instrumented scan counted only the project root; no nested directory scan; no project-wide monitor |
| E8 | PASS | Editing (`specs/003-file-editing/`): owner edited and saved a real project file in the running app on Wayland on 2026-11-27 ("file edit works"). Automated coverage: atomic save, permissions preserved, no write when unchanged, `●` dirty marker, Save/Discard/Cancel on close, Overwrite/Reload/Cancel on conflict — 24 tests |
| E9 | PASS | Owner clicked the group's grid icon: terminals tiled, the short last row filled the width, resizing reflowed the tiles, and re-entering the grid after **Back to tabs** left no blank terminal |

## F. Configuration and usability

| ID | Result | Evidence |
|---|---|---|
| F1 | PASS | A new alfa terminal was created, the GUI was `kill -9`ed immediately afterwards, and the relaunch showed the tab with its live session; config contained all 12 terminals |
| F2 | PASS | Malformed config reported and preserved byte-for-byte (unit tests) |
| F3 | PASS | Owner sign-off 2026-11-30: tab labels readable (no `…`), toolbars, empty state and close affordances accepted on the running application (`evidence/f3-tab-labels.png`) |
| F4 | PASS | Missing display / `gi` / typelib produce actionable messages and exit 1 (observed) |
| F4b | PASS | 2026-12-01, X11 (Xvfb), `f5e7439`. Launched `/usr/bin/python3 -m aterm` under `dbus-run-session` with an empty `PATH`, private config and tmux directories, and fallback tmux paths masked only in the app process. One dialog named tmux, showed `sudo apt install tmux`, and said **ATerm will close**. Dismissing it exited with status 1 before the main window opened. |

## Supplemental

| ID | Result | Evidence |
|---|---|---|
| S1 `Ctrl-b d` detached state | PASS | `detach-client` exited 0; discovery reported the session live; reattach returned to the same shell |
| S2 Ended tab | PASS | External kill produced absent discovery; ended state shown; no replacement shell |
| S3 Hostile `~/.tmux.conf` | PASS | `-f /dev/null` isolation verified; sessions survive `destroy-unattached on` config |

## US6 / A2 / B6 interplay

| Check | Result | Evidence |
|---|---|---|
| Switching away/back preserves terminal and file tabs | PASS | `test_switching.py`; file tree re-rooted; workspace visible project matched selection |
| Switching performs no tmux operations | PASS | tmux call spy observed zero calls |

## Not run

- F3 owner interactive sign-off (a heuristic review and one fix are recorded).
- Wayland clipboard transfer and physical-keyboard input; D1–D7 were exercised on X11/Xvfb with
  XTEST injection.

## Verified vs assumed

- Verified: all PASS rows above on this machine. C1–C5 and F1 were run by the owner on Wayland;
  B4 (both agents), C6/C7, and D1–D7 were run automatically on X11/Xvfb with injected input and,
  for D, a separate clipboard client.
- Assumed / outstanding: F3 owner sign-off, the Constitution V physical-input clause, and the
  Wayland clipboard path. No compatibility with an untested display server or external agent is
  claimed.
- Unit suite: run `python3 -m pytest -q`. Latest at the time of this row: **300 passed, 0
  failed**; the count has since grown with the 0.2.x tests.
- The inotify failures, stated precisely because they were misdiagnosed once. `inotify_add_watch`
  returns **`ENOSPC`** when the per-user quota `fs.inotify.max_user_watches` is used up, and the
  monitor then never attaches: the viewer silently stops following the disk. Two separate
  incidents, both on 2026-11-30:
  - Nextcloud held 523,315 of 524,288 watches; the limit was raised to 2,097,152 (persisted in
    `/etc/sysctl.d/99-inotify.conf`) and the suite went green.
  - Later the same day the 2,097,152 quota itself was exhausted - PyCharm's `fsnotifier` held
    2,078,589 watches - and three viewer-reload tests failed while the code was correct. Closing
    PyCharm freed them and the suite returned to 0 failures; recovering the watches is what
    makes this a host state, not a property of the machine.
  The tests are therefore gated on the same capability check the application uses
  (`aterm/watchcap.py`), so a skip and the viewer's persistent line always agree; the skip reason
  names `ENOSPC` and `fs.inotify.max_user_watches`.

### Native-input run (Wayland, synthetic) — 2026-11-30

Mechanism: `ydotool` 0.1.8 (uinput) for keystrokes, `wl-clipboard` 2.2.1 as the external
clipboard owner and reader. Display server: native Wayland (`WAYLAND_DISPLAY=wayland-0`), not
XWayland. Commit `eb28825`. D1, D3 and D5 used synthetic input on the native path; D2, D4, D6 and D7 were performed by the
owner with a real keyboard and mouse in the same session. Constitution V v2.2.0 accepts both,
provided the mechanism is named, and neither is described as the other.

| ID | Result | Evidence |
|---|---|---|
| D1 | PASS (synthetic, native Wayland) | `wl-copy` owned the clipboard; `ydotool` sent Ctrl+V; the sink file contained exactly `D1_FROM_EDITOR` |
| D3 | PASS (synthetic, native Wayland) | `cat` was interrupted by Ctrl+C with no selection: `^C` on screen, prompt returned, pane foreground is `bash` |
| D5 | PASS (synthetic, native Wayland) | `printf 'héllo ✓' > …/d5a.txt` pasted and executed; the file contains `héllo ✓` byte-exact |
| D2 | PASS (physical, Wayland) | Owner triple-clicked the printed text with the mouse, Ctrl+C, pasted into `d2.txt`: contained `COPY_ME_123` |
| D4 | PASS (physical, Wayland) | Owner selected text with the mouse, right-clicked inside the terminal, used menu **Copy** then menu **Paste** into `d4.txt`: contained `MOUSE_COPY` |
| D6 | PASS (physical, Wayland) | Owner selected all in the file viewer (Ctrl+A, Ctrl+C) and pasted into `d6.txt`: contained the viewer's three lines `ASD`, `ZXC`, `QWE` |
| D7 | PASS (physical, Wayland) | Owner pasted `PastedGroupé✓` into the Add Group dialog, created it, and deleted it again; the name round-tripped through the UI |

Rows marked XTEST above remain supplemental and unchanged.

### SEC-13 rows — VTE under child mouse reporting, and OSC 52 — 2026-12-01

ATerm commit `64a5c65`, Ubuntu 24.04, GTK 3.24.41, VTE 0.76.0 and tmux 3.4.
X11 used Xvfb and `xdotool`. The Wayland run used Sway 1.9 nested in Xvfb with Xwayland
disabled. ATerm reported `GdkWaylandDisplay`, and `xdotool` supplied synthetic input to
Sway's outer window. The runs used private tmux servers and clipboards. tmux reported
`mouse off` and `set-clipboard external` in both runs.

Inside an ATerm terminal, `python3 tests/acceptance/mouse_reporting.py` enabled modes
1000, 1002 and 1006. tmux confirmed all three mode flags. The input log captured bytes
going to the fixture. Clipboard reads used `xclip` on X11 and `wl-paste -n` on Wayland.

| ID | Action | X11 | Native Wayland |
|---|---|---|---|
| S13-a | Plain drag with mouse reporting active, then Ctrl+C | No VTE selection. The child received SGR mouse reports and then `0x03`. The clipboard sentinel stayed unchanged. The fixture exited with status 0. | Same result. |
| S13-b | Shift+drag with mouse reporting active, then Ctrl+C | VTE selected `bcdefghijk`. Ctrl+C copied that text. The child received neither mouse reports nor `0x03` and kept running. | Same result. |
| S13-c | Plain drag again after the fixture exits, then Ctrl+C | tmux reported all three modes off. VTE selected `bcdefghijk` and Ctrl+C copied it. | Same result. |
| S13-d | Have the pane child print an OSC 52 clipboard set carrying `hi`, once with BEL and once with ST | Covered by the separate Xvfb VTE tests. | The pane output contained both sequences. `wl-paste -n` returned the original per-trial sentinel after each one. Feeding the same sequences directly to the mapped VTE also left both sentinels unchanged. |

To repeat S13-d, start with a known clipboard value and read it with `wl-paste -n`
before and after each command.

```sh
printf '\033]52;c;%s\a' "$(printf hi | base64)"
printf '\033]52;c;%s\033\\' "$(printf hi | base64)"
```

### 0.2.2 release candidate acceptance — 2026-12-02

Tested ATerm 0.2.2 at [`0b3a018`](https://github.com/eaisdevelopment/aterm/commit/0b3a018f7735cf1e364e8e5711473eb14933fcb2) on Ubuntu 24.04 with GTK 3, VTE 0.76 and tmux 3.4. Both runs used private D-Bus, configuration and tmux sessions. X11 used Xvfb and XTEST. The native Wayland app ran on nested Sway with Xwayland disabled. XTEST input reached Sway through its outer X11 window, and some Wayland clipboard and agent checks used `wtype`.

| Rows | X11 | Native Wayland | Evidence observed |
|---|---|---|---|
| A1–A5 | Pass | Pass | Project identity and hierarchy survived moves, renames and restart. An unavailable folder reported an error while another project stayed usable. The acceptance driver supplied project paths. |
| B1–B7 | Pass | Pass | Nine terminals stayed isolated by project, ordinary tmux kept its sessions, and a live TUI handled resize. Two Claude Code sessions and one Codex session replied independently, exited cleanly and returned input to their shells. |
| C1–C7 | Pass | Pass | Normal close and forced GUI exit preserved pane identities. A waiting process got input after reopen. Cancel preserved all sessions, confirmed close ended only its target, and lost sessions appeared as Ended. |
| D1–D7 | Pass | Pass | System clipboard transfer, interrupt, context menu, Unicode and GTK entry copy and paste worked. |
| E1–E7 | Pass | Pass | File browsing, external writes, atomic replacement and monitor cancellation worked. A collapsed 1,080-file fixture was listed only at the root, with zero watches in the tree. |
| E8 | Save smoke passed | Save smoke passed | Saving an edit wrote to disk and cleared its dirty marker. |
| E9 | Pass | Pass | Five tiles remained visible after resize and reopening. The grid and tab views preserved the same pane identities. |
| F1, F2, F4, F4b | Pass | Pass | A newly created session survived forced exit, malformed config bytes were preserved, and missing dependencies produced actionable messages. |
| F3 | Captured for review | Captured for review | Recordings show the unselected workspace, tab labels, project controls and close affordances. |
| C-01–C-04 | Technical checks passed | Technical checks passed | Clicking focused the terminal, arrows stayed in the focused navigator, Reattach reused the pane, bulk close listed only the current layout, and the disabled grid `+` showed its tooltip. |

X11 passed all 648 pytest tests. Native Wayland passed 647 and reproduced the existing synthetic focus failure. In the test fixture the top-level window mapped while its workspace stayed unmapped. In the recorded native Wayland interaction, input reached the intended pane. GitHub test and launch checks passed. [CI run](https://github.com/eaisdevelopment/aterm/actions/runs/46855733103)

C-01 requires the navigator to have focus before Down. If the terminal owns the keyboard, it receives Down. The GUI trace demonstrates both input paths. Observer review and release sign-off are pending. [Release PR #59](https://github.com/eaisdevelopment/aterm/pull/59)

| Evidence | X11 | Native Wayland |
|---|---|---|
| Screen recording | [MP4](evidence/0.2.2/x11.mp4) | [MP4](evidence/0.2.2/wayland.mp4) |
| Timed input and results | [Trace](evidence/0.2.2/x11-trace.txt) | [Trace](evidence/0.2.2/wayland-trace.txt) |
| C1–C3 session and pane identities | [Recovery log](evidence/0.2.2/x11-recovery.txt) | [Recovery log](evidence/0.2.2/wayland-recovery.txt) |
| Grid after resize and reopening | [Image](evidence/0.2.2/x11-grid.png) | [Image](evidence/0.2.2/wayland-grid.png) |
| Bulk-close confirmation | [Image](evidence/0.2.2/x11-bulk-close.png) | [Image](evidence/0.2.2/wayland-bulk-close.png) |
