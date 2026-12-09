# ATerm acceptance runs

Acceptance is **manual** on the integrated application in a real Ubuntu desktop
session, with real keyboard and mouse. The specification's §10 tables A–F are
mandatory; supplemental S1–S3 verify the owner-approved behaviours.

## Environment

- Ubuntu desktop (X11 or Wayland). Record which display server was exercised.
- Python 3, PyGObject, GTK 3, VTE 2.91, tmux.
- Record whether the input was physical or injected, and name the tool for
  injected input. The row's acceptance conditions govern which runs count.

## Run

```sh
# normal run
bin/aterm            # or: python3 -m aterm

# isolated destructive run (set before the process starts)
export XDG_CONFIG_HOME=$(mktemp -d)
export TMUX_TMPDIR=$(mktemp -d)
# dbus-run-session gives the GtkApplication a session bus; without one the
# process can stall before it builds a window, which is not an ATerm failure.
dbus-run-session -- bin/aterm
```

Clean up an isolated run **with the same `TMUX_TMPDIR` set**:

```sh
tmux -L aterm kill-server
```

Ordinary Quit never stops the tmux server. The explicit, confirmed advanced
Management actions can stop ATerm's dedicated server; keep those destructive
checks inside the same private fixture. The command above is test cleanup.

### Process containment for acceptance

Run acceptance tasks that start wrapped terminal programs through
`/usr/bin/python3 tests/acceptance/run_contained.py -- COMMAND` on the
systemd user bus. Put `dbus-run-session` and the private display inside
`COMMAND`. The wrapper keeps test processes in one disposable cgroup and
verifies that group is empty at exit. The default tmux cleanup cannot reliably
reap programs started through `script`, such as the Vim and htop wheel
fixtures. The key-policy probe requires containment for `--wheel-programs`.

Run `/usr/bin/python3 tests/acceptance/containment_live.py` to verify that
the runner reaps real tmux, direct pane processes and wrapped children after
success, failure, cancellation and an external timeout. This probe starts its
own D-Bus sessions and uses disposable configuration and tmux paths.

## Supplemental clipboard and Wayland CI

The `tests` workflow runs the live VTE clipboard test on Xvfb and on native
Wayland under headless Weston 13. It observes what reaches a disposable tmux
pane when Ctrl+C is pressed with and without a selection, Ctrl+V pastes
clipboard text, and Ctrl+Shift+C passes through under the current key policy.
The test uses XTEST via xdotool on X11 and a private Weston keyboard on Wayland.
These checks supplement the release acceptance rows.

From the repository root on Ubuntu 24.04, with `weston`, `libweston-13-dev`,
`gcc`, `pkg-config` and the regular test dependencies available, run
`bash tests/acceptance/wayland_ci.sh`. It starts its own compositor and D-Bus
sessions, verifies that ATerm maps on Wayland, and runs the full pytest suite.
The clipboard test changes the clipboard on that private display.

## Configuration compatibility

The X11 launch job and the native Wayland job run
[`schema_compatibility.py`](schema_compatibility.py) from a checkout with the
release history and tags. Each historical ATerm build writes its own
configuration and saved layout. The candidate reads the fixture, saves twice,
and restarts. The older loader refuses the upgraded configuration and then
launches successfully after the original-byte backup is restored. Each launch
attaches to the same private tmux session and foreground process. A
current-schema case covers save and restart. A pinned release with the same
schema also reopens the file saved by the candidate, guarding compatibility
between releases that share a schema.

The script pins the historical Git commits. Its source list includes the
0.3.0 candidate so schema 4 can be exercised before 0.3.0 ships. Once that
release is tagged, update its pin to the published commit if the candidate
changes. After each new schema ships, pin at least one published build that
uses it. The script starts its own D-Bus sessions and creates a
fresh configuration and tmux socket for each case.

On X11, run the following from the repository root.

```sh
PYTHONPATH="$PWD" GDK_BACKEND=x11 GIO_USE_VFS=local GTK_USE_PORTAL=0 \
  NO_AT_BRIDGE=1 GTK_A11Y=none GSETTINGS_BACKEND=memory \
  xvfb-run -a -s "-screen 0 1600x1000x24" \
  /usr/bin/python3 tests/acceptance/schema_compatibility.py
```

## Recording

Save one JSON evidence file per candidate. Each element in the array uses
the fields below.

| Field | Value |
| --- | --- |
| `id` | Acceptance row ID, such as `C2` or `C-02` |
| `result` | `pass`, `fail`, `assumed`, or `not-run` |
| `commit`, `version` | Tested Git commit and ATerm version |
| `display`, `input` | Display server (`X11` or `Wayland` for the release matrix) and input mechanism |
| `artifact` | Evidence link or recorded reason for an unperformed row. For C1–C3, record the session names and foreground process identities compared. |
| `paths` | List of repository-relative files or directories covered by the test |

Run the verifier before sign-off. For a release, pass the same candidate and
evidence to GitHub Actions' **release evidence** workflow and to the release
process.

```sh
python3 tests/acceptance/summarise.py /path/to/evidence.json --release <candidate-sha> --gate
```

With `--gate`, every A–F row, comprehension question and entry in
[the additional release rows](release-rows.json) needs a pass on X11 and
native Wayland from the candidate itself. Use the exact IDs in that file for
the feature checks. Each row pins the commit so later changes
to covered paths can be detected in reports. [Historical results](results.md)
retain earlier observations and their limits.

A feature is not verified because a library is documented to support it. Report
unverified external-agent cases (B4) explicitly.
