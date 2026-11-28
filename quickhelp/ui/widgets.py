"""Small GTK widget helpers shared by the UI modules.

These helpers build the repetitive "bold label + input" blocks used by the
command form, so layout code stays short and consistent.
"""

import gi

gi.require_version("Gtk", "3.0")

from gi.repository import GLib, Gtk


def add_section_label(box: Gtk.Box, text: str) -> Gtk.Label:
    """Pack a bold, left-aligned section label into ``box``."""
    label = Gtk.Label()
    # Escape the text so user-supplied content cannot inject markup.
    label.set_markup(f"<b>{GLib.markup_escape_text(text)}</b>")
    label.set_xalign(0)
    box.pack_start(label, False, False, 0)
    return label


def add_labeled_entry(box: Gtk.Box, text: str) -> Gtk.Entry:
    """Add a section label followed by a single-line entry."""
    add_section_label(box, text)
    entry = Gtk.Entry()
    box.pack_start(entry, False, False, 0)
    return entry


def add_labeled_text_view(
    box: Gtk.Box,
    text: str,
    height: int,
    monospace: bool = False,
) -> Gtk.TextView:
    """Add a section label and a scrollable, wrapping text view.

    ``height`` is the minimum content height in pixels. Set ``monospace`` for
    fields where alignment matters, such as shell commands.
    """
    add_section_label(box, text)
    scroll = Gtk.ScrolledWindow()
    scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
    scroll.set_min_content_height(height)
    scroll.set_propagate_natural_width(False)
    scroll.set_propagate_natural_height(False)

    view = Gtk.TextView()
    view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
    view.set_left_margin(6)
    view.set_right_margin(6)
    view.set_top_margin(6)
    view.set_bottom_margin(6)
    if monospace:
        view.set_monospace(True)

    scroll.add(view)
    box.pack_start(scroll, False, False, 0)
    return view


def text_of(view: Gtk.TextView) -> str:
    """Return the trimmed contents of a text view's buffer."""
    buffer = view.get_buffer()
    start, end = buffer.get_start_iter(), buffer.get_end_iter()
    return buffer.get_text(start, end, True).strip()


def set_text(view: Gtk.TextView, text: str) -> None:
    """Replace a text view's contents, treating None as an empty string."""
    view.get_buffer().set_text(text or "")
