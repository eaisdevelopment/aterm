# TEL-01 Supervisor telemetry contract

Scope: independent ATerm status collection for Supervisor and its reference consumer. The interface runs on Ubuntu and has a lifecycle independent of the GTK process. This candidate includes no provider account UI, account backend, balance collection, authentication credentials or browser companion.

## Transport and requests

The service binds an AF_UNIX stream socket under the operator's private runtime directory. The directory is owned by the service user with mode 0700. The socket mode is 0600. Check the connecting UID using Linux SO_PEERCRED and reject mismatches before reading the request. The socket grants the operator read access to this projection only.

Protocol v1 uses UTF-8 JSON, one newline-terminated request and response, then close. A request contains integer `version: 1` and `operation: "snapshot"` or `operation: "events"`. The events request accepts an optional cursor and limit of 1–64. Reject malformed frames, unsupported versions, fields or operations. Default maximum input is 2 KiB, output 64 KiB, and one client deadline is 1 second. Return a bounded error code or a bounded result. No operations write state, dispatch prompts, control processes or inject terminal input.

The socket is `$XDG_RUNTIME_DIR/aterm-telemetry/supervisor.sock`. A missing or
unsafe runtime directory leaves this service unavailable. A successful envelope
has `version: 1`, `ok: true` and an object named `result`. A protocol failure
has `version: 1`, `ok: false` and `error` set to one of `invalid_request`,
`unsupported_version`, `unsupported_operation` or `unavailable`. Unauthorized
peers get a closed connection before any request is read. A consumer treats a
missing socket, rejected peer, timeout, malformed reply or version mismatch as
unavailable.

## Snapshot and events

- The snapshot identifies the protocol and service instance, service version and readiness, latest observed app version/health, UTC capture time and age, and session/pane observations. Report a missing source as unavailable and an older observation as stale. A snapshot may be partial.
- Resource readings use RSS bytes and CPU percentage as a delta over measured monotonic time, with 100% representing one CPU. Include interval, source and UTC capture time. An initial sample without a CPU delta reports unavailable. PID and host process start ticks identify the measured process. Unknown attribution is explicit and never becomes a zero reading.
- Terminal association uses stable terminal and session IDs plus pane ID when verified. Counts and bounded event records describe observed lifecycle transitions. Cursor ordering and loss detection use a service instance ID and monotonic sequence. Mark gaps after a cursor expires or the service restarts. Consumers recover with a new snapshot.
- Limit every sample and event page. Start with a five-second sampling period, stale after 15 seconds, a 256-event bounded in-memory buffer and no persistent telemetry history. Measure the default collector on an idle fixture and under the 48-session regression workload. Initial targets are under 1% of one CPU on average when idle and at most 64 MiB of telemetry-specific RSS on the supplied fixture. Report measured overhead and limits before release.
- The projection excludes terminal contents, entered commands, filesystem paths, clipboard, credentials, and raw provider payloads.

### Snapshot result

| Field | Shape and meaning |
| --- | --- |
| `instance_id` | Opaque string for this service run. |
| `service` | Object with `version` and `status`, one of `starting`, `ready` or `degraded`. |
| `app` | Object with `version`, `pid`, `start_ticks` and `observation`. Version and process identity are nullable. |
| `tmux` | Object with `session_count`, `pane_count`, `observation`, `truncated` and `panes`. Counts are nullable when the source cannot be read. `panes` is a bounded array. |
| `resources` | Bounded array of measured processes and their attribution. |
| `cursor` | Object with `instance_id` and integer `sequence` marking the event stream position at the snapshot. |

An `observation` has `state` (`fresh`, `stale` or `unavailable`), `observed_at`
(UTC timestamp or null) and `age_ms` (non-negative integer or null). An empty,
fresh tmux observation has zero counts. A failed collection with a previous
sample may retain the old reading with its timestamp and stale state. A pane
record carries `terminal_id`, `session_id`, `pane_id`, `pid` and `start_ticks`.
Use null for any unverified association. A resource record carries `pid`,
`start_ticks`, `role` (`app`, `server`, `pane` or `unknown`), nullable
`terminal_id`, `source` (`procfs`), `observation`, `rss_bytes`, `cpu_percent`
and `interval_ms`. Omit the resource record if its process identity cannot be
verified. A known process with no measurement has null metric values. A CPU
value requires a delta for the same PID and start ticks with a positive interval.

### Events result

`events` accepts a cursor object of the same shape as the snapshot cursor.
The result contains `instance_id`, `gap`, `next_cursor`, `has_more` and an
`events` array. The first event in an instance has sequence 1. A consumer
with no cursor can read the retained events. A cursor for another instance,
older than the retained range, or ahead of the last produced event returns
`gap: true` and an empty page. The consumer takes a fresh snapshot before
resuming. Otherwise the next cursor tracks the last event returned, or the
input cursor for an empty page. The service reports `has_more` when retained
events remain beyond that cursor.

Each event has `sequence`, `observed_at`, `kind` and a `subject` object.
Kinds are `app_started`, `app_ended`, `session_observed`, `session_missing`,
`pane_observed` and `pane_missing`. A subject can carry app process identity
or the applicable pane fields above. Detection time is the observation time.
A partial or failed observation must never produce absence or end events.
Death details from an OS service may be collected later through separately
approved diagnostics. The absence event itself carries no inferred cause.

Supervisor or the reference consumer proves fresh reads, stale/unavailable display, recovery after restart, and a cursor gap reset. Installed tests bind the actual production interface in private runtime directories, verify unauthorized requests are rejected, and check matching pane identities and zero foreground PTY bytes on X11 and native Wayland.

## Shared implementation boundary

`aterm.telemetry_protocol` supplies protocol version 1, request validation,
bounded response envelopes, deadline-based frame reads and the Unix socket
client. The collector calls `serve_projection(connection, project)` once per
accepted connection inside its connection context manager. The function checks
the kernel peer UID before reading bytes, validates the read operation and
invokes `project(request)` against the collector's already captured state.
Source failures return the bounded `unavailable` response. Collection runs
outside this callback so a request does not start a sampling operation.

The consumer calls `read_projection(runtime_directory, request)`. The runtime
directory and its `aterm-telemetry` child must be canonical, owned by the
current UID and mode 0700. The endpoint must be an owned socket with mode 0600.
The client checks the service UID with `SO_PEERCRED` before sending a request.
It validates the response envelope. The consumer remains responsible for the
snapshot and event projection fields, freshness display and cursor recovery.

The framing limits include the final newline. Duplicate object keys,
nonfinite numbers, multiple frames, unsupported versions and extra request
fields are rejected. A cursor instance is a nonempty string of at most 128
characters. Its sequence is an integer from zero through `2**63 - 1`.
Each connection uses a one-second total I/O deadline.

## GUI identity and heartbeat input

The GUI publishes its own PID, procfs start ticks, package version and GUI
heartbeat through private local registration. It publishes immediately after
activation and every five seconds from the GTK loop. The GTK callback captures
UTC and monotonic time, then submits bounded file work. Cleanup runs before
the file executor closes. Source failures leave optional telemetry unavailable.
Registration never includes project paths, account data or terminal content.

The source is `$XDG_RUNTIME_DIR/aterm-telemetry/app.json`. An explicitly set
`ATERM_TELEMETRY_RUNTIME` overrides that parent for isolated application/service
instances. The service's `--runtime` takes precedence over both environment
settings. GUI and service must use the same private parent. Pytest always
assigns a separate telemetry parent without changing a Wayland compositor's
runtime directory. Standalone acceptance refuses the operator's default
telemetry runtime and prints a private launch recipe.

The registration's own version-1 schema contains exactly `version`,
`instance_id`, `pid`, `start_ticks`, `app_version`, `observed_at` and
`monotonic_ns`. It is bounded to 2048 bytes and held in an owned regular 0600
file under canonical owned 0700 directories. Duplicate or extra fields,
symlinks and unsafe storage are rejected. Cross-publisher locks are
nonblocking. Coalescing retains at most one pending heartbeat. Immutable
publisher claim time fences delayed old writers, and nonce/PID/start-ticks
matching prevents old cleanup from deleting a newer record.

Collection verifies the registered PID and start ticks before using its
version. Heartbeat age uses monotonic capture time, independent of wall-clock
steps or daylight saving. A stale GUI heartbeat can coexist with fresh OS
process metrics. A failed registration read retains stale evidence. Confirmed
registration withdrawal or observed process exit ends the prior app identity;
the event states no cause. Reused PID numbers cannot inherit the earlier
app attribution. The explicit `--app-pid` probe mode binds its first verified
start ticks and also rejects PID reuse.

The service's tmux metadata query uses `-N -L aterm` with a fixed identity-only
format containing stable session ID, pane ID, pane PID and server PID, a two-second deadline and a 16 KiB stdout bound. Only its owned query
client is reaped on timeout/overflow. Terminal commands and contents are never
requested. `--tmux-tmpdir` selects the metadata socket root independently of the
Supervisor runtime directory. Inherited `TMUX_TMPDIR` is validated too. A
canonical owned root or root-owned sticky shared root is admitted. An existing
per-user tmux directory must be owned and mode 0700. A failed source retains
stale evidence. More than 64 panes yields explicit truncation, null counts and
a degraded service; partial reads never change the complete lifecycle baseline.
A temporary procfs failure cannot erase a previously verified pane incarnation.
Server PID from the metadata answer is independently verified through procfs
before resource attribution; terminal-ID association remains null when unknown.

Sampling publishes one coherent captured snapshot, cursor and retained event
set. Protocol reads copy that captured state and update observation ages;
they perform no source IO and do not wait for a slow collection operation.
The endpoint lock and socket inode bind cleanup to this service instance.
Only an owned stale socket with connection refusal is replaceable. Timeout,
permission errors, live endpoints, unsafe child directories and changed inodes
never authorize endpoint removal.

The command-line reference reader uses the same client. From the ATerm
checkout, run `python3 -m aterm.telemetry_client snapshot` or
`python3 -m aterm.telemetry_client events --cursor INSTANCE SEQUENCE --limit 64`.
It reads the socket under `XDG_RUNTIME_DIR`, prints one JSON envelope and exits
with status 1 for an unavailable service or a rejected request. A reported
cursor gap requires a new snapshot before resuming events. The reference
reader runs without GTK. Installed consumer acceptance still requires real
collector output, lifecycle changes, freshness and service restart evidence.

Socket, service lock, stale-endpoint probing and cleanup use one pinned private
directory inode. Renaming or replacing the visible directory cannot redirect
those operations into the replacement. A live or unknown endpoint is preserved.
Failure to start the sampling thread still releases the endpoint and descriptors.
Registration reads accumulate bounded short reads through EOF. The standalone
service uses its own 64 MiB systemd slice and task limit. Installed acceptance
measures both collector procfs readings and service-cgroup CPU/memory so owned
metadata query children are included in the overhead result.
