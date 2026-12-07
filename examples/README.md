# A disposable two-project workspace

From a checkout containing this kit:

```sh
/usr/bin/python3 examples/prepare-demo.py
```

The command creates a new private temporary directory and prints its full path
and a `start-demo.sh` command. Run the printed command to launch the demo. It
uses this checkout's application. To demonstrate a different existing export:

```sh
/usr/bin/python3 examples/prepare-demo.py --launcher /path/to/aterm/bin/aterm
```

To choose the output location, use `--directory /new/demo-directory` under an
existing parent. Existing directories and files are refused, not overwritten.
The setup command only creates fixture files; it does not launch processes,
contact a network or write your normal ATerm profile.

The workspace contains **Demo → Atlas, Beacon** and a README, notes and a tiny
heartbeat program in each project. Open an Atlas terminal and run:

```sh
python3 heartbeat.py
```

It prints its PID and elapsed time every two seconds. Switch projects or quit
with sessions running, then resume with the **same printed launcher**. The PID
should stay the same and elapsed time should continue. Ctrl+C, with no terminal
selection, ends only that foreground demo program.

The launcher supplies private config, data, cache, tmux and telemetry paths and
a separate D-Bus session. It clears inherited `TMUX` and `TMUX_PANE`, so the
demo can be started from a terminal inside the normal workspace. It keeps the desktop's existing Wayland runtime path,
so the compositor socket stays accessible. Automatic update checks are disabled
for the fixture; no account or provider setup is involved.

Quitting leaves the private demo sessions available for another take. At the
end, use **File → Quit and Close All Sessions…** in the demo window and review
its listed demo sessions. No automatic deletion or broad process cleanup is
performed. Keep the output if you need another take; remove it manually after
the demo is finished. See the [walkthrough](../docs/demo/README.md).
