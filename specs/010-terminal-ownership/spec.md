# Terminal ownership and recovery (010)

**Status** — The owner approved D-07(b) on 2 December 2026 for ATerm 0.4.0. DOC-50 records the approved specification during H1. FEAT-09 implements it during H2.

Loading a saved layout can hide a live terminal that was created after the layout was saved. A named layout replaces the visible hierarchy. ATerm keeps the omitted terminal's ownership record so the operator can bring its existing session back into view.

## Owner decision

D-07(a) approved keeping records across a load. The D-07(b) approval covers the recovery surface as a new capability under constitution principle I, the change to spec 002 FR-4, and the configuration version bump. The design follows principles II and III because tmux manages session lifetime and ATerm persists ownership before attaching.

Approved replacement for [spec 002 FR-4](../002-saved-sets/spec.md#functional-requirements) when FEAT-09 ships.

> Loading replaces the visible groups, projects and terminals with the named layout. The same atomic configuration write keeps ownership records for omitted terminals whose sessions are live or unknown. After persistence succeeds, ATerm detaches the old VTE clients and reconciles the loaded layout on the dedicated tmux server.

A saved layout entry can restore a terminal already owned by the current configuration. A fresh
observation of absence also allows a saved entry to return as Ended. Live or unverified sessions
with only a saved layout match still require Adopt.

## User stories

### US1 · Find and show a terminal from another layout

I created a terminal after saving a layout. I can load that layout, restart ATerm, and find the terminal under **Outside this layout**. **Show here** adds it to its original project if that project exists in the layout. If the project is missing, I choose an existing destination project. I return to the same session and pane.

### US2 · Adopt a session without a tab

I can open **Sessions without a tab**, review a compatible session on ATerm's server, and choose a project for **Adopt**. ATerm saves the association before it attaches. If saving fails, the session stays in **Sessions without a tab**. The list gives me identity hints without granting ownership.

### US3 · Load and close a layout with predictable scope

I can handle an unavailable server or a failed configuration write without losing track of sessions. **Close Sessions and Quit** still names and acts on the current layout's terminals.

## Functional requirements

- **FR-001** Layout load replaces the visible hierarchy. In the same atomic write, ATerm carries forward existing outside-layout records and keeps each newly omitted terminal with live or unknown liveness. A terminal ID and session name each have one durable record across both collections. A record present in the new visible layout leaves the outside-layout collection. Failed persistence leaves the prior layout and attachments in place.
- **FR-002** Configuration adds a top-level `outside_layout` list. Each entry stores the terminal `id`, `session_name`, `name`, original `project_id`, and `project_name`. The terminal's existing activity preferences travel with it. Liveness stays in memory. Named layouts continue to snapshot the visible hierarchy. The new config field uses the next `CONFIG_VERSION`, currently planned as version 4, with a migration from its predecessor, an empty-list default, an original-byte rollback copy and ARC-01(b) write protection.
- **FR-003** ATerm retains up to 256 outside-layout records. A fresh discovery with a definitive missing or ended result permits removal. Timeout, error, or incomplete discovery keeps the record. If a load would exceed capacity after pruning verified ended records, ATerm reports the count and limit before persisting and leaves the old layout active. If a cleanup write fails, the durable records remain and cleanup can retry.
- **FR-004** One recovery surface has a known section called **Outside this layout** and an unverified section called **Sessions without a tab**. The known section reads durable outside-layout records and displays live or unknown liveness. The unverified section reads one off-thread discovery of live sessions on `tmux -L aterm` that match `SESSION_PATTERN` and have no active or outside-layout ownership record. A saved layout match or `pane_current_path` can supply a display name. When the switcher is available, it hosts the two sections. The same surface supports a menu entry for direct access.
- **FR-005** **Show here** makes a known terminal visible. ATerm verifies that the exact session is live and still has the creation timestamp shown by discovery. It persists the visible project association and removal from the outside-layout collection together, and attaches only after the write. If verification fails, the entry keeps its prior association until reconciliation confirms an end. A failed write leaves the record in its previous location.
- **FR-006** **Adopt** requires an explicitly chosen existing project, a compatible derived terminal identity and a fresh check of the live session and its creation timestamp. Matching a saved layout or a session-name pattern provides a hint. An otherwise eligible session whose name cannot yield a valid terminal ID stays visible with an explanation of the unavailable action. Successful adoption persists ownership before attach. Failed persistence keeps the session unverified. If attach fails after persistence, the normal terminal reconciliation rules apply. For either recovery action, an empty layout prompts the operator to add a destination using the existing **Add Project** flow.
- **FR-007** Recovery and adoption use read-only discovery and attachment to existing sessions. The two sections expose only their recovery actions and retry when appropriate. The confirmed bulk-close target set comes from the current visible layout. An outside-layout or unverified session is excluded from that set.
- **FR-008** Discovery and checks run on the existing tmux worker. Applying a result on the GTK thread requires the current layout generation. Dismissed dialogs and stale results cannot apply changes to a replacement layout.

## Acceptance

| ID | Evidence |
| --- | --- |
| SC-001 | On both X11 and native Wayland, create a terminal after saving an empty or different layout. Record terminal ID, exact session name, creation timestamp and pane PID. Load the saved layout, restart ATerm, find the record under **Outside this layout**, and use **Show here**. For an empty layout, add a destination project before **Show here**. The four values match before and after. |
| SC-002 | Seed a live session matching `SESSION_PATTERN` and a saved layout but with neither active nor outside-layout ownership. Verify it is unverified, that the recovery UI offers no close or kill action, and that the session stays live when the current layout's bulk close is confirmed. Check the same exclusion for an outside-layout session. |
| SC-003 | For **Adopt** and **Show here**, trace definitive probe, persisted ownership and attachment in order. Inject a write failure and verify the prior section and persisted record state. The action trace contains no session-create or session-kill command. |
| SC-004 | Migrate a v3 fixture with no outside records. Check original-byte backup, atomic write and reload. A version 2 fixture loader and the previous supported loader refuse the new version or preserve the new field when saving. Check that the supported downgrade restores its readable copy with the private tmux pane still alive. |
| SC-005 | Test pruning of confirmed ended records, retention on timeouts, a failed cleanup save, duplicate identity rejection and refusal at the capacity limit. Test discard of a discovery from an older layout generation. |
