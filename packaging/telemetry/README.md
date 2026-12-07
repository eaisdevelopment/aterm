# Supervisor telemetry service

`aterm-telemetry.service` runs the installed `bin/aterm-telemetry` launcher
with isolated system Python. It uses its own `aterm-telemetry.slice`, a 64 MiB
memory limit, 16-task limit and eight-second stop timeout. It is independent
of the GTK process and needs no backend, account service or provider component.
No provider identity, password, token, browser or profile is used by this service.
The slice retires automatically when no service requires it; the installer
never issues a slice-wide stop.

## Install and remove

Use a frozen ATerm source export with safe canonical paths and permissions.
The source may belong to the current user or root. Source files, directories
and their ancestors cannot be group/world writable; root-owned sticky `/tmp`
and `/var/tmp` are permitted ancestor anchors. Existing installation metadata
and unit files must belong to the current user. The installer refuses unsafe
paths and never changes their ownership or permissions to make them pass.
Export with `git -c tar.umask=0022 archive` so the archive does not inherit
Git's group-writable tar defaults.

`bin/install-telemetry` defaults to a plan with no writes or service-manager
calls. Run it by absolute path, or pass an absolute `--source-root` identifying
the exported app. For example, with a source export at `/opt/aterm`:

```sh
/usr/bin/python3 /opt/aterm/bin/install-telemetry
/usr/bin/python3 /opt/aterm/bin/install-telemetry --apply
/usr/bin/python3 /opt/aterm/bin/install-telemetry --stop --apply
/usr/bin/python3 /opt/aterm/bin/install-telemetry --uninstall --apply
```

`--apply` installs the two fixed unit files, enables and starts the user
service. `--stop --apply` stops that service and retains its files and enabled
setting. `--uninstall --apply` stops and disables the service, removes only
its two recorded unit files and then removes the ownership record. The source
export, registration, GUI configuration and unrelated files are preserved. Never remove a source export while an installed service uses it.

The installer uses `$XDG_CONFIG_HOME/systemd/user`, with the normal HOME
fallback. Its complete ownership inventory is
`$XDG_STATE_HOME/aterm-telemetry/install.json`, also with the normal fallback,
under an owned 0700 directory. The record is owned regular 0600 metadata and
binds the source root, exact unit names and hashes. An atomic durable inventory
precedes unit writes, and a nonblocking lock serializes changes. Interrupted
writes/removals can be retried. A failed stop or disable aborts removal.
Unmarked units, modified content, aliases and foreign drop-ins are refused.
Manager queries and changes use `/usr/bin/systemctl` and the current UID's local
`/run/user/UID/bus`. Inherited PATH, bus, runtime and remote-manager overrides do
not select another manager. XDG installation roots still determine the unit
inventory and must match that local manager's effective fragment paths.

An upgrade from a new source export uses `--source-root /new/export --apply`.
It validates the previous inventory, stops the old service, publishes the new
ownership transaction, writes the new units and starts them. Stop/removal
must name the source that owns the current installation. Before manager
changes, both effective service and slice fragments must match the inventory,
with no drop-ins. A fresh inactive implicit slice is permitted at preflight;
after reload activation requires the exact installed unit fragments. A custom
XDG config directory outside the manager's lookup cannot activate a same-name
foreign unit. Partial files retain their ownership record for retry.

## Runtime and acceptance

The service and GUI use the same private `XDG_RUNTIME_DIR`. Tests may assign
`ATERM_TELEMETRY_RUNTIME` to a different private parent without changing the
Wayland compositor runtime. `TMUX_TMPDIR`, when supplied, selects the dedicated
metadata server's root separately. Canonical owned roots and root-owned sticky
shared roots are accepted; an existing per-user tmux directory must be owned
and mode 0700. Socket and lock operations pin one validated directory inode.

Run the real lifecycle acceptance only with an exact source archive and the
standalone GTK-enabled disposable Ubuntu fixture image. This image contains
only OS/GTK/test dependencies and needs no application backend or bundle.
Reuse an existing suitable image with `ATERM_SYSTEMD_IMAGE=IMAGE_ID`; build
the fixture only when it is unavailable. From the clean candidate checkout:

```sh
docker build --build-arg WITH_GTK=1 -t aterm-telemetry-systemd-test:ubuntu24.04 -f packaging/telemetry/Dockerfile.systemd .
scripts/ops/prepare-release.sh --candidate 1.3.0 /absolute/private/new-release-assets
bash tests/acceptance/telemetry_systemd_ci.sh /absolute/private/new-release-assets/aterm-1.3.0.tar.gz
```

By default each idle/48-session overhead window lasts 20 seconds. Set
`ATERM_TELEMETRY_SOAK_SECONDS=300` before the runner for five-minute windows.
The accepted value is a canonical integer from 20 through 300; invalid input
is rejected before Docker activity. Nested deadlines and load-session lifetimes
follow the selected duration. RSS is sampled about once per second with a
bounded maximum/count, collector PID/start identity stays fixed, and CPU/memory
accounting includes the service's owned metadata-query children. The raw PTY
counter is published atomically and checked for exact zero throughout.

The runner inspects the bounded archive before Docker activity, records its
SHA-256 and exact version/commit marker, and accepts the public version-prefixed
`.tar.gz` directly. It strips that one verified prefix during disposable
extraction. Decompressed bytes, including tar metadata, are bounded before
parsing; preflight has a 512 MiB address-space cap and 15-second deadline.
Validated compressed bytes are frozen privately and the copied digest is
checked before extraction. Flat Git exports remain supported when they carry the same two-line
`_version.txt` marker. Links, traversal, duplicate entries and mixed release
roots are refused. Final installation evidence can therefore use the exact
download asset rather than a separately generated source tree.

The runner owns and removes a bounded container, uses its real systemd user
manager, and tests X11 and native Wayland in private D-Bus/config/runtime/tmux
roots. It never installs units on the host. Unit tests remain separate from
this installed gate. The Supervisor projection contract and evidence limits
are in `specs/017-application-monitoring/supervisor-telemetry.md`. Historical
component results do not establish acceptance of this extracted candidate.
Installed X11/Wayland, whole-application upgrade and rollback, and final release
checks are **Not run** on the extracted candidate until recorded separately.

The runner optionally accepts a second source tar for the exact published
1.2.0 baseline and a third for the exact 1.0.0 compatibility baseline. Each
archive must contain its version/full-commit `_version.txt` marker. Those
cycles use separate private roots and the actual installed export on both
displays. The 1.0 cycle supports retained 016/SC-006; that row also needs the
new feature scenario evidence and cannot pass from rollback alone.
