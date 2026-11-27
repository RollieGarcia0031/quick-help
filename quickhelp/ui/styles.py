"""Application CSS.

Styles are installed once per process via :func:`apply_css`; GTK applies them
to every window, so the install is guarded by a module-level flag.
"""

import gi

gi.require_version("Gtk", "3.0")

from gi.repository import Gdk, Gtk

# Uses GTK theme colors (@theme_*) so the app blends with the user's theme.
CSS = b"""
window {
    background: @theme_bg_color;
}
searchentry {
    padding: 7px;
    font-size: 12pt;
}
listbox row {
    padding: 9px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.10);
}
listbox row:selected {
    background: @theme_selected_bg_color;
    color: @theme_selected_fg_color;
}
.command-title {
    font-size: 14pt;
    font-weight: bold;
}
.category-title {
    font-size: 12pt;
    font-weight: bold;
}
.category-count {
    font-size: 10pt;
}
textview {
    background: alpha(@theme_fg_color, 0.06);
}
"""

_installed = False


def apply_css() -> None:
    """Register the application stylesheet with GTK (idempotent)."""
    global _installed
    if _installed:
        return

    provider = Gtk.CssProvider()
    provider.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(),
        provider,
        Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
    )
    _installed = True
