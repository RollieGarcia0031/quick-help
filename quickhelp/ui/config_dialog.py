"""Dialog for adding, editing, reordering, and deleting commands.

The dialog works on clones of the caller's commands. Nothing is written to
disk here: :meth:`ConfigDialog.get_commands` returns the edited copies and
``MainWindow`` persists them after the dialog closes with OK.
"""

import gi

gi.require_version("Gtk", "3.0")

from gi.repository import Gtk

from ..core.models import DEFAULT_CATEGORY, Command
from .command_form import CommandForm


class ConfigDialog(Gtk.Dialog):
    """Two-pane editor: entry list on the left, form on the right."""

    def __init__(self, parent: Gtk.Window, commands: list[Command]):
        super().__init__(title="Configure Quick Help")
        self.set_transient_for(parent)
        self.set_modal(True)
        self.set_keep_above(True)
        self.set_default_size(980, 660)
        self.set_border_width(12)
        self.add_button("Cancel", Gtk.ResponseType.CANCEL)
        self.add_button("Save", Gtk.ResponseType.OK)
        self.set_default_response(Gtk.ResponseType.OK)

        # Edit copies so cancelling leaves the main window untouched.
        self.commands = [command.clone() for command in commands]
        self.rows: list[Gtk.ListBoxRow] = []
        self.selected_command: Command | None = None
        self.selected_row: Gtk.ListBoxRow | None = None

        content = self.get_content_area()
        content.set_spacing(10)

        paned = Gtk.Paned.new(Gtk.Orientation.HORIZONTAL)
        paned.set_position(330)
        content.pack_start(paned, True, True, 0)

        paned.pack1(self._build_list_panel(), True, False)
        paned.pack2(self._build_form_panel(), True, False)

        # Select the first entry when there is one; otherwise blank form.
        self._rebuild(0 if self.commands else None)
        self.show_all()

    def _build_list_panel(self) -> Gtk.Box:
        """Build the scrollable entry list plus add/delete/move buttons."""
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        frame = Gtk.Frame(label="  Entries  ")
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_propagate_natural_width(False)
        scroll.set_propagate_natural_height(False)

        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.listbox.connect("row-selected", self.on_row_selected)
        scroll.add(self.listbox)
        frame.add(scroll)
        panel.pack_start(frame, True, True, 0)

        tools = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._tool_button(tools, "Add", self.on_add)
        self.delete_button = self._tool_button(tools, "Delete", self.on_delete)
        self.up_button = self._tool_button(tools, "Up", self.on_up)
        self.down_button = self._tool_button(tools, "Down", self.on_down)
        panel.pack_start(tools, False, False, 0)
        return panel

    def _build_form_panel(self) -> Gtk.Box:
        """Build the scrollable form used to edit the selected entry."""
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        frame = Gtk.Frame(label="  Entry details  ")

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_propagate_natural_width(False)
        scroll.set_propagate_natural_height(False)

        self.form = CommandForm()
        scroll.add(self.form)
        frame.add(scroll)
        panel.pack_start(frame, True, True, 0)
        return panel

    def _tool_button(self, box: Gtk.Box, label: str, callback) -> Gtk.Button:
        """Create a button, wire its handler, and pack it evenly."""
        button = Gtk.Button(label=label)
        button.connect("clicked", callback)
        box.pack_start(button, True, True, 0)
        return button

    def _add_row(self, command: Command) -> None:
        """Add one list row and remember it for later refresh/selection."""
        row = Gtk.ListBoxRow()
        row.command = command

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.set_margin_start(8)
        box.set_margin_end(8)
        box.set_margin_top(5)
        box.set_margin_bottom(5)

        title = Gtk.Label(label=command.title)
        title.set_xalign(0)
        title.set_line_wrap(True)

        category = Gtk.Label(label=command.category)
        category.set_xalign(0)
        category.set_line_wrap(True)
        category.get_style_context().add_class("dim-label")

        box.pack_start(title, False, False, 0)
        box.pack_start(category, False, False, 0)
        # Keep references so _refresh_row can update labels in place.
        row.title_label = title
        row.category_label = category
        row.add(box)

        self.listbox.add(row)
        self.rows.append(row)

    def _rebuild(self, select_index: int | None = None) -> None:
        """Flush the form, regenerate every row, then restore selection.

        Called after any structural change (add, delete, reorder).
        """
        # Save whatever the user is currently editing before replacing rows.
        self.form.commit()
        self.selected_command = None
        self.selected_row = None

        for child in self.listbox.get_children():
            self.listbox.remove(child)
        self.rows = []
        for command in self.commands:
            self._add_row(command)

        self.listbox.show_all()
        if select_index is not None and 0 <= select_index < len(self.rows):
            self.listbox.select_row(self.rows[select_index])
        else:
            self.form.load(None)
            self._update_tool_sensitivity()

    def _refresh_row(self, row: Gtk.ListBoxRow | None) -> None:
        """Update a row's labels from its command (after leaving the form)."""
        if row is None:
            return
        row.title_label.set_text(row.command.title)
        row.category_label.set_text(row.command.category)

    def _selected_index(self) -> int | None:
        """Return the selected command's index, or None when nothing is selected."""
        if self.selected_command is None:
            return None
        try:
            return self.commands.index(self.selected_command)
        except ValueError:
            return None

    def _update_tool_sensitivity(self) -> None:
        """Enable delete/up/down only when the selection allows them."""
        index = self._selected_index()
        self.delete_button.set_sensitive(index is not None)
        self.up_button.set_sensitive(index is not None and index > 0)
        self.down_button.set_sensitive(
            index is not None and index < len(self.commands) - 1
        )

    def on_row_selected(self, _listbox: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
        """Commit edits to the previous row and load the newly selected one."""
        # Leaving a row: write its pending form edits back before switching.
        if self.selected_row is not None and self.selected_row is not row:
            self.form.commit()
            self._refresh_row(self.selected_row)

        self.selected_row = row
        self.selected_command = getattr(row, "command", None) if row else None
        self.form.load(self.selected_command)
        self._update_tool_sensitivity()

    def on_add(self, _button: Gtk.Button) -> None:
        """Append a blank command, select it, and focus its title."""
        self.form.commit()
        self.commands.append(
            Command(category=DEFAULT_CATEGORY, title="New command")
        )
        self._rebuild(len(self.commands) - 1)
        # Pre-select the placeholder title so typing replaces it.
        self.form.title_entry.grab_focus()
        self.form.title_entry.select_region(0, -1)

    def on_delete(self, _button: Gtk.Button) -> None:
        """Delete the selected command and select its nearest neighbor."""
        index = self._selected_index()
        if index is None:
            return
        del self.commands[index]
        self._rebuild(min(index, len(self.commands) - 1))

    def on_up(self, _button: Gtk.Button) -> None:
        """Move the selected command one position earlier."""
        self._move(-1)

    def on_down(self, _button: Gtk.Button) -> None:
        """Move the selected command one position later."""
        self._move(1)

    def _move(self, delta: int) -> None:
        """Swap the selected command with its neighbor, if in range."""
        self.form.commit()
        index = self._selected_index()
        if index is None:
            return
        target = index + delta
        if not 0 <= target < len(self.commands):
            return
        self.commands[index], self.commands[target] = (
            self.commands[target],
            self.commands[index],
        )
        self._rebuild(target)

    def get_commands(self) -> list[Command]:
        """Commit pending edits and return independent copies for saving."""
        self.form.commit()
        return [command.clone() for command in self.commands]
