import io

from aterm.deps import (
    DependencyFailure,
    DependencyStatus,
    _display_ok,
    bootstrap_environment,
    format_failure,
    report_failures,
    run_checks,
)


def _ok():
    return None


def test_all_checks_pass_and_report_tmux_version():
    status = run_checks(
        import_gi=_ok,
        require_versions=_ok,
        init_display=lambda: True,
        resolve_tmux=lambda: "/home/u/.local/bin/tmux",
        probe_version=lambda path: "tmux 3.4",
    )
    assert status.ok is True
    assert status.failures == ()
    assert status.tmux_path == "/home/u/.local/bin/tmux"
    assert status.tmux_version == "tmux 3.4"


def test_missing_gi_short_circuits_with_actionable_remedy():
    called = []

    def boom():
        raise ImportError("no module named gi")

    def later():
        called.append("later")

    status = run_checks(
        import_gi=boom,
        require_versions=later,
        init_display=lambda: called.append("display") or True,
        resolve_tmux=lambda: called.append("tmux") or "/t/tmux",
        probe_version=lambda path: "tmux 3.4",
    )
    assert status.ok is False
    assert len(status.failures) == 1
    failure = status.failures[0]
    assert "PyGObject" in failure.name
    assert "python3-gi" in failure.remedy
    assert called == []


def test_missing_gtk_vte_typelib_is_reported_before_display_or_tmux():
    def boom():
        raise ImportError("Requiring namespace Vte version 2.91 failed")

    called = []
    status = run_checks(
        import_gi=_ok,
        require_versions=boom,
        init_display=lambda: called.append("display") or True,
        resolve_tmux=lambda: called.append("tmux") or "/t/tmux",
        probe_version=lambda path: "tmux 3.4",
    )
    assert len(status.failures) == 1
    assert "VTE" in status.failures[0].name
    assert "gir1.2-vte-2.91" in status.failures[0].remedy
    assert called == []


def test_display_and_tmux_failures_are_both_reported():
    status = run_checks(
        import_gi=_ok,
        require_versions=_ok,
        init_display=lambda: False,
        resolve_tmux=lambda: None,
        probe_version=lambda path: None,
    )
    names = [failure.name for failure in status.failures]
    assert status.ok is False
    assert any("display" in name.lower() for name in names)
    assert any("tmux" in name.lower() for name in names)
    assert len(status.failures) == 2


def test_broken_tmux_binary_is_reported():
    status = run_checks(
        import_gi=_ok,
        require_versions=_ok,
        init_display=lambda: True,
        resolve_tmux=lambda: "/broken/tmux",
        probe_version=lambda path: None,
    )
    assert len(status.failures) == 1
    assert "tmux" in status.failures[0].name.lower()
    assert "/broken/tmux" in status.failures[0].problem
    assert "PATH" in status.failures[0].remedy


def test_display_check_exception_is_treated_as_failure():
    def boom():
        raise RuntimeError("no compositor")

    status = run_checks(
        import_gi=_ok,
        require_versions=_ok,
        init_display=boom,
        resolve_tmux=lambda: "/t/tmux",
        probe_version=lambda path: "tmux 3.4",
    )
    assert len(status.failures) == 1
    assert "display" in status.failures[0].name.lower()


def test_failure_format_names_problem_and_remedy_on_separate_lines():
    failure = DependencyFailure(
        name="tmux", problem="was not found on PATH.", remedy="sudo apt install tmux"
    )
    text = format_failure(failure)
    assert text.startswith("ATerm: tmux: was not found on PATH.")
    assert "\n  sudo apt install tmux" in text


def test_report_failures_writes_each_and_returns_one():
    stream = io.StringIO()
    failures = (
        DependencyFailure("one", "problem one", "remedy one"),
        DependencyFailure("two", "problem two", "remedy two"),
    )
    assert report_failures(failures, stream=stream) == 1
    text = stream.getvalue()
    assert "problem one" in text and "remedy one" in text
    assert "problem two" in text and "remedy two" in text


def test_report_failures_returns_zero_when_none():
    stream = io.StringIO()
    assert report_failures((), stream=stream) == 0
    assert stream.getvalue() == ""


def test_status_ok_is_false_with_failures():
    status = DependencyStatus(failures=(DependencyFailure("x", "y", "z"),))
    assert status.ok is False


def test_display_result_tuple_unpacks_the_success_flag():
    # PyGObject 3.48 binds Gtk.init_check() as (initialized, argv); bool(tuple)
    # would be True even when initialization failed.
    assert _display_ok((False, [])) is False
    assert _display_ok((True, [])) is True
    assert _display_ok(False) is False
    assert _display_ok(True) is True


def test_bootstrap_reports_missing_gi_without_running_version_checks():
    stream = io.StringIO()
    called = []

    def boom():
        raise ImportError("no module named gi")

    code = bootstrap_environment(
        import_gi=boom,
        require_versions=lambda: called.append("versions"),
        stream=stream,
    )
    assert code == 1
    assert "python3-gi" in stream.getvalue()
    assert called == []


def test_bootstrap_reports_missing_typelib():
    stream = io.StringIO()

    def boom():
        raise ValueError("Namespace Vte not available")

    code = bootstrap_environment(
        import_gi=_ok, require_versions=boom, stream=stream
    )
    assert code == 1
    assert "gir1.2-vte-2.91" in stream.getvalue()


def test_bootstrap_returns_zero_when_dependencies_are_present():
    assert bootstrap_environment(import_gi=_ok, require_versions=_ok) == 0


def test_a_missing_tmux_with_a_display_is_reported_in_a_dialog():
    """STB-04: a desktop launch has no stderr anyone reads."""
    shown = []

    code = bootstrap_environment(
        import_gi=lambda: None,
        require_versions=lambda: None,
        resolve_tmux=lambda: None,
        display_ok=lambda: True,
        show_dialog=lambda failures, parent: shown.append(failures),
        stream=io.StringIO(),
    )

    # ATerm cannot work without tmux, so it says so and exits rather than
    # opening a window whose every action would fail (STB-04 audit, F4b).
    assert code == 1, "a missing tmux stops the start, and the dialog says so"
    assert len(shown) == 1
    failure = shown[0][0]
    assert failure.name == "tmux"
    assert "apt install tmux" in failure.remedy
    assert "will close" in failure.remedy


def test_no_dialog_is_shown_without_a_display():
    shown = []

    bootstrap_environment(
        import_gi=lambda: None,
        require_versions=lambda: None,
        resolve_tmux=lambda: None,
        display_ok=lambda: False,
        show_dialog=lambda failures, parent: shown.append(failures),
        stream=io.StringIO(),
    )

    assert shown == []


def test_no_dialog_is_shown_when_tmux_exists():
    shown = []

    bootstrap_environment(
        import_gi=lambda: None,
        require_versions=lambda: None,
        resolve_tmux=lambda: "/usr/bin/tmux",
        display_ok=lambda: True,
        show_dialog=lambda failures, parent: shown.append(failures),
        stream=io.StringIO(),
    )

    assert shown == []
