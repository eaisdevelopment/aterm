# ATerm product and code audit

30 November 2026 · ATerm 0.1.0 · `main` at `d9636ca52ca5`

## Recommendation

Build ATerm around the operator who already runs agents in local shells and needs to find the right live terminal, see what needs attention, and resume work quickly. Directory-backed projects, independent tmux sessions that outlive the window, live group grids, and file inspection alongside terminals give ATerm a credible foundation. The next release should earn trust in **where an action goes, what survives, and whether it can be found again**.

Fix the four reproduced defects below before adding new agent features. Then make the project navigator double as a keyboard-friendly terminal switcher with truthful session state. Test that workflow with a realistic set of concurrent sessions before deciding whether to add notifications or guided launches.

## Current experience

| Operator job | What ATerm does today | Implication |
| --- | --- | --- |
| Start work in a project | Add an existing directory, select it, click `+`, and start the agent in an ordinary shell. Terminal names start at `Terminal 1` for each project and can be changed by double-clicking the tab label. | Mixed CLI tools fit naturally. As names repeat across projects, the UI needs to carry project and task context. [Creation and naming](../../aterm/app.py#L98) · [Launch](../../aterm/app.py#L1306) · [Tab actions](../../aterm/workspace.py#L384) |
| Move between active runs | The navigator lists groups and projects. Each project has its own scrollable notebook containing terminals and file tabs. Terminal state is explained inside individual tabs. | The user opens project after project to locate a run or check why a shell disappeared. The navigator has no terminal-level inventory, cross-project quick switch, or state roll-up. [Navigator](../../aterm/navigator.py#L58) · [Project workspace](../../aterm/workspace.py#L43) · [Terminal states](../../aterm/terminal.py#L280) |
| Watch parallel runs | The group grid moves the same VTE widgets into tiles with project and terminal labels, then returns them to their tabs. Layout optimizes cell geometry. | Keep live tiling as a strength. With many panes and full-screen TUIs, operators also need to pick a few terminals to watch and return to a readable focused view. The current cells have labels and live widgets, with no per-cell focus or maximize control. [Grid composition](../../aterm/workspace.py#L70) · [Grid sizing and cell header](../../aterm/grid.py#L18) |
| Resume after closing the app | Startup discovers live tmux sessions and eagerly reattaches configured terminals. Runtime project selection is left out of the config, and the window starts on the empty workspace until a project is selected. | Process continuity is strong. Restoring the operator’s last place is a separate opportunity, especially when several projects have similarly named terminals. [Startup](../../aterm/app.py#L139) · [Reconciliation](../../aterm/app.py#L486) · [Configuration](../../aterm/config.py#L180) |
| Inspect an agent’s output files | The file tree scans on demand, and open UTF-8 viewers reload external changes when clean and protect edits on normal close and save conflicts. Selecting another project resets the file tree to its root. | Preserve the light file workflow. Give terminal navigation and context restoration priority over expanding the editor. [File tree](../../aterm/files.py#L102) · [Project selection](../../aterm/app.py#L261) · [Editing contract](../../specs/003-file-editing/spec.md#L33) |

The architecture supports this direction. Stable terminal IDs, exact tmux targeting, persistence before creation, real VTE attachments, and bounded scrollback are worth preserving. The previous audit and backlog record completed fixes for atomic replacement and backups, viewer reload ordering, X11 CI, and moving terminal registration out of the worker. The issues below are at the workflow boundaries between those components. [Tmux contract in code](../../aterm/tmux.py#L66) · [Terminal identity](../../aterm/terminal.py#L115) · [Scrollback](../../aterm/terminal.py#L24) · [Prior backlog status](../../docs/backlog-plan.md#L61)

## Reproduced defects

### P0 · Loading a saved layout discards unsaved file edits

Open a text file, type without saving, then accept the confirmation to load another layout. In the probe, the single layout confirmation was followed by zero Save / Discard / Cancel prompts. The dirty viewer disappeared and the original on-disk content remained.

`load_named_set()` validates and saves the replacement hierarchy and calls `workspace.reset()`, which destroys file viewers. Ordinary close and bulk quit use `_confirm_dirty_viewers()`. Use the existing guard after validating the target layout and before replacing the config or destroying tabs. Cover dirty viewers in both selected and background projects. Cancel and a failed Save must keep the current config, tabs, and buffers. [Load path](../../aterm/app.py#L299) · [Workspace reset](../../aterm/workspace.py#L296) · [Dirty viewer guard](../../aterm/app.py#L1257)

### P0 · A saved layout can hide a live terminal from management and bulk close

Save a layout containing Alpha, then open a terminal in Beta and load the Alpha-only layout. The Beta pane kept the same PID, while its tab and active project record disappeared. The bulk-close dialog omitted Beta and the operation closed both Alpha sessions. The same Beta pane was still live after the window closed. If the user never saved a layout that included Beta, the saved-set menu offers no route back to it.

The saved-set spec deliberately preserves sessions when a layout loads. The gap is reachability and the scope promised by **Quit and Close All Sessions…**. Reconciliation iterates configured entries, and bulk close enumerates the same entries. The dialog also flattens process names into a single list, so they cannot be matched to the relevant terminal. In the short term, show the terminals that loading will hide and label the bulk action with its actual scope. For durable recovery, propose keeping verified ATerm terminal-to-project associations independent of the active layout and expose a way to return to hidden live terminals. Show the project, terminal and processes together before termination. Treat unmatched sessions on the dedicated server as having unknown ownership and preserve exact per-session targeting. [Saved-set contract](../../specs/002-saved-sets/spec.md#L29) · [Reconciliation](../../aterm/app.py#L486) · [Bulk session selection](../../aterm/app.py#L998) · [Confirmation text](../../aterm/dialogs.py#L237)

### P1 · New terminal can target the wrong project from a group grid

Select Alpha, open the grid for an empty Beta group, then click the workspace `+`. The control stayed enabled, a second live terminal was created in Alpha, and the Beta grid remained empty. The file tree also remains scoped to the previously selected project when the grid opens.

The grid changes the visible workspace without changing the stored project selection used by creation. Make the target explicit in the control and file pane. In grid mode, require a project choice for a new terminal or disable the global control until the operator selects a project. The resolved project and directory should be visible before the shell opens. [Grid entry and selection](../../aterm/app.py#L254) · [Creation target](../../aterm/app.py#L1306) · [Workspace toolbar](../../aterm/app.py#L1817)

### P1 · A failed config write can make a successful rename retry temporary

With a live terminal, simulate a one-time config save failure during rename. Retry using the terminal’s existing tab. The rename returns success and the tab displays `Retry`, while the persisted name is still `Terminal 1`. The tab will show the old name after restart.

The rollback replaces `AppState` with a deep copy, but the tab’s callbacks still hold the old `Project` and `Terminal` objects. Resolve stable IDs against current state when an action or asynchronous completion mutates it. Start with rename and audit the same pattern in terminal close and creation completion. A regression check should force one write failure, retry from the original tab, and verify that the visible and stored names agree. [Rename and rollback](../../aterm/app.py#L662) · [References captured by the tab](../../aterm/workspace.py#L130) · [Close completion](../../aterm/app.py#L1618)

## Proposed next release

### 1. Make process ownership and recovery understandable

Fix the reproduced defects. Call named snapshots **Layouts** throughout the UI and reserve **Terminal session** for a running or ended tmux session. The File menu currently calls both things sessions, and the README still describes a Sets toolbar button that the window no longer builds. Preview the number of terminals that will stay visible or become hidden before loading a layout, and state the outcome of each close operation. Explain separately what happens when a session has ended and when the tmux server is unavailable. [File menu](../../aterm/app.py#L1694) · [README](../../README.md#L112) · [Terminal state resolution](../../aterm/app.py#L1485)

### 2. Give the operator one place to find and resume work

Add a searchable list of configured terminals, grouped by project, and include the proposed recovery list for hidden live terminals once ownership is recorded. Show project, terminal name and one of **Attached**, **Detached**, **Ended**, or **Unknown**. Use **Connecting** while the VTE attachment is pending. Those states describe the terminal and should come from observed attachment and tmux state. A live shell can contain an agent that is working, waiting, or already finished.

- Make the list and a single quick-switch command keyboard accessible. Preserve the terminal’s existing clipboard and control-key behavior when choosing shortcuts. Highlight the focused terminal in both tabs and grid, include the project in the focus cue, and use text alongside color for state. [Clipboard key handling](../../aterm/terminal.py#L33)
- Return to the last project and terminal after a normal restart if they still exist. Fall back to the list if they are missing or ended. Agree on persistence for UI selection before changing the existing state contract. [Persisted fields](../../aterm/config.py#L180)
- Keep the group grid for scanning a few active terminals. Let the operator focus or maximize a cell and return to the same arrangement. Test selecting a cell, resizing and returning to tabs with a streaming TUI and its original pane PID. Make files collapsible while monitoring terminals so the terminal area can use the full window. [Grid and return behavior](../../aterm/workspace.py#L70) · [Window layout](../../aterm/app.py#L1773)

### 3. Validate attention signals before broadening scope

An explicit **Needs attention** marker, with a jump to the marked terminal, is a small prototype worth testing. A later opt-in signal could come from an explicit user-configured terminal event if the owner approves it. Avoid inferring approvals, progress or completion from terminal output, inactivity, or process names. Treat automatic notifications, agent integrations, launch templates, Git worktrees, and orchestration as scope decisions. The constitution currently excludes agent-specific integration, status inference and orchestration, and requires explicit owner approval for new behavior. [Product scope](../../.specify/memory/constitution.md#L56)

VS Code’s Agents window lists sessions across projects and provides active-session cues, side-by-side arrangements and a way to maximize a session. The macOS cmux documentation shows how a workspace badge and a jump to the latest unread notification let operators act without watching every pane. ATerm can measure similar tasks by how quickly an operator finds the right terminal and how easily they can tell where keystrokes will go. [VS Code Agents window](https://code.visualstudio.com/docs/agents/run/agents-window) · [cmux notifications](https://cmux.com/docs/notifications)

## Engineering and acceptance gates

| Gate | Evidence to collect |
| --- | --- |
| Session and edit safety | Use real tmux and VTE to cover older layout loads with dirty edits, a session created after the snapshot, recovery of that same pane, and both quit actions. Include Save / Discard / Cancel, failed config write and retry, and a surviving session after a failed kill. Record config state, dialog contents and pane identity before and after. |
| Correct target and keyboard use | From a grid for Beta with Alpha previously selected, the chosen project and directory must match the shell that opens. On native Wayland and X11, verify opening, switching, returning from grid and focused TUI input using keyboard only. Include similar names, long labels and indicator text visible without relying on color. |
| Multi-project usability | Trial with 6 projects and 24 terminals, including a detached terminal, an ended terminal, a hidden live terminal and a dirty viewer. Ask 3–5 operators to resume a named run, find the terminal that needs attention and return to the previous task. Establish the current baseline first. Proposed gates are a median of 3 seconds to resume a named visible run and zero wrong-target actions in the trial. |
| Resource use and responsiveness | Measure time from launch to the first usable terminal, switch latency, GUI and tmux RSS, attachment count and idle CPU at 12, 24 and 48 sessions, with both idle and streaming panes. Startup currently attaches every configured live terminal, and file scans share the two-worker pool with tmux metadata. Measure before changing attachment policy. Preserve live identity and fast switching if selective attachment proves necessary. The existing 12-terminal measurement describes an earlier build on one host. [Eager restore](../../aterm/app.py#L486) · [Worker wiring](../../aterm/app.py#L119) · [Resource observation](../../docs/verification-report.md#L253) |

Keep `AtermApplication` as the GTK coordinator. Build the navigator and switcher on one testable projection of stable IDs and observed session state. Keep discovery and process work off the GTK thread. The reproduced rollback issue justifies changing how lifecycle actions resolve IDs. [Existing application wiring](../../aterm/app.py#L107) · [Async completion](../../aterm/app.py#L1659)

## Evidence and limits

- Reviewed the current Python paths for startup, terminal lifecycle, project navigation, grids, layout storage, and viewer teardown. Used the existing audit, backlog, specs, and acceptance evidence to distinguish historical findings from current ones. The checkout had a pre-existing local edit to `CLAUDE.md`. This was a local product and engineering review. [Previous audit](../../docs/audit-2026-11-30.md) · [Backlog](../../docs/backlog-plan.md)
- With isolated `XDG_CONFIG_HOME` and `TMUX_TMPDIR`, `/usr/bin/python3 -m pytest -q` returned **397 passed, no skips, 7 warnings** on both native Wayland and X11/Xvfb. The warnings included GTK deprecations and two VTE teardown warnings in the scrollback test. CI already has an X11 suite and launch smoke check. [CI workflow](../../.github/workflows/tests.yml#L27)
- The four findings were reproduced with an isolated native-Wayland GTK application, real VTE and tmux 3.4, a disposable config and a private server. The probe invoked application callbacks and GTK button signals, supplied dialog responses programmatically and injected one config write failure. It did not exercise physical input, run a fresh acceptance session with real agent CLIs, or measure a scaled workload.
- The project’s acceptance record already reports owner sign-off for F3 and E9 and native Wayland clipboard coverage. Its earlier outstanding sections and the README still describe some of that work as pending. Update those summaries from the dated rows and keep the display server and input method visible. [Current acceptance rows](../acceptance/results.md#L87) · [Dated Wayland evidence](../acceptance/results.md#L144) · [README status](../../README.md#L7)

## Questions for the team

1. Should every live ATerm-managed terminal remain discoverable across layout changes? The recommended answer is yes. That gives layouts a clear role as a way to organize the view and lets the team define bulk-close scope independently.
2. Should the next release focus on safe layout changes, reliable session recovery, and keyboard-first navigation? That is the recommended scope before investing in attention automation.
3. Which real 6-project workflow should serve as the benchmark, and which terminal states do operators need to act on? Use that trial to decide whether manual attention markers are enough.
