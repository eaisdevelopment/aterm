# Contract: tmux operations

**Applies to**: every metadata or lifecycle call ATerm makes to tmux.
**Source**: specification §2, §5.1–§5.6, §10 B1/B7/C1–C7; Constitution II; FR-003, FR-004,
FR-005, FR-006, FR-008, FR-014.
**Evidence**: `research.md` §2; probes in `/tmp/aterm-research-tmux/` and
`/tmp/aterm-research-vte-tmux/`.

## Server identity

| Rule | Requirement |
|---|---|
| Server | Always `tmux -L aterm`. Never the default server, never bare `tmux`. Never pass both `-L` and `-S` (`-S` silently wins). |
| Socket | `$TMUX_TMPDIR/tmux-<uid>/aterm` if `TMUX_TMPDIR` names an existing directory, otherwise `/tmp/tmux-<uid>/aterm`. Use the same environment for every invocation so the path is stable. |
| Config isolation | Pass `-f /dev/null` on the invocation that may start the server. The `-L` server otherwise loads the user's `~/.tmux.conf`; a `destroy-unattached on` there destroyed the first detached session **during `new-session`**, before any corrective `set-option` could run. Later clients do not re-read the config, but passing the flag consistently is harmless. |
| Survival options | Never enable `destroy-unattached`. If an `aterm` server already exists, verify/force `destroy-unattached off` and `remain-on-exit off`; a server ATerm starts with `-f /dev/null` already has the defaults. If `remain-on-exit` is ever on, treat a listed session with `pane_dead=1` as ended. |
| Shutdown | Never `kill-server` as an ATerm operation. No GUI shutdown, crash, or signal handler may kill the server or any session. |
| Invocation | Argument arrays only (`Gio.Subprocess` or `subprocess` off the GTK main thread). Never `shell=True`, never string interpolation of names or paths. |
| Binary | Resolve `shutil.which("tmux")` once and pass the absolute path. On this machine `/usr/bin/tmux` is absent and `~/.local/bin/tmux` is a wrapper that sets `LD_LIBRARY_PATH`; do not invoke `tmux.real`. Verify with `tmux -V` under a timeout. If a `.desktop` launch has a minimal `PATH`, fall back to `~/.local/bin`, `/usr/local/bin`, `/usr/bin`, `/snap/bin` before reporting F4. |
| Timeouts | Every metadata call is bounded. The attach call is long-lived and has no completion timeout. |
| Threading | Metadata calls run off the GTK main thread; results are marshalled with `GLib.idle_add`. |

## Operations

All examples assume `S = session_name` and `D = absolute project directory`.

### 1. Create a session (after the association is persisted)

```sh
tmux -L aterm -f /dev/null new-session -d -s S -c D
```

- **Precondition**: the terminal identity + project association were atomically persisted and
  the write confirmed (FR-006); `D` is an accessible directory (FR-015). Do not delegate this
  check to tmux: `new-session -c /nonexistent` returns 0 and silently runs the shell in `$HOME`.
- **Postcondition**: verify with `has-session -t =S`. `new-session` can return 0 even when it
  failed (invalid `-c`, missing socket parent), so the exit code alone is not enough.
- One window, one pane, running the user's login shell in `D`; pass no command, no
  `default-shell` override, no `-e PATH`.
- **On failure**: report it; do not present a live terminal and do not launch a replacement. The
  persisted association is reconciled on next startup (§5.6).

### 2. Probe existence

```sh
tmux -L aterm has-session -t =S
```

- Exit `0`: live session with the exact name. Exit `1`: absent. Other errors (missing binary,
  permission, wedged socket): report, do not read as "absent".
- `=` is mandatory: without it, a unique prefix can match a different, longer session name
  (observed).

### 3. Discover live sessions

```sh
tmux -L aterm list-sessions -F '#{session_name}'
```

- One newline-terminated name per session; rc 0.
- rc 1 means no server, whether the socket file is absent (`error connecting ... (No such file
  or directory)`) or stale (`no server running on ...`). This is the normal first-launch case
  and must not erase groups or projects (FR-007).
- A persisted name missing from the live set is ended/unavailable; never present it as recovered
  and never recreate it.
- The socket file is **not** authoritative: it survives normal server exit, `kill-server`, and
  SIGKILL. Use command exit status and the session listing.
- If `remain-on-exit` could be on, check `pane_dead` for each listed session before calling it
  live.

### 4. Attach (interactive, inside the VTE PTY)

```sh
tmux -L aterm attach-session -t =S
```

- Spawned via `Vte.Terminal.spawn_async` with the absolute tmux path and `envv=None`; VTE injects
  a capable `TERM` (xterm-256color). `TERM` unset/dumb makes attach fail.
- It is an attachment client, not a metadata call. Never spawn a shell wrapper such as
  `sh -c`; never synthesize a replacement shell.
- Attach only when discovery found the session; otherwise show ended/unavailable.
- `child-exited` delivers the raw wait status. Decode with `os.waitstatus_to_exitcode`. The
  status is ambiguous: external detach and external kill-session both produce 0, and a non-zero
  client exit can follow a live session. Run `discover_sessions`
  (`list-sessions -F '#{session_name}\t#{pane_dead}'`) afterward:
  - live and not `pane_dead` → detached: show the truthful detached state and an explicit
    Reattach action; reattach spawns a new client for the same session (no new session/shell).
  - absent or `pane_dead=1` → ended: move the tab to the ended page; never launch a replacement.
  - query error/timeout → unknown: show retry, never a false ended claim.
- Destroying the VTE widget SIGKILLs the client; the session survives. Do not interpret that as
  the session ending.

### 5. Close one terminal tab (confirmed only)

```sh
tmux -L aterm kill-session -t =S
```

- Only after explicit confirmation that names the session and its running processes (FR-008).
- Affects exactly `S`; no other session, including one in the same project, may be touched.
- On success: remove the tab and its persisted association.
- On failure: report it; retain the tab and association; never claim success.
- `=` is mandatory.

### Pane-target commands (if ever used)

`send-keys`, `capture-pane`, and `show-options -t` reject a bare `=NAME`; use `=NAME:0`. ATerm
must not use `capture-pane` as a terminal substitute.

## Failure taxonomy

| Observation | Meaning | Required handling |
|---|---|---|
| `tmux` not found / `tmux -V` fails | Missing or broken dependency | Startup error with install/PATH instruction (F4) |
| `error connecting ... (No such file or directory)`, rc 1 | No socket / no server | Empty live set; keep all metadata |
| `no server running on ...`, rc 1 | Stale socket / no server | Same; never trust the socket file |
| `can't find session: S` | Session ended externally | Ended/unavailable; remove stale association or label it ended (§5.6) |
| `duplicate session: S` | Identity collision / race | Do not attach blindly; report and reconcile |
| `new-session` rc 0 but `has-session` rc 1 | Silent creation failure | Report; no live terminal recorded |
| `no sessions` from attach | Server absent | Unavailable; never launch a replacement |
| `open terminal failed: not a terminal` / `terminal does not support clear` | Bad attach client/TERM | Report; fix TERM |
| Timeout | Hung server/client | Report; do not kill the server as a remedy |

## Session names

- Generate only `[A-Za-z0-9_-]`, in the form `aterm_<terminal-id>`.
- tmux silently rewrites `:` and `.` to `_`, which can collide two identities; `=` is stored
  literally; empty names are rejected; names are case-sensitive.
- Never derive a session name from a project name or filesystem path.

## Invariants (acceptance-relevant)

1. `tmux -L aterm` is the only server ATerm ever addresses (B7).
2. Destructive targeting always uses `=` exact match (C5, C6).
3. No code path runs `kill-server` (C7).
4. No code path enables `destroy-unattached`; `-f /dev/null` prevents config-driven destruction
   (C1, C2).
5. GUI shutdown/crash/kill performs no tmux kill of any kind (C1, C2).
6. Nine terminals produce nine independent sessions on `aterm` (B1).
7. The initial working directory of each session is its project root, verified before creation
   and after (B2).
8. An unrelated session on the default server is never managed or terminated (B7).
