# Terminal grid (005)

**Status:** approved 2026-11-27 by the project owner ("I want smartly create a grid and fill it
with terminals dynamically"); implemented.
**Decision owner:** project owner.

## Problem

A group can hold several projects, each with its own terminals, but only one project's workspace
is visible at a time. The owner wants one click on a group to see every terminal in that group at
once — "see all opened terminal per projects and see the full picture."

## Decisions

| Decision | Choice | Rejected alternative |
|---|---|---|
| What a cell holds | One cell per terminal tab in the group | One cell per project showing its active tab, or a non-interactive preview |
| Where the terminals come from | The real VTE widgets, moved into the grid and back | Second tmux attach clients per cell |
| Grid shape | The split maximising `min(width/cols, height/rows)` for the current area | Fixed `ceil(sqrt(n))` square root |
| When it reflows | On window resize, and when a terminal is added or closed | Fixed at the moment the grid opens |
| Where it appears | The workspace area; navigator and file tree stay | A separate window |
| How you leave | The **Back to tabs** button, or selecting any project | Grid persists until the app restarts |

The second-client alternative was rejected because tmux sizes a session to its smallest attached
client, so a normal tab would shrink to grid-cell size while the grid was open, and it would
double the client count for no benefit.

## Functional requirements

- **FR-1** A group row in the navigator carries a clickable grid icon; project rows carry none.
- **FR-2** Activating it shows every terminal of that group's projects, in project order then tab
  order, with a cell label naming the project and terminal.
- **FR-3** Cells hold the live terminals: typing, output, scrollback and processes are unaffected
  by entering or leaving the grid. No tmux session is created, reattached or killed.
- **FR-4** The layout adapts to the available area, preferring the split that keeps cells largest:
  4 terminals on a wide window give 2×2, 6 give 3×2, 9 give 3×3, and a tall narrow window stacks
  rather than splits.
- **FR-5** Opening or closing a terminal while the grid is visible adds or removes its cell.
- **FR-6** A group with no terminals shows a placeholder instead of an empty area.
- **FR-7** Leaving the grid restores every terminal to its original tab; selecting a project also
  leaves the grid. The grid is transient and is never persisted.

## Non-goals

- Editing project/terminal metadata from the grid, reordering cells, or pinning a grid.
- Showing a project's file viewer cells; the grid is terminals only.
- Independent scrollback copies or snapshots.

## Acceptance

| Check | Result |
|---|---|
| Group icon tiles its terminals | PASS — 6 terminals in a 1000×700 workspace lay out 3×2 |
| Resize reflows | PASS — 2 terminals stack in a 500×1000 area, split in a wide one |
| Terminals keep running | PASS — live widgets are moved, not recreated; no tmux calls |
| New/closed terminal updates the grid | PASS |
| Empty group | PASS — placeholder shown |
| Back to tabs / selecting a project | PASS — every terminal returns to its tab |

Covered by `tests/unit/test_grid.py`, `test_navigator_grid.py`, `test_grid_app.py` (23 tests).
The owner's visual check in the running app is the remaining evidence.
