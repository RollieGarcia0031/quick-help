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
    padding: 7px 10px;
    font-size: 11pt;
    border-radius: 8px;
    border: 1px solid alpha(@theme_fg_color, 0.15);
    background: alpha(@theme_fg_color, 0.04);
}
searchentry:focus {
    border-color: @theme_selected_bg_color;
    box-shadow: 0 0 0 1px @theme_selected_bg_color;
}
listbox {
    background: transparent;
}
listbox row {
    padding: 7px 9px;
    margin: 1px 2px;
    border-radius: 6px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.07);
    transition: background-color 100ms ease;
}
listbox row:hover {
    background: alpha(@theme_fg_color, 0.05);
}
listbox row:selected {
    background: @theme_selected_bg_color;
    color: @theme_selected_fg_color;
}
listbox row:selected .dim-label,
listbox row:selected .category-count,
listbox row:selected .snippet-preview {
    color: alpha(@theme_selected_fg_color, 0.88);
}
listbox row:selected .badge {
    background: alpha(@theme_selected_fg_color, 0.25);
    color: @theme_selected_fg_color;
}
.command-title {
    font-size: 12pt;
    font-weight: 600;
}
.category-title {
    font-size: 11pt;
    font-weight: 600;
}
.category-count {
    font-size: 9.5pt;
}
.snippet-preview {
    font-family: monospace;
    font-size: 9pt;
    padding: 2px 6px;
    border-radius: 4px;
    background: alpha(@theme_fg_color, 0.08);
    color: alpha(@theme_fg_color, 0.85);
}
.badge {
    font-size: 8.5pt;
    font-weight: bold;
    padding: 2px 7px;
    border-radius: 9px;
}
.badge-cli {
    background: alpha(#27ae60, 0.18);
    color: #27ae60;
}
.badge-url {
    background: alpha(#2980b9, 0.18);
    color: #2980b9;
}
.badge-cat {
    background: alpha(@theme_fg_color, 0.08);
    color: alpha(@theme_fg_color, 0.7);
}
.badge-count {
    font-size: 8.5pt;
    font-weight: 600;
    padding: 2px 8px;
    border-radius: 10px;
    background: alpha(@theme_fg_color, 0.09);
    color: alpha(@theme_fg_color, 0.75);
}
.header-row {
    padding: 6px 8px 4px 8px;
    margin-top: 4px;
}
.header-title {
    font-size: 10pt;
    font-weight: bold;
    color: alpha(@theme_fg_color, 0.65);
    letter-spacing: 0.5px;
}
.back-row {
    background: alpha(@theme_fg_color, 0.04);
    border-radius: 6px;
    padding: 6px 10px;
    margin-bottom: 4px;
}
.back-row:hover {
    background: alpha(@theme_fg_color, 0.09);
}
.action-primary {
    background: @theme_selected_bg_color;
    color: @theme_selected_fg_color;
    font-weight: bold;
    border-radius: 6px;
    padding: 6px 14px;
}
.action-copied {
    background: #27ae60;
    color: #ffffff;
    font-weight: bold;
    border-radius: 6px;
    padding: 6px 14px;
}
.code-container {
    background: alpha(@theme_fg_color, 0.06);
    border: 1px solid alpha(@theme_fg_color, 0.12);
    border-radius: 6px;
}
.code-view {
    font-family: monospace;
    background: transparent;
}
.notes-card {
    background: alpha(@theme_fg_color, 0.04);
    border-left: 3px solid @theme_selected_bg_color;
    border-radius: 0 6px 6px 0;
    padding: 8px 10px;
}
.shortcut-pill {
    font-family: monospace;
    font-size: 8.5pt;
    font-weight: bold;
    padding: 1px 5px;
    border-radius: 4px;
    background: alpha(@theme_fg_color, 0.10);
    border: 1px solid alpha(@theme_fg_color, 0.16);
}
.config-header-title {
    font-size: 13pt;
    font-weight: 700;
}
.config-header-desc {
    font-size: 9pt;
    color: alpha(@theme_fg_color, 0.6);
}
.breadcrumb-bar {
    background: alpha(@theme_fg_color, 0.04);
    border: 1px solid alpha(@theme_fg_color, 0.08);
    border-radius: 8px;
    padding: 6px 10px;
}
.breadcrumb-item {
    font-size: 9.5pt;
    color: alpha(@theme_fg_color, 0.65);
}
.breadcrumb-active {
    font-size: 10pt;
    font-weight: bold;
    color: @theme_fg_color;
}
.content-card-frame {
    background: alpha(@theme_fg_color, 0.02);
    border: 1px solid alpha(@theme_fg_color, 0.10);
    border-radius: 8px;
}
.form-card {
    background: alpha(@theme_fg_color, 0.03);
    border: 1px solid alpha(@theme_fg_color, 0.09);
    border-radius: 8px;
    padding: 12px 14px;
    margin-bottom: 8px;
}
.form-card-title {
    font-size: 10pt;
    font-weight: bold;
    color: alpha(@theme_fg_color, 0.85);
    margin-bottom: 2px;
}
.form-card-desc {
    font-size: 8.5pt;
    color: alpha(@theme_fg_color, 0.55);
}
.form-label {
    font-size: 9.5pt;
    font-weight: 600;
    color: alpha(@theme_fg_color, 0.85);
}
.btn-accent {
    background: @theme_selected_bg_color;
    color: @theme_selected_fg_color;
    font-weight: bold;
    border-radius: 6px;
    padding: 5px 12px;
}
.btn-danger-subtle {
    border-radius: 6px;
    padding: 4px 10px;
    color: alpha(@theme_fg_color, 0.7);
    transition: all 120ms ease;
}
.btn-danger-subtle:hover {
    background: alpha(#e74c3c, 0.15);
    color: #e74c3c;
    border-color: alpha(#e74c3c, 0.3);
}
.btn-tool {
    border-radius: 6px;
    padding: 5px 12px;
}
.empty-card {
    background: alpha(@theme_fg_color, 0.02);
    border: 1px dashed alpha(@theme_fg_color, 0.14);
    border-radius: 8px;
    padding: 28px 16px;
}
.empty-card-title {
    font-size: 11pt;
    font-weight: 600;
    color: alpha(@theme_fg_color, 0.75);
}
.empty-card-subtitle {
    font-size: 9pt;
    color: alpha(@theme_fg_color, 0.5);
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
