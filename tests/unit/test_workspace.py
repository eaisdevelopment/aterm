import gi

gi.require_version("Gtk", "3.0")

import pytest
from gi.repository import Gtk

from aterm.model import Project, Terminal
from aterm.workspace import Workspace
from tests.waiting import iterate_gtk, wait_until


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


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


def test_tab_label_requests_enough_width_for_its_text():
    workspace = Workspace()
    workspace.add_terminal(
        _project(), _terminal(), FakeTab(), on_close=lambda *_: None
    )
    notebook = workspace.notebook_for("p_1")
    box = notebook.get_tab_label(notebook.get_nth_page(0))
    label = _label_in_tab(box)
    assert label is not None
    assert label.get_text() == "Terminal 1"
    assert label.get_width_chars() >= len("Terminal 1")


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
