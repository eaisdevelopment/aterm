"""WM-02/03: file operation menus retain the clicked target across project switches."""

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from display_marker import needs_display
from aterm import files
from aterm.files import FileTree, KIND_DIR, KIND_FILE
from tests.unit.test_files import _submit, _pump, _child_names

pytestmark = needs_display


def test_copy_menu_survives_project_switch_and_paste_uses_clicked_directory(tmp_path, monkeypatch):
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir()
    second.mkdir()
    clicked = second / "clicked"
    clicked.mkdir()
    source = first / "copy Ω.txt"
    source.write_bytes(b"keep all bytes\x00\xff")
    menus = []
    monkeypatch.setattr(Gtk.Menu, "popup_at_pointer", lambda menu, event: menus.append(menu))
    tree = FileTree(lambda _: None, submit=_submit)
    window = Gtk.Window()
    window.add(tree)
    window.show_all()
    try:
        tree.set_root(str(first), "p_first")
        _pump()
        tree._show_path_menu(str(source), str(first), None, kind=KIND_FILE)
        menu = menus.pop()
        next(item for item in menu.get_children() if item.get_label() == "Copy").activate()
        menu.destroy()
        tree.set_root(str(second), "p_second")
        _pump()
        tree._show_path_menu(str(clicked), str(second), None, kind=KIND_DIR)
        menu = menus.pop()
        paste = next(item for item in menu.get_children() if item.get_label() == "Paste")
        assert paste.get_sensitive()
        paste.activate()
        menu.destroy()
        _pump()
        assert (clicked / source.name).read_bytes() == source.read_bytes()
        assert not (second / source.name).exists()
        assert tree._root == ("p_second", str(second))
        assert not tree._write_pending
    finally:
        window.destroy()


def test_create_menu_uses_clicked_folder_and_cancellation_writes_nothing(tmp_path, monkeypatch):
    target = tmp_path / "clicked"
    target.mkdir()
    menus = []
    monkeypatch.setattr(Gtk.Menu, "popup_at_pointer", lambda menu, event: menus.append(menu))
    tree = FileTree(lambda _: None, submit=_submit)
    window = Gtk.Window()
    window.add(tree)
    window.show_all()
    try:
        tree.set_root(str(tmp_path), "p")
        _pump()
        for name, folder in ((" new Ω ", True), ("empty.txt", False), (None, False)):
            monkeypatch.setattr(files.dialogs, "ask_display_name", lambda *args, name=name, **kwargs: name)
            tree._show_path_menu(str(target), str(tmp_path), None, kind=KIND_DIR)
            menu = menus.pop()
            title = "Add new folder" if folder else "Add new file"
            next(item for item in menu.get_children() if item.get_label() == title).activate()
            menu.destroy()
            _pump()
        assert (target / " new Ω ").is_dir()
        assert (target / "empty.txt").read_bytes() == b""
        assert _child_names(tree) == ["clicked"]
        assert sorted(path.name for path in target.iterdir()) == [" new Ω ", "empty.txt"]
    finally:
        window.destroy()
