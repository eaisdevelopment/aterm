# ATerm user guide

This guide covers ATerm 1.5.1. See the [demo kit](demo/README.md)
for a repeatable introduction with disposable projects.

## Start ATerm

On Ubuntu 24.04 with a desktop session, install the system packages.

```sh
sudo apt install git python3 python3-gi gir1.2-gtk-3.0 gir1.2-vte-2.91 tmux
```

Clone the repository and install a desktop launcher pinned to the 1.5.1 tag. The installer
reads release tags from the Git checkout.

```sh
git clone https://github.com/eaisdevelopment/aterm.git
cd aterm
bin/install-desktop --tag v1.5.1
```

If you already have a checkout, run `git fetch --tags` there before installing.

If ATerm is already open, use **File → Quit (sessions keep running)**. Open **ATerm** from the desktop
menu and verify the new version in **Help → About ATerm**.
For development, run `/usr/bin/python3 -m aterm` from the checkout. From another working directory,
use the full path to the checkout's `bin/aterm`. See
[platform requirements and troubleshooting](troubleshooting.md).

## Work in a project

1. Select **Add Project** and choose an existing directory. Use **Add Group** to organise projects
   or the project context menu to move a project between groups.
2. Select the project. Click the **+ in** button, which shows the project's name, to open a terminal
   there. Selecting a group grid disables the button until you choose a project.
3. Use the grid icon on a group to display its terminals together. **Back to tabs** returns to
   single-project tabs. When the Projects heading says **Keyboard focus**, typing stays in the
   project list. Click a project row or press Enter on it to give its terminal the keyboard.
4. To leave terminals working while you close the window, choose
   **File → Quit (sessions keep running)**. Return to ATerm on the same tmux socket to reconnect.

The Projects heading selects alphabetical or manual order. In manual mode,
move or drag projects within their group; alphabetical mode keeps the stored
manual order for later. Drag a terminal or file tab within its
project to change its position. Right-click a terminal tab and choose **Rename Terminal…**
to rename that tab. Hover over a shortened tab label to read the full name.

Use **View → Go to Terminal…** or **Ctrl+Shift+P** to find a terminal in the current layout.
Type parts of its group, project or terminal name. The results show each terminal's state and
paths distinguish projects that share a name. Click a result or select it with **Up** and **Down**
and press **Enter**. Press **Escape** to close the switcher and return focus to where you opened it.
Plain **Ctrl+P** still goes to the terminal.

Use **View → All Terminals** for a persistent list of the current layout’s terminals.
Each row shows its group, project, name and state. Select a row and press Enter
or choose **Open Terminal**. Escape or **Back to Workspace** returns to the
previous view. **Recover Terminals…** opens the existing recovery flow for
records outside the layout.

Right-click a connected terminal tab and choose **Find in Terminal History…**
to search for literal text. Enter or **Next** finds an older match, **Previous**
finds a newer match, and **Return to Live** restores the live pane.

For terminal history, use **Shift+Page Up** and **Shift+Page Down**, or scroll with the wheel.
If a full-screen program requests mouse reporting, the wheel goes to that program while the
terminal follows the live screen. **Ctrl+B** followed by **[** opens tmux copy mode. Press **q**
to return to live output. For text copied to other apps, select it in VTE and press **Ctrl+C**.
With no selection that key goes to the foreground program. **Ctrl+V** pastes through VTE.

Ordinary mouse drag selects text and right-click opens **Copy/Paste**, including
when a terminal application requests mouse reporting. You do not need Shift for
these clipboard gestures. A new plain drag replaces the previous selection;
double/triple click and intentional Shift selection remain available. Selection
alone does not copy to the regular clipboard. Linux PRIMARY and desktop
clipboard-manager synchronization remain separate desktop behavior. The wheel
still reaches a live mouse-aware program through the existing history policy.

## Save, switch and recover layouts

**File → Save Layout As…** snapshots the groups, projects and visible terminal associations
under a name. **File → Load Layout** switches the visible workspace. **Delete Layout…** removes
the saved snapshot. ATerm keeps the sessions omitted from a loaded layout running.

**Quit and Close All Sessions…** lists the sessions in the current layout and asks before
ending them. Review the named sessions in the dialog and use **Quit (sessions keep running)**
when you want to leave them running.

### Recover a terminal

- **Detached** indicates a live session without a GUI attachment. Choose **Reattach** on the tab.
- **Unknown** indicates that ATerm could not verify the session state. Once tmux responds,
  use **Retry**.
- **Ended** means ATerm could not find the recorded session on its current tmux server. If you
  switched launchers or desktop sessions, [check the tmux socket](troubleshooting.md#a-terminal-disappeared-or-cannot-reconnect)
  first. Once you confirm the session has ended, open a new terminal to start a fresh shell.

When a layout hides an owned terminal, choose **View → Recover Terminals**, select the terminal
and a destination project, and choose **Show here**. For a live session that ATerm has not owned,
**Adopt** explicitly creates an association. Check the session name and destination before
adopting it.

## Monitor and mark terminals

Right-click a terminal tab and enable **Monitor activity**. **View → Activity Dashboard**
lists the watched terminals across projects. Click a row or press Enter on it to jump to its terminal.
The project
badge shows the highest-priority watched terminal in that project. Hover over it to identify the
terminal that supplied the status.

| Status | What ATerm observed |
| --- | --- |
| Watching | Less than 60 seconds since observation began, with no text update yet |
| Recent activity, blue | New terminal text within the last 60 seconds |
| Quiet, green | At least 60 seconds without a text update |
| Quiet 5m+, yellow | At least 300 seconds without a text update |
| Quiet 10m+, red | At least 600 seconds without a text update |
| Activity unavailable or Ended | No active observation interval |

A new text line or a change to a displayed line restarts the timer. Browsing history and cursor
or style changes leave the timer in place. **Since last Enter** shows the time since an operator
submitted plain Enter during observation. An agent may be waiting or computing during quiet time.
Use what is on screen to decide where to intervene.

With monitoring enabled, the terminal tab's **Slave driver** switch can send the idle
prompt and Enter once after ten quiet minutes. This is off by default. Enable it on sessions
where you want the foreground program to receive that prompt. Turning monitoring off also turns
it off.

For an explicit reminder, use **Mark terminal** in the tab menu. **View → Marked Terminals**
lists these terminals, and **Jump to Next Marked Terminal** cycles through them. Marks persist
until you choose **Clear mark**.

## Supervisor and resources

The sidebar is included in 1.4.0 and later. Earlier releases do not have it.

The right side has **Supervisor** above **Resources & Events**. Drag the dividers
to resize the sections, or toggle **View → Supervisor and Resources** to hide
them. The sidebar stays within 15% of the window width; narrow views wrap
controls and present process details vertically. Hiding the panel does not end its terminal.

Click **Start Supervisor** for an ordinary shell. You can run your own commands
there; ATerm does not launch an agent or type instructions automatically. The
session reconnects after a normal quit/reopen and stays independent of the
selected project. Type `exit` when you want to end it. **Quit and Close All
Sessions** still closes the current layout's terminals; Supervisor remains
outside that layout. Its ownership is retained in **Recover Terminals**, where
the current Supervisor is labelled as already in the panel rather than offered
as a duplicate project tab. Older compatible versions can recover its session.

The resource view separates **host RAM**, **ATerm**, **tmux server**, and the
processes actually using memory. The table's RAM column is **RSS**, so shared
pages can occur in more than one process; do not add it as unique physical RAM.
Process CPU 100% means one logical CPU. The first CPU sample needs a second
reading before it has a percentage.

The project column names the current verified terminal ancestry. **Unassigned**
is normal for other programs and workloads launched into independent services;
ATerm does not guess their project. A large Python test can consume far more
memory than the tmux server that hosts its launching shell.

Project resource symbols are separate from activity badges: green **Low**,
yellow **Elevated**, red **High**, and `?` **Unknown**. Hover for measured values
and thresholds. These indicate consumption, not a leak or agent status. Samples
refresh every five seconds and become **Stale** after 15 seconds. Partial or
failed observations do not claim that sessions ended. The event list reports
observed pane changes during this run; it is not a persistent audit log.

Provider balances and automatic resource-warning prompts remain deferred.

## tmux management

These controls shipped in 1.5.0 and are included in 1.5.1.
Choose **Management → tmux & Sessions…** to inspect ATerm's dedicated server.
The window shows server PID/start identity, uptime, CPU/RSS, session ownership,
attached clients, history storage and each pane's actual history capacity.
Server RSS excludes the programs running in terminals. A stale, incomplete or
unavailable observation cannot authorize a session or server action.

- **Open Terminal** selects an existing owned terminal. Retained terminals use
  **Recover Terminals…**; unknown sessions are inspect-only.
- **Detach Here** disconnects this ATerm window's attachment client and keeps
  the terminal record and programs running. Use its **Reattach** button to return.
- **Close Session…** uses the existing confirmation for one visible owned
  terminal. Closing the management window leaves sessions running.
- **History for New Terminals…** saves a line capacity for future ATerm terminals
  and Supervisor terminals. Existing panes retain their original capacity and
  history. The choice is saved beside the app configuration as `tmux.json`.
- **Export Diagnostics…** first explains the exported metadata, then opens a
  native chooser at Home (or the last chosen folder). It writes a new private
  JSON file and reports its full path. Existing files are never overwritten.
  Terminal contents, commands, environment and clipboard data are excluded.

**Advanced** contains **Stop Server…** and **Restart Empty Server…**. These end
the listed sessions and their programs, including retained terminals and
Supervisor. They require a complete owned scope, refuse unknown sessions, show
the affected sessions before confirmation and recheck server/session/pane
identity before acting. If the scope changes, refresh and confirm again.
Restart creates an empty server; it cannot restore the terminated programs.
Any unverified surviving processes are reported explicitly. Ordinary Quit and
Detach continue to leave sessions running.

## Browse and edit files

Click a folder in **Files** to open its listing and open a file to read it. **Refresh Files**
rereads the project root and open folders. A long directory has a **more (show all)** row.
Expanded folders, the selected entry and the scroll position are remembered for each project
during the current run.

Right-click a file or folder in **Files** to copy its name, project-relative path,
absolute path, directory path, or file URI. The clicked entry supplies the path.
On a normal quit, ATerm remembers open file tabs and the tab order for each project.
It restores them on the next launch. Unsaved edits follow the viewer's usual
Save, Discard, and Cancel prompts.

In an editable text file, **Ctrl+S** saves and **Ctrl+Shift+S** opens **Save As…**. When an
external change conflicts with an unsaved edit, the viewer asks how to proceed. Use **Save As…**
to keep your work at a different path. A file tab's context menu offers absolute and relative
paths, File Info, and the file manager handoff. For files larger than the edit limit or files with
save restrictions, the viewer describes why the original is read-only.

Use **Ctrl+F** in the viewer for find next and previous, and **Ctrl+G** for
go-to-line. The position readout shows the logical line and column. These
controls operate on the open buffer, including unsaved text. Right-click the
file tab and enable **Wrap Lines** to fit long lines to the current width.
The setting lasts for that tab and preserves the file’s text and newlines.

If startup reports a damaged configuration, review the backup path, time,
schema and counts, select a copy, and choose **Restore Configuration**. ATerm
keeps the damaged bytes in a separate `config.json.unreadable-…` file. A changed
copy requires a fresh preview and confirmation.

## Update ATerm

After the window opens, ATerm checks the public GitHub latest-stable release
metadata on a worker. A newer version offers **Install update** or **Later**.
An offline startup stays quiet. Use **Help → Check for Updates…** to check
explicitly and receive retry feedback.

**Install update** downloads the official source package and checksums, verifies
the tagged revision and installs a separate per-user export. You can continue
working while it runs. A completed installation offers **Restart now** or
**Later**; it does not close your window automatically. Restart uses the normal
unsaved-file choices and preserves running tmux sessions.

Versions before 1.3.1 need one initial upgrade to gain the checker. Install the published
1.5.1 source archive as described in the [README](../README.md#install-and-start),
quit with sessions running and reopen from the desktop entry. Merely opening an
already-running old instance does not switch its code.

Automatic checks send public release requests with an ATerm version User-Agent,
without project, terminal or credential data. Set `ATERM_DISABLE_UPDATE_CHECK=1`
to disable automatic checks. Manual checks remain available. Keep older exports
for [rollback](troubleshooting.md#return-to-an-earlier-release).

## Copy a path versus copy a file

The Files context menu copies names, paths and URIs as clipboard text. Separate
file-operation actions create a folder or empty file in the clicked directory,
or copy a file/folder and paste it into another project's clicked directory.
These operations do not use or change the terminal clipboard. Copies refuse
collisions, symbolic links and special files, preserve the source and publish
only the complete destination; they do not merge or overwrite existing entries.

## Before a presentation

You can demonstrate your usual workspace, keeping private data out of view,
or choose the [optional demo kit](demo/README.md) for disposable sample projects.
Leave optional activity automation off; quiet text
is not proof that an agent needs input. The core workflow requires no agent
account or sign-in. The [brief](demo/brief.md) separates shipped results,
release evidence, limitations and future work.
