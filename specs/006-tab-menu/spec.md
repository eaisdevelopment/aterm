# File-tab context menu and line numbers (006)

**Status:** approved 2026-11-30 by the project owner; implementation in progress.
**Decision owner:** project owner.

## Problem

A file opens in a tab whose only controls are the label and an × button. Paths have to be read
off the screen or retyped, and there is no way to refresh a file, save without reaching for
Ctrl+S, or open a file anywhere else. The owner asked for a right-click menu on the tab and for
line numbers in the viewer.

## Decisions

| Decision | Choice | Rejected alternative |
|---|---|---|
| Where the menu hangs | A `Gtk.EventBox` around the label only | Wrapping the whole tab box (breaks the close button and the tab structure tests) |
| Copy sources | Always the live `tab.path` | The tab label (it carries the `● ` dirty prefix) |
| Relative path outside the project (after Save As) | Copy the truthful `../…` value | Disabling the item, which hides a real answer |
| Clipboard access | A shared helper, created lazily after GTK init | Reading the clipboard (blocking; forbidden) or module-level creation |
| Save/reload/close | Call the existing app methods | Re-implementing them in the menu |
| Reveal / open external / terminal here | Behind explicit menu items with guards | Doing them automatically on open |
| Line numbers | A second, non-editable `Gtk.TextView` gutter sharing the font and scroll offset | Adding GtkSourceView (its GIR typelib is not installed here) |

## Functional requirements

- **FR-1** Right-clicking a file tab's label opens a menu for that tab; left-click still selects
  the tab and the × button still closes it.
- **FR-2** Copy File Name, Copy Relative Path (to the project root), Copy Absolute Path, Copy
  Directory Path and Copy File URI put plain text on the system clipboard.
- **FR-3** Copy All Text copies the whole buffer, including unsaved edits.
- **FR-4** Save and Save As are offered only for an editable tab; Save is enabled only while
  there are unsaved edits. They call the same paths as the button and Ctrl+S, including the
  conflict dialog.
- **FR-5** Reload from Disk is disabled while there are unsaved edits; Discard Changes and Reload
  confirms first and then replaces the buffer with the disk copy.
- **FR-6** Close Tab keeps the Save / Discard / Cancel prompt. Close Other File Tabs closes the
  other file tabs of the same project, never terminals, and stops on Cancel.
- **FR-7** File Info shows absolute and project-relative path, size, modification time,
  permission bits, whether the tab is editable and whether the path is a symbolic link.
- **FR-8** Reveal in File Manager opens the containing folder; Open in External Editor launches
  the desktop default for the file and is disabled while the tab is dirty; Open Terminal Here
  creates a terminal whose session starts in the file's directory, validated before the terminal
  is persisted.
- **FR-9** A Show Line Numbers toggle displays a gutter aligned with the buffer, updating as
  lines are added or removed and following the vertical scroll.
- **FR-10** Every action tolerates a tab that was closed, or a file that was deleted, between the
  menu appearing and the action running.

## Non-goals

- Renaming, deleting, duplicating or creating files from the menu (`specs/003` non-goals).
- Syntax highlighting, code folding, or a full editor gutter.

## Verification

Pure logic (paths, menu labels, info text, gutter numbering) is unit-tested; menu sensitivity is
asserted per state; outbound actions are tested with the launcher mocked. The owner's interactive
check on a real project is the remaining acceptance evidence.
