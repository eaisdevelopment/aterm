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

## Combined packaged native UI checkpoint (9 December)

The unchanged application payload is pinned to
5653f32a140b0bca3680757bd04a3193eeab7dc2. Hosted full X11/native-Wayland and
launch jobs are SUCCESS at aceeb795aef73bf001251a23328ddfc9ffffa56c after the
inner/outer catalogue corrections. This follow-up changes only the acceptance
probe and records; it does not relabel the package's full pin.

- Twelve fresh native cases pass: light/dark/HighContrast on both backends,
  actual scales 1/2, interface zoom 100/125/200%, reset through native menus,
  constrained widths 920/1100/1440 and actual active/BACKDROP states. Preferences
  persist at mode 0600; + in Website, focus and original process identities
  remain checked. X11 imports the extracted .deb payload with private xfwm4;
  native Wayland imports the apt-installed payload under UID 1000 in the bounded
  existing image/private Weston. Neither imports /work application code.
- The private silent reader displays sixteen standard/bright foreground and
  sixteen background ANSI samples. VTE's HTML range export supplies all 32
  actual color attributes; exact before/after equality includes the drawn
  terminal background. Terminal/viewer fonts, viewer bytes and zero reader
  input remain independent assertions. Missing samples cannot pass.
- Initial absolute row 1/2 reads exported an empty range. A diagnostic captured
  cursor row 28 despite the visible sample occupying the first three lines.
  VTE's cursor coordinates are absolute; the export now reads the two complete
  fixed sample lines preceding that silent reader's cursor. Failed fixed-row/
  viewport attempts and passing cursor-based cases remain preserved. No
  terminal settings or application behavior were changed.
- The earlier native Wayland submenu deadline was reproduced with bounded
  menu/focus traces: the child popup mapped and immediately dismissed after
  a short synthetic key tap. Weston 13 updates its grab serial on release.
  Holding Right until the submenu has painted, then releasing it, preserves
  the triggering serial. Twelve held-key cases passed before the ANSI extension;
  twelve final color cases pass with the same native interaction, original
  deadlines and assertions. Protocol logging is not enabled in the final matrix.
  This does not resolve either unexplained D29 management failure.
- Resolved enabled UI role samples meet 4.5:1 in active and inactive states;
  matrix minimum 5.155:1. Screenshots capture mapped X11 or the actual private
  Weston compositor; the deliberate inactive-window fixture partly occludes
  the latter. This is not a physical display/owner reading trial, complete
  accessibility audit or arbitrary user palette verification.

Evidence root: /home/dev/temp/aterm-backlog-delivery-2026-12-08/
installed-ui-5653f32/. Final cases: x11-color-cursor/ and wayland-color-cursor/;
color-checkpoint.json records twelve result hashes and the exact probe hash.
Prior held cases and failed color diagnostics remain separately named. Owner
reading, full release acceptance and publication remain open. No installed
owner app, owner terminal, tag or release was changed.

After the final probe edit, guarded UI-style/interface-control/preferences/
invariant checks pass 37 tests, zero skips, exit 0 with cleanup verified;
packaged-ui-color-final-focused.log in the Home evidence root. Probe pyflakes
and whitespace checks pass. New hosted CI is required after committing this
acceptance-only follow-up; the earlier green head is not its result.

Sources: VTE cursor/range API and the exact Weston 13 implementation:
https://gnome.pages.gitlab.gnome.org/vte/gtk3/method.Terminal.get_cursor_position.html
https://raw.githubusercontent.com/GNOME/vte/0.76.0/src/vtegtk.cc
https://raw.githubusercontent.com/wayland-mirror/weston/13.0.0/libweston/input.c
https://raw.githubusercontent.com/wayland-mirror/weston/13.0.0/libweston/desktop/seat.c
