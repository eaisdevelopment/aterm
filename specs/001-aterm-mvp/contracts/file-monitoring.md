# Contract: open-file monitoring

**Applies to**: every file open in a read-only viewer, for every open viewer (not only the
visible tab).
**Source**: specification §7.3, §9, §10 E1–E7; Constitution IV; FR-010, FR-011, FR-012, FR-016.
**Evidence**: `research.md` §4; probes in `/tmp/aterm-research-gio-watch/`.

## Design: one filtered parent-directory monitor

For each open viewer, create exactly **one** monitor on the file's **parent directory**:

```python
monitor = Gio.File.new_for_path(parent_dir).monitor_directory(
    Gio.FileMonitorFlags.WATCH_MOVES, None)
```

- The parent-directory inode is stable across a temp-file-plus-rename save, so the monitor
  survives the replacement without recreation.
- On this GLib 2.80 backend `monitor_file()` happens to watch the parent directory internally
  (`strace`), but that is undocumented and emits `DELETED` for the temp path. Do not depend on
  it, and do not run a second file monitor.
- `WATCH_MOVES` collapses a same-directory replacement into one `RENAMED(tmp → target)` and a
  cross-directory replacement into `MOVED_IN(target)`.
- A directory monitor reports every child; **every event MUST be filtered to the exact open
  path**. Unfiltered delivery is directory-level watching, which §7.3 and Constitution IV
  forbid.

## Lifecycle

```text
open file  → validate it is a regular readable file → create/select viewer tab
           → create the parent-directory monitor → render read-only content
change     → exact-path filter → per-viewer debounce → async re-read by path
           → compare bytes → unchanged: no-op
                           → changed: update buffer, preserve scroll
close tab  → remove pending timeout, disconnect handler, cancel monitor and read, drop refs
```

Monitoring exists **only** for open viewers. Closing a viewer leaves no active monitor for that
file (E5).

## Event filtering

Accept an event only when:

- `file.get_path() == open_path`, **or**
- `other_file is not None and other_file.get_path() == open_path` (a `RENAMED`/`MOVED` whose
  destination is the open path).

Everything else (temp files, sibling files) is ignored.

### Path loss versus replacement

| Event | Meaning | Action |
|---|---|---|
| `DELETED` / `MOVED_OUT` with `file == open_path` | The open path disappeared | Mark viewer deleted/unavailable; keep content and tab |
| `RENAMED` with `file == open_path` and `other_file != open_path` | The open file was renamed away | Same: path loss; do **not** follow the rename |
| `RENAMED` / `MOVED_IN` with `other_file == open_path` | Atomic replacement of the open path | Reload from the path |
| `CREATED` / `CHANGED` / `CHANGES_DONE_HINT` on `open_path` | Normal save or recreation | Reload |
| `ATTRIBUTE_CHANGED` on `open_path` | e.g. permission fix | Retry a failed read |

A normal atomic save must never be mistaken for deletion. It arrives as a replacement
(`other_file == open_path`) or as `CREATED(open_path)`, not as path loss.

## Event handling

1. **Debounce per viewer**: on each relevant event, remove the pending `GLib.timeout` and add a
   new short timeout (tens of milliseconds; a concrete value is an implementation choice).
   Idle-only coalescing is insufficient: measured 4 reads for three appends vs 2 with a
   reset-per-event debounce. `GFileMonitor.rate-limit` (default 800 ms) did **not** merge writes
   10 ms apart and is not the coalescer.
2. **Re-read by path**, asynchronously:
   `Gio.File.new_for_path(open_path).load_contents_async(...)`. Never read a cached handle.
3. **Compare bytes** with the last displayed bytes. If equal, do nothing (an identical-byte
   replacement still changes the inode/etag).
4. If different: capture the `ScrolledWindow` vertical adjustment, replace the read-only buffer
   text, then restore the adjustment. Measured: naive `set_text` moved scroll 1234.0 → 10.0;
   restore returned 1234.0.
5. Keep the viewer read-only; never write to project files.

### Observed sequences (GLib 2.80, Wayland, inotify)

In-place append: `CHANGED(target)`, `CHANGES_DONE_HINT(target)`.

Atomic replacement with `WATCH_MOVES`:

```text
CREATED(tmp), CHANGED(tmp), CHANGES_DONE_HINT(tmp), RENAMED(tmp -> target)
```

With the exact-path filter the visible sequence is `CREATED(target)`,
`CHANGES_DONE_HINT(target)`; a replacement of the open path is matched via `other_file`.

## Lifecycle and cleanup

- Create the monitor and connect `changed` on the **GTK main thread**; events are delivered in
  that thread's default `GLib.MainContext` (verified under `Gtk.main()` on Wayland).
- Store the monitor, handler id, pending debounce source id, and a `Gio.Cancellable` for the
  in-flight read on the viewer.
- On close: remove the pending source, disconnect the handler, `monitor.cancel()`, cancel the
  read, and drop all references. A bound-method handler forms a viewer↔monitor cycle.
- `cancel()` is permanent; there is no `cancelled` signal and no restart. If the **parent
  directory** is replaced/deleted (the monitor reports `DELETED` for the directory path) or
  `is_cancelled()` is true, create a **new** monitor and reconnect.
- Cancel an in-flight read on close and check viewer liveness in the completion; never touch a
  destroyed widget.

## Error behaviour

Monitor creation does **not** validate the path (a nonexistent parent or a directory both return
an uncancelled monitor). Validate the target separately and map read errors:

| Condition | `Gio.File.load_contents` error | Required result |
|---|---|---|
| Missing file | `G_IO_ERROR_NOT_FOUND` (1) | Deleted indication; keep tab |
| Path is a directory | `G_IO_ERROR_IS_DIRECTORY` (3) | Unsupported indication |
| Permission denied | `G_IO_ERROR_PERMISSION_DENIED` (14) | Actionable error; retry on a later event |
| Invalid UTF-8 | `UnicodeDecodeError` on strict decode | Unsupported/binary indication |
| Symlink cycle while navigating | — | Traversal terminates; error shown |

Never render binary content as text, never close the tab on error, and never affect terminals.
`ATTRIBUTE_CHANGED` after a permission fix is the natural recovery trigger.

## Resource rules

- Large reads and decoding run off the GTK main thread; results are marshalled back.
- Only open viewers hold content and monitors; closing releases both (FR-016).
- No project indexing, recursive scan, or project-wide watcher is created (E7; §7.1).
- Do not share a directory monitor between viewers unless measured and justified; each viewer
  owns its monitor and cancellation.

## Verification boundary

E3–E5 were exercised as isolated GIO/GTK component probes on GLib 2.80/Wayland, not on the
integrated ATerm application. Constitution V still requires the integrated test with a real
terminal driving the writes.
