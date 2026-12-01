# ATerm acceptance runs

Acceptance is **manual** on the integrated application in a real Ubuntu desktop
session, with real keyboard and mouse. The specification's §10 tables A–F are
mandatory; supplemental S1–S3 verify the owner-approved behaviours.

## Environment

- Ubuntu desktop (X11 or Wayland). Record which display server was exercised.
- Python 3, PyGObject, GTK 3, VTE 2.91, tmux.
- This machine has no Xvfb, xdotool/ydotool/wtype, or clipboard tooling, so
  clipboard, TUI input, and process survival cannot be automated. Do not report
  a headless result as proof of those behaviours.

## Run

```sh
# normal run
bin/aterm            # or: python3 -m aterm

# isolated destructive run (set before the process starts)
export XDG_CONFIG_HOME=$(mktemp -d)
export TMUX_TMPDIR=$(mktemp -d)
dbus-run-session -- bin/aterm
```

`dbus-run-session` is required, not optional: ATerm is a `GtkApplication` with a fixed id, so
without a bus of its own the run either joins your desktop instance (and your existing window comes
forward instead of the isolated one) or, with no bus at all, waits on activation and never opens a
window. The private bus is what makes the isolated run a separate application instance.

Clean up an isolated run **with the same `TMUX_TMPDIR` set**:

```sh
tmux -L aterm kill-server
```

ATerm itself never runs `kill-server`; this is test-only cleanup.

## Recording

Use `tests/acceptance/results.md`. For every row record:

- Pass / fail / not run, and why.
- The evidence observed (command, output, screenshot).
- The display server used.
- For C1–C3, the session names and foreground process identities compared.

A feature is not verified because a library is documented to support it. Report
unverified external-agent cases (B4) explicitly.
