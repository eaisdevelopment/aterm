# Terminal switcher and keyboard policy (008)

**Status** — D-05(2) approved the keyboard policy on 30 November 2026. On 4 December 2026, the owner confirmed the switcher is required and delegated release timing. FEAT-02 targets ATerm 0.4.0 under D-05(1).

The switcher extends the MVP's [project switching story](../001-aterm-mvp/spec.md#user-story-6--switch-projects-without-losing-workspace-state-priority-p2). It gives the operator a direct route to an existing terminal in another project. While the filter has focus, the underlying workspace stays on the original tab until the operator activates a result.

## User stories

### US1 · Find and resume

I can open **Go to Terminal…**, type parts of a group, project, or terminal name, and activate the intended tab. Paths distinguish projects with the same name. I can see each terminal's state before I choose it.

### US2 · Return to the same place

I can inspect the results and press Escape to return to the exact widget that had focus. A background reattach or viewer completion does not take the keyboard during or after that return.

### US3 · Keep program keys available

When VTE has focus, I can use terminal program keys, including F10, without accidentally invoking the application menu or switcher.

## Functional requirements

- **FR-001** In a focused VTE, ATerm can claim only Ctrl+Shift+letter chords approved individually under D-05 and the single Shift+Page Up and Shift+Page Down exception specified by spec 009. The policy reserves plain Ctrl+letter, Alt+letter, Alt+digit, Ctrl+Page Up and Ctrl+Page Down, Escape, function keys, and the IBus chords Ctrl+Shift+E and Ctrl+Shift+U for their existing routes. Existing clipboard decisions, including Ctrl+C with a selection, follow the [terminal interaction contract](../001-aterm-mvp/contracts/terminal-interaction.md#clipboard-and-keyboard-contract).
- **FR-002** GTK's menu-bar F10 shortcut gives way when a VTE has focus. The original key event reaches the focused terminal. Outside VTE, GTK's normal menu shortcut remains available. After the policy is verified, amend the MVP terminal interaction contract's **Any other key** row and the keyboard wording in MVP spec section 6 to cite these routes.
- **FR-003** **Go to Terminal…** appears in the **View** menu and invokes one application action. Ctrl+Shift+P is its proposed binding, contingent on the D8 check on X11 and native Wayland. Opening the switcher puts focus in the filter before the operator enters text.
- **FR-004** Results describe terminals with tabs in the current layout. Each row carries the terminal and project IDs and shows the group, project, terminal name and current StateStore status. Use the UX-13 path context when project names collide. If the displayed names and path still collide, show a stable terminal ID for those rows. When spec 010 ships, its recovery records can supply additional rows through the same result model.
- **FR-005** Case-insensitive subsequence search matches the in-memory group, project and terminal names, including visible path context or terminal ID used to distinguish rows. The initial order follows the navigator and terminal order. Filtering preserves that order and selects its first result. Up and Down move within the results. Enter and an explicit pointer activation open the selected result. An empty result set retains focus in the filter and offers a clear empty state.
- **FR-006** Building, filtering and selecting results use in-memory state. The switcher performs no filesystem or subprocess operations. Activating a row resolves its IDs against the current layout and uses the existing tab selection and focus path. A missing or replaced tab stays unavailable and leaves the operator in the switcher. Status tabs open through their existing focus behavior. The action creates no tmux session and sends no terminal input.
- **FR-007** Escape, closing the dialog and other cancellation paths restore the widget that had focus before opening. If that widget has been destroyed, focus returns to the available pane for the previous project. Background attachment and file completions may update their displays and data without changing the current input target. Each status has visible text and an accessible name.
- **FR-008** **View → All Terminals** opens a full-workspace table while keeping the sidebar available. The table lists the current layout's terminals in navigator and terminal order with group, project, terminal and text state. It uses the switcher's name disambiguation and identifies the selected keyboard target. Status updates preserve the selection and input focus.
- **FR-009** Enter, double-click or **Open Terminal** opens the selected tab by stable project and terminal IDs using the existing workspace path. An unavailable action stays in the table. Opening the table or returning from it sends no terminal input, creates no session and keeps the same pane. **Back to Workspace** and Escape return to the previous workspace and focus when available. **Recover Terminals…** appears when ownership records exist outside the layout and opens the existing recovery flow specified by [spec 010](../010-terminal-ownership/spec.md).

## Acceptance

| ID | Evidence |
| --- | --- |
| SC-001 | Inventory each ATerm accelerator and key handler that runs with VTE focus. Trace registrations to the allowed policy and its one named exception. Verify F10 uses the existing menu route outside VTE and the terminal route inside VTE. Confirm the MVP contract amendment. |
| SC-002 | D8 runs on X11 and native Wayland with the actual ATerm window and focused VTE. Record the input mechanism and destination for Ctrl+C with no selection, Ctrl+R, Ctrl+B, Escape, Alt+F, F10, and each approved application chord. Exercise `cat -v`, vim, htop, mc, Claude Code and Codex on both backends and report individual rows. Verify the PTY bytes with a raw-input fixture. The first Ctrl+B reaches tmux as its existing prefix. Ctrl+B twice uses tmux's existing literal-prefix route to reach the program. Re-run D7 through the normal Add Group entry. |
| SC-003 | On the 0.4.0 candidate, query and activate each of 60 seeded terminals across six projects with similar names, including repeated project and parent directory names and repeated terminal names. For each target, count the opening chord, each navigation keystroke, and Enter. Exclude only text entered in the filter. Each target takes at most four counted keystrokes. Trace the focused terminal ID, and repeat using Escape to verify the original widget. |
| SC-004 | Assert no filesystem, GIO file or subprocess calls in the switcher result building and filtering path. Exercise empty results, unavailable tabs, keyboard and pointer activation, state changes and a background file completion or reattach while the switcher owns input. Activating a result and cancelling the switcher each send zero bytes to the PTY. |
| SC-005 | Run the four owner comprehension rows on the 0.4.0 candidate, including where typed input goes and what Detached means. Run the find-and-resume trial with 3–5 operators, six projects and 24 similar-named terminals if people can participate. The owner's usage observation can supply the trial evidence. Record times as a baseline trend and treat any wrong-target action as a release blocker. |
| SC-006 | Open All Terminals with real X11 and native Wayland input on a layout of six projects and at least 24 terminals. Verify readable states and duplicate labels, keyboard and pointer activation, an unavailable row, status updates while the list owns focus, Escape and return to the grid, and the existing recovery entry for an outside-layout record. Compare session and pane identities before and after and verify that overview input never reaches the foreground program. |
