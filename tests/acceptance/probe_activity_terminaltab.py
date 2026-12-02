"""Probe AD-02's text technique inside the real TerminalTab.

acodex verified on VTE 0.76 that `Terminal.get_text_range_format` plus
`get_cursor_position` works, and that a GtkScrolledWindow's adjustment gives
the extent. TerminalTab has no such scroller: `widget` is a Gtk.Stack and the
VTE is a named child, so the adjustment is VTE's own. This probe answers three
questions in that configuration:

  1. does the technique read live text at all, with SCROLLBACK_LINES in force;
  2. is `get_vadjustment().get_upper()` fresh when `contents-changed` fires, or
     is it one tick stale (sample now, then again on idle, and compare);
  3. does reading keep working after the view is scrolled away from the tail,
     where `get_text_format` showed a historical viewport.

Run under a private TMUX_TMPDIR and XDG_CONFIG_HOME:

    XDG_CONFIG_HOME=$(mktemp -d) TMUX_TMPDIR=$(mktemp -d) \
    xvfb-run -a -s "-screen 0 1600x1000x24" \
    python3 tests/acceptance/probe_activity_terminaltab.py /tmp/table.md
"""

import subprocess
import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")
from gi.repository import GLib, Gtk, Vte  # noqa: E402

from aterm.model import Project, Terminal, derive_session_name  # noqa: E402
from aterm.terminal import SCROLLBACK_LINES, TerminalTab  # noqa: E402
from aterm.tmux import TMUX_SERVER, resolve_tmux_path  # noqa: E402

NAME = derive_session_name("probe")
SCRIPT = (
    "printf 'phase:newline\\n'; sleep 0.4; echo alpha; sleep 0.4; "
    "printf 'beta'; sleep 0.6; "
    "printf '\\nphase:identical\\n'; sleep 0.4; "
    "for i in $(seq 1 60); do echo SAME; done; sleep 0.4; "
    "printf 'phase:scrolled\\n'; sleep 0.4; "
    "for i in $(seq 1 40); do echo tail-$i; sleep 0.05; done; sleep 0.4; echo done"
)

samples = []
immediate_vs_idle = []
tail_seen = {"during_scroll": []}


def read_tail(vte, rows=3):
    """Live tail text through acodex's API, for the real terminal.

    The end row comes from the cursor, which is fresh at signal time; the
    adjustment's extent is not (see the table), so it is recorded separately.
    """
    adjustment = vte.get_vadjustment()
    _column, cursor_row = vte.get_cursor_position()
    end = int(cursor_row) + 1
    start = max(0, end - rows)
    text, _length = vte.get_text_range_format(
        Vte.Format.TEXT, start, 0, max(start, end - 1), vte.get_column_count() - 1
    )
    lines = [line for line in text.split("\n") if line.strip()]
    return end, " | ".join(lines[-rows:])


def on_changed(vte):
    upper_now, tail_now = read_tail(vte)
    column, row = vte.get_cursor_position()
    samples.append(
        {
            "upper": upper_now,
            "value": int(vte.get_vadjustment().get_value()),
            "page": int(vte.get_vadjustment().get_page_size()),
            "row": row,
            "col": column,
            "tail": tail_now[-60:],
        }
    )

    def deferred():
        later = int(vte.get_vadjustment().get_upper())
        row_later = int(vte.get_cursor_position()[1])
        if later != upper_now:
            immediate_vs_idle.append((upper_now, later, row_later))
        return False

    GLib.idle_add(deferred)


def main():
    out = sys.argv[1]
    tmux = resolve_tmux_path()
    project = Project(id="p_probe", name="Probe", path="/tmp")
    terminal = Terminal(id="probe", name="Probe", session_name=NAME)
    if tmux is None:
        print("tmux is not installed", file=sys.stderr)
        raise SystemExit(2)

    created = subprocess.run(
        [tmux, "-L", TMUX_SERVER, "new-session", "-d", "-s", NAME, "-c", "/tmp",
         "bash", "-lc", SCRIPT],
        capture_output=True, text=True, timeout=10,
    )
    if created.returncode != 0:
        print("could not create the probe session:", created.stderr, file=sys.stderr)
        raise SystemExit(2)

    window = Gtk.Window()
    tab = TerminalTab(project, terminal, tmux)
    window.add(tab.widget)
    window.set_default_size(700, 400)
    window.show_all()
    tab.attach()

    def hook(_terminal_tab=None):
        vte = tab._vte
        if vte is None:
            return False
        vte.connect("contents-changed", on_changed)
        return False

    GLib.timeout_add(200, hook)

    # Scroll away from the tail while output continues, at 2.4 s in.
    def scroll_away():
        vte = tab._vte
        if vte is not None:
            vte.get_vadjustment().set_value(0)
            _upper, tail = read_tail(vte)
            tail_seen["during_scroll"].append(tail[-40:])
        return False

    GLib.timeout_add(2400, scroll_away)
    GLib.timeout_add(5200, Gtk.main_quit)
    Gtk.main()

    rows = [
        "# AD-02 probe: TerminalTab, no GtkScrolledWindow",
        "",
        f"- SCROLLBACK_LINES in force: {SCROLLBACK_LINES}",
        f"- samples taken on contents-changed: {len(samples)}",
        f"- immediate vs idle extent differences: {len(immediate_vs_idle)}",
        f"- tail read while scrolled away: {tail_seen['during_scroll']}",
        "",
        "| # | upper | value | page | row | col | tail |",
        "|---|---|---|---|---|---|---|",
    ]
    for index, sample in enumerate(samples[:12]):
        rows.append(
            f"| {index} | {sample['upper']} | {sample['value']} | {sample['page']} "
            f"| {sample['row']} | {sample['col']} | {sample['tail']} |"
        )
    if immediate_vs_idle:
        rows += ["", "Immediate/idle extent pairs (upper now, upper on idle, cursor row):", "",
                 "| now | on idle | row |", "|---|---|---|"]
        rows += [f"| {a} | {b} | {c} |" for a, b, c in immediate_vs_idle]
    with open(out, "w", encoding="utf-8") as handle:
        handle.write("\n".join(rows) + "\n")

    subprocess.run(
        [tmux, "-L", TMUX_SERVER, "kill-session", "-t", "=" + NAME],
        capture_output=True, timeout=10,
    )
    print(f"wrote {out}: {len(samples)} samples")


if __name__ == "__main__":
    main()
