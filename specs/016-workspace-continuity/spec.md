# Workspace continuity and safe teardown (016)

The owner approved the eight scope items for ATerm 1.1.0. This specification
extends [project context retention](../001-aterm-mvp/spec.md),
[file-tab actions](../006-tab-menu/spec.md), and
[terminal ownership and recovery](../010-terminal-ownership/spec.md).

## Requirements

- **FR-001 · BL-D20.** A normal quit remembers open file identities and order by
  project. Startup restores them through the ordinary viewer. A missing or
  unreadable file is presented independently of the other restored tabs. Existing
  Save, Discard and Cancel decisions govern unsaved changes.
- **FR-002 · BL-D20, BL-D17.** The separate per-profile workspace record stores
  opened file paths, terminal identities and their notebook order. Schema 4 and
  the named-layout format remain compatible. Explicitly loading a named layout
  applies its saved terminal order. Workspace recovery respects current project
  identity and does not cross a layout replacement.
- **FR-003 · BL-D17.** Dragging reorders terminal and file tabs inside their
  project's notebook. The active tab, live session and pane survive a reorder.
  The agreed mixed order survives a normal quit and restart.
- **FR-004 · BL-D21, BL-D22.** Terminal labels use available space to display
  names. The full name is available when constrained. The context menu's
  **Rename Terminal…** action targets the clicked tab and reuses the existing
  rename dialog.
- **FR-005 · BL-D13.** The Files pane offers the same five path-copy actions as
  the file-tab menu. The clicked file or folder supplies the path and its
  owning project supplies the relative-path base.
- **FR-006 · BL-D15.** The Projects pane displays projects alphabetically by
  display name within each group. The sort is case-insensitive and deterministic.
  Project and group actions target their stable IDs. Show why manual project
  order actions are unavailable in the alphabetical navigator view. Preserve
  stored order for named layouts and existing grid behavior.
- **FR-007 · BL-A4, BL-D16.** On verified close, target the exact confirmed
  session and handle attributable surviving processes within that close scope.
  Report survivors whose ownership cannot be verified. Quit and Detach preserve
  live panes. The acceptance harness reaps its own process trees.

## Acceptance

| Row | Evidence |
| --- | --- |
| SC-001 | Open files in two projects, quit normally and relaunch. Restore the files to the right projects, including after another file becomes unavailable. Verify Save, Discard, and Cancel. |
| SC-002 | Drag terminal and file tabs within one project. Verify active tab, existing pane/process identity, order after restart, and the separately saved named-layout order. |
| SC-003 | Verify short and long tab labels at roomy and constrained sizes with status and close controls visible. Rename an inactive tab through its context menu and exercise cancel. |
| SC-004 | Right-click an unselected file and folder. Verify all five clipboard values. Verify navigation sorting after rename and selection across duplicate names and separate groups. |
| SC-005 | Compare direct and wrapped process teardown against 1.0.0. Exercise successful, cancelled, failed and timed-out harness runs. Report uncertain survivors and verify adjacent panes and processes remain. |
| SC-006 | Install the exact candidate, exercise the new rows on X11 and native Wayland, and roll back to 1.0.0 on the same private tmux server with the same live panes. |
