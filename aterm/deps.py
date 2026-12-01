"""Startup dependency checks with actionable, non-GUI error reporting.

Checks run before any window is built. If ``gi`` or the typelibs are missing,
no GTK dialog is possible, so failures are written to stderr and the process
exits non-zero.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import Callable, Iterable, TextIO

from aterm.tmux import probe_tmux_version, resolve_tmux_path


@dataclass(frozen=True)
class DependencyFailure:
    name: str
    problem: str
    remedy: str


@dataclass(frozen=True)
class DependencyStatus:
    failures: tuple[DependencyFailure, ...] = ()
    tmux_path: str | None = None
    tmux_version: str | None = None

    @property
    def ok(self) -> bool:
        return not self.failures


def format_failure(failure: DependencyFailure) -> str:
    return f"ATerm: {failure.name}: {failure.problem}\n  {failure.remedy}"


def report_failures(
    failures: Iterable[DependencyFailure], stream: TextIO | None = None
) -> int:
    """Write each failure to ``stream`` and return 1, or 0 when none."""
    failures = tuple(failures)
    if not failures:
        return 0
    output = sys.stderr if stream is None else stream
    for failure in failures:
        print(format_failure(failure), file=output)
    return 1


def _display_ok(result) -> bool:
    """Interpret ``Gtk.init_check()``.

    PyGObject 3.48 binds GTK 3's call as ``(initialized, argv)``; a non-empty
    tuple is truthy even when initialization failed, so the flag must be read
    explicitly. Plain bools are also accepted for test injection.
    """
    if isinstance(result, tuple):
        return bool(result[0]) if result else False
    return bool(result)


def _gi_failure(exc: Exception) -> DependencyFailure:
    return DependencyFailure(
        name="PyGObject (gi)",
        problem=f"is not importable for this Python ({exc}).",
        remedy=(
            "Install it with 'sudo apt install python3-gi' and run ATerm "
            "with the system /usr/bin/python3."
        ),
    )


def _tmux_failure() -> DependencyFailure:
    return DependencyFailure(
        name="tmux",
        problem="was not found on PATH or in common locations.",
        remedy=(
            "Install it with 'sudo apt install tmux' (Ubuntu 24.04 provides "
            "tmux 3.4), or add your tmux directory to PATH. ATerm will close: "
            "every terminal it runs is a tmux session."
        ),
    )


def _version_failure(exc: Exception) -> DependencyFailure:
    return DependencyFailure(
        name="GTK 3 / VTE 2.91",
        problem=f"typelibs are unavailable ({exc}).",
        remedy=(
            "Install 'gir1.2-gtk-3.0' and 'gir1.2-vte-2.91', then run "
            "ATerm with the system /usr/bin/python3."
        ),
    )


def _import_gi() -> None:
    import gi

    # Touching the module proves it imported; the name is otherwise unused.
    assert gi is not None


def _require_versions() -> None:
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Vte", "2.91")
    from gi.repository import Gtk, Vte

    # The import itself is the check; these references keep it in use.
    assert Gtk is not None and Vte is not None


def _init_display() -> bool:
    from gi.repository import Gtk

    return _display_ok(Gtk.init_check())


def _resolve_tmux() -> str | None:
    return resolve_tmux_path()


def _probe_tmux(tmux_path: str) -> str | None:
    return probe_tmux_version(tmux_path)


def show_dependency_dialog(
    failures: Iterable[DependencyFailure], parent=None
) -> None:
    """Show startup failures in a dialog, when a display can carry one.

    ``bootstrap_environment`` writes to stderr because gi or the typelibs may
    be missing, and then no GTK call is possible. A missing tmux is different:
    the toolkit is there and the owner launched this from the desktop entry,
    where stderr goes nowhere. The package name is in the remedy, so the
    dialog is actionable on its own (STB-04).
    """
    failures = tuple(failures)
    if not failures:
        return
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    detail = "\n\n".join(format_failure(failure) for failure in failures)
    dialog = Gtk.MessageDialog(
        transient_for=parent,
        modal=True,
        destroy_with_parent=True,
        message_type=Gtk.MessageType.ERROR,
        buttons=Gtk.ButtonsType.CLOSE,
        text="ATerm cannot start every part of itself",
        secondary_text=detail,
    )
    dialog.run()
    dialog.destroy()


def bootstrap_environment(
    *,
    import_gi: Callable[[], object] = _import_gi,
    require_versions: Callable[[], object] = _require_versions,
    resolve_tmux: Callable[[], str | None] = _resolve_tmux,
    display_ok: Callable[[], bool] = lambda: _display_ok(_init_display()),
    show_dialog: Callable[[tuple, object], None] = show_dependency_dialog,
    stream: TextIO | None = None,
) -> int:
    """Check only the imports needed before loading the GUI modules.

    This runs in ``aterm.__main__`` before ``aterm.app`` is imported, so a
    missing ``gi`` or typelib produces the actionable message instead of a raw
    traceback. Returns 0 on success and 1 after reporting a failure.
    """
    failures: list[DependencyFailure] = []
    try:
        import_gi()
    except Exception as exc:
        failures.append(_gi_failure(exc))
    else:
        try:
            require_versions()
        except Exception as exc:
            failures.append(_version_failure(exc))
    if failures:
        return report_failures(failures, stream=stream)

    # The toolkit works from here, so a missing tmux can be reported where a
    # desktop launch will see it. ATerm cannot work without tmux - every
    # terminal is a tmux session - so the dialog says that the app will close,
    # and it does: exit status 1, the same as the other dependency failures.
    if resolve_tmux() is None and display_ok():
        try:
            show_dialog((_tmux_failure(),), None)
        except Exception:  # noqa: BLE001 - a dialog must never stop the start
            pass
        return 1
    return 0


def run_checks(
    *,
    import_gi: Callable[[], object] = _import_gi,
    require_versions: Callable[[], object] = _require_versions,
    init_display: Callable[[], object] = _init_display,
    resolve_tmux: Callable[[], str | None] = _resolve_tmux,
    probe_version: Callable[[str], str | None] = _probe_tmux,
) -> DependencyStatus:
    """Run startup checks in order.

    ``gi`` and the GTK/VTE typelibs are prerequisites for a display or a
    dialog, so those failures short-circuit. Display and tmux failures are
    collected together.
    """
    failures: list[DependencyFailure] = []

    try:
        import_gi()
    except Exception as exc:
        failures.append(_gi_failure(exc))
        return DependencyStatus(tuple(failures))

    try:
        require_versions()
    except Exception as exc:
        failures.append(_version_failure(exc))
        return DependencyStatus(tuple(failures))

    try:
        display_ok = _display_ok(init_display())
        display_problem = "cannot open a display."
    except Exception as exc:
        display_ok = False
        display_problem = f"cannot open a display ({exc})."
    if not display_ok:
        failures.append(
            DependencyFailure(
                name="display",
                problem=display_problem,
                remedy="Run ATerm inside an X11 or Wayland desktop session.",
            )
        )

    tmux_path = resolve_tmux()
    tmux_version: str | None = None
    if not tmux_path:
        failures.append(
            DependencyFailure(
                name="tmux",
                problem="was not found on PATH or in common locations.",
                remedy=(
                    "Install tmux or add its directory to PATH "
                    "(for example ~/.local/bin)."
                ),
            )
        )
    else:
        tmux_version = probe_version(tmux_path)
        if not tmux_version:
            failures.append(
                DependencyFailure(
                    name="tmux",
                    problem=f"{tmux_path} exists but 'tmux -V' failed.",
                    remedy=(
                        "Repair the tmux installation or put a working tmux on "
                        f"PATH (checked {tmux_path})."
                    ),
                )
            )

    return DependencyStatus(tuple(failures), tmux_path, tmux_version)
