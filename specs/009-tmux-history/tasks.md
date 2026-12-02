# Delivery tasks for the terminal history route

## Phase 1 · Keyboard history

- [ ] T001 [US1] Build exact-pane arguments for copy-mode page-up and page-down in `aterm/tmux.py`. Verify entry, repeated paging and exit at the live bottom with the private live-tmux checks. Covers FR-001, FR-002, FR-005 and SC-004.
- [ ] T002 [US1] Apply the D-05(2) history chord exception in `aterm/terminal.py` using the bounded metadata runner. Test modified keys, no input sent to the program and a stale completion. Covers FR-002, FR-005 and SC-004.
- [ ] T003 [US1] Record the X11 and native Wayland D8 page-in and page-out checks in `tests/acceptance/`. Covers SC-001.

## Phase 2 · Wheel history

- [ ] T004 [US2] Implement bounded cached pane metadata and executor submission in `aterm/tmux.py` and `aterm/terminal.py`. Scope cache and outstanding input to the current attachment and generation. Covers FR-003, FR-004, FR-005 and SC-004.
- [ ] T005 [US2] Wire the VTE wheel handler and coalesce history commands. Preserve program mouse reporting and the normal clipboard route. Verify active copy mode, alternate screen without mouse reporting, stale flags and wheel-down exit. Covers FR-003, FR-004, FR-005, FR-006, SC-002 and SC-004.
- [ ] T006 [US2] Pin the native pointer, program mouse reporting and clipboard traces in `tests/acceptance/`. Verify activity tracking and same-pane identity and record results in `docs/product/delivery-ledger.md`. Covers FR-006, SC-002, SC-003 and SC-005.

## Task order

T001 through T003 complete the keyboard route. T004 and T005 follow, then T006 records the full candidate evidence.
