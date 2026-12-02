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

ATerm itself never runs `kill-server`; this is test-only cleanup.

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
