# Standalone readability task status

Branch: feat/ui-readability-implementation-2026-12-08, based on feature
checkpoint 14cdbff2abee782bce265aa5b2d7b96811b514be. No installed app was changed.

- UI-001: Chrome roles implemented (blue headings/folders/groups, teal fields/
  table headers, semibold values and selected backgrounds); + in [project]
  preserved and emphasized. Native mapped light/dark X11 images inspected.
  Inspection found a long count field clipping; replaced it with separate
  Sessions/Terminals/Events rows and reran the snapshot.
- UI-002: Explicit leaf/list selectors and subtree exclusions. Focused tests
  verify VTE font and viewer text remain unchanged. Real mapped X11 probe
  verifies same session/pane, zero reader input and byte-identical open file.
- UI-003: Theme notifications and HighContrast fallback implemented; native
  X11 component check passes. Backdrop/scaling/native Wayland UI acceptance
  remains NOT VERIFIED.
- UI-004: Escaped key/value markup implemented and tested. New menu/dialog
  labels reuse chrome tracking; terminal/file content widgets are excluded.
- UI-005: In progress. Initial focused shell checks: 79 passed, one skipped
  because its keyboard fixture was not enabled (not full acceptance). Focused
  UI roles/dialog/files/workspace replay: 58 passed, zero skips. Lint passed.
  Later count-label and Add Terminal emphasis edits require final replay.

Evidence: /home/dev/temp/aterm-backlog-delivery-2026-12-08/ui-native/
(native-light.png/json and native-dark.png/json), ui-roles-focused.log and
ui-focused-initial.log in the parent directory. All runs use bounded user
services, private Xvfb/D-Bus/config/tmux; owner sessions are untouched.

D6 text sizing is still WM-10, not implemented by this visual styling pass.
The full requested goal remains active. This branch is not released or merged.

GTK CSS syntax reference used for scope/font properties:
https://docs.gtk.org/gtk3/css-properties.html . The implementation currently
adds no font-size rule; future UI zoom must stay on tagged chrome leaves/lists.

## Native implementation checkpoint

- Full X11 suite after popup/selection styling: 1,651 passed, zero skips,
  exit 0 (x11-ui-full.log/xml in the evidence directory).
- Full native Wayland suite: 1,651 passed, zero skips, exit 0 for pytest;
  all nine historical/current schema checks passed. The combined command then
  failed in the additional image probe because python3-gi-cairo was absent.
  This is a capture dependency failure, not a whole-command acceptance pass.
  Reused a downloaded/extracted distro GI bridge (no host install/image build)
  for a separate capture replay; its result is recorded below when complete.
- X11 matrix: nine real mapped app runs, light/dark/HighContrast at 100/150/200%
  text DPI, 920px requested width. All pass; same session/pane identity,
  byte-identical viewer file, same VTE font and zero unintended reader input.
  Resolved GTK resource value/field colors and explicit list palette samples
  meet 4.5:1: lowest 6.059 light, 7.247 dark, 13.885 HighContrast. These samples
  do not establish complete accessibility, physical readability, status-glyph
  contrast, or compositor backdrop behavior. X11 images are mapped-window
  pixels; Wayland images are GTK widget rendering, not compositor screenshots.
- Popup labels are explicitly tracked even when not children of the window;
  selected tree rows are semibold. Disabled/menu-hover labels retain native
  state colors. No terminal ancestor selector or terminal appearance change.
- D6 scaling follow-up: fixed resource-table column widths clip at large text;
  font-aware sizing is still required. System display scaling, real inactive
  window states and the owner reading trial remain NOT VERIFIED.
- Spec-010 advisory: map validates (58 claims/26 exclusions); ten mapped claims
  checked, zero DRIFT, nine review, one ok, zero unverifiable. Reviewed all five
  higher-risk groups and their enforcing ownership/load/recovery paths plus
  lower-risk wiring; no confirmed ownership divergence. Corrected only a moved
  numeric View-menu excerpt to 1302–1319. Receipt: spec010-ui.json.
- Package/new tests/probe pyflakes and diff whitespace check passed. No owner
  configuration, installed app, provider profile or live session was changed.

Capture follow-up: fixed the probe to wait for a real focus/layout frame before
GTK draw, and to set private XDG roots before importing GTK (GLib caches its
configuration directory). Added assertions for the effective private config and
exactly one viewer. Earlier captures sharing the outer private workspace are
superseded, not counted as clean matrix evidence. Owner paths were never used.
Final nine-case X11 replay is ui-x11-matrix-final.log. Native Wayland desktop
shell replay is ui-wayland-matrix-desktop.log; kiosk had forced 1600px, so its
920px request was not constrained-width proof. Both final matrices cover all
three appearances and text scales; inspect their exit results before acceptance.
