# File editing (003)

**Status:** approved 2026-11-27 by the project owner; implementation started.
**Decision owner:** project owner.
**Relationship to the MVP:** the ratified specification makes the text viewer read-only
(§1.1 line 25) and lists "code editing" in §1.2's excluded capabilities. The owner decided
that editing ordinary text files in the existing viewer is in scope. This feature supersedes
those clauses; everything else in the specification stands. Constitution principle IV was
amended to v2.0.0 to match.

## Problem

The viewer can display a file but not change it. Any small fix meant switching to a terminal
editor, and reopening the file afterwards. The owner wants to edit and save in place.

## Decisions

| Decision | Choice | Rejected alternative |
|---|---|---|
| Where editing happens | The existing viewer tab | Separate editor windows or a second app mode |
| When a file is written | Only on an explicit save (Ctrl+S or the Save button) | Autosave on every change |
| Save mechanics | Temp file in the same directory → flush → atomic replace, mode preserved | Truncate and rewrite the target |
| Files that did not decode as UTF-8 | Save refused; tab stays read-only | Save with replacement characters |
| File changed on disk while edits are pending | Keep the edits, warn, and ask on save (Overwrite / Reload / Cancel) | Silently reload, or last-writer-wins |
| Closing with unsaved edits | Confirm: Save / Discard / Cancel | Silent discard |
| Save As | Writes the new path, then the tab follows it | Save a copy and keep showing the original |
| Our own save triggering the monitor | Ignored, because the buffer already equals the saved bytes | Suppress monitors for a timeout window |

The decisions preserve the product shape: ATerm is not an IDE, so there is no formatting, no
line-ending conversion, no file-tree mutation, and no write of any kind except a save the user
asked for.

## Functional requirements

- **FR-1** A viewer for a file that decoded as UTF-8 is editable, with undo and redo available.
- **FR-2** A save writes the buffer to the file it came from. Save is available from the
  viewer's Save button (enabled only while there are unsaved edits) and from Ctrl+S while that
  viewer has focus.
- **FR-3** Saves are atomic and preserve the file's permission bits. Saving unchanged content
  performs no write.
- **FR-4** A tab with unsaved edits is marked (a leading `●` in its label). Closing such a tab,
  removing its project, and quitting ATerm each ask Save / Discard / Cancel first.
- **FR-5** If the file changes on disk while the viewer has unsaved edits, the viewer keeps the
  edits, shows that the file changed, and requires a choice on save: overwrite, reload, cancel.
  Without unsaved edits the existing automatic reload behaviour is unchanged.
- **FR-6** A viewer whose content was binary, undecodable, unreadable, or missing is read-only
  and refuses to save, reporting why.
- **FR-7** Save As writes the buffer to a chosen path and the tab then follows that file,
  including its monitor. A cancelled Save As writes nothing.
- **FR-8** A failed save is reported in the viewer and does not clear the unsaved marker, the
  buffer, or the file.
- **FR-9** Saving must not cause a reload loop, and must not clear the monitor or the tab.
- **FR-10** The viewer supports case-insensitive Find with next and previous matches and
  Go to Line within the currently displayed buffer, including unsaved text. Ctrl+F and Ctrl+G
  open the respective bars from the file text. Find can wrap around the buffer and reports
  when it wraps or has no matches. The line and column readout uses one-based logical lines
  and character columns. A jump outside the available lines reports the problem and preserves
  the current position. Escape closes the bar and returns focus to the file text. Search and
  navigation work with read-only text and preserve dirty state, undo history and file bytes.
- **FR-11** The file tab offers opt-in soft wrap for display. Wrapping starts off and the
  choice lasts for the open tab. Wrapped continuations share their logical line number.
  Selection, copy, save, and automatic reload use the original text and newline boundaries.
  Terminal tabs retain their existing display and input behavior.

## Non-goals

- Syntax highlighting, formatting, line-ending conversion, or encoding conversion.
- Creating files, renaming or deleting files, or editing directories from the file tree.
- Autosave, background writes, or writes triggered by an agent or a terminal.
- Multi-cursor, search-and-replace, or refactoring tools.

## Acceptance

| Check | Result |
|---|---|
| Open a text file, type, Ctrl+S, reopen from disk | Content saved; no reload loop; monitor still live |
| Save with no changes | No write; file mtime unchanged |
| External change while edits pending | Edits kept, warning shown; save asks for a decision |
| Close a dirty tab | Save / Discard / Cancel each behave as named |
| Quit with a dirty viewer | Same prompt before the window closes |
| Open a binary or non-UTF-8 file | Tab is read-only and Save is refused with a reason |
| Save As to a new path | New file written atomically; tab and monitor follow it |
| Save to an unwritable path | Error shown; unsaved marker retained |
| Permission bits of an edited file | Unchanged after save |
| Find and Go to Line on X11 and native Wayland | Find navigates both ways in the displayed buffer, including unsaved and non-ASCII text. Go to Line and the readout use logical positions. Escape returns to the text. Ctrl+F and Ctrl+G in a focused terminal still reach the program. |
| Viewer soft wrap on X11 and native Wayland | Toggle through the clicked file tab. A narrow window wraps and a wide window expands. Verify logical gutter numbers, copy, byte-identical Save, append, reload and the default after reopening. |

## Verification

Unit tests cover the save path, atomicity, mode preservation, no-op saves, conflict detection,
encoding refusal, Save As retargeting, dirty marking, and the monitor's self-save behaviour.
The owner's interactive check on a real project file is the remaining acceptance evidence.
