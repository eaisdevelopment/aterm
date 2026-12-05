# TEL-01 Supervisor telemetry contract

Scope: status collection for Supervisor and its reference consumer. The interface runs on Ubuntu and has a lifecycle independent of the GTK process. Provider account operations use their separate authenticated boundary.

## Transport and requests

The service binds an AF_UNIX stream socket under the operator's private runtime directory. The directory is owned by the service user with mode 0700. The socket mode is 0600. Check the connecting UID using Linux SO_PEERCRED and reject mismatches before reading the request. The socket grants the operator read access to this projection only.

Protocol v1 uses UTF-8 JSON, one newline-terminated request and response, then close. A request contains integer `version: 1` and `operation: "snapshot"` or `operation: "events"`. The events request accepts an optional cursor and limit of 1–64. Reject malformed frames, unsupported versions, fields or operations. Default maximum input is 2 KiB, output 64 KiB, and one client deadline is 1 second. Return a bounded error code or a bounded result. No operations write state, dispatch prompts, control processes or inject terminal input.

## Snapshot and events

- The snapshot identifies the protocol and service instance, service version and readiness, latest observed app version/health, UTC capture time and age, and session/pane observations. Report a missing source as unavailable and an older observation as stale. A snapshot may be partial.
- Resource readings use RSS bytes and CPU percentage as a delta over measured monotonic time, with 100% representing one CPU. Include interval, source and UTC capture time. An initial sample without a CPU delta reports unavailable. PID and host process start ticks identify the measured process. Unknown attribution is explicit and never becomes a zero reading.
- Terminal association uses stable terminal and session IDs plus pane ID when verified. Counts and bounded event records describe observed lifecycle transitions. Cursor ordering and loss detection use a service instance ID and monotonic sequence. Mark gaps after a cursor expires or the service restarts. Consumers recover with a new snapshot.
- Limit every sample and event page. Start with a five-second sampling period, stale after 15 seconds, a 256-event bounded in-memory buffer and no persistent telemetry history. Measure the default collector on an idle fixture and under the 48-session regression workload. Initial targets are under 1% of one CPU on average when idle and at most 64 MiB of telemetry-specific RSS on the supplied fixture. Report measured overhead and limits before release.
- The projection excludes terminal contents, entered commands, filesystem paths, clipboard, credentials, and raw provider payloads.

Supervisor or the reference consumer proves fresh reads, stale/unavailable display, recovery after restart, and a cursor gap reset. Installed tests bind the actual production interface in private runtime directories, verify unauthorized requests are rejected, and check matching pane identities and zero foreground PTY bytes on X11 and native Wayland.
