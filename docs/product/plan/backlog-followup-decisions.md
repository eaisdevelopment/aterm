# Backlog follow-up decisions

Each row has its own owner decision. The [follow-up ledger](../backlog-followup-ledger.md) records the outcome and release assignment when the owner decides.

| ID | Recommendation | Status |
| --- | --- | --- |
| BL-D11 | Add a full-workspace terminal overview with status and jump. | Owner approved implementation on 2026-12-04. |
| BL-P3 | Close the Files-only proposal. A full-sidebar change has its own scope. | Owner approved closure of the Files-only proposal on 2026-12-04. |
| BL-P1 | Add a Find in Terminal History action using tmux's existing history mode. | Owner approved implementation on 2026-12-04. |
| BL-D7 | Prepare a release-pinned `.deb` pilot for Ubuntu 24.04. | Owner approved pilot engineering on 2026-12-04. Publication has a separate release decision. |
| BL-P2 | Add an explicit restore choice to the unreadable-configuration startup dialog. | Owner approved implementation on 2026-12-04. |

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

## BL-P1 · Find in terminal history

**Recommendation.** Add **Find in Terminal History…** to the terminal menu. Open a small application query field for the exact attached tab, use the existing tmux copy-mode history route, and expose next, previous and return to live output. Preserve the terminal's plain Ctrl+F and Ctrl+G. Keep any additional global keyboard shortcut for a separate keyboard decision.

**Evidence.** Spec 009 shipped in 0.3.0 and is present in published 1.1.0. On `9ee1b82f6552939a4d10f061a8784091fa69f8a6`, real Shift+Page Up entered history on the selected ATerm tab. A private tmux search moved the pane's scroll position from 33 to 207 and the match appeared in the VTE on both X11 and native Wayland. The other pane stayed live. Neither foreground program received input during search. Return to live kept the same pane identity and the previously measured activity timestamp. The next ordinary key reached the selected program. These results verify the underlying mechanism. [History contract](../../../specs/009-tmux-history/spec.md)

**Alternatives.** Document tmux's existing copy-mode search first, with no new UI. Searching VTE's local buffer would avoid tmux control calls and cover text already drawn in that attachment. An ATerm action on tmux history reaches output accumulated while ATerm was detached and requires exact pane validation and a well-defined return path.

**Acceptance if approved.** Open against an attached pane with duplicate names elsewhere and a target line produced while detached. Check next and previous matches, no result, Cancel, existing copy mode and selection, stale or replaced pane, and correct target after switching projects. Verify zero foreground bytes until return to live, an unchanged activity clock during browsing, no shell interpolation of the query, and preserved pane identity on both displays.

## BL-D7 · Debian package pilot

**Recommendation.** Prepare one `.deb` pilot from an exact approved Ubuntu 24.04 release revision. Derive package metadata, About and published asset names from the same release version. Use `apt install ./aterm_VERSION_all.deb` so dependencies resolve. Keep the existing pinned installer available and document how to switch the user-level launcher and desktop registration when both installations exist. A recurring package feed is a separate distribution decision.

**Evidence.** DeepSeek's [disposable Ubuntu 24.04.5 probe](https://github.com/eaisdevelopment/aterm/blob/5c650b69c7f00b6b108f7a31df3d2f4135341ff0/probes/bl-d7/evidence.log) installed a prototype, upgraded it, removed it, reinstalled the older package and purged it. The fixture pane's PID survived from before upgrade through purge, and removal preserved the user config checksum. The two package versions both imported ATerm 1.1.0. Desktop validation checked the entry's syntax. The [prototype builder](https://github.com/eaisdevelopment/aterm/blob/5c650b69c7f00b6b108f7a31df3d2f4135341ff0/probes/bl-d7/build-deb.sh) leaves the `@REPO@` placeholder from the existing template in its Exec field and invokes the module through `PYTHONPATH`, which the current launcher deliberately avoids exporting. These are pilot defects to fix and test, along with the residual directory on removal. The probe did not exercise a GUI launch from the desktop entry.

**Alternatives.** Keep the published pinned installer and source archive as the supported routes. A release asset adds normal apt ownership and removal with a bounded packaging surface. A maintained apt repository adds signing, repository availability and operational work beyond that pilot.

**Acceptance if approved.** Build two genuine revisions with matching CLI, About, package metadata and tag evidence. In disposable Ubuntu, install with apt, launch from the app grid and CLI, verify bundled icons and dependencies, and check for desktop and PATH precedence with an existing pinned install. Upgrade, downgrade while installed, remove and purge. Verify configuration bytes, pane identity and reattachment, and remove installed package files and desktop records without touching user data. Exercise the installed GUI on X11 and native Wayland before requesting publication.

## BL-P2 · Guided recovery from a configuration backup

**Recommendation.** Extend the unreadable-configuration startup dialog with an explicit restore choice. Show the validated copy's path, timestamp, schema version and current counts. Preserve the unreadable file under a separate name before atomic replacement. If either file changes after preview, reload the preview and ask again. After replacement, run the normal loader and reconnect surviving owned panes through the existing ownership rules.

**Evidence.** On `9ee1b82f6552939a4d10f061a8784091fa69f8a6`, the startup dialog listed the valid rolling schema-4 copy and omitted an invalid migration copy. The broken startup kept the corrupt bytes and original pane. An isolated, explicit replacement from the validated copy preserved the corrupt bytes beside it and the restarted application reattached to the same pane and PID. The 17 checks passed on each display. The startup error appears before the normal window exists, so a normal File menu action cannot serve this case. [Recovery contract](../../stability.md) · [Ownership contract](../../../specs/010-terminal-ownership/spec.md)

**Alternatives.** Keep the current preview and recovery guide. This avoids giving ATerm a new write action and leaves the manual file replacement with the operator. Automatic replacement would select a copy without the operator's confirmation and could silently remove newer project or ownership records.

**Acceptance if approved.** Verify invalid, valid and changed-after-preview copies and errors during preservation or replacement. A readable current config opens normally. Confirm that cancelled or failed recovery preserves the original bytes, interrupted recovery can be retried, outside-layout and current ownership rules still hold, and the same live pane can be recovered on X11 and native Wayland. Keep this action limited to the active configuration. Named saved layouts have their established load and recovery path.

## BL-D6 · Font size and zoom

The viewer uses GTK's monospace text view and the terminal uses VTE's default font. The evidence gate requires a dated readability case with the affected surface, display scale, and usable target size. Trial that size in the affected view. Check how it changes the usable text area. For a VTE trial, also check the terminal dimensions in a tab and the group grid. [Viewer setup](../../../aterm/viewer.py) · [VTE setup](../../../aterm/terminal.py)

## BL-D8 · Change a project folder

**Current behavior.** Remove Project refuses a project with terminal tabs and checks for unsaved viewer edits. Adding a project allocates a new ID. The Files pane and new project terminals use the configured root. Open viewers and restored file tabs use absolute paths, while each named layout carries the project paths it had when saved. [Layout editor](../../../aterm/layout_editor.py) · [Files pane](../../../aterm/app.py) · [Terminal creation](../../../aterm/terminal_creation.py) · [Viewer controller](../../../aterm/viewer_controller.py) · [Tab continuity](../../../aterm/workspace_state.py) · [Saved layouts](../../../aterm/layouts_controller.py)

**Scope to settle.** Confirm whether the operator moved the files or is switching to a different checkout. For a root-only change, retain the project ID, validate the new directory, and persist the new root before refreshing Files and recomputing relative paths. Existing viewers keep their absolute targets and dirty buffers. Existing shells keep their working directory and pane identity. New terminals use the new root, and previously saved layouts keep their captured paths. Verify that an unavailable target or write failure leaves the original root and workspace intact. A request to move files or redirect open views needs its own behavior. [Project persistence](../../../aterm/config.py) · [Terminal launch and attachment](../../../aterm/tmux.py)
