"""Reusable form for editing one command.

The form is intentionally "dumb": it is loaded with a ``Command`` and writes
values back into that same object on :meth:`CommandForm.commit`. It never
creates or copies commands itself, so the owning dialog controls the list and
the command's category.
"""

import gi

gi.require_version("Gtk", "3.0")

from gi.repository import Gtk

from ..core.models import (
    COMMAND_KIND,
    DEFAULT_CATEGORY,
    DEFAULT_TITLE,
    URL_KIND,
    Command,
    normalize_name,
)
from .widgets import set_text, text_of


def _build_card(title: str, subtitle: str) -> Gtk.Box:
    """Create a styled visual card container with title and subtitle."""
    card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    card.get_style_context().add_class("form-card")

    header_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    t_label = Gtk.Label(label=title)
    t_label.set_xalign(0)
    t_label.get_style_context().add_class("form-card-title")

    s_label = Gtk.Label(label=subtitle)
    s_label.set_xalign(0)
    s_label.get_style_context().add_class("form-card-desc")

    header_box.pack_start(t_label, False, False, 0)
    header_box.pack_start(s_label, False, False, 0)
    card.pack_start(header_box, False, False, 2)
    return card


def _field_header(text: str, helper: str = "") -> Gtk.Box:
    """Create a label with an optional dimmed helper suffix."""
    box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    lbl = Gtk.Label(label=text)
    lbl.set_xalign(0)
    lbl.get_style_context().add_class("form-label")
    box.pack_start(lbl, False, False, 0)
    if helper:
        hlp = Gtk.Label(label=f"— {helper}")
        hlp.set_xalign(0)
        hlp.get_style_context().add_class("dim-label")
        box.pack_start(hlp, False, False, 0)
    return box


class CommandForm(Gtk.Box):
    """Structured form with visual cards for every editable ``Command`` field."""

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.set_border_width(10)

        # The command currently loaded, or None when the form is blank.
        self._command: Command | None = None
        # Guard against commit() firing while load() is populating widgets.
        self._loading = False

        # Card 1: General Information
        general_card = _build_card(
            "General Information",
            "Classification, entry type, and display title",
        )

        row_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)

        # Category field (read-only)
        cat_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        cat_box.pack_start(_field_header("Category", "fixed"), False, False, 0)
        self.category_entry = Gtk.Entry()
        self.category_entry.set_editable(False)
        self.category_entry.set_can_focus(False)
        self.category_entry.set_tooltip_text(
            "Choose or change category in the Categories page."
        )
        cat_box.pack_start(self.category_entry, True, True, 0)
        row_top.pack_start(cat_box, True, True, 0)

        # Type field (Command vs Link)
        type_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        type_box.pack_start(_field_header("Type", "action kind"), False, False, 0)
        self.kind_combo = Gtk.ComboBoxText()
        self.kind_combo.append(COMMAND_KIND, "⚡ Shell Command")
        self.kind_combo.append(URL_KIND, "🔗 Web Link (URL)")
        self.kind_combo.set_active_id(COMMAND_KIND)
        type_box.pack_start(self.kind_combo, True, True, 0)
        row_top.pack_start(type_box, True, True, 0)

        general_card.pack_start(row_top, False, False, 0)

        # Title field
        general_card.pack_start(
            _field_header("Title", "descriptive name shown in lists"),
            False,
            False,
            0,
        )
        self.title_entry = Gtk.Entry()
        self.title_entry.set_placeholder_text("e.g. Convert MP4 to GIF")
        general_card.pack_start(self.title_entry, False, False, 0)

        # Description field
        general_card.pack_start(
            _field_header("Description", "quick summary"),
            False,
            False,
            0,
        )
        desc_scroll = Gtk.ScrolledWindow()
        desc_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        desc_scroll.set_min_content_height(60)
        self.description_view = Gtk.TextView()
        self.description_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.description_view.set_left_margin(6)
        self.description_view.set_right_margin(6)
        self.description_view.set_top_margin(6)
        self.description_view.set_bottom_margin(6)
        desc_scroll.add(self.description_view)
        general_card.pack_start(desc_scroll, False, False, 0)

        self.pack_start(general_card, False, False, 0)

        # Card 2: Command / Payload
        payload_card = _build_card(
            "Command / Action",
            "Executable script, command snippet, or URL",
        )
        payload_card.pack_start(
            _field_header("Command / URL", "monospace snippet"),
            False,
            False,
            0,
        )

        cmd_container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        cmd_container.get_style_context().add_class("code-container")
        cmd_scroll = Gtk.ScrolledWindow()
        cmd_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        cmd_scroll.set_min_content_height(80)
        self.command_view = Gtk.TextView()
        self.command_view.set_monospace(True)
        self.command_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.command_view.set_left_margin(8)
        self.command_view.set_right_margin(8)
        self.command_view.set_top_margin(6)
        self.command_view.set_bottom_margin(6)
        self.command_view.get_style_context().add_class("code-view")
        cmd_scroll.add(self.command_view)
        cmd_container.pack_start(cmd_scroll, True, True, 0)
        payload_card.pack_start(cmd_container, False, False, 0)

        self.pack_start(payload_card, False, False, 0)

        # Card 3: Tags & Notes
        meta_card = _build_card(
            "Tags & Notes",
            "Keywords for instant search and detailed usage tips",
        )
        meta_card.pack_start(
            _field_header("Tags / Keywords", "comma separated"),
            False,
            False,
            0,
        )
        self.keywords_entry = Gtk.Entry()
        self.keywords_entry.set_placeholder_text(
            "e.g. ffmpeg, video, gif, convert"
        )
        meta_card.pack_start(self.keywords_entry, False, False, 0)

        meta_card.pack_start(
            _field_header("Notes", "optional caveats, examples, or parameters"),
            False,
            False,
            0,
        )
        notes_container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        notes_container.get_style_context().add_class("notes-card")
        notes_scroll = Gtk.ScrolledWindow()
        notes_scroll.set_policy(
            Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC
        )
        notes_scroll.set_min_content_height(70)
        self.notes_view = Gtk.TextView()
        self.notes_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.notes_view.set_left_margin(6)
        self.notes_view.set_right_margin(6)
        self.notes_view.set_top_margin(4)
        self.notes_view.set_bottom_margin(4)
        notes_scroll.add(self.notes_view)
        notes_container.pack_start(notes_scroll, True, True, 0)
        meta_card.pack_start(notes_container, False, False, 0)

        self.pack_start(meta_card, False, False, 0)

        # Start disabled until a command is loaded.
        self.set_sensitive(False)

    def load(self, command: Command | None) -> None:
        """Populate the widgets from ``command``, or clear them for None."""
        self._loading = True
        self._command = command

        if command is None:
            self._clear()
            self.set_sensitive(False)
        else:
            self.category_entry.set_text(command.category)
            self.title_entry.set_text(command.title)
            set_text(self.description_view, command.description)
            set_text(self.command_view, command.command)
            set_text(self.notes_view, command.notes)
            self.kind_combo.set_active_id(
                URL_KIND if command.is_url else COMMAND_KIND
            )
            self.keywords_entry.set_text(", ".join(command.keywords))
            self.set_sensitive(True)

        self._loading = False

    def commit(self) -> Command | None:
        """Write widget values back into the loaded command.

        Returns the updated command, or None when nothing is loaded (or the
        form is mid-load). The category is read-only; blank titles fall back
        to the default.
        """
        if self._loading or self._command is None:
            return None

        command = self._command
        command.category = normalize_name(command.category) or DEFAULT_CATEGORY
        command.title = self.title_entry.get_text().strip() or DEFAULT_TITLE
        command.description = text_of(self.description_view)
        command.command = text_of(self.command_view)
        command.notes = text_of(self.notes_view)
        command.kind = (
            URL_KIND
            if self.kind_combo.get_active_id() == URL_KIND
            else COMMAND_KIND
        )
        # Split the comma-separated field and drop empty fragments.
        command.keywords = [
            keyword.strip()
            for keyword in self.keywords_entry.get_text().split(",")
            if keyword.strip()
        ]
        return command

    def _clear(self) -> None:
        """Reset every widget to its empty/default state."""
        self.category_entry.set_text("")
        self.title_entry.set_text("")
        set_text(self.description_view, "")
        set_text(self.command_view, "")
        set_text(self.notes_view, "")
        self.kind_combo.set_active_id(COMMAND_KIND)
        self.keywords_entry.set_text("")
