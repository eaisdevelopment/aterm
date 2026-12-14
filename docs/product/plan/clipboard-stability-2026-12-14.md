# Clipboard stability: BL-D34

The owner selected this defect fix on 14 December 2026 after normal copying
failed in a terminal that retained application mouse reporting at a shell
prompt. The earlier SEC-13 tests documented this behavior but accepted
Shift-drag. The owner's ordinary selection/right-click requirement supersedes
that workaround. The program that originally left the mode enabled is unknown.

## Scope and implementation

`ClipboardTerminal` remains a native VTE terminal. Its class handlers copy
left/right pointer events and apply VTE's Shift bypass internally. Ordinary
left drag starts a new native selection; a new plain drag cannot accidentally
extend the old selection. Explicit Shift and word/line multi-clicks retain
native handling. The matching release/drag events use the same bypass so they
cannot leak to the child. Middle-click and wheel handling are unchanged.

The terminal family GType prefix keeps the subclass outside ChromeStyle
tracking and interface zoom. The existing keyboard controller, native clipboard
and right-click menu are reused. No polling, terminal-output parsing, child-mode
reset, tmux mouse setting, buffer bridge, input injection or process restart is
introduced. Program wheel input still follows specification 009.

The change applies to every new/reconnected terminal widget. Existing widgets
in an already-running installed GUI are not replaced by editing source. This
branch is not a published release or an installation into the owner's app.

## Verification and limits

Final local source verification on 14 December: **1,895 passed, zero skipped**
on X11 and **1,895 passed, zero skipped** on native Wayland. The focused native
pointer/clipboard/chrome/history selection passed **22 tests per backend**.
Pyflakes for the application and changed Python tests, shell syntax and diff
whitespace checks passed. The X11 full suite ran through the bounded test guard
with a verified-cleanup receipt; native Wayland ran in a disposable container
with finite memory/task/runtime limits and no network. Both use CI's 022 umask.
The container uses a private headless Weston display, not XWayland. Its local
unit-suite harness omits the separate schema replay; that unrelated CI/release
gate is not claimed here. Earlier failures and setup corrections remain raw
evidence, including one native run correctly rejected for a missing GIO CLI
that caused a skipped test.

- Native X11 uses XTEST via xdotool. Native Wayland uses a private headless
  Weston seat, evdev keyboard input and an added optional pointer FIFO. The
  helper waits for rendered frames before pressing and balances button state;
  tests do not call the class handler directly or synthesize GTK events.
- The same regression passes with ordinary terminal output and fails on the
  unmodified 1.5.0 application under child mouse reporting. The native Wayland
  unchanged-build control fails both the plain-drag and real-PTY reproduction.
- Real private tmux/PTY tests retain the session/pane/process identity while a
  reporting child is live, after that child is SIGKILLed, and after GUI detach/
  reattach. Clipboard gestures send no click/drag or interrupt bytes to the
  recorder. Explicit Ctrl+C without selection remains `0x03`.
- Tests verify explicit clipboard writes, second-selection replacement,
  double/triple click, right-click menu, Unicode/multiline paste through VTE,
  no extra Enter and exclusion from chrome styling. VTE's native LF-to-CR paste
  conversion is asserted rather than replaced with custom input handling.
- The raw full X11/Wayland unit-suite outcomes and bounded cleanup receipts
  are retained with the local task evidence. Earlier setup failures remain
  recorded: missing test tools in the minimal container, a missing GIO CLI,
  incorrect pointer-fixture sequencing and different runner umasks. They are
  not counted as product passes.
- No owner-desktop mechanical test, human approval, external code review,
  full release matrix, package publication or host installation is inferred.

The updated backlog distinguishes the selected defect from phrase/delay
configuration, a proposed remote tmux backend and previously parked work.
It also reconciles D23–D32, D6/D7 and readability against shipped 1.5.0.

## Research trail

No knowledge vault is configured in the repository instructions. Applicable
sources are MVP section 6, the terminal interaction contract, specification
009, the installed SEC-13 acceptance record, current terminal/history-wheel/
chrome code and the owner's explicit correction. The upstream VTE 0.76.0 mouse
handlers were read to verify selection/menu bypass and release semantics.
Configuration/credentials are not needed for the product change; tests use
private HOME/XDG/tmux/display resources. Spec 010 ownership logic is unchanged,
so this task is outside the approved external spec-check pilot's mapped scope.
