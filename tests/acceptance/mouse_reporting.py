"""Put a terminal child into mouse-reporting mode, so selection can be observed.

SEC-13 asks what a drag does once a program has asked the terminal for mouse
events (modes 1000, 1002 and 1006, the triplet a full-screen TUI uses). This
script enables them and then waits, printing nothing else, so the operator or
the acceptance runner can drag inside the terminal and watch what the text does.

Run it inside an ATerm terminal:

    python3 tests/acceptance/mouse_reporting.py

Leave with Ctrl+C. While it waits, a drag that produces a VTE selection shows the
selected text highlighted and lets Ctrl+C copy it; a drag that tmux or a
mouse-enabled child consumes leaves nothing selected, and ATerm's Ctrl+C would
then send 0x03 instead of copying - which is the fact the acceptance row records.
"""

from __future__ import annotations

import sys
import time

import _isolate

# A private root before anything can reach the owner's tmux server.
_isolate.ensure_private_environment()


ENABLE = "\x1b[?1000h\x1b[?1002h\x1b[?1006h"
DISABLE = "\x1b[?1000l\x1b[?1002l\x1b[?1006l"


def main() -> int:
    sys.stdout.write(ENABLE)
    sys.stdout.flush()
    try:
        sys.stdout.write(
            "mouse reporting ON (1000/1002/1006). Drag in this terminal, then "
            "Ctrl+C to stop.\n"
        )
        sys.stdout.flush()
        while True:
            time.sleep(0.2)
    except KeyboardInterrupt:
        return 0
    finally:
        sys.stdout.write(DISABLE)
        sys.stdout.flush()


if __name__ == "__main__":
    raise SystemExit(main())
