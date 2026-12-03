# Spec 011 · Remember the last project and tab

**Status** — Proposed for 0.4.0 under D-10. Owner decision pending.

**Roadmap** — FEAT-04, after ARC-02.

ATerm already reconnects to live tmux panes at startup. On the 0.3.0 candidate
`4755e73`, it restores the window geometry, then leaves the workspace at the
project chooser. Returning to a specific terminal takes a separate project and
tab selection. The proposal restores that place using the project's and
terminal's existing IDs.


**Baseline, 2026-12-03** — In private profiles, select a project and its
terminal, quit, and launch again. X11 and native Weston both show the
unselected workspace on restart. The same tmux session, pane, and foreground
process survive both GUI exits. The configuration bytes match across both
runs. The probe drives the normal GTK selection and quit paths.

## Requirements

- **FR-1** — Remember the last selected project and its active terminal by
  stable ID. Handle selection made through the navigator, tabs, or any shipped
  command that selects a project and terminal. A group grid is a temporary
  view. Starting ATerm returns to the remembered project workspace.
- **FR-2** — For an active viewer tab or a project without an active terminal,
  remember the project and open its ordinary workspace on restart. Viewer
  reopening would require additional persisted file identity, which is outside
  this proposal. If the operator clears the project selection, remember that
  empty selection.
- **FR-3** — Store `ui-state.json` alongside `config.json` using the atomic
  writer. The complete payload has two keys, `project_id` and `terminal_id`.
  Their values are existing opaque IDs matching the model's ID format, or
  JSON null. The only valid value for `terminal_id` with a null `project_id`
  is null. This makes the contents path-free. The configuration schema and
  saved layout format continue to describe the project and terminal hierarchy.
- **FR-4** — Coalesce rapid selection changes with a debounced write. On
  ordinary quit after existing quit checks succeed, flush any pending write.
  A crash may lose a selection still waiting to be written. Atomic replacement
  preserves a complete previous selection if the write fails. A missing,
  unreadable, malformed, or invalid sidecar uses the ordinary startup view.
- **FR-5** — Apply the remembered selection once during startup, using the
  loaded layout and the tabs built by normal reconciliation. If the project
  exists and the terminal ID resolves within that project, select the existing
  tab in its reconciled state, including Ended or Unknown. A missing terminal
  falls back to the project workspace. A missing project falls back to the
  ordinary startup view. Layout loading uses its normal selection rules and
  supersedes any pending startup restoration.
- **FR-6** — An operator navigation action after the window opens has
  precedence over the remembered selection and any discovery result arriving
  later. The selection restore uses presentation APIs and leaves session
  discovery, creation, attachment, and termination to their existing flows.

Upon approval, amend constitution principles I and III in the same change
that adopts this spec. The amendment authorizes UI selection as a
presentation preference. `config.json` remains the authority for the durable
hierarchy and terminal associations, and the optional atomic sidecar supplies
only the two selection IDs. The session-lifetime contract applies throughout.
[Constitution](../../.specify/memory/constitution.md#i-closed-agent-neutral-product-scope)

## Acceptance

| ID | Exercise | Expected result |
| --- | --- | --- |
| WS1 | Select the second of two same-named terminals in one of two same-named projects, then restart while it streams. Run with a discovery spy and with live tmux. | The intended project and tab are selected by ID. The existing pane and foreground PID match. Discovery and attachment calls match ordinary reconciliation for the same layout. |
| WS2 | Repeat restart with the selected terminal confirmed ended, and with discovery unavailable. | The selected recorded tab shows Ended or Unknown, respectively. The tmux command trace contains zero session creations, kills, and input injections. |
| WS3 | Restart with a missing terminal, a terminal now in another project, and a removed project. | The first two cases show the original project workspace. The removed project uses the ordinary startup view. |
| WS4 | Quit with a viewer tab, the group grid, and an empty selection, in separate runs. | Startup shows the viewer's project workspace, the last selected project workspace, and the ordinary startup view, respectively. The viewer case performs no file reopen. |
| WS5 | Try a missing, unreadable, malformed, and invalid sidecar. Include a path string where an ID belongs. Then fail an atomic write during a normal selection. | Startup remains usable in every case. The previously saved JSON survives the failed write. Hashes of `config.json` and a saved layout match before and after a selection-only round trip on the current schema. |
| WS6 | Delay reconciliation, select a different project, then release discovery. Repeat by loading a layout while a startup selection is pending. | The operator-selected project or the newly loaded layout wins. A stale startup result cannot change the current tab, layout, or keyboard target. |
| WS7 | Change tabs rapidly, quit before the write timer fires, and inspect the sidecar. Include a project path and a different shell working directory as canaries. | The final project and terminal IDs are recorded in one complete JSON document. The payload contains exactly the two specified keys and neither path. |

Run the restart and keyboard cases on X11 and native Wayland with a private
D-Bus session, configuration directory, and tmux socket. Use fake discovery
for command-count parity, delayed results, and unavailable-server coverage.
