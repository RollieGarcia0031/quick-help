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
from .widgets import (
    add_labeled_entry,
    add_labeled_text_view,
    add_section_label,
    set_text,
    text_of,
)


class CommandForm(Gtk.Box):
    """Vertical form with widgets for every editable ``Command`` field."""

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.set_border_width(12)

        # The command currently loaded, or None when the form is blank.
        self._command: Command | None = None
        # Guard against commit() firing while load() is populating widgets.
        self._loading = False

        self.category_entry = add_labeled_entry(self, "Category")
        self.category_entry.set_editable(False)
        self.category_entry.set_can_focus(False)
        self.category_entry.set_tooltip_text(
            "Choose the category in the Configure dialog."
        )
        self.title_entry = add_labeled_entry(self, "Title")
        self.description_view = add_labeled_text_view(self, "Description", 78)

        add_section_label(self, "Type")
        self.kind_combo = Gtk.ComboBoxText()
        # Active IDs are the model values, labels are what the user sees.
        self.kind_combo.append(COMMAND_KIND, "Command")
        self.kind_combo.append(URL_KIND, "Link (URL)")
        self.kind_combo.set_active_id(COMMAND_KIND)
        self.pack_start(self.kind_combo, False, False, 0)

        self.command_view = add_labeled_text_view(
            self, "Command / Link", 96, monospace=True
        )
        self.keywords_entry = add_labeled_entry(
            self, "Tags / keywords (comma separated)"
        )
        self.notes_view = add_labeled_text_view(self, "Notes", 96)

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
