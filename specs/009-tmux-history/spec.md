# Terminal history (009)

**Decision** — D-06(a) approved the keyboard route followed by the wheel route. RSH-01 found wheel-generated Up and Down keys in agent sessions, placing FEAT-03 in ATerm 0.3.0. The constitution II and MVP §5.3 amendments in this change record the approved history boundary before implementation.

ATerm attaches through a real VTE PTY. The dedicated tmux server holds bounded history for each pane. The operator can page through that history while the foreground program continues to run.

**Owner correction, 23 December 2026:** after confirming the session-only
program-wheel repair, the owner requested applying it across projects/groups
and preventing recurrence. Enable native program mouse input at server creation
and startup repair. BL-D34's native selection/menu bypass remains mandatory;
this revises the earlier mouse-off policy without authorizing synthetic arrows
or a tmux-buffer clipboard bridge.

## User stories

### US1 · Read earlier output with the keyboard

With the terminal focused, I can press Shift+Page Up or Shift+Page Down to page through tmux history. I can return to the live terminal by paging to the bottom. The key events go to the history route while I browse.

### US2 · Use the wheel in history and terminal programs

I can use the wheel to browse output and return to the live bottom. An application that turned on mouse reporting receives the wheel in its live pane. Scrolling a pane without mouse reporting cannot send synthetic Up or Down keys to its program.

## Functional requirements

- **FR-001** VTE renders the real PTY and retains its bounded emulator buffer. The dedicated tmux server keeps bounded pane history through the existing `history-limit` setting. ATerm stores no terminal output copy and uses no production `capture-pane` operation.
- **FR-002** Shift+Page Up and Shift+Page Down are the named history exception in the D-05(2) policy. With VTE focus, these keys queue a page-up or page-down in tmux copy mode. The keyboard path works without cached pane flags. It consumes the original event and sends no input to the foreground process. Going down to the live bottom exits copy mode.
- **FR-003** The wheel routes vertical input by the current pane's `alternate_on`, `mouse_any_flag` and `pane_in_mode` metadata. An active copy-mode view scrolls its history. At the live pane, the wheel follows the VTE program route when the child requested mouse reporting. Otherwise the wheel operates on tmux history in either screen mode. A downward scroll at the live bottom leaves the position at the bottom. The application sends no synthetic Up or Down keys.
- **FR-004** Pane metadata is read on ATerm's bounded tmux executor and cached for the current attachment. Refresh after attachment, pointer entry or a scroll with stale flags. Unsure liveness or mouse state pauses routing until fresh metadata is available. Buffered work applies only to the same current tab, pane and layout generation, and drops on failure or expiry. Coalesce history wheel ticks into at most one history command per burst. Refreshes are coalesced and stay off the GTK thread.
- **FR-005** All commands use argument arrays on the dedicated `aterm` server and address the pane with exact session matching and a trailing colon. History navigation leaves the session, pane, foreground process and selected workspace in place. It does not reset text-recency monitoring while the operator browses history.
- **FR-006** Enable mouse mode on the dedicated tmux server at creation and startup repair, including after a server restart. Programs that condition their mouse capture on tmux must retain their native wheel route across projects and groups. Child mouse reporting keeps its program-wheel route, while ordinary left drag and right-click retain VTE selection/Copy/Paste under the owner's BL-D34 correction (14 December 2026). Shift must not be required. The Ctrl+B prefix and existing Ctrl+B followed by `[` route stay available. A tmux-buffer clipboard bridge stays in backlog item BL-K2. The `smcup@` terminal override is a fallback for a later owner trial if wheel routing misfires.
- **FR-007** **Find in Terminal History…** opens an ATerm query field for the attached terminal selected through its tab menu. Search uses literal text in tmux copy mode. **Next**, **Previous** and **Return to Live** operate on the same validated attachment and pane. The original Ctrl+F and Ctrl+G routes remain available in the live terminal. Find text and controls send zero input to the foreground program. An existing selection or incompatible tmux mode is protected.

## Acceptance

| ID | Evidence |
| --- | --- |
| SC-001 | On X11 and native Wayland, D8 sends Shift+Page Up and Shift+Page Down to focused VTE with seeded scrollback. Observe history movement and exit at the live bottom. A private raw-input recorder receives zero bytes for both chords. |
| SC-002 | On each backend, verify the pointer injection produces a real GTK scroll event. Use the wheel on a pane without mouse reporting. Earlier output becomes visible, repeated forward scrolling returns to the live bottom, and a private input recorder receives neither Up nor Down. |
| SC-003 | Exercise actual htop and vim with `mouse=a` where the program requests mouse reporting. Verify the mouse-reporting flag, program response and absence of history entry on both backends. Report a program or display separately when its input or mouse state cannot be verified. |
| SC-004 | Unit and live guards check exact pane targets with trailing colon, command arrays, coalesced worker submission, fresh flags, stale-generation discard and entry/exit at the bottom. The production path neither reads pane contents nor runs tmux commands on the GTK main thread. |
| SC-005 | On X11 and native Wayland recheck mouse-on server policy, ordinary drag selection and right-click Copy/Paste while a child requests mouse reporting, and activity timer continuity when history is browsed. Preserve intentional Shift selection too. Capture the same pane identity before and after. The BL-D34 owner correction strengthens the older Shift-only selection requirement. |
| SC-006 | On both displays, search for literal text that includes punctuation and output accumulated during detachment. Verify next and previous, no match, return to live, selection protection and stale pane identity. Compare raw PTY input, visible target, pane geometry and recency before and after. |

## Decision evidence

[RSH-01](../../tests/acceptance/rsh01-probes.md) recorded wheel-generated arrow keys under X11, including in an agent permission menu. [SEC-13 rows S13-a–d](../../tests/acceptance/results.md#sec-13-rows--vte-under-child-mouse-reporting-and-osc-52--2026-12-01) recorded that a plain drag reaches a reporting child, Shift+drag still selects and copies in VTE, and this VTE leaves the system clipboard intact after OSC 52 with BEL or ST. Those historical results supported the earlier mouse-off policy. The later BL-D34 native clipboard bypass and the owner's 23 December program-wheel correction supersede that policy; the VTE clipboard path remains mandatory.
