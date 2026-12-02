# Delivery tasks for terminal ownership and recovery

These are H2 implementation tasks. Start with D-07(b) approval and the ARC-01(b), ARC-02 and ARC-04 integrations.

## Phase 1 · Approve and lay the persistence foundation

- [x] T001 Record D-07(b) in `docs/product/delivery-ledger.md`, add the approved recovery surface to constitution principle I in `.specify/memory/constitution.md`, and amend FR-4 in `specs/002-saved-sets/spec.md`. Constitution 2.5.0 records the scope and this change uses configuration schema 4. Covers FR-001, FR-002 and FR-004.
- [x] T002 Implement the outside-layout records and shared validation in `aterm/model.py`, `aterm/config.py` and `aterm/state.py`. Unit checks cover migration, original bytes, saved layouts, duplicate identities, capacity and rollback. The development probe restored v2 and v3 configurations with the same live tmux pane. SC-004 remains part of exact-candidate acceptance in T009. Covers FR-001 and FR-002.
- [x] T003 Implement bounded retention, pruning and failed-cleanup retry through `aterm/state.py` and `aterm/sessions.py`. Unit checks cover definitive absence, incomplete discovery, failed persistence, overflow and stale results. Covers FR-003, FR-008 and SC-005.

## Phase 2 · Show a known terminal from another layout

- [x] T004 [US1] Wire atomic layout replacement and outside ownership retention through `aterm/app.py` and `aterm/state.py`. Verify restored visible entries leave the outside list and failed writes preserve existing attachments. Covers FR-001 and FR-003.
- [x] T005 [US1] Add **View → Recover Terminals** with **Outside this layout**. The existing tmux worker rechecks identity before **Show here** saves ownership and attaches. Covers FR-004, FR-005, FR-008 and SC-003.

## Phase 3 · Adopt a session without a tab

- [x] T006 [US2] Discover unverified sessions and load saved names for display on the file worker. Owned identities are excluded, and a compatible name is required for the action. Covers FR-004 and FR-006.
- [x] T007 [US2] Wire **Sessions without a tab** and **Adopt** with explicit destination selection and persistence before attachment. Both sections offer **Add Project** in an empty layout. Unit and development acceptance checks cover write order, changed identity and failure. Covers FR-006, FR-008 and SC-003.

## Phase 4 · Confirm safety and close the release gate

- [x] T008 [US3] The private live probe verifies that bulk close ends its visible targets while an outside-layout pane and an unverified pane survive. Covers FR-007 and SC-002.
- [ ] T009 [US3] Pin SC-001 through SC-005 for the exact H2 candidate, including X11, native Wayland, integration, downgrade and ordered metadata and attachment traces. The development probe is [ownership_live.py](../../tests/acceptance/ownership_live.py). Record final evidence in `docs/product/delivery-ledger.md`.

## Task order

T001 precedes implementation. T002 and T003 supply persistence and discovery to T004 through T007. T005 and T007 provide the recovery actions to verify in T008 and T009. T009 closes the feature's release gate after implementation and the focused checks.
