import gi

gi.require_version("Gtk", "3.0")

from gi.repository import Gtk

from display_marker import needs_display

from aterm.model import Project, Terminal
from aterm.state import TerminalState
from aterm.workspace import Workspace
from tests.waiting import iterate_gtk, wait_until


pytestmark = needs_display


class FakeTab:
    def __init__(self):
        self.widget = Gtk.Label(label="terminal")
        self.focus_count = 0
        self.destroyed = 0
        self.disconnected = 0

    def grab_focus(self) -> None:
        self.focus_count += 1

    def destroy(self) -> None:
        self.destroyed += 1

    def disconnect_handlers(self) -> None:
        self.disconnected += 1


def _project(project_id="p_1") -> Project:
    return Project(id=project_id, name=project_id, path=f"/tmp/{project_id}")


def _terminal(terminal_id="t_1", name="Terminal 1") -> Terminal:
    return Terminal(id=terminal_id, name=name)


def _close_buttons(label):
    return [child for child in label.get_children() if isinstance(child, Gtk.Button)]


def test_add_terminal_creates_a_project_page_and_selects_the_tab():
    window = Gtk.Window()
    workspace = Workspace()
    window.add(workspace)
    window.show_all()
    try:
        assert wait_until(window.get_mapped, iterate=iterate_gtk)
        project = _project()
        terminal = _terminal()
        tab = FakeTab()
        closed = []

        workspace.add_terminal(
            project,
            terminal,
            tab,
            on_close=lambda proj, term: closed.append(term.id),
        )

        assert workspace.visible_project_id() == "p_1"
        notebook = workspace.notebook_for("p_1")
        assert notebook.get_n_pages() == 1
        assert notebook.get_current_page() == 0
        assert wait_until(lambda: tab.focus_count == 1, iterate=iterate_gtk)

        label = notebook.get_tab_label(notebook.get_nth_page(0))
        assert isinstance(label, Gtk.Box)
        buttons = _close_buttons(label)
        assert len(buttons) == 1
        buttons[0].emit("clicked")
        assert closed == ["t_1"]
    finally:
        window.destroy()


def test_icon_buttons_identify_each_tab_with_full_names_and_paths():
    workspace = Workspace()
    name = "Development tools for the daily reporting project"
    projects = [
        Project(id=f"p_{i}", name=name, path=f"/tmp/project_{i}") for i in range(2)
    ]
    filenames = [f"{projects[0].path}/{folder}/notes.txt" for folder in ("one", "two")]
    for path in filenames:
        workspace.add_viewer(projects[0], path, FakeTab(), "notes.txt", on_close=lambda *_: None)
    for i, project in enumerate(projects):
        workspace.add_terminal(
            project, _terminal(f"t_{i}", "Terminal 3"), FakeTab(), on_close=lambda *_: None
        )

    def read_buttons():
        controls = []
        for project in projects:
            notebook = workspace.notebook_for(project.id)
            for index in range(notebook.get_n_pages()):
                label = notebook.get_tab_label(notebook.get_nth_page(index))
                for button in _close_buttons(label):
                    if isinstance(button.get_child(), Gtk.Image):
                        accessible = button.get_accessible()
                        controls.append((accessible.get_name(), accessible.get_description()))
        return controls

    assert read_buttons() == [
        (f"Close notes.txt in {name}", filenames[0]),
        (f"Close notes.txt in {name}", filenames[1]),
        (f"Close Terminal 3 in {name}", projects[0].path),
        (f"Close Terminal 3 in {name}", projects[1].path),
    ]
    projects[0].rename("Reports")
    workspace.refresh_project_accessibility(projects[0].id)
    workspace.rename_terminal(projects[0].id, "t_0", "Agent")
    workspace.retitle_viewer(projects[0].id, filenames[0], "one/notes.txt")
    assert read_buttons()[:3] == [
        ("Close one/notes.txt in Reports", filenames[0]),
        ("Close notes.txt in Reports", filenames[1]),
        ("Close Agent in Reports", projects[0].path),
    ]


def test_terminal_describes_state_mark_and_activity_without_colour():
    workspace = Workspace()
    project, terminal = _project(), _terminal()
    tab = FakeTab()
    workspace.add_terminal(project, terminal, tab, on_close=lambda *_: None)
    workspace.set_terminal_state(project.id, terminal.id, TerminalState.ATTACHED)
    workspace.set_terminal_mark(project.id, terminal.id, True)
    workspace.set_terminal_activity(project.id, terminal.id, "Quiet 10m+")
    accessible = tab.widget.get_accessible()
    assert accessible.get_name() == "Terminal 1 in p_1"
    assert accessible.get_description() == "Attached. Marked. Quiet 10m+. /tmp/p_1"

    workspace.set_terminal_state(project.id, terminal.id, TerminalState.DETACHED)
    workspace.set_terminal_mark(project.id, terminal.id, False)
    workspace.set_terminal_activity(project.id, terminal.id, None)
    assert accessible.get_description() == "Detached. /tmp/p_1"


def test_terminal_status_keeps_activity_details_after_state_refresh():
    workspace = Workspace()
    project, terminal = _project(), _terminal()
    tab = FakeTab()
    workspace.add_terminal(project, terminal, tab, on_close=lambda *_: None)
    workspace.set_terminal_state(project.id, terminal.id, TerminalState.ATTACHED)
    workspace.set_terminal_activity(project.id, terminal.id, "Quiet 10m+", "#e5a50a")
    status = workspace._projects[project.id].tabs[terminal.id].status_label
    try:
        for state in (TerminalState.DETACHED, TerminalState.ATTACHED,
                      TerminalState.ATTACHED):
            workspace.set_terminal_state(project.id, terminal.id, state)
            # The observer need not send a changed activity value after reconnect.
            workspace.set_terminal_activity(project.id, terminal.id, "Quiet 10m+", "#e5a50a")
            name = "Detached" if state == TerminalState.DETACHED else "Attached"
            assert status.get_tooltip_text() == f"{name} · Quiet 10m+"
            assert status.get_accessible().get_name() == name
            assert status.get_accessible().get_description() == "Quiet 10m+"
            assert ('foreground=' in status.get_label()) == (state == TerminalState.ATTACHED)

        workspace.set_terminal_activity(project.id, terminal.id, None)
        assert status.get_tooltip_text() == "This tab is connected to the session."
        assert status.get_accessible().get_description() == "This tab is connected to the session."
        assert 'foreground=' not in status.get_label()
    finally:
        workspace.destroy()


def test_page_tab_announces_the_terminal_state_after_rename_and_removal():
    workspace = Workspace()
    project = _project()
    first, second = _terminal("t_first", "Planner"), _terminal("t_second", "Builder")
    for terminal in (first, second):
        workspace.add_terminal(project, terminal, FakeTab(), on_close=lambda *_: None)

    notebook = workspace.notebook_for(project.id)
    tabs = notebook.get_accessible()
    builder = tabs.ref_accessible_child(1)
    assert builder.get_role().value_nick == "page-tab"
    assert builder.get_name() == "Builder in p_1. Connecting"

    workspace.set_terminal_state(project.id, second.id, TerminalState.ENDED)
    assert builder.get_name() == "Builder in p_1. Ended"
    workspace.remove_terminal(project.id, first.id)
    assert tabs.ref_accessible_child(0).get_name() == "Builder in p_1. Ended"

    project.rename("Reports")
    workspace.refresh_project_accessibility(project.id)
    workspace.rename_terminal(project.id, second.id, "Agent")
    workspace.set_terminal_state(project.id, second.id, TerminalState.DETACHED)
    workspace.set_terminal_mark(project.id, second.id, True)
    workspace.set_terminal_activity(project.id, second.id, "Quiet 10m+")
    assert builder.get_name() == "Agent in Reports. Detached"
    assert builder.get_description() == "Marked. Quiet 10m+. /tmp/p_1"

    workspace.set_terminal_state(project.id, second.id, TerminalState.ATTACHED)
    assert builder.get_name() == "Agent in Reports. Attached"


def test_switching_projects_hides_without_removing_pages():
    workspace = Workspace()
    p1, p2 = _project("p_1"), _project("p_2")
    workspace.add_terminal(p1, _terminal("t_1"), FakeTab(), on_close=lambda *_: None)
    workspace.add_terminal(p2, _terminal("t_2"), FakeTab(), on_close=lambda *_: None)

    workspace.show_project("p_2")
    assert workspace.visible_project_id() == "p_2"
    assert workspace.notebook_for("p_1").get_n_pages() == 1
    assert workspace.notebook_for("p_2").get_n_pages() == 1

    workspace.show_project("p_1")
    assert workspace.visible_project_id() == "p_1"
    assert workspace.notebook_for("p_1").get_n_pages() == 1


def test_remove_terminal_removes_only_that_page_and_destroys_the_tab():
    workspace = Workspace()
    project = _project()
    first, second = FakeTab(), FakeTab()
    workspace.add_terminal(
        project, _terminal("t_1"), first, on_close=lambda *_: None
    )
    workspace.add_terminal(
        project, _terminal("t_2"), second, on_close=lambda *_: None
    )

    removed = workspace.remove_terminal("p_1", "t_1")
    assert removed is first
    assert first.destroyed == 1
    assert second.destroyed == 0
    assert workspace.notebook_for("p_1").get_n_pages() == 1
    assert workspace.current_terminal_id("p_1") == "t_2"


def test_rename_updates_the_tab_label_without_changing_pages():
    workspace = Workspace()
    project = _project()
    workspace.add_terminal(
        project, _terminal(), FakeTab(), on_close=lambda *_: None
    )

    workspace.rename_terminal("p_1", "t_1", "Build shell")
    assert workspace.terminal_label_text("p_1", "t_1") == "Build shell"
    assert workspace.notebook_for("p_1").get_n_pages() == 1


def test_unknown_project_shows_the_placeholder():
    workspace = Workspace()
    workspace.show_project("missing")
    assert workspace.visible_project_id() is None


def test_tabs_lists_open_tabs_across_projects():
    workspace = Workspace()
    first, second = FakeTab(), FakeTab()
    workspace.add_terminal(
        _project("p_1"), _terminal("t_1"), first, on_close=lambda *_: None
    )
    workspace.add_terminal(
        _project("p_2"), _terminal("t_2"), second, on_close=lambda *_: None
    )
    assert list(workspace.tabs()) == [first, second]


def test_tab_for_returns_the_open_tab():
    workspace = Workspace()
    tab = FakeTab()
    workspace.add_terminal(
        _project(), _terminal("t_1"), tab, on_close=lambda *_: None
    )
    assert workspace.tab_for("p_1", "t_1") is tab
    assert workspace.tab_for("p_1", "missing") is None
    assert workspace.tab_for("missing", "t_1") is None


def test_add_viewer_uses_a_filename_label_and_shares_the_workspace():
    workspace = Workspace()
    project = _project()
    tab = FakeTab()
    workspace.add_viewer(
        project,
        "/tmp/project/README.md",
        tab,
        "README.md",
        on_close=lambda *_: None,
    )
    assert workspace.tab_for_viewer("p_1", "/tmp/project/README.md") is tab
    assert workspace.viewer_label_text("p_1", "/tmp/project/README.md") == "README.md"
    assert tab in list(workspace.tabs())
    assert workspace.visible_project_id() == "p_1"


def test_remove_viewer_removes_only_that_page():
    workspace = Workspace()
    project = _project()
    first, second = FakeTab(), FakeTab()
    workspace.add_viewer(project, "/tmp/a", first, "a", on_close=lambda *_: None)
    workspace.add_viewer(project, "/tmp/b", second, "b", on_close=lambda *_: None)

    removed = workspace.remove_viewer("p_1", "/tmp/a")
    assert removed is first
    assert first.destroyed == 1
    assert workspace.tab_for_viewer("p_1", "/tmp/a") is None
    assert workspace.tab_for_viewer("p_1", "/tmp/b") is second


def test_show_viewer_selects_the_existing_page():
    workspace = Workspace()
    project = _project()
    first, second = FakeTab(), FakeTab()
    workspace.add_viewer(project, "/tmp/a", first, "a", on_close=lambda *_: None)
    workspace.add_viewer(project, "/tmp/b", second, "b", on_close=lambda *_: None)

    assert workspace.show_viewer("p_1", "/tmp/a") is True
    notebook = workspace.notebook_for("p_1")
    current = notebook.get_nth_page(notebook.get_current_page())
    assert first.widget.get_parent() is current


def test_add_viewer_can_be_hidden_when_another_project_is_selected():
    workspace = Workspace()
    project = _project()
    tab = FakeTab()
    workspace.add_viewer(
        project,
        "/tmp/a",
        tab,
        "a",
        on_close=lambda *_: None,
        reveal=False,
    )
    assert workspace.visible_project_id() is None
    assert workspace.tab_for_viewer("p_1", "/tmp/a") is tab


def test_remove_project_destroys_viewers_and_page():
    workspace = Workspace()
    project = _project()
    tab = FakeTab()
    workspace.add_viewer(
        project, "/tmp/a", tab, "a", on_close=lambda *_: None
    )
    workspace.remove_project("p_1")
    assert tab.destroyed == 1
    assert workspace.tab_for_viewer("p_1", "/tmp/a") is None
    assert workspace.visible_project_id() is None


def test_adding_the_same_terminal_twice_is_idempotent():
    workspace = Workspace()
    first, second = FakeTab(), FakeTab()
    project, terminal = _project(), _terminal("t_1")
    workspace.add_terminal(project, terminal, first, on_close=lambda *_: None)
    workspace.add_terminal(project, terminal, second, on_close=lambda *_: None)
    assert workspace.notebook_for("p_1").get_n_pages() == 1
    assert workspace.tab_for("p_1", "t_1") is first


def _label_in_tab(box):
    for child in box.get_children():
        if isinstance(child, Gtk.Label):
            return child
        if isinstance(child, Gtk.EventBox):
            for nested in child.get_children():
                if isinstance(nested, Gtk.Label):
                    return nested
    return None


def test_terminal_tab_strip_displays_short_names_and_keeps_full_long_names_accessible():
    window = Gtk.Window()
    window.set_default_size(720, 320)
    workspace = Workspace()
    window.add(workspace)
    project = _project()
    notebook = workspace.ensure_project(project).notebook
    try:
        for index, name in enumerate(("Terminal 1", "Terminal 2"), start=1):
            terminal = _terminal(f"t_{index}", name)
            workspace.add_terminal(
                project, terminal, FakeTab(), on_close=lambda *_: None,
                on_rename=lambda *_: None,
            )
            workspace.set_terminal_state(project.id, terminal.id, TerminalState.ATTACHED)
            workspace.set_terminal_mark(project.id, terminal.id, True)

        window.show_all()
        boxes = [notebook.get_tab_label(notebook.get_nth_page(index)) for index in range(2)]
        labels = [_label_in_tab(box) for box in boxes]
        assert wait_until(lambda: all(label.get_mapped() for label in labels), iterate=iterate_gtk)
        for box, label in zip(boxes, labels):
            assert not label.get_layout().is_ellipsized()
            assert _close_buttons(box)[0].get_mapped()
            controls = [child for child in box.get_children() if isinstance(child, Gtk.Label)]
            assert [control.get_text() for control in controls if control.get_mapped()] == [
                "● Attached", "Marked",
            ]

        long_name = "Monitor the very long terminal job name while preserving its tab controls"
        workspace.rename_terminal(project.id, "t_2", long_name)
        assert wait_until(labels[1].get_layout().is_ellipsized, iterate=iterate_gtk)
        assert labels[1].get_tooltip_text() == long_name
        page_tab = notebook.get_accessible().ref_accessible_child(1)
        assert page_tab.get_name() == f"{long_name} in {project.name}. Attached"
        assert _close_buttons(boxes[1])[0].get_mapped()
    finally:
        window.destroy()


def test_tab_order_restores_known_pages_without_changing_selection_or_notifying():
    window = Gtk.Window()
    changes = []
    workspace = Workspace(on_tab_order_changed=changes.append)
    window.add(workspace)
    project = _project()
    first_file = FakeTab()
    first_file.widget = Gtk.Entry()
    first_key, second_key = "/tmp/notes.txt", "/tmp/plan.txt"
    try:
        workspace.add_terminal(project, _terminal(), FakeTab(), on_close=lambda *_: None)
        workspace.add_viewer(project, first_key, first_file, "Notes", on_close=lambda *_: None)
        workspace.add_terminal(project, _terminal("t_2"), FakeTab(), on_close=lambda *_: None)
        workspace.add_viewer(project, second_key, FakeTab(), "Plan", on_close=lambda *_: None)
        workspace.show_viewer(project.id, first_key)
        window.show_all()
        assert wait_until(first_file.widget.get_mapped, iterate=iterate_gtk)
        first_file.widget.grab_focus()
        selected_page = first_file.widget.get_parent()

        workspace.apply_tab_order(project.id, [
            ("terminal", "t_2"), ("file", "/tmp/missing"), ("terminal", "t_2"),
            ("file", second_key),
        ])

        notebook = workspace.notebook_for(project.id)
        assert workspace.tab_order(project.id) == [
            ("terminal", "t_2"), ("file", second_key),
            ("terminal", "t_1"), ("file", first_key),
        ]
        assert notebook.get_nth_page(notebook.get_current_page()) is selected_page
        assert window.get_focus() is first_file.widget
        assert changes == []
    finally:
        window.destroy()


def test_mixed_notebook_pages_are_reorderable_and_report_the_project():
    changes = []
    workspace = Workspace(on_tab_order_changed=changes.append)
    project, other = _project(), _project("p_2")
    key = "/tmp/notes.txt"
    workspace.add_terminal(project, _terminal(), FakeTab(), on_close=lambda *_: None)
    workspace.add_terminal(other, _terminal("t_2"), FakeTab(), on_close=lambda *_: None)
    workspace.add_viewer(project, key, FakeTab(), "Notes", on_close=lambda *_: None)
    notebook = workspace.notebook_for(project.id)
    terminal_page, file_page = (notebook.get_nth_page(index) for index in range(2))
    for page in (terminal_page, file_page):
        assert notebook.get_tab_reorderable(page)
        assert not notebook.get_tab_detachable(page)

    notebook.reorder_child(file_page, 0)

    assert changes == [project.id]
    assert workspace.tab_order(project.id) == [("file", key), ("terminal", "t_1")]
    assert workspace.tab_order(other.id) == [("terminal", "t_2")]
    assert workspace.tab_order("unknown") == []


def test_reset_destroys_every_tab_and_returns_to_the_blank_page():
    workspace = Workspace()
    project = _project()
    terminal_tab = FakeTab()
    viewer_tab = FakeTab()
    workspace.add_terminal(
        project, _terminal(), terminal_tab, on_close=lambda *_: None
    )
    workspace.add_viewer(
        project, "/tmp/file", viewer_tab, "file", on_close=lambda *_: None
    )

    workspace.reset()

    assert terminal_tab.destroyed == 1
    assert viewer_tab.destroyed == 1
    assert workspace.visible_project_id() is None
    assert list(workspace.tabs()) == []


def test_a_dirty_viewer_is_marked_in_its_tab_label():
    workspace = Workspace()
    project = _project()
    tab = FakeTab()
    workspace.add_viewer(
        project, "/tmp/notes.txt", tab, "notes.txt", on_close=lambda *_: None
    )

    workspace.set_viewer_dirty("p_1", "/tmp/notes.txt", True)

    assert workspace.viewer_label_text("p_1", "/tmp/notes.txt") == "● notes.txt"

    workspace.set_viewer_dirty("p_1", "/tmp/notes.txt", False)

    assert workspace.viewer_label_text("p_1", "/tmp/notes.txt") == "notes.txt"


def test_marking_an_unknown_viewer_dirty_is_harmless():
    workspace = Workspace()
    workspace.set_viewer_dirty("missing", "/tmp/none", True)
