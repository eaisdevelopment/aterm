# Implementation plan for terminal ownership and recovery

**Delivery** — DOC-50 drafts the capability during H1. FEAT-09 ships as one unit in 0.4.0 after D-07(b), ARC-01(b), ARC-02 and ARC-04. STB-07 supplies the liveness semantics and STB-10 supplies the load dialogue.

## Constitution check

| Principle | Design check |
| --- | --- |
| I | D-07(b) explicitly approves the recovery surface. Record the approved capability in the constitution and revise spec 002 FR-4 before implementing it. |
| II | Reuse native VTE attachment and the dedicated tmux server. Preserve the exact session and pane through loads, recovery and restart. The existing confirmed bulk action targets current layout terminals. |
| III | Keep one XDG config with an atomic migration and durable ownership. Save before attaching and use authoritative liveness to prune records. |
| IV | The only writes are ATerm metadata. Path hints are read-only display inputs. |
| V | Run the lifecycle gate on the real integrated app with private X11 and native Wayland sessions. Record input mechanism, exact revision, terminal ID, session creation and pane PID. |

## Changes by module

| Area | Work |
| --- | --- |
| `aterm/model.py`, `aterm/config.py`, `aterm/state.py` | Represent a terminal's existing metadata with an original project reference in the bounded outside-layout collection. Validate all visible and outside IDs and session names as one identity set. Use the ARC-01 migration and atomic save path. Keep runtime status in StateStore. On a saved-layout load, carry forward outside ownership from the active config. |
| `aterm/sessions.py`, `aterm/tmux.py` | Reuse the display-free SessionService and bounded tmux executor for discovery, read-only hints and exact probes. Capture session creation with the recovery row and confirm it again when applying the selected action. Reject a missing, changed or ended target. Associate observations with the captured layout generation. |
| `aterm/app.py`, `aterm/workspace.py` | Persist a completed load or recovery transaction on the GTK thread, then apply the UI change. Resolve current records by ID. Reuse the switcher when available. Offer the recovery menu entry and build the two sections with labelled actions and keyboard navigation. Keep current-layout bulk close on its existing path. |
| `tests/unit/`, `tests/acceptance/` | Add migration, capacity, persistence order and stale-completion checks. Exercise the real private server and native input against the exact H2 release candidate. Retain the downgrade and same-pane traces. |

## Transaction order

1. Build the proposed visible hierarchy and outside-layout ownership from the requested layout and the current state. Apply only a discovery that verified its targets. Preserve uncertain records. Validate uniqueness and the capacity limit before saving.
2. Persist the complete config once. Apply the visible layout after success and attach only to verified existing sessions. Keep the prior state after a failed write.
3. For **Show here** and **Adopt**, re-check the selected session's exact identity and creation timestamp. Validate the current destination on the GTK thread. Publish the new ownership after persistence and attach through the normal session path. Trigger reconciliation after attach failure.

## Dependencies and verification

Use the current UX-12 liveness labels and the approved switcher integration. FEAT-09 can be reviewed before the switcher is available through the menu entry. Complete the integration into the switcher once that component lands.

For SC-004, exercise both the v2 refusal fixture and the immediately preceding loader. Use a private config copy and retain the schema backup through the downgrade run. Pair this evidence with the live SC-001 identity and pane check. Report capacity overflow and probe-failure results as separate rows.
