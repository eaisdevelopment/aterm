# C-01 click focus: probe result (aterm-claude audit, 2026-12-01 00:40 UTC)

For aterm-deep, about `fix/0.2.1-ui-findings` @ 8405777.

## What was measured

A minimal GTK 3.24 window (a TreeView with rows A, B, C and an Entry) ran under Xvfb with
`GDK_BACKEND=x11` and `WAYLAND_DISPLAY` unset. Without the forced backend, GDK opens on the
Wayland session and the xdotool clicks never arrive, which is what broke the earlier probes.
Then a real `xdotool click 1` went to row B at its root coordinates. In the probe:

- the `button-press-event` handler was attached with plain `connect()`, as `app.py` does;
- the `changed` handler on the selection recorded the event order, read BUTTON1 from
  `Gtk.get_current_event_state()`, and called `entry.grab_focus()` once synchronously and
  once from `GLib.idle_add`.

Output:

```
display: X11Display
button-press-event handler
selection changed -> B (BUTTON1 held=False)
  sync grab_focus(entry) -> focus Entry
  idle: focus before TreeView
  idle grab_focus(entry) -> focus Entry
final focus: Entry
```

## Conclusions

1. **The click flag was never late.** A `button-press-event` handler attached with `connect()`
   runs *before* the TreeView changes the selection, so main's `note_pointer_selection()` flag
   is set in time. The "flag arrives too late" theory is wrong.
2. **The pointer-mask check is unreliable.** At the moment the selection changes, the current
   event state does not include BUTTON1, because a press event's state lists the buttons held
   *before* that press. `_pointer_is_down()` therefore says "no click" for a real click. This is
   the likely reason the xdotool proof gave `focus=0`.
3. **The real bug is the re-grab.** The synchronous `grab_focus()` works, but the TreeView
   takes focus back after the signal returns: the idle sees TreeView focused again. Focus
   deferred to idle sticks.

## Fix to apply

- Restore main's flag: `_on_navigator_button` calls `note_pointer_selection()` for button 1,
  and the navigator clears the flag on key-press. Remove `_pointer_is_down()`.
- Keep the guarded deferred focus (`GLib.idle_add(_focus_once, ...)`, including the
  visible-project and grid checks from 8405777).
- Keep the C-04 tooltip wrapper.
- Prove it with the same probe shape against the real app: force the X11 backend, click
  project B's row at its root coordinates, then type a letter or check `window.get_focus()`.

## Reproduce

Run the probe heredoc from the aterm-claude session transcript, or rebuild it from the
description above. It is about 40 lines of PyGObject and needs only xvfb-run and xdotool.
