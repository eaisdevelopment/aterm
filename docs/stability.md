# ATerm compatibility contract

This contract applies through ATerm 1.5.1. The owner approved the original
schema 4 compatibility contract on 4 December 2026. The release
gate records the exact revision, historical release pins, and acceptance evidence.

## Configuration and saved layouts

ATerm reads UTF-8 JSON from `$XDG_CONFIG_HOME/aterm/config.json`. An unset or relative
`XDG_CONFIG_HOME` uses `~/.config`. The config records the displayed hierarchy in order and the
terminal associations that survive a GUI restart.

| Record | Required fields | Additional fields |
| --- | --- | --- |
| Root | `groups` | `version`, `outside_layout`, `project_order` |
| Group | `id`, `name`, `projects` | |
| Project | `id`, `name`, absolute `path`, `terminals` | |
| Terminal | `id`, `name`, `session_name` | Boolean `monitor_activity`, `slave_driver`, `marked`, each defaulting to false |
| Terminal outside the loaded layout | Terminal fields plus `project_id` and `project_name` | Same terminal preferences |

IDs for groups, projects, and terminals use 1 to 64 ASCII letters, digits, underscores or
hyphens and are unique within their respective types. The stored session name is `aterm_`
followed by the exact terminal ID. Each terminal ID and session name has one owner across the
visible and outside-layout lists. Session discovery also recognises names with up to 94 characters
after `aterm_`. Recovery lists a matching live session without ownership, and offers **Adopt**
only when the suffix is a valid terminal ID. ATerm retains up to 256 outside-layout records.
It keeps liveness, terminal output, time counters, and the Files pane navigation state in memory.

A named layout is a separate UTF-8 JSON file under `aterm/sets/` named
`set_<16 lowercase hexadecimal digits>.json`. Its root fields are `name`, `groups`
and optional `project_order` (alphabetical when omitted).
It snapshots the visible hierarchy, terminal identities, order, and the two activity preferences.
Manual marks and outside-layout ownership belong to the active configuration. To restore or adopt
a live terminal, use [Recover Terminals](user-guide.md#recover-a-terminal). A separately derived
`window.json` stores window geometry. [Ownership specification](../specs/010-terminal-ownership/spec.md)

ATerm 1.1 stores the open file paths and mixed tab order separately in
`workspace.json` under the same profile. A normal quit saves those values after
the usual decisions about unsaved edits. Explicitly loading a named layout uses
its saved terminal order. Copy the profile directory to include workspace state
in backups. [Workspace continuity specification](../specs/016-workspace-continuity/spec.md)

A reader uses the known fields of a valid file with extra fields. Before replacing an existing
configuration or named layout, ATerm validates the old document strictly. Invalid contents and
unrecognised fields cause a write refusal and preserve the previous bytes. A configuration whose
schema version is greater than the reader's is rejected on load. Config and layout saves replace
the named directory entry atomically. The file viewer follows a symbolic link target when the
operator explicitly opens the link or chooses it in Save As.

## Upgrade and rollback

| Source | Configuration schema | One-time backup on migration from that schema |
| --- | --- | --- |
| 0.1.0 | 1, represented by the absence of a version key | `config.json.pre-v2` |
| 0.2.0, 0.2.1, 0.2.2 | 2 | `config.json.pre-v3` |
| 0.3.0 | 3, adds activity preferences | `config.json.pre-v4` |
| 0.4.0, 1.0, 1.1, 1.2, 1.3 and 1.4 | 4, adds outside-layout ownership | `config.json.pre-v5` when upgrading to 1.5 |
| 1.5.0 and 1.5.1 | 5, adds project-order mode | Same-schema reopen |

On read, older documents migrate in memory in order from 1 through 5. Before the first write
from an older schema, ATerm creates a copy of the original bytes. The suffix identifies the
first migration from the original schema, even if a release crosses several schema versions.
For example, going directly from 0.2.2 to a schema 4 release makes `config.json.pre-v3`.
`config.json.bak` contains the previous successful configuration when a rolling backup could
be written.

For an upgrade, quit with sessions running, keep a copy of the profile directory, and start the
chosen release on the same tmux socket. A surviving pane reattaches to the same process.
The optional 1.3 application telemetry service uses separate runtime/install
metadata and adds no configuration schema field. Its absence or failure does
not prevent ordinary ATerm use. See the [1.3 upgrade and rollback notes](releases/v1.3.0.md).
For a downgrade, keep a copy of the current profile. Releases through 1.4.0
cannot read schema 5. Restore the original schema-4 `config.json.pre-v5` as
`config.json`, or restore a compatible profile, before launching them. The
backup predates any new 1.5 terminal associations; keep the newer profile to
recover those associations later. ATerm 1.0 and 0.4.0 can reopen schema 4 and
ignore the 1.1 workspace file. A 1.5.1 to 1.5.0 return needs no schema migration.
For a release that uses an earlier schema, restore a compatible configuration
before launching it, and recover saved layouts from the same profile copy when needed. Terminals
created since that copy may remain live on the same socket. Their ownership records remain in the
newer profile copy. Use the [rollback procedure](troubleshooting.md#return-to-an-earlier-release).

Release CI exercises the historical writers and GUI loaders under X11 and native Wayland, checks
original migration bytes, reopens the written layout and verifies the same pane across restart
and rollback. The release gate pins those runs to the exact candidate. The delivery ledger tracks
the prior runs and release decisions. [Delivery ledger](https://github.com/eaisdevelopment/aterm/pull/94)

## tmux scope and input

ATerm uses a dedicated server named `aterm`. The socket directory follows the launch environment,
including `TMUX_TMPDIR` when set. A restart or rollback must use the same socket to find the same
sessions. ATerm starts its dedicated server with an empty tmux configuration and owns these
settings on that server.

| Setting | Value | Effect |
| --- | --- | --- |
| `destroy-unattached` | `off` | Keep a session after detaching its last client |
| `exit-unattached` | `off` | Keep the server when clients detach |
| `remain-on-exit` | `off` | Report a session as ended when its last pane exits |
| `escape-time` | `10` | Bound the delay for Escape sequences |
| `status` | `off` | Use the ATerm tab bar |
| `history-limit` | `10000` | Bound the history of new tmux panes |

The dedicated server uses tmux's default mouse-off policy. A child application can request its
own mouse reporting. Session commands target exact names as `=name`. Pane commands use the exact
session with a trailing colon, `=name:`. Explicit close actions are scoped to the confirmed
sessions. Quitting and detaching leave tmux processes running.

| Input | Behavior with terminal focus |
| --- | --- |
| `Ctrl+C` with a selection | Copy to the system clipboard |
| `Ctrl+C` with no selection | Pass Ctrl+C through to the foreground program |
| `Ctrl+V` | Use VTE's system-clipboard paste, with the existing text and line breaks |
| `F10` | Deliver the event to the terminal before the window menu |
| `Shift+Page Up`, `Shift+Page Down` | Browse tmux history, with forward navigation returning to live output |
| `Ctrl+B` | Send the tmux prefix sequence to the dedicated server |
| `Ctrl+P` | Pass the key through to the terminal |
| `Ctrl+Shift+P` | Open **Go to Terminal…** with focus in the filter and no input sent to the terminal |
| Wheel | Browse tmux history, or deliver scroll input to a live child that requested mouse reporting |
| Plain application chords including `Alt+letter`, `Alt+digit`, and `Escape` | Keep VTE and tmux handling |

With the switcher open, typing filters the current layout's terminal tabs by group, project or
terminal name. **Enter** or a click activates the chosen tab. **Escape** restores the previously
focused widget if it is still available. Activation and cancellation send no terminal input.

`Ctrl+Shift+E` and `Ctrl+Shift+U` stay available to the input method. With the focus outside a
terminal, GTK and the focused widget handle clipboard and menu keys.
[Terminal input contract](../specs/001-aterm-mvp/contracts/terminal-interaction.md),
[Switcher and keyboard policy](../specs/008-terminal-switcher/spec.md),
[History behavior](../specs/009-tmux-history/spec.md).
