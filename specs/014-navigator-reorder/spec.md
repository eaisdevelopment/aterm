# Spec 014 · Reorder groups and projects in the navigator

**Status** — Proposed for 0.4.0 under D-11(f). Implementation awaits an owner decision.

**Roadmap** — UX-52, after ARC-02.

**Evidence** — The [owner's 2026-11-30 request](../../docs/plan-2026-11-30.md#8-parking-lot)
asks for drag reordering. The current navigator already offers **Move Group Up**, **Move Group
Down**, **Move Up**, **Move Down**, and **Move to Group** in its context menus. The gesture and a
way to discover the existing actions are the remaining work.

This adds a mouse route to [spec 001, user story 3](../001-aterm-mvp/spec.md).
Both routes follow the metadata-only rule in [constitution principle IV](../../.specify/memory/constitution.md#iv-project-data-is-unmodified-except-by-explicit-save-unindexed-and-failures-are-contained).

## Requirements

- **FR-1** — Drag a group above or below another group to place it there in the group order.
  Drag a project above or below another project to place it there in the target project's group.
  Drop a project inside a group row to place it at the end of that group, including an empty
  group. ATerm shows the destination before the operator releases the pointer.
- **FR-2** — Cancelling, dropping outside a valid target or returning a row to its original
  position leaves the configuration untouched. Groups remain at the top level. Projects remain
  children of a group.
- **FR-3** — Both the drag and menu routes update the model through the same configuration commit
  path. A successful change persists the new order and membership. A failed save restores the
  previous order and membership and shows the existing configuration error.
- **FR-4** — Reordering or moving a project preserves group and project IDs, project roots,
  terminal IDs and tmux sessions. It preserves the current selection, selected tab, Files root
  and active grid. If a move changes membership in a displayed group grid, the grid stays open
  and reflects the committed membership. Focus stays with the active terminal when it remains
  in that grid.
- **FR-5** — Keep the existing context-menu actions usable by mouse and keyboard. Document the
  actions and the drag gesture together in the README Groups section.

## Acceptance

| ID | Exercise | Expected result |
| --- | --- | --- |
| A2.1 | Drag a group across two others and move it back using its menu. | The navigator and saved order agree on each move. The open project and terminal stay selected. |
| A2.2 | Reposition a project in its own group, between two projects in another group, and inside an empty group. | Each drop resolves to the advertised position. The project ID, root, terminal IDs and live pane IDs match the starting state. |
| A2.3 | With a project and file tab open, move a different project with the mouse and the keyboard menu. Repeat with a group grid open, including a move that changes its membership. | Selection, tab and Files root stay in place. The grid remains active and uses the committed membership. |
| A2.4 | Drop on the original position, cancel a drag, drop on an incompatible row, and simulate a failed configuration save. | The first three make zero saves. The failed save reports an error and leaves the original order and membership in the model and navigator. |
| A2.5 | Restart after a successful move, then follow the README to find and use each menu action. | The saved order and membership are restored. The same live tmux panes can be reached. Both mouse and keyboard menu routes work. |

Run A2.1–A2.5 with the integrated GUI on X11 and native Wayland in private tmux and configuration
environments. Verify the save count and failed-write behavior in regression tests.
