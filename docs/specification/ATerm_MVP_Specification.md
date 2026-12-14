# ATerm — MVP Implementation Specification

**Specification version:** 1.0  
**Target platform:** Ubuntu Linux  
**Next target platform:** macOS (not part of this implementation)  
**Audience:** Coding agent responsible for implementation and verification

## 1. Purpose and scope

ATerm is a lightweight, local desktop application for organising terminal-based work in multiple projects. It replaces the use of a full IDE when the user primarily interacts with CLI agents and occasionally needs to inspect project files.

A project is an existing directory on the local filesystem. The user can run several independent terminal sessions in that directory, switch between projects without interrupting those sessions, and inspect the text files produced or modified by the processes running in them.

ATerm is not an IDE, an AI agent orchestrator, a task management system, or a replacement for the CLI applications themselves. Claude Code, Codex, and other agents are ordinary interactive programs from ATerm's perspective. Their installation, authentication, subscriptions, configuration, execution and agent-specific functionality remain outside ATerm.

The objective is to deliver a small, reliable working application quickly. Prefer established components and straightforward implementations. Do not implement additional product features on the basis that they might be useful later.

### 1.1 Required capabilities

- Organise projects into named groups.
- Associate each project with a local directory.
- Open multiple independent terminal tabs per project, in the project's directory.
- Keep terminal sessions alive while switching tabs and projects, when ATerm closes, and when its GUI process crashes or is killed.
- Reconnect to existing terminal sessions when ATerm starts again.
- Navigate project directories and inspect ordinary text files in read-only tabs.
- Automatically reload an open text file when it changes on disk.
- Provide normal system clipboard interactions, including Ctrl+C, Ctrl+V and a right-click context menu in the terminal.
- Provide an opt-in [terminal activity dashboard](../../specs/015-agent-activity-dashboard/spec.md) with the elapsed time since observed text changes and operator Enter submissions.
- Let the operator set, clear and revisit [marked terminals](../../specs/007-marked-terminals/spec.md).
- Avoid project indexing, code analysis and unnecessary background processing.

### 1.2 Out of scope

The owner's 7 December 2026 scope admits the optional bounded local application
telemetry service in [the Supervisor contract](../../specs/017-application-monitoring/supervisor-telemetry.md).
This exception covers app/service health, observed session/pane events and
attributable CPU/memory through a read-only authorized Unix interface. Provider
account/balance/billing monitoring and the full Supervisor/resource UI remain
deferred. All other exclusions below retain their existing approved amendments.

No agent-specific integrations, agent launch templates, AI provider APIs, model or subscription management, agent status inference, automated orchestration, prompt dispatch, task queues, SSH or remote execution, Git integrations, Git worktrees, project indexing, semantic search, LSP, autocomplete, code editing, image previews, database server, custom background daemon or cloud service.

Terminal marks store the operator's navigation choices on existing terminal records.

The MVP does not restore processes after a system reboot or the termination of the tmux server. It does not require Windows or macOS builds. Do not introduce a portability framework for future platforms.

## 2. Agreed technical architecture

| Component | Technology | Responsibility |
| --- | --- | --- |
| Application logic | Python 3 | Project metadata, session management, file access and application lifecycle |
| Desktop interface | GTK 3 (PyGObject) | Native windows, panes, trees, tabs, dialogs and menus |
| Terminal emulator | VTE for GTK 3 | Real PTY, terminal rendering, keyboard and mouse input, clipboard |
| Persistent terminal processes | tmux | Independent terminal sessions that survive the GUI process |
| Configuration | Local JSON file | Project groups, project directories, terminal identities and display names |
| Open-file monitoring | GIO / GFileMonitor | Notifications when an opened file changes on disk |

Use VTE as the embedded terminal. Do not build a terminal emulator, use a web-based terminal, or substitute subprocess stdout/stderr pipes for an interactive PTY. The chosen GTK/VTE stack avoids bundling a browser runtime and provides mature Linux terminal functionality, including the GTK clipboard integration.

Use a dedicated tmux server with the socket name `aterm`. The existing user's default tmux server must not be used or modified by ATerm.

```text
ATerm GUI process (Python / GTK 3)
  ├── Project and session metadata (local JSON)
  ├── Project navigator / file tree
  ├── Read-only text viewer (GIO monitoring of open files)
  └── Terminal tabs (VTE widgets)
        └── PTY running a tmux client
              └── Dedicated tmux server: aterm
                    ├── Session A: user shell → CLI agent
                    ├── Session B: user shell → CLI agent
                    └── Session C: user shell → CLI agent
```

The GUI owns presentation and attachment clients. The tmux server owns the persistent terminal sessions. The lifetime of a terminal session must not depend on the lifetime of its VTE widget or the GUI process.

Keep project/configuration logic and tmux operations reasonably separate from widget code. This is ordinary code organisation, not a requirement to implement cross-platform abstractions or a second backend. macOS compatibility of GTK/VTE, packaging and platform-specific clipboard shortcuts will be evaluated when porting; it is not established by this specification.

## 3. Domain model and project management

The user-facing hierarchy is:

```text
Application
  ├── Group A
  │     ├── Project A (directory)
  │     │     ├── Terminal 1
  │     │     ├── Terminal 2
  │     │     └── Files
  │     └── Project B (directory)
  └── Group B
        └── Project C (directory)
              ├── Terminal 1
              └── Files
```

### 3.1 Groups

A group is a named logical collection of projects. It is not a directory and does not affect filesystem paths, processes, or agent configuration.

The user must be able to create named groups, organise projects into those groups, move a project from one group to another, and change the display order of groups/projects. The organisation must persist across application restarts.

Moving a project between groups must not move files on disk, change its project identity, restart its terminals or change its root directory.

### 3.2 Projects

Each project has a stable internal identity, a display name and an absolute path to an existing local directory.

The user must be able to add a project by selecting its directory, rename it in the interface, remove it from the project list, and switch between projects. Adding or renaming a project must not modify the directory or require an ATerm-specific file inside it. Removing a project from the list must never delete project files.

The directory path is the source of truth for file browsing and the initial working directory of new terminal sessions. A project is not required to be a Git repository.

Project removal must not silently terminate any live terminal sessions. The separately agreed destructive action is closing a terminal tab after confirmation. The MVP need not provide a separate removal workflow for a project with live sessions; it can require those sessions to be closed first. Similarly, no destructive group-deletion workflow is required.

If a project's directory becomes unavailable, keep the project metadata and present a clear error for the failed filesystem operation. Do not terminate any existing terminal sessions merely because a directory cannot currently be accessed.

## 4. User interface

Provide one primary desktop window with the following components:

```text
+----------------------+------------------------------------------------+
| PROJECTS             | Terminal 1 | Terminal 2 | README.md | +        |
| Group A              +------------------------------------------------+
|   Project A          |                                                |
|   Project B          |                                                |
| Group B              |         Active terminal or text viewer         |
|   Project C          |                                                |
+----------------------+                                                |
| FILES — Project A    |                                                |
|   src/               |                                                |
|     main.py          |                                                |
|   README.md          |                                                |
+----------------------+------------------------------------------------+
```

This layout illustrates the agreed interface structure, not a pixel-level design requirement. Use native GTK components and resizable panes. No elaborate dashboard, custom visualisation or agent-specific widgets are required.

The project navigator shows groups and their projects. Selecting a project changes the file tree and the workspace to that project. The file tree and workspace must always refer to the same selected project.

The workspace contains the selected project's terminal and text-viewer tabs. Switching projects hides the previous project's workspace; it does not close its terminal sessions or discard its open tabs during the running GUI session. Returning to a project restores access to its workspace. Selecting a tab changes which terminal or file is visible and receives input.

There must be an obvious action, such as the `+` button in the tab bar, to create a plain terminal in the selected project. No agent selector, command template chooser or agent configuration dialog is required. The user launches agents manually, exactly as in an ordinary terminal.

A terminal tab must have a display name and an explicit close action. Support renaming terminal tabs without changing their internal session identity. Text files have separate read-only tabs and can be closed without affecting any terminal process.

## 5. Terminal sessions

### 5.1 Session creation

Each new terminal tab represents one independent tmux session. Do not use a single shared shell or PTY for several tabs. Two terminals in the same project must be able to run two instances of the same CLI application or entirely different applications concurrently.

When the user creates a terminal:

1. Verify that the selected project's root directory is available.
2. Allocate a stable terminal identity and associate it with that project.
3. Create a tmux session on the dedicated `aterm` server, with the project's root directory as the initial working directory and the user's ordinary shell as the command.
4. Start a tmux attachment client in the tab's VTE PTY and attach it to that session.
5. Display the interactive terminal and allow normal typing, shell commands and agent execution.

The user can change directories from inside the shell using normal commands. Do not add a separate working-directory selector or persist the shell's current working directory as a product feature.

Ensure that interactive shell initialisation behaves normally. An agent available through the user's regular shell environment must be usable from ATerm; do not unnecessarily replace the user's PATH or shell startup configuration. Do not hard-code Claude Code, Codex or any other agent executable into terminal creation.

### 5.2 tmux integration

All ATerm tmux operations must explicitly address the named server. Example command forms (use argument arrays in Python, not shell command-string interpolation):

```sh
tmux -L aterm new-session -d -s <session_name> -c <project_directory>
tmux -L aterm attach-session -t =<session_name>
tmux -L aterm list-sessions -F '#{session_name}'
tmux -L aterm has-session -t =<session_name>
tmux -L aterm kill-session -t =<session_name>
```

The attachment command runs interactively inside the VTE PTY. It is not a metadata subprocess. The `new-session`, discovery and management commands are ordinary short-lived subprocesses. Use stable, safe session names derived from internal terminal identifiers rather than project names or paths. Target sessions exactly; avoid tmux's prefix matching when performing destructive operations.

The command forms are implementation guidance, not a separate user-facing API. The implementation may adjust arguments to the installed versions of VTE and tmux while preserving the specified behaviour.

The dedicated server must retain sessions when they have no attached client. In particular, do not enable a policy that destroys a session when its final client detaches. Do not alter the user's normal tmux configuration or default server. The application must never use `kill-server` as its normal shutdown operation.

### 5.3 Interactive behaviour

Use VTE's normal terminal rendering and PTY mechanisms. The terminal must support ordinary shell input, cursor movement, control sequences, interactive full-screen TUI programs, Unicode, streaming output and terminal resizing. CLI agents must be able to redraw their interfaces and receive input normally.

Resizing the window or terminal pane must update the PTY size so the attached tmux session and the foreground program receive appropriate dimensions.

Switching tabs or projects must not interrupt, restart or terminate their processes. The implementation may keep terminal widgets attached or detach and reattach as appropriate, but session continuity and interactive state are mandatory. Live terminal interaction uses the real VTE PTY. History can use VTE's bounded scrollback and the dedicated tmux server's bounded pane history through copy mode, as specified in [spec 009](../../specs/009-tmux-history/spec.md). ATerm must not replace the live terminal with periodic `capture-pane` snapshots or accumulate an unbounded output copy in application memory.

### 5.4 Closing a terminal tab

Closing an individual terminal tab is a destructive action and must require confirmation. The dialog must make clear that the corresponding terminal session and its running processes will be terminated.

- Cancel: leave the tab, session and processes unchanged.
- Confirm: terminate only that tab's corresponding tmux session and remove the tab and its persisted association.

If termination fails, report the failure rather than presenting the session as successfully closed. No other session, including another session in the same project, may be affected.

### 5.5 Closing or losing the ATerm GUI

Closing ATerm itself is not equivalent to closing its terminal tabs. On ordinary GUI shutdown, leave the tmux server and all live sessions running. The VTE attachment clients may be detached or terminated; the persistent tmux sessions must not be killed.

The same survival requirement applies when the GUI crashes or is forcibly killed. Terminal persistence must not rely on a graceful GTK shutdown handler or on saving the terminal state at exit.

When an agent is running in a terminal, its process and shell context must remain intact. If it is waiting for input, it remains waiting. If it produces output while ATerm is closed, tmux continues processing that output.

### 5.6 Restart and reconnection

On application startup:

1. Load saved groups, projects and terminal associations.
2. Discover live sessions on the dedicated tmux server.
3. Match them to persisted terminal identities and their projects.
4. Recreate the corresponding terminal tabs and attach VTE clients when needed.

Reconnecting must attach to the existing session; it must not launch a replacement shell or agent. The current terminal screen and interactive process must be accessible again. Exact restoration of the entire former VTE scrollback is not required; tmux retains its own screen and history according to its configuration.

If the tmux server does not exist, there are no surviving tmux sessions. If an individual session has already ended, it must not be presented as running. Display a clear ended/unavailable state or otherwise remove the stale association in a way that does not suggest that a session was recovered. Never automatically launch a replacement agent or shell under the guise of reconnection.

A normal shell exit may end its tmux session. Losing the tmux server or rebooting the operating system is an accepted limit of persistence. No process checkpointing, agent-context reconstruction or restart orchestration is required.

## 6. Clipboard and input handling

Clipboard behaviour is a mandatory acceptance requirement, not an optional usability enhancement. The embedded terminal must work with the actual Ubuntu system clipboard, not merely with an application-local buffer or X11 primary selection.

**Owner correction, 14 December 2026 (BL-D34):** Ordinary left-drag selection
and right-click Copy/Paste belong to ATerm even when a child requests mouse
reporting or leaves that mode enabled after an abnormal exit. They must not
require holding Shift or entering a shell reset command. Keep selection/copy
native to VTE, explicit regular-clipboard writes, conditional Ctrl+C and the
existing wheel/history route. Selecting text alone must not overwrite the
regular clipboard; Linux PRIMARY remains a distinct toolkit/desktop mechanism.
Apply the same policy after reconnect without restarting the pane process.

| Input | Required terminal behaviour |
| --- | --- |
| Mouse drag | Select terminal text using the terminal widget |
| Ctrl+C with terminal text selected | Copy that selection to the system clipboard; do not interrupt the foreground process |
| Ctrl+C without terminal text selected | Forward the ordinary terminal Ctrl+C input to the foreground program |
| Ctrl+V | Paste text from the system clipboard into the active terminal |
| Right-click | Open a context menu providing Copy and Paste |

The conditional Ctrl+C rule applies to the VTE text selection. Without a selection, preserve normal terminal semantics: forward the control input, rather than killing a process through a separate management command. A program may handle Ctrl+C itself.

For Ctrl+V, consume the GUI shortcut when performing the paste so the raw control character is not also sent to the terminal. Use VTE's native clipboard/paste functionality (such as `paste_clipboard`) so bracketed paste and terminal input behaviour are handled by the established emulator. Do not implement paste by synthesising individual keypresses or by issuing shell commands. Do not append an Enter or newline that is not present in the copied text.

Use VTE's native selection/copy functionality for Copy. Ensure keyboard and context-menu actions invoke the same clipboard behaviour. The right-click menu must be usable inside the actual terminal widget, not just on the tab header or in other parts of the application.

Clipboard text must support Unicode and multiline content. Copying and pasting must work both between ATerm components and between ATerm and external desktop applications. Additional Linux terminal shortcuts may remain available if provided by the toolkit, but they cannot replace the required Ctrl+C/Ctrl+V workflow.

Ordinary GTK input fields and the text viewer must also support their usual desktop clipboard behaviour. The special terminal shortcut handling must be scoped to the active terminal so that it does not interfere with other widgets.

Validate this on the actual Ubuntu desktop session using real keyboard and mouse interaction. A successful paste into a project-name field alone is not evidence that terminal paste works. Where both X11 and Wayland are available for testing, report which environment was tested; do not claim verification of an untested environment.

## 7. File explorer and text viewer

### 7.1 Directory browsing

The file explorer displays the directory tree of the selected project. Show files and directories, allow directory expansion/collapse, and open text files from the tree.

Load directory contents on demand. Do not recursively scan a project when adding or selecting it. Do not build an index of files, symbols, source code, Git history or dependencies. Large unrelated subdirectories must not be processed merely because the project exists.

Directory listings must be read again when the user navigates or re-expands a directory, so files created by an agent can be discovered without restarting ATerm. Continuous background monitoring of the whole project tree is not part of the MVP. The only automatic file monitoring specifically required is for open text files.

Handle inaccessible directories, deleted files and filesystem errors without crashing the GUI or interrupting terminal sessions. Directory traversal must not recurse indefinitely through symbolic links.

### 7.2 Text viewing

Opening a text file creates or selects a read-only viewer tab in that project's workspace. The viewer displays the actual contents of the file and allows ordinary navigation, scrolling, mouse selection and copying to the system clipboard.

Support common source code, configuration, documentation and other ordinary text files. Display Unicode text correctly. Plain text viewing is sufficient; syntax highlighting, Markdown rendering, image rendering, editing, saving, formatting and code intelligence are not required. Use the existing GTK text-viewing component rather than building an editor.

The viewer must not write to project files. If a file cannot be read or is not supported as text, present a clear error or unsupported-file indication. Do not render arbitrary binary files as if they were text. Use an ordinary UTF-8 text-reading strategy for the MVP, with graceful handling of unsupported encodings and unreadable files.

The user can open more than one text file and switch among file and terminal tabs. Closing a text viewer must not affect terminal sessions. Persistence of open file tabs across application restarts is not required by this MVP.

### 7.3 Automatic updates of opened files

Use GIO file-monitoring facilities for files currently open in a viewer. Start monitoring when a file is opened and stop when its viewer is closed. Monitoring is not conditional on the file currently being the visible tab; it applies to open viewers in the running application.

When an opened file changes on disk, reload its current contents automatically. The user must not need to close and reopen the file to see an agent's latest saved changes.

Handle normal save operations, including programs that write a temporary file and replace the original path atomically. Use path-based re-reading and re-establish the relevant monitor if replacement invalidates it. Coalesce redundant change notifications as needed. If monitoring requires observing a parent directory to handle replacement, filter events to the relevant open file only; do not turn this into general directory or recursive project monitoring.

Keep the viewer read-only and preserve its scroll position where practical. Avoid replacing displayed text unnecessarily when its contents have not changed. A deletion or temporary access failure must be indicated without crashing the application or affecting terminal processes.

## 8. Local configuration and consistency

Persist configuration centrally outside project directories. A JSON file in the user's application configuration directory is sufficient; for Ubuntu, the standard XDG configuration location (for example, `~/.config/aterm/config.json`) is an appropriate implementation choice. No database is required.

The configuration must contain enough information to reconstruct the project/group hierarchy, display order, project identities, project paths, terminal identities, terminal names and terminal-to-project associations after a restart. It must not attempt to persist agent prompts, model credentials, subscriptions, terminal process memory or copies of project source files.

Illustrative minimal structure:

```json
{
  "groups": [
    {
      "id": "group-1",
      "name": "Company A",
      "projects": [
        {
          "id": "project-1",
          "name": "Example Project",
          "path": "/home/user/projects/example",
          "terminals": [
            {
              "id": "terminal-1",
              "name": "Terminal 1",
              "session_name": "aterm_terminal-1"
            }
          ]
        }
      ]
    }
  ]
}
```

This is an illustrative implementation schema, not a user-facing configuration format that must remain fixed forever. Use generated unique identities in actual data. Ordered arrays can represent display order. Names may change without changing identities.

Write configuration when the relevant changes occur rather than relying on application exit. Use a straightforward atomic file replacement strategy to avoid leaving partially written JSON after a crash. In particular, persist a terminal's identity and project association before creating its persistent tmux session, so an abrupt GUI termination cannot leave a successfully created session with no recoverable association. Handle creation failures without pretending a live session exists. Do not start a persistent session if its association cannot be stored.

A missing configuration file on first launch means an empty project list. An unreadable or invalid configuration must not be silently overwritten with an empty one. Report the problem and preserve the original data. A missing tmux server must not erase groups or projects.

## 9. Reliability, performance and deployment

- All operation is local. No account, network service, external API or custom persistent service is required by ATerm itself.
- Keep GUI operations responsive. Avoid long-running filesystem reads, terminal waits or unbounded subprocess operations on the GTK main thread. Use straightforward asynchronous or worker execution where necessary; do not introduce a distributed architecture.
- Do not scan or index project directories in the background. Do not accumulate unbounded terminal logs or copies of file contents. Release viewer resources and file monitors when their tabs are closed.
- A failure affecting one file, directory or terminal session must not unnecessarily stop unrelated sessions or terminate the application.
- Report actionable errors when dependencies are missing, directories cannot be accessed, sessions cannot be created or attached, configuration cannot be stored, or files cannot be opened.
- Running ATerm as root must not be necessary. Use the current user's filesystem permissions and the dedicated user-level tmux server.
- Use standard Ubuntu dependencies and provide clear installation and launch instructions. A complex installer or cross-platform packaging pipeline is not required for the MVP.

The user must be able to run several active terminals across several projects without the unnecessary RAM and CPU overhead of IDE indexing. No numeric memory budget or performance benchmark was agreed; do not invent one as an acceptance threshold. Report measured resource consumption during practical testing if available.

## 10. Acceptance tests

All mandatory behaviour must be tested on Ubuntu. A feature is not verified simply because a library is documented to support it. Use the real integrated application for terminal, clipboard and GUI lifecycle tests.

### A. Groups and projects

| ID | Test | Expected result |
| --- | --- | --- |
| A1 | Create two groups and add at least two existing directories to each | The hierarchy is correct; no files or configuration are created inside the project directories |
| A2 | Move a project between groups, rename a project and change display order | Paths and terminal identities are unchanged; the navigator reflects the changes |
| A3 | Close and reopen ATerm | Group membership, project names, paths and order are restored |
| A4 | Remove a project with no live terminals | Only its ATerm list entry is removed; its directory and files remain intact |
| A5 | Select a project whose path is unavailable | The error is visible; other projects and existing sessions continue to work |

### B. Terminal functionality and isolation

| ID | Test | Expected result |
| --- | --- | --- |
| B1 | Open three terminals in each of three distinct projects | Nine independent sessions exist on the `aterm` tmux server |
| B2 | Run `pwd` in a newly created terminal in each project | The initial working directory is that project's root |
| B3 | Run separate commands and change directory in one terminal | Other terminals remain independent |
| B4 | Launch two Claude Code instances and one Codex instance in one project, if installed and authenticated | All three are independently interactive in the same project directory |
| B5 | Run an interactive TUI and resize the terminal pane | Input, screen redraw and dimensions behave normally |
| B6 | Switch repeatedly among tabs and projects while commands produce output | No process is stopped or restarted; returning to each terminal gives access to its continuing session |
| B7 | Maintain a separate ordinary tmux session on the default server while using ATerm | ATerm operations neither manage nor terminate that unrelated session |

B4 requires the existing agent installations and subscriptions. If they are unavailable, verify equivalent terminal behaviour with local interactive CLI/TUI programs and explicitly report that the real-agent test remains outstanding. Do not claim real-agent compatibility has been empirically verified without running the test.

### C. Persistence and destructive actions

| ID | Test | Expected result |
| --- | --- | --- |
| C1 | Run long-lived commands in three terminals, close the entire ATerm window, wait, and reopen it | The same tmux sessions and foreground processes survive and reconnect; output has continued |
| C2 | Repeat C1 but forcibly kill only the ATerm GUI process instead of closing it normally | The dedicated tmux server and sessions remain live; restart restores their associations and attachment |
| C3 | Leave a CLI program waiting for input, restart ATerm, and continue interacting | It receives input in the existing process; no replacement is launched |
| C4 | Request the closure of one terminal tab and cancel the confirmation | The session and all processes remain untouched |
| C5 | Request closure again and confirm | Only that terminal's corresponding session ends; other terminals continue |
| C6 | End an individual shell/session externally and then reopen ATerm | The application does not incorrectly present the missing session as recovered |
| C7 | In an isolated test environment, terminate the dedicated tmux server, then reopen ATerm | Project metadata is intact; lost terminal processes are not falsely reported as restored or silently recreated |

For C1–C3, compare session names and foreground process identities where practical. A new shell that happens to open the same directory is not a successful reconnection.

### D. Clipboard and keyboard

| ID | Test | Expected result |
| --- | --- | --- |
| D1 | Copy a command from an external application and press Ctrl+V inside an ATerm terminal | The command appears as terminal input without an added newline |
| D2 | Select terminal output with the mouse, press Ctrl+C, and paste into an external application | The selected text is copied correctly; the foreground process is not interrupted |
| D3 | Run a command that responds to Ctrl+C; clear terminal selection and press Ctrl+C | Normal terminal interrupt behaviour is preserved |
| D4 | Right-click inside the actual terminal and use Copy and Paste | A usable menu appears; both actions interact with the system clipboard |
| D5 | Paste multiline text and Unicode into a terminal program that safely accepts arbitrary text | Content is delivered correctly, with normal terminal paste semantics and no extra newline |
| D6 | Copy text from a read-only file viewer and paste it into a terminal; repeat between two terminal tabs | Clipboard transfer works between components and tabs |
| D7 | Use Ctrl+C/Ctrl+V in ordinary GTK text fields | Terminal-specific shortcut handling does not break the other controls |

Do not use an unsafe multiline shell command as a clipboard test. A safe text-input program or test shell is sufficient to verify input. Terminal paste must pass D1 and D4 on Ubuntu before the MVP is accepted.

### E. File browsing and updates

| ID | Test | Expected result |
| --- | --- | --- |
| E1 | Expand project directories, open multiple source or text files, switch tabs | Correct content is visible; the viewer is read-only |
| E2 | Create a new file from a terminal and navigate/re-expand its containing directory | The new file is discoverable without application restart or indexing |
| E3 | Modify an open file from a terminal | Its viewer updates automatically without manual reopening |
| E4 | Save a new file to a temporary path and atomically replace an opened file | The open viewer updates to the replacement content and subsequent changes remain observable |
| E5 | Close a file viewer, then change that file | No unnecessary open-file monitor or viewer remains active |
| E6 | Attempt to open an inaccessible, deleted or binary file | The GUI handles the failure without affecting terminals |
| E7 | Add a project with a large nested tree, without expanding its directories | No recursive project scan, code index or project-wide file watcher is started |

### F. Configuration and practical usability

| ID | Test | Expected result |
| --- | --- | --- |
| F1 | Create a session and forcibly kill ATerm shortly after creation | Any successfully created live session remains associated with its project on restart |
| F2 | Reopen with a malformed configuration in an isolated test | The failure is visible; the original configuration is not silently overwritten |
| F3 | Work with several active projects and terminals, while browsing files | The interface remains usable; no IDE-style indexing or blocking background work is present |
| F4 | Start with a missing required dependency in an isolated test | ATerm reports the missing dependency rather than failing silently |

## 11. Implementation and delivery instructions

The specification describes the required product, not a prescribed repository layout. Keep the source tree and module structure small. Organise code by clear responsibilities, not by speculative abstractions.

A practical implementation sequence is to establish a functioning GTK/VTE/tmux terminal workspace first, verify real clipboard interactions and process survival, add project grouping and persistent associations, then implement the file tree and read-only monitored viewers. Integrate and run the full acceptance suite. This is an engineering sequence, not a change in product priorities or a requirement to deliver separate versions.

Deliver working application source code, concise English installation/launch instructions for Ubuntu, and a verification report identifying the environment, tests performed, results, and any tests not performed. The report must distinguish verified behaviour from assumptions. All project documentation and specifications must be written in English.

Do not expand the MVP with additional user-facing features without explicit approval. The illustrative data schema, exact command arguments, error-handling safeguards and code organisation in this document resolve ordinary implementation mechanics; they do not authorise a broader product scope. Where a genuine new product decision is necessary, present the decision and its rationale for approval before implementing it.

**Definition of done:** the integrated application satisfies the required functionality and acceptance tests on Ubuntu, with any unverified external-agent cases clearly reported. In particular, independent project-scoped terminals must reconnect to their original live processes after GUI termination, ordinary Ctrl+C/Ctrl+V and right-click clipboard interactions must work inside the actual terminal, and project files must be viewable without indexing.
