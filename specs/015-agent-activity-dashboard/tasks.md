# Delivery tasks for the agent activity dashboard (015)

Use the [specification](spec.md) as the acceptance contract. Deliver this
dashboard before the remaining roadmap items.

## Define and prove the observation path

| Task | Owner | Depends on | Deliverable |
| --- | --- | --- | --- |
| AD-01 Confirm scope and delivery order | Codex | — | Record the owner’s decision on spec 015. Align the applicable scope and roadmap records, including D-04(d) and BL-R4, with opt-in observation of terminal text recency. Record the dashboard as the first feature delivery after 0.2.2. |
| AD-02 Prove text and Enter detection | Deep | — | Use isolated GTK/VTE and tmux sessions to demonstrate the distinction between new text, an in-place text change, a newly appended repeat, and a redraw of unchanged text. Verify background tabs and projects, resize and scroll behaviour, and plain Enter with and without input sent to the PTY. Hand off the tested observation contract and any cases where the signal is ambiguous. |
| AD-03 Prepare acceptance scenarios and fixtures | Claude | — | Map every acceptance row to a repeatable check. Prepare shell and TUI fixtures for new lines, repeated lines and in-place changes, a quiet session, and a scenario using a real agent. Prepare isolated X11 and Wayland runs and a controlled-clock plan for the 60, 300, and 600 second boundaries. |

AD-01, AD-02, and AD-03 can proceed in parallel once work resumes.
AD-02 determines whether the specified text behaviour is achievable. If a case
cannot be distinguished reliably, record the reproduction and resolve the
behaviour in spec 015 before implementing that case.

## Implement the dashboard

| Task | Owner | Depends on | Deliverable |
| --- | --- | --- | --- |
| AD-04 Implement terminal observation | Deep | AD-01, AD-02 | Wire observation into the `TerminalTab` VTE and attachment lifecycle. Report the initial text baseline, qualifying text changes, and plain Enter through a timestamp-only interface. Stop observation and release comparison state when disabled or the attachment ends. Cover the proven detection cases with targeted regression checks. |
| AD-05 Persist the per-terminal switch | Codex | AD-01 | Add **Monitor activity** to the terminal UI and persist the boolean in the existing config. Verify the default for old and new terminals, restart behaviour, and the existing config migration and rollback contract. An unchecked terminal stops contributing to the dashboard. |
| AD-06 Implement timers and priority rules | Codex | AD-01 | Build the display-independent state from stable terminal IDs, lifecycle state, and observation timestamps. Derive the 60, 300, and 600 second bands, neutral states, **Since last Enter**, row order, and project badge state. Verify boundaries, reset behaviour, missing input history, and ties with a controlled elapsed-time clock. |
| AD-07 Build the dashboard and project badges | Codex | AD-06 | Add one main UI entry, the all-project list, accessible status labels, and project badges without changing sidebar order. Activate rows through existing navigation using stable IDs. Verify that refresh and sorting preserve focus, and that duplicate names and removed terminals are handled. |

Deep owns the VTE observation code. Codex owns the model, configuration,
dashboard, navigation, and app-level wiring. Agree the interface after AD-02.
It carries observation events and timestamps. Terminal text and input bytes
stay inside the existing terminal boundary.

## Integrate, verify, and deliver

| Task | Owner | Depends on | Deliverable |
| --- | --- | --- | --- |
| AD-08 Independently verify the observer | Claude | AD-03, AD-04 | Reproduce the AD-02 cases against Deep’s implementation, including hidden-project updates, repeated output, false resets and Enter isolation. Record results against the tested revision and return reproducible defects to Deep. |
| AD-09 Integrate and run regression checks | Codex | AD-04, AD-05, AD-06, AD-07, AD-08 | Connect the observer, state and UI in one candidate. Verify enable, disable, restart, detach and reattach across the app lifecycle. Run the repository suite and CI on the candidate and route failures to the owning agent. |
| AD-10 Run integrated acceptance | Claude | AD-03, AD-09 | Run every spec 015 acceptance row on the candidate on X11 and native Wayland with private D-Bus, XDG config and tmux state. Record the tested commit, display server, input mechanism, and pass or fail evidence. Include live agent output and verify that reattach keeps the same tmux session and pane. |
| AD-11 Prepare the dashboard for release | Codex | AD-09, AD-10 | Resolve remaining defects with the task owners and repeat affected checks on the final candidate. Record the acceptance evidence, update the release notes and roadmap, and bring the dashboard candidate to sign-off under the existing release process. |

The first parallel work after scope approval is Deep’s observer and Codex’s
config and timer work. Claude prepares acceptance in parallel and independently
checks the observer before testing the integrated candidate.
