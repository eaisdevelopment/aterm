# Delivery tasks for the terminal switcher and keyboard policy

D-05(2) covers FEAT-01. D-05(1) records the owner's switcher requirement for FEAT-02. The 0.4.0 integration includes the ARC-02 and UX-13 foundations.

## Phase 1 · Keyboard policy

- [ ] T001 [US3] Scope F10 in `aterm/app.py` and `aterm/terminal.py` to the focused VTE route. Add a key-handler and accelerator registration check in `tests/unit/`. Covers FR-001, FR-002 and SC-001.
- [ ] T002 [US3] Amend the keyboard contract in `specs/001-aterm-mvp/contracts/terminal-interaction.md` and the spec wording in `specs/001-aterm-mvp/spec.md` after the policy probe. Add the D8 and D7 verification rows under `tests/acceptance/`. Covers FR-001, FR-002, SC-001 and SC-002.

## Phase 2 · Find and activate a result

- [x] T003 [US1] Record D-05(1) in `docs/product/delivery-ledger.md`. Connect **Go to Terminal…** to one action in `aterm/app.py`. Gate Ctrl+Shift+P on D8. Covers FR-003 and SC-002.
- [x] T004 [US1] Build ordered result rows in `aterm/terminal_switcher.py` and wire StateStore statuses, project contexts and generation checks. Verify the search and collision cases with `tests/unit/`. Covers FR-004, FR-005, FR-006 and SC-004.
- [x] T005 [US1] Implement explicit activation in `aterm/app.py` using the normal `aterm/navigator.py` and `aterm/workspace.py` focus path. Check unavailable targets, empty results, keyboard and pointer selection, and zero PTY input. Covers FR-005, FR-006 and SC-004.

## Phase 3 · Restore focus and verify the release candidate

- [x] T006 [US2] Restore the previous focused widget in `aterm/terminal_switcher.py`. Align background completions with the current focus target in `aterm/app.py` and `aterm/workspace.py`. Covers FR-007 and SC-004.
- [ ] T007 [US1] Run SC-003 for all 60 targets with native input. Capture each target and its Escape result in `tests/acceptance/`. Include the D8 and D7 results for the exact candidate. Covers SC-002 and SC-003.
- [ ] T008 [US2] Record the four comprehension rows and the 24-terminal trial or owner usage observation in `tests/acceptance/` and `docs/product/delivery-ledger.md`. Resolve any wrong-target action before release. Covers SC-005.

## Task order

T001 precedes the D8 policy probe and T002. T003 records approval before T004 through T006. T007 follows integration and verifies the candidate before the owner comprehension and release gates in T008.

## 0.4.0 draft evidence

Both X11 and native Wayland activated all 60 seeded targets with real input. Each activation used at most two non-text keys, and Escape restored the exact focused widget for all 60 targets. The live D8 probe verified that Ctrl+Shift+P opened the switcher and that plain Ctrl+P delivered one `0x10` byte to VTE. File, creation and reconciliation tests verify that late completions preserve the operator's current target. Repeat the release checks on the official 0.4.0 revision.
