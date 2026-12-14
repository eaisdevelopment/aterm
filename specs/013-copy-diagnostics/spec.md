# Spec 013 · Copy diagnostics

**Status** — Proposed under D-11(c). Implementation awaits the owner's decision.

**Roadmap** — FEAT-21, after ARC-04.

## Problem

An operator reporting a recovery problem has to gather facts about the running build,
the configuration and the dedicated tmux server. On 2026-12-03, an engineering exercise
on 0.4.0 candidate `193e8095b5f1bd32818ca0188dbc6db4971b91ae` reproduced an apparent
Ended terminal after changing the private tmux socket on X11 and native Wayland. The
probe used tmux metadata queries to establish that the original session, pane and
process were still live. Restoring the original socket reopened the same pane. The
owner's field report required by D-11(c) has yet to be recorded.

The summary can establish whether a dedicated server is reachable from the current
launch. Two distinct sockets can both be classed as custom. A warning about a change
from the last verified socket remains a separate decision under STB-16 and D-14(b).

## Requirements

- **FR-1** — Add **Copy diagnostics** to **About**. Generate and copy a plain-text
  snapshot when the operator activates the control. Confirm when it has been copied.
- **FR-2** — Report the ATerm and tmux versions, the active GTK display backend, the
  configuration health and declared schema version, the presence of `.bak` and
  `.pre-v2` copies, dedicated `aterm` server reachability, the socket category
  (`default` or `custom`), and aggregate counts of managed terminals by state.
  Use `Unavailable` for fields that could not be established. Count retained
  terminals outside the loaded layout once each.
- **FR-3** — Build the summary on demand outside the GTK thread. Use the application's
  bounded, read-only metadata paths. Copy the completed text on the GTK thread.
  Leave the configuration, layout files, servers and sessions untouched. Keep the
  result in memory until it is passed to the clipboard. Ship without a diagnostic log.
- **FR-4** — Use an allowlist of typed fields and fixed labels. Exclude terminal
  input and output, file contents, environment values, process arguments, names of
  individual terminals and projects, and private paths. Map error outcomes to fixed
  labels so raw exceptions and subprocess output cannot enter the summary.

## Acceptance

| ID | Exercise | Expected result |
| --- | --- | --- |
| DIAG-01 | Open About and activate **Copy diagnostics** on X11 and native Wayland. | One plain-text snapshot reaches the clipboard for each activation and names the active backend. Merely opening About leaves the clipboard alone. |
| DIAG-02 | Exercise a healthy configuration, a refused configuration, missing recovery copies and an unavailable private tmux server. | Available fields identify the actual health and reachability. Unknown fields say `Unavailable`. No server is created and config bytes stay the same. |
| DIAG-03 | Seed distinct canaries in typed terminal text and terminal output, a file, an environment value, arguments, project and terminal names, the home and socket paths, `TMUX_TMPDIR` and a subprocess error. | None of the canaries appears in the clipboard. The socket field is categorical and terminal states are counts only. |
| DIAG-04 | Record thread IDs for the checks while delaying a private tmux metadata response. | The GTK dialog remains responsive, the timeout is reported through the summary, and every diagnostic subprocess runs off the GTK thread. |
| DIAG-05 | Generate a summary with visible and outside-layout terminals, then reopen the original pane. | Aggregate counts match the managed records. The same pane and process are still present. No diagnostic log exists. |

## Release disposition

Record D-11(c) separately before introducing the control. The recommendation for the
current 0.4.0 candidate is to keep the proposal in the backlog pending a dated operator
report that needed shell commands to diagnose. The [1.0 re-audit](https://github.com/eaisdevelopment/aterm/pull/133)
records the same private socket-mismatch behavior in the later candidate.
