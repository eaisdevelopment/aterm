"""Apply approved text roles only to ATerm chrome, never VTE or file text."""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
import weakref

from gi.repository import Gtk, Pango


@dataclass(frozen=True)
class Palette:
    text: str
    secondary: str
    heading: str
    field: str
    selected: str
    selected_text: str
    panel: str


LIGHT = Palette("#202833", "#4b586a", "#23488f", "#0e6864", "#e5edff", "#153e9d", "#ffffff")
DARK = Palette("#e8edf4", "#b5c0ce", "#a7c5ff", "#7ed6cf", "#273b59", "#dbeafe", "#202630")


def palette(widget: Gtk.Widget) -> Palette | None:
    """Use the actual GTK surface; HighContrast keeps native colors."""
    settings = widget.get_settings()
    theme = settings.get_property("gtk-theme-name") or ""
    if "highcontrast" in theme.lower().replace("-", ""):
        return None
    found, background = widget.get_style_context().lookup_color("theme_bg_color")
    dark = settings.get_property("gtk-application-prefer-dark-theme")
    if found:
        dark = (0.2126 * background.red + 0.7152 * background.green
                + 0.0722 * background.blue) < 0.5
    return DARK if dark else LIGHT


def semantic_markup(widget: Gtk.Widget, markup: str) -> str:
    """Use native HighContrast foregrounds for semantic chrome indicators."""
    if palette(widget) is None:
        return escape(Pango.parse_markup(markup, -1, "_")[2])
    return markup


def role(widget: Gtk.Widget, name: str) -> Gtk.Widget:
    """Roles are explicit leaf/list classes, never a terminal ancestor font rule."""
    if name not in ("heading", "field", "value", "secondary", "tab-name", "list"):
        raise ValueError("Unknown ATerm text role")
    widget.get_style_context().add_class("aterm-" + name)
    if isinstance(widget, (Gtk.Label, Gtk.Entry, Gtk.TreeView, Gtk.ComboBox)):
        widget.get_style_context().add_class("aterm-ui-text")
    return widget


def key_values(label: Gtk.Label, pairs: list[tuple[str, str]]) -> None:
    """Keep field names distinct from values without interpreting user text as markup."""
    label._aterm_key_values = tuple(pairs)
    _render_pairs(label)


def _render_pairs(label: Gtk.Label) -> None:
    from gi.repository import GLib
    colors = palette(label)
    lines = []
    for name, value in label._aterm_key_values:
        field, value = GLib.markup_escape_text(name), GLib.markup_escape_text(value)
        if colors:
            field = f'<span foreground="{colors.field}">{field}</span>'
        lines.append(f"{field}  <b>{value}</b>")
    label.set_markup("\n".join(lines))


class ChromeStyle:
    """One provider per application window; dynamic chrome gets the same roles."""

    def __init__(self, window: Gtk.Window) -> None:
        self.window = window
        self.text_scale = 100
        window._aterm_chrome_style = self
        self._widgets = weakref.WeakSet()
        self._provider = Gtk.CssProvider()
        self._screen = window.get_screen()
        Gtk.StyleContext.add_provider_for_screen(self._screen, self._provider,
                                                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        settings = window.get_settings()
        self._signals = [(settings, settings.connect("notify::" + name, self.reload))
                         for name in ("gtk-theme-name", "gtk-application-prefer-dark-theme",
                                      "gtk-font-name", "gtk-xft-dpi")]
        self._closed = False
        window.connect("destroy", self.close)
        self.track(window)
        self.reload()

    def track(self, widget: Gtk.Widget) -> None:
        if widget in self._widgets:
            return
        # Neither type is chrome. Do not descend into their implementation widgets.
        if isinstance(widget, Gtk.TextView) or widget.__gtype__.name.startswith("Vte"):
            return
        self._widgets.add(widget)
        if isinstance(widget, (Gtk.Label, Gtk.Entry, Gtk.TreeView, Gtk.ComboBox)):
            widget.get_style_context().add_class("aterm-ui-text")
        if isinstance(widget, Gtk.Label):
            widget.get_style_context().add_class("aterm-label")
        if isinstance(widget, Gtk.Notebook):
            widget.get_style_context().add_class("aterm-tabs")
            for page in widget.get_children():
                self._track_tab(widget, page)
            widget.connect("page-added", lambda book, page, _number: self._track_tab(book, page))
        if isinstance(widget, Gtk.Container):
            for child in widget.get_children():
                self.track(child)
            widget.connect("add", lambda _container, child: self.track(child))
        if isinstance(widget, Gtk.MenuItem):
            submenu = widget.get_submenu()
            if submenu is not None:
                self.track(submenu)

    def _track_tab(self, notebook: Gtk.Notebook, page: Gtk.Widget) -> None:
        self.track(page)
        label = notebook.get_tab_label(page)
        if label is not None:
            self.track(label)

    def set_text_scale(self, scale: int) -> None:
        from aterm.interface_preferences import TEXT_SCALES
        if type(scale) is not int or scale not in TEXT_SCALES:
            raise ValueError("Unsupported interface text size")
        self.text_scale = scale
        self.reload()

    def reload(self, *_args) -> None:
        if self._closed:
            return
        colors = palette(self.window)
        css = ".aterm-heading, .aterm-value { font-weight: 600; }\n"
        if self.text_scale != 100:
            font = Pango.FontDescription.from_string(
                self.window.get_settings().get_property("gtk-font-name")
            )
            size = (font.get_size() or 10 * Pango.SCALE) / Pango.SCALE
            unit = "px" if font.get_size_is_absolute() else "pt"
            # A desktop baseline avoids multiplying nested table/header labels.
            css += f".aterm-ui-text {{ font-size: {size * self.text_scale / 100:.3f}{unit}; }}\n"
        if colors is not None:
            css += f"""
label.aterm-label {{ color: {colors.text}; }}
label.aterm-heading {{ color: {colors.heading}; font-weight: 600; }}
label.aterm-field {{ color: {colors.field}; }}
label.aterm-secondary {{ color: {colors.secondary}; }}
label.aterm-tab-name {{ color: {colors.text}; }}
label.aterm-label:disabled {{ color: @insensitive_fg_color; }}
menuitem:hover label.aterm-label {{ color: @theme_selected_fg_color; }}
treeview.aterm-list {{ color: {colors.text}; background-color: {colors.panel}; }}
treeview.aterm-list:selected {{ color: {colors.selected_text}; background-color: {colors.selected}; font-weight: 600; }}
notebook.aterm-tabs header tabs tab:checked label.aterm-tab-name {{ color: {colors.selected_text}; font-weight: 600; }}
notebook.aterm-tabs header tabs tab:checked {{ background-color: {colors.selected}; }}
"""
        else:
            # HighContrast mutes enabled headings and inactive-window labels.
            # Resolve these roles from its own palette, including menu selection
            # and disabled colors; never impose the light/dark RGB palette.
            css += """
label.aterm-label, label.aterm-field { color: @theme_fg_color; }
label.aterm-label:disabled, label.aterm-field:disabled { color: @insensitive_fg_color; }
menuitem:hover label.aterm-label { color: @theme_selected_fg_color; }
"""
        # Semantic surfaces own their paired foreground/background colors.
        # Tracking still provides interface zoom without replacing those roles.
        css += """
button.destructive-action label.aterm-label,
button.suggested-action label.aterm-label,
infobar label.aterm-label { color: inherit; }
"""
        self._provider.load_from_data(css.encode())
        for widget in list(self._widgets):
            if isinstance(widget, Gtk.Label) and hasattr(widget, "_aterm_key_values"):
                _render_pairs(widget)
            widget.queue_draw()

    def close(self, *_args) -> None:
        if self._closed:
            return
        self._closed = True
        for owner, signal in self._signals:
            owner.disconnect(signal)
        self._signals.clear()
        Gtk.StyleContext.remove_provider_for_screen(self._screen, self._provider)


def style_dialog(dialog: Gtk.Window) -> None:
    """Transient dialogs reuse the primary window's chrome provider and tracking."""
    parent = dialog.get_transient_for()
    while parent is not None:
        manager = getattr(parent, "_aterm_chrome_style", None)
        if manager is not None:
            manager.track(dialog)
            return
        parent = parent.get_transient_for()


def style_menu(menu: Gtk.Menu, owner: Gtk.Widget) -> None:
    """Track separately parented popup labels, including a VTE's chrome menu."""
    parent = owner.get_toplevel()
    while isinstance(parent, Gtk.Window):
        manager = getattr(parent, "_aterm_chrome_style", None)
        if manager is not None:
            manager.track(menu)
            return
        parent = parent.get_transient_for()


def style_notice(bar: Gtk.InfoBar) -> None:
    """Track a packed notice explicitly; Gtk.Box packing does not emit add."""
    manager = getattr(bar.get_toplevel(), "_aterm_chrome_style", None)
    if manager is not None:
        manager.track(bar)


def run_dialog(dialog: Gtk.Dialog) -> int:
    """Style explicitly created application dialogs before their nested loop."""
    style_dialog(dialog)
    return dialog.run()
