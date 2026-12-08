# Workspace management and recovery (019)

Owner authority: active goal set 8 December 2026 explicitly requests full
implementation of BL-D29, D23–D28, D30–D32, D6 and D7, plus approved UI
readability as a standalone task. This supersedes their prior implementation
deferrals; unrelated parked/rejected work and provider work remain unchanged.
Publication still follows the release runbook and an exact-candidate decision.

## Required behavior and acceptance

- **WM-01 / D29:** Management → tmux & Sessions opens an on-demand window for
  ATerm's dedicated server only. Show server availability, PID/start identity,
  uptime, CPU/RSS, history usage, counts/clients and session/project/terminal
  association. Separate server RSS from pane descendants; unknowns stay unknown.
  Reads are bounded, asynchronous and do not start absent servers. Reuse existing
  open/recover/detach/confirmed-close ownership paths. Unknown sessions remain
  inspect-only. Export allowlisted diagnostics after showing scope. Explicit
  history settings distinguish current/future panes. Advanced stop/restart must
  enumerate the complete owned scope, refuse unknown sessions/stale identity,
  require destructive confirmation and never imply processes can be restored.
- **WM-02 / D23:** Explicit Files context-menu actions create a single child
  folder or empty file at the clicked directory (including project root).
  Reject invalid names, collisions, symlink destinations and inaccessible paths;
  cancellation/failure preserve existing entries. Refresh the relevant tree.
- **WM-03 / D24:** Copy file/folder then Paste in another project's clicked
  folder. Keep a local file-operation selection across project switches; never
  consume terminal clipboard contents. Copy recursively on request off-thread,
  refuse self/descendant copies and destination collisions without merging or
  overwriting, do not follow symbolic links or special files, and preserve source.
  Stage privately and publish the complete copy; failure cleans only owned staging.
  Bound an explicit copy to 100,000 entries, 16 GiB, 64 directory levels and
  five minutes, with a visible refusal when exceeded. No partial target is published.
- **WM-04 / D25:** Existing terminal status glyphs use each terminal's own
  ActivityStatus palette. Monitoring off/watching/unavailable/ended stay neutral;
  retain attached/detached state and accessible text. Never use aggregate project
  resource colors, steal focus, change clocks or send input.
- **WM-05 / D26:** Process/CPU/RAM headings sort ascending first, then reverse.
  Sort the bounded full sample before its 20-row display limit, numerically for
  CPU/RSS, stable PID/start tie-breakers and unknown CPU last in both directions.
  Heading arrows identify the direction; refresh preserves the user's choice.
- **WM-06 / D27/D28:** Project heading explicitly selects alphabetical A–Z or
  manual display; clicking a row continues to select it. Alphabetical display
  preserves stored manual order. Manual mode enables project Move Up/Down and
  drag reordering within a group; group ordering reuses existing actions.
  Persist mode and manual order across restart/layout round trips. IDs, paths,
  running terminals and selected project stay unchanged. Boundary moves disabled.
- **WM-07 / D30:** Automatically snapshot accepted configuration/workspace
  changes, using serialized off-thread atomic writes and bounded history (latest
  30 distinct valid snapshots; 10 MiB per snapshot). Exclude text, prompts,
  credentials and memory. On restart offer Restore latest / Start fresh for a
  valid prior workspace. Fresh retains existing ownership/history and starts a
  new visible workspace/history without killing sessions. Delayed writes cannot
  overwrite newer state; crash/failed writes preserve valid recovery points.
- **WM-08 / D31:** Save Session As and Load Session use native choosers and a
  versioned validated metadata file at arbitrary chosen paths. Atomic mode-0600
  saves, explicit overwrite confirmation, truthful location/error. Load validates
  before replacing state, preserves dirty-viewer decisions, omitted terminal
  ownership, persist-before-attach and D30 history. Missing sessions are Ended,
  never recreated. Cancel/invalid files leave the workspace unchanged.
- **WM-09 / D32:** Dashboard events name the observed project/terminal, retain
  observed labels after rename/removal and say detected / no longer detected.
  Do not claim creation, death cause, exit code or progress. Keep raw pane/session
  IDs in explicit diagnostics only, a 32-event ring and per-run count. Partial
  observations never establish absence or associate old events to replacements.
- **WM-10 / D6:** Add adjustable ATerm interface text size/zoom with desktop
  default/reset and persisted selection. Respect system scaling, check clipping
  and focus at representative sizes. Prior owner boundary still excludes VTE,
  terminal fonts/ANSI colors and file contents; do not style them through global
  inherited selectors. Terminal-font controls are not authorized by this UI task.
- **WM-11 / D7:** Build release-pinned Debian artifacts/checksums and test clean
  install, upgrade, downgrade, remove/purge and source-installed coexistence in a
  disposable environment on X11/Wayland, preserving live session identity and
  config. Prepare public asset/install text; owner exact-candidate publication
  decision remains the final step. Do not label unpublished assets distributed.

## Standalone approved readability task

**UI-01:** Implement the approved revision 2 independently: blue headings, teal
field names/table headers, semibold values, selected foreground/backgrounds,
visible + in [project]. Limit styling to ATerm-owned chrome. Light/dark normal
text targets 4.5:1, primary content 7:1 where practical. Honor high contrast.
Verify selected/backdrop/focus, X11/native Wayland and scaling. The HTML preview
is the approved visual reference, not native acceptance evidence.

## Compatibility and acceptance boundaries

Keep GTK3, VTE, JSON/XDG and the dedicated server. Do not add providers,
automatic terminal input, worktree management or project indexing. Existing
specifications 002/003/006/010/015/016/018 apply except the narrow additions
above (explicit file creation/copy and selectable manual project ordering).
Management's advanced confirmed actions are exceptions to the prior tab/menu
termination surfaces; ordinary Quit/Detach never stops a server.

Each WM row and UI-01 needs real integrated X11 and native Wayland evidence,
including failures/cancellation, private state, bounded execution and same-pane/
foreground identity with zero unintended PTY bytes. Unit tests supplement this.
