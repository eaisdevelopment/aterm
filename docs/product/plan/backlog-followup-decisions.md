# Backlog follow-up decisions

Each row has its own owner decision. The [follow-up ledger](../backlog-followup-ledger.md) records the outcome and release assignment when the owner decides.

| ID | Recommendation | Status |
| --- | --- | --- |
| BL-D11 | Add a full-workspace terminal overview with status and jump. | Pending owner decision |
| BL-P3 | Close the Files-only proposal. Consider an explicit grid sidebar collapse when more width is needed. | Pending owner decision |
| BL-P1 | Pending the private terminal-history search and input-routing probe. | Investigation underway |
| BL-D7 | Pending the disposable package lifecycle probe. | Investigation underway |

## BL-D11 · All-project terminal view

**Recommendation.** Add **All Terminals** to View. Show an overview of the current layout with one row per terminal, grouped by project, and include each terminal's state and visible keyboard target. Reuse current switcher labels, status text, stable IDs and jump behavior. Include a separate link to Terminal Recovery when outside-layout records exist. The overview should use the workspace without adding another live embedding of any terminal. It can be left open while status updates arrive and exited with a return to the previous workspace.

**Evidence.** On `1d49a23a17db21d454d8ef4e7c6bea9ae6a1c39e`, an isolated X11 fixture had 24 terminals across six projects and two groups, with repeated project and terminal names. The current switcher produced 24 distinct rows. The current group grid held 12 tiles. Feeding both groups into the existing grid produced 24 tiles and raised the window height from the requested 960 px to 1,039 px at 1,440 px wide. Its smallest cells were 204 × 236 px. On exit, all 24 tabs were still registered. The fixture used status tabs. It establishes layout pressure and row coverage. A live-pane trial is still required for any tiled design. [Switcher contract](../../../specs/008-terminal-switcher/spec.md) · [Grid contract](../../../specs/005-terminal-grid/spec.md)

**Alternatives.** Keep the existing modal **Go to Terminal** chooser as the only all-project list. This has no new surface and already finds all tabs in the current layout. A dedicated overview gives the operator a persistent status surface. A single live grid would show output directly and would need limits or paging, explicit input targeting, refresh behavior under churn, and checks for VTE reparenting and tmux resize across groups.

**Acceptance if approved.** Seed at least 24 terminals across six projects with repeated labels, a mix of attached, detached, ended and unverified states, and an outside-layout record. Verify the exact ID on each keyboard or pointer jump, zero input before explicit focus, no new sessions, unchanged pane identities and an accessible state without relying on color. Verify unavailable targets, unchanged focus on background updates, tab retention when leaving, and recovery through the existing explicit route. Run on X11 and native Wayland.

## BL-P3 · Collapsible Files in the grid

**Recommendation.** Close the Files-only proposal as a space-saving feature. If the owner wants wider grid tiles, approve a grid-only **Hide Sidebar** control separately under this decision. Make it explicit and reversible. Leaving the grid restores the sidebar, its prior split, and the normal project view. Each new grid visit starts with the sidebar shown.

**Evidence.** In the same X11 fixture, the 1,440 × 960 window offered 1,229 × 899 px to the group grid with Files visible, hidden, and restored. Hiding the full sidebar offered 1,440 × 899 px, a gain of 211 px at the same window size. Files and the project navigator share one vertical sidebar. Hiding its lower section gives more room to the navigator. [Grid contract](../../../specs/005-terminal-grid/spec.md)

**Alternatives.** Leave the sidebar as it is and keep projects and files available. Provide a Files-only fold if the owner wants more vertical space for projects specifically. The full-sidebar control provides grid width and temporarily removes direct access to both sidebar panes.

**Acceptance if approved.** Hold the window size fixed and verify that grid width grows by the sidebar allocation. Show and hide it with keyboard and pointer, restore the split on every grid exit route, preserve the selected project and pane, and keep focus predictable if its widget is hidden. Verify that repeated toggles preserve live panes and terminal input on X11 and native Wayland.
