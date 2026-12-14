# Spec 012 · Clean up Ended tabs and start a fresh terminal

**Status** — Proposed for 0.4.0 under D-11(b). The two decisions require
dated operator evidence of manually closing Ended tabs after a reboot.

**Roadmap** — FEAT-10, after STB-07 and UX-12.

The current Ended page retains the tab and explains that its session could
not be recovered. Closing an Ended tab handles one record at a time. The
0.3.0 candidate `4755e73` passed C6 and C7 on X11 and native Wayland, covering
loss of a session and loss of the entire server. The 0.4.0 accessibility
draft announces the outcomes of reconciliation to assistive technology.
[Current acceptance](../../tests/acceptance/automated_gui.md#c6c7-session-and-server-loss)
and [accessibility draft](https://github.com/eaisdevelopment/aterm/pull/104).

## Decision 1 · Remove Ended records

- **FR-1** — Offer **Remove N Ended Terminals…** in the project and group
  menus when the chosen scope contains managed Ended tabs in the current
  layout. Show one confirmation listing the candidates by group, project and
  terminal. Use IDs to bind the approved scope when names repeat.
- **FR-2** — After confirmation, probe the frozen candidates off the GTK
  thread on the configured dedicated tmux server using exact session names.
  A definite session miss on that server qualifies for removal. A present
  session, timeout, access failure, or ambiguous reply retains the record.
  Treat a missing endpoint as unverified unless there is evidence that it is
  the previously verified endpoint and that its server has gone away. If this
  evidence depends on the socket identity decision, require D-14(b) for that
  case. A retained dead pane still belongs to a present session.
- **FR-3** — Apply only to the approved current-layout records whose identity,
  membership and lifecycle context still match after the probe. Use the
  existing lifecycle admission guard and one atomic configuration commit.
  On success, remove the confirmed records and their tabs and report removed
  and retained counts. A cancelled confirmation or failed commit leaves the
  records and tabs intact. This operation edits metadata only. Reattachment
  follows normal discovery for any record found live.

## Decision 2 · Start a new terminal from an Ended page and report reconnect results

- **FR-4** — Add **New Terminal Here…** to a managed Ended tab. Use its current
  project and the existing new-terminal flow, including name entry, a new
  terminal ID, durable association, and then session creation and attachment.
  Run the ordinary login shell at the project root and retain the Ended record.
  If the page changes state or its project disappears before committing,
  require the operator to start the action from the current view again.
- **FR-5** — Keep the Ended page's existing **Reattach** action and its message
  that the old session was not recovered. Reattach targets the old ID.
  **New Terminal Here…** targets the newly persisted ID and runs only the
  ordinary shell.
- **FR-6** — Once the current reconciliation batch settles, show an accessible,
  non-modal result, for example **Reconnected 3 of 5. 1 ended. 1 unverified.**
  Count current-layout records that participated in that batch. Credit only
  verified attachments, and include unresolved checks as unverified. Publish
  the result through the existing accessibility announcement route. Discard
  late results from a superseded layout or reconciliation.

## Acceptance

| ID | Exercise | Expected result |
| --- | --- | --- |
| ET1 | Open the project and group actions with repeated terminal names and a mix of Attached, Ended, Unknown and outside-layout records. Cancel one confirmation. | The count and fully qualified names cover only Ended records in the chosen current-layout scope. Cancel performs zero probes, saves and kills. |
| ET2 | After confirmation, make one candidate live and one definitively absent. Repeat with a timeout, an unreachable server and a present session with a dead pane. | The exact checks run off the GTK thread. Only confirmed-absent metadata is removed. A recovered pane keeps its record, identity and process. No tmux process is terminated. |
| ET3 | Change layouts during verification, then separately fail the configuration write. | A stale operation applies zero changes to the new layout. The failed write reports the error and leaves the original records and tabs intact. |
| ET4 | Use New Terminal Here on a confirmed Ended tab, then repeat with a failed configuration write. | The old tab remains Ended. The new association is durable before tmux creates the fresh terminal. Its initial command is the normal login shell. A failed write creates zero sessions. |
| ET5 | Reattach from the Ended page after session loss and server loss. Then reconcile a mixed batch of Attached, Ended and Unknown records. | C6 and C7 keep their existing meaning and Reattach creates zero sessions. The non-modal summary and accessible announcement agree with the verified result. No action shifts focus away from the operator's current input. |
| ET6 | Verify an exact miss on the current server, a proven loss of the previously verified endpoint, and a change to a different empty socket directory. | The first two cases permit removal of the approved record. The alternate or unverified endpoint retains it. Exercise the proven-loss route only with the approved socket identity behavior. |

Run the shipped decision's rows on X11 and native Wayland with private
configuration, D-Bus and tmux. Record each part of D-11(b) separately with
the evidence and the owner's disposition. Update the MVP and constitution
product-scope record on adoption.
