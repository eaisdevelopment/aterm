# Presenter notes and likely questions

| Question | Accurate answer |
| --- | --- |
| Is this another shell or terminal protocol? | ATerm uses GTK/VTE for the GUI and a dedicated tmux server for terminal lifetime. Your ordinary shell and foreground tools run inside the pane. |
| Why does a process survive the window? | The GUI's VTE client attaches to a tmux-owned session. Normal GUI closure detaches the client; it does not end that session. |
| Does it recover after a reboot? | No. The tmux process must remain alive. A remembered terminal is an association, not saved process memory. |
| Does switching layouts kill my commands? | Loading changes the visible hierarchy. Omitted owned sessions keep running and can be recovered explicitly. |
| What does Detached mean? | A live session currently has no GUI attachment. It does not mean the foreground job has ended. Unknown means liveness could not be verified. |
| Where will typing go after I select a project? | A click/activation transfers focus to that project's terminal. Arrow navigation in the project list keeps the list's focus until activation. Demonstrate the actual focus indication rather than guessing. |
| Does the + button always open in the highlighted row? | Read its project label. A selected project supplies the launch target; the button is disabled when only a group grid is selected. |
| Is it safe to close the app? | Use Quit (sessions keep running) to retain sessions. Quit and Close All Sessions is a separate confirmed action with a named scope. Unsaved viewer choices still apply. |
| Does it inspect my agents or balances? | Provider monitoring is deferred. Existing activity timing reports text-change/quiet intervals, not semantic agent state. Optional local telemetry is a separate read-only service. |
| Can it create or copy files in the tree? | It currently browses/edits and copies path text. New file/folder actions and cross-project content Copy/Paste are backlog items. |
| Will it replace my tmux setup? | It uses its dedicated server and does not load the normal user tmux configuration. It is not a wrapper around an arbitrary default tmux session. |
| Are updates automatic? | The check is automatic; installation and restart are explicit choices. Offline startup stays usable. No project/terminal/credential data are sent in the release request. |
| Can we deploy it to colleagues immediately? | Confirm support expectations and the licence first. Public source availability is not an open-source licence; organisational use requires written permission. |

## If a demonstration step fails

- **The normal app appears instead of the demo:** close that window with sessions
  running if appropriate and run the exact printed demo launcher. It has a
  separate D-Bus session, profile and tmux socket. Do not alter a live profile.
- **The resumed demo looks empty:** confirm you used the same demo directory and
  launcher. A new fixture deliberately creates another private socket.
- **The key reaches the wrong widget:** name the widget with focus and click the
  intended terminal or editor. Do not type repair commands into an unknown target.
- **The worker is Ended:** a process may have been explicitly closed. State that
  fact and open a new demo terminal if needed; do not claim the replacement is
  the same process. Unknown calls for retry, not an assumption that it died.
- **The GUI is too dense:** enlarge the window or use the desktop's scale setting
  before continuing. Do not promise an application font/zoom control that is
  still evidence-gated.
- **The update check has no offer:** the current release may already be latest,
  the network may be unavailable, or the fixture's automatic check is disabled.
  Use the manual check for feedback; do not publish or install a fake release.

Keep the presentation on the simple path. Optional automation, destructive
recovery, host resource stress and real agent sign-in add no evidence to the
core demonstration and should not be performed during it.
