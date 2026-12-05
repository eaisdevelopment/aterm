# ATerm monitoring runtime (KT03)

Scope: the isolated **runtime packaging** only — install, start, stop, restart, and the
boundaries that make the service separable from the app and from the owner's environment.

Out of scope here, by the 1.3 split: the native GTK IPC boundary (KT04, acodex) and the
Supervisor telemetry contract/implementation (TEL-01/02).

Pinned base: `ab524f6` (the commit the coordinator named). Everything in this directory is new.

## What "isolated" means, concretely

| Boundary | Where | Why |
|---|---|---|
| Unit | `aterm-monitor.service` in the user manager, own `Slice=aterm-monitor.slice` | stopping `app.slice` does not take the collector with it |
| Storage | `~/.local/state/aterm-monitor/`, mode 0700 | never touches `~/.config/aterm` or a project directory |
| Credentials | `~/.config/aterm-monitor/credentials/`, mode 0700, separate unit env file | readable only by the service user, never by the GUI |
| Transport | `127.0.0.1` only, port from `ATERM_MONITOR_PORT` (default 8737), authenticated | no LAN listener, no reuse of the app's port |
| Workers | bounded pool, size from `ATERM_MONITOR_WORKERS` (default 2) | the 1.3 requirement is a bounded worker count under load |
| Owner state | read-only and opt-in; no default-profile reads | no `tmux -L aterm` writes, no `~/.config` writes |

## Bootstrap contract

`bootstrap.sh` defaults to **render-only**: it writes the tree under `--root` and prints the
commands it would run. It touches the user manager only with `--apply`, and refuses to run as
root or to install over a path that is not empty unless `--force` is given.

```sh
./bootstrap.sh --root /tmp/aterm-kt03              # render, print, change nothing
./bootstrap.sh --root ~/.local/lib/aterm-monitor --apply   # install and start
./bootstrap.sh --stop --apply                      # stop and disable
./bootstrap.sh --uninstall --root ... --apply      # remove files and unit
```

Verification is the point of KT03: `--verify` checks install/start/stop/restart against the
private root and reports PASS/FAIL per step rather than assuming them.
