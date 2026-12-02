# Marked terminals (007)

D-04(b) approves manual, persistent marks and jump-to-next for ATerm 0.4.0.
The operator sets and clears each mark. Opening a marked terminal leaves its
mark in place. D-04(a) defers Bell badges and D-04(c) keeps alerts deferred.
[Owner decisions](../../docs/product/delivery-ledger.md#owner-decisions)

The list indexes terminal records from the current layout. Its entries represent
the operator's marks. Each entry opens the existing workspace tab. This capability
expands the terminal navigation scope in specification §1.1 and belongs under
Constitution principle I. The §1.2 exclusion on task queues remains applicable.

## User story

I mark several terminals that I want to revisit. I can check their group counts,
open the list, or jump to the next marked terminal with a menu action. The marks
are there when I reopen ATerm. I clear each mark after I finish following up.

## Functional requirements

- **FR-001** A terminal tab menu offers **Mark terminal** or **Clear mark**
  according to its state. Marked tabs show the text **Marked**. The action saves
  the configuration before changing the indicator. A failed save leaves the
  previous mark and displays the save error.
- **FR-002** The mark is a boolean on the terminal's durable ownership record,
  with a default of false in older configurations. Schema 4 includes it
  alongside spec 010's ownership fields. A mark survives viewing, session state
  changes, restart, and movement outside the current layout. A named layout
  snapshots the visible hierarchy and leaves current marks under the ownership
  record. Explicit deletion of the terminal record removes its metadata.
- **FR-003** **View → Marked Terminals** shows the visible layout's marked
  terminals in group, project and tab order. Each row identifies the project
  and terminal and shows **Marked**. Activating a row shows its existing tab.
  Recovering an outside-layout terminal makes its mark visible again.
- **FR-004** **View → Jump to Next Marked Terminal** follows the same ordering,
  starts after the current terminal, and wraps to the first. With no current
  terminal it starts at the first mark. With an empty list the action is
  unavailable. The menu entry is the approved route. A shortcut requires its
  own owner decision and the D8 checks on X11 and native Wayland.
- **FR-005** Group rows show a count of marked terminals in their visible
  projects, using text that remains readable without colour. The count follows
  the same records as the list and changes after a successful write.
- **FR-006** Marking, clearing, displaying and jumping operate on ATerm metadata
  and existing workspace widgets. The code path is limited to showing and
  focusing the selected tab. It leaves terminal input, process lifetime and
  application activity observations to their existing controls.

## Acceptance

| ID | Evidence |
| --- | --- |
| SC-001 | Use a real tab menu on both backends to mark and clear a terminal. Check the label and group count. Refuse one write and verify that the displayed and durable mark stay at their last saved value. |
| SC-002 | Mark three terminals in separate projects. Use the list and the jump menu to visit each in layout order, wrap, and return keyboard focus to the selected terminal. Viewing preserves each mark. |
| SC-003 | Restart ATerm with two marked terminals. Load a saved layout, then recover an omitted marked terminal. Check the durable flag, visible group count, same pane and explicit clearing. |
| SC-004 | Guard the attention path against reading terminal text. Spy on tmux operations and PTY input during a mark, a clear, and jump-to-next. These actions produce zero process or input operations. |
| SC-005 | Verify the menu and list through keyboard navigation and read the marks and group counts without colour. Record the input mechanism and display server for each run. |

The RSH-04 operator trial measures time to follow up and stale marks. Bell
measures remain pending while Bell badges are deferred. The trial informs scope
decisions after release.
