"""Dialog for managing categories and the commands inside them.

The dialog edits clones of the caller's database. Nothing is written to disk
here: :meth:`ConfigDialog.get_data` returns the edited copies and ``MainWindow``
persists them after the dialog closes with OK.
"""

import gi

gi.require_version("Gtk", "3.0")

from gi.repository import Gtk

from ..core.categories import (
    DEFAULT_CATEGORY,
    CommandDatabase,
    add_category,
    commands_in,
    count_commands,
    delete_category,
    find_name,
    merge_categories,
    move_category,
    rename_category,
)
from ..core.models import Command, normalize_name
from .command_form import CommandForm


class ConfigDialog(Gtk.Dialog):
    """Category-first editor: categories, their commands, and a details form."""

    def __init__(self, parent: Gtk.Window, database: CommandDatabase):
        super().__init__(title="Configure Quick Help")
        self.set_transient_for(parent)
        self.set_modal(True)
        self.set_keep_above(True)
        self.set_default_size(1060, 680)
        self.set_border_width(12)
        self.add_button("Cancel", Gtk.ResponseType.CANCEL)
        self.add_button("Save", Gtk.ResponseType.OK)
        self.set_default_response(Gtk.ResponseType.OK)

        snapshot = database.clone()
        self.categories = merge_categories(snapshot.categories, snapshot.commands)
        self.commands = snapshot.commands
        self.selected_category: str | None = None
        self.selected_command: Command | None = None
        self.selected_row: Gtk.ListBoxRow | None = None
        self.category_rows: list[Gtk.ListBoxRow] = []
        self.rows: list[Gtk.ListBoxRow] = []
        self._updating = False

        content = self.get_content_area()
        content.set_spacing(10)

        outer = Gtk.Paned.new(Gtk.Orientation.HORIZONTAL)
        outer.set_position(280)
        content.pack_start(outer, True, True, 0)

        outer.pack1(self._build_category_panel(), True, False)
        inner = Gtk.Paned.new(Gtk.Orientation.HORIZONTAL)
        inner.set_position(330)
        outer.pack2(inner, True, False)
        inner.pack1(self._build_command_panel(), True, False)
        inner.pack2(self._build_form_panel(), True, False)

        self._rebuild_categories()
        self._rebuild_commands()
        self._updating = True
        self.show_all()
        self.category_listbox.unselect_all()
        self._updating = False
        self._open_category(None)

    def _build_category_panel(self) -> Gtk.Box:
        """Build the scrollable category list and its management buttons."""
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        self.category_frame = Gtk.Frame(label="  Categories  ")
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_propagate_natural_width(False)
        scroll.set_propagate_natural_height(False)

        self.category_listbox = Gtk.ListBox()
        self.category_listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.category_listbox.connect("row-selected", self.on_category_selected)
        scroll.add(self.category_listbox)
        self.category_frame.add(scroll)
        panel.pack_start(self.category_frame, True, True, 0)

        tools = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.new_category_button = self._tool_button(
            tools, "New", self.on_new_category
        )
        self.rename_category_button = self._tool_button(
            tools, "Rename", self.on_rename_category
        )
        self.delete_category_button = self._tool_button(
            tools, "Delete", self.on_delete_category
        )
        self.category_up_button = self._tool_button(
            tools, "Up", self.on_category_up
        )
        self.category_down_button = self._tool_button(
            tools, "Down", self.on_category_down
        )
        panel.pack_start(tools, False, False, 0)
        return panel

    def _build_command_panel(self) -> Gtk.Box:
        """Build the command list for the open category and its buttons."""
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        self.command_frame = Gtk.Frame(label="  Commands  ")
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_propagate_natural_width(False)
        scroll.set_propagate_natural_height(False)

        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.listbox.connect("row-selected", self.on_row_selected)
        scroll.add(self.listbox)
        self.command_frame.add(scroll)
        panel.pack_start(self.command_frame, True, True, 0)

        tools = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.add_command_button = self._tool_button(tools, "Add", self.on_add)
        self.delete_button = self._tool_button(tools, "Delete", self.on_delete)
        self.up_button = self._tool_button(tools, "Up", self.on_up)
        self.down_button = self._tool_button(tools, "Down", self.on_down)
        panel.pack_start(tools, False, False, 0)
        return panel

    def _build_form_panel(self) -> Gtk.Box:
        """Build the scrollable form used to edit the selected command."""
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

    def _add_category_row(self, category: str) -> None:
        """Add one category row with its command count."""
        row = Gtk.ListBoxRow()
        row.category = category

        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        name = Gtk.Label(label=category)
        name.set_xalign(0)
        name.get_style_context().add_class("category-title")

        count = count_commands(self.commands, category)
        count_label = Gtk.Label(
            label=f"{count} command{'s' if count != 1 else ''}"
        )
        count_label.set_xalign(1)
        count_label.get_style_context().add_class("category-count")
        count_label.get_style_context().add_class("dim-label")

        arrow = Gtk.Label(label="›")
        arrow.get_style_context().add_class("dim-label")

        box.pack_start(name, True, True, 0)
        box.pack_end(arrow, False, False, 0)
        box.pack_end(count_label, False, False, 0)
        box.set_margin_start(8)
        box.set_margin_end(8)
        box.set_margin_top(5)
        box.set_margin_bottom(5)
        row.add(box)

        self.category_listbox.add(row)
        self.category_rows.append(row)

    def _add_placeholder_row(self) -> None:
        """Show a hint when the open category has no commands."""
        row = Gtk.ListBoxRow()
        row.set_selectable(False)
        row.set_activatable(False)

        label = Gtk.Label(label="No commands yet — use Add.")
        label.set_xalign(0)
        label.set_margin_start(8)
        label.set_margin_end(8)
        label.set_margin_top(8)
        label.set_margin_bottom(8)
        label.get_style_context().add_class("dim-label")
        row.add(label)
        self.listbox.add(row)

    def _add_row(self, command: Command) -> None:
        """Add one command row and remember it for later refresh/selection."""
        row = Gtk.ListBoxRow()
        row.command = command

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        title = Gtk.Label(label=command.title)
        title.set_xalign(0)
        title.set_line_wrap(True)
        title.get_style_context().add_class("command-title")

        description = Gtk.Label(label=command.description)
        description.set_xalign(0)
        description.set_line_wrap(True)
        description.set_max_width_chars(48)
        description.get_style_context().add_class("dim-label")

        box.pack_start(title, False, False, 0)
        box.pack_start(description, False, False, 0)
        box.set_margin_start(8)
        box.set_margin_end(8)
        box.set_margin_top(5)
        box.set_margin_bottom(5)
        row.title_label = title
        row.description_label = description
        row.add(box)

        self.listbox.add(row)
        self.rows.append(row)

    def _rebuild_categories(
        self,
        select_category: str | None = None,
        select_command: Command | None = None,
        select_first_command: bool = False,
    ) -> None:
        """Regenerate the category list, then open the requested category."""
        self._updating = True
        for child in self.category_listbox.get_children():
            self.category_listbox.remove(child)
        self.category_rows = []
        for category in self.categories:
            self._add_category_row(category)
        self.category_listbox.show_all()

        target_row = None
        if select_category is not None:
            desired = find_name(self.categories, select_category)
            if desired is not None:
                for row in self.category_rows:
                    if (
                        normalize_name(row.category).casefold()
                        == normalize_name(desired).casefold()
                    ):
                        target_row = row
                        break
        if target_row is not None:
            self.category_listbox.select_row(target_row)
        else:
            self.category_listbox.unselect_all()
        self._updating = False
        self._update_category_sensitivity()

        self._open_category(
            target_row.category if target_row else None,
            select_command=select_command,
            select_first=select_first_command,
        )

    def _rebuild_commands(
        self,
        select_command: Command | None = None,
        select_first: bool = False,
    ) -> None:
        """Flush the form and regenerate commands for the open category."""
        self._updating = True
        self.form.commit()
        self._refresh_row(self.selected_row)
        self.selected_command = None
        self.selected_row = None

        for child in self.listbox.get_children():
            self.listbox.remove(child)
        self.rows = []

        if self.selected_category is None:
            self.command_frame.set_label("  Commands  ")
            self.listbox.show_all()
            self.form.load(None)
            self._updating = False
            self._update_command_sensitivity()
            return

        self.command_frame.set_label(f"  Commands · {self.selected_category}  ")
        visible = commands_in(self.commands, self.selected_category)
        if visible:
            for command in visible:
                self._add_row(command)
        else:
            self._add_placeholder_row()
        self.listbox.show_all()

        target_row = None
        if select_command is not None:
            for row in self.rows:
                if row.command is select_command:
                    target_row = row
                    break
        if target_row is None and select_first and self.rows:
            target_row = self.rows[0]

        if target_row is None:
            self.form.load(None)
        else:
            self.listbox.select_row(target_row)
            self.selected_row = target_row
            self.selected_command = target_row.command
            self.form.load(self.selected_command)
        self._updating = False
        self._update_command_sensitivity()

    def _refresh_row(self, row: Gtk.ListBoxRow | None) -> None:
        """Update a row's labels from its command after leaving the form."""
        if row is None or not hasattr(row, "title_label"):
            return
        row.title_label.set_text(row.command.title)
        row.description_label.set_text(row.command.description)

    def _category_index(self) -> int | None:
        """Return the open category's registry index, or None."""
        if self.selected_category is None:
            return None
        stored = find_name(self.categories, self.selected_category)
        if stored is None:
            return None
        return self.categories.index(stored)

    def _global_index(self, command: Command) -> int | None:
        """Return the stored position of a command object by identity."""
        for index, candidate in enumerate(self.commands):
            if candidate is command:
                return index
        return None

    def _visible_index(self) -> int | None:
        """Return the selected command's index within the open category."""
        if self.selected_command is None or self.selected_category is None:
            return None
        visible = commands_in(self.commands, self.selected_category)
        for index, command in enumerate(visible):
            if command is self.selected_command:
                return index
        return None

    def _update_category_sensitivity(self) -> None:
        """Enable category actions only when the selection allows them."""
        index = self._category_index()
        is_fallback = (
            find_name([self.selected_category or ""], DEFAULT_CATEGORY)
            is not None
        )
        self.rename_category_button.set_sensitive(index is not None)
        self.delete_category_button.set_sensitive(
            index is not None and not is_fallback
        )
        self.category_up_button.set_sensitive(index is not None and index > 0)
        self.category_down_button.set_sensitive(
            index is not None and index < len(self.categories) - 1
        )

    def _update_command_sensitivity(self) -> None:
        """Enable command actions only when the selection allows them."""
        index = self._visible_index()
        count = len(commands_in(self.commands, self.selected_category or ""))
        self.add_command_button.set_sensitive(self.selected_category is not None)
        self.delete_button.set_sensitive(index is not None)
        self.up_button.set_sensitive(index is not None and index > 0)
        self.down_button.set_sensitive(
            index is not None and index < count - 1
        )

    def _open_category(
        self,
        category: str | None,
        select_command: Command | None = None,
        select_first: bool = True,
    ) -> None:
        """Show only the commands belonging to ``category``."""
        self.selected_category = category
        self._rebuild_commands(select_command=select_command, select_first=select_first)
        self._update_category_sensitivity()

    def on_category_selected(
        self, _listbox: Gtk.ListBox, row: Gtk.ListBoxRow | None
    ) -> None:
        """Open the activated category and show its commands."""
        if self._updating:
            return
        self._open_category(getattr(row, "category", None) if row else None)

    def on_row_selected(
        self, _listbox: Gtk.ListBox, row: Gtk.ListBoxRow | None
    ) -> None:
        """Commit edits to the previous row and load the newly selected one."""
        if self._updating:
            return
        if self.selected_row is not None and self.selected_row is not row:
            self.form.commit()
            self._refresh_row(self.selected_row)
        self.selected_row = row
        self.selected_command = getattr(row, "command", None) if row else None
        self.form.load(self.selected_command)
        self._update_command_sensitivity()

    def on_new_category(self, _button: Gtk.Button) -> None:
        """Create a validated category and open its empty command list."""
        name = self._prompt("New category", "Category name:")
        if name is None:
            return
        try:
            created = add_category(self.categories, name)
        except ValueError as exc:
            self._show_error("Could not create category", str(exc))
            return
        self._rebuild_categories(select_category=created)

    def on_rename_category(self, _button: Gtk.Button) -> None:
        """Rename the open category and propagate the name to its commands."""
        if self.selected_category is None:
            return
        name = self._prompt(
            "Rename category", "New category name:", self.selected_category
        )
        if name is None:
            return
        try:
            renamed = rename_category(
                self.categories, self.commands, self.selected_category, name
            )
        except ValueError as exc:
            self._show_error("Could not rename category", str(exc))
            return
        self._rebuild_categories(
            select_category=renamed, select_command=self.selected_command
        )

    def on_delete_category(self, _button: Gtk.Button) -> None:
        """Delete the open category, moving its commands to the fallback."""
        if self.selected_category is None:
            return
        stored = find_name(self.categories, self.selected_category)
        if stored is None:
            return
        index = self.categories.index(stored)
        try:
            delete_category(self.categories, self.commands, stored)
        except ValueError as exc:
            self._show_error("Could not delete category", str(exc))
            return
        remaining = list(self.categories)
        next_category = (
            remaining[min(index, len(remaining) - 1)] if remaining else None
        )
        self._rebuild_categories(
            select_category=next_category,
            select_command=self.selected_command,
            select_first_command=True,
        )

    def on_category_up(self, _button: Gtk.Button) -> None:
        """Move the open category one position earlier."""
        self._move_category(-1)

    def on_category_down(self, _button: Gtk.Button) -> None:
        """Move the open category one position later."""
        self._move_category(1)

    def _move_category(self, delta: int) -> None:
        """Swap the open category with its neighbor, if in range."""
        if not move_category(self.categories, self.selected_category or "", delta):
            return
        self._rebuild_categories(
            select_category=self.selected_category,
            select_command=self.selected_command,
        )

    def on_add(self, _button: Gtk.Button) -> None:
        """Append a command to the open category and focus its title."""
        if self.selected_category is None:
            return
        command = Command(category=self.selected_category, title="New command")
        self.commands.append(command)
        self._rebuild_commands(select_command=command)
        self.form.title_entry.grab_focus()
        self.form.title_entry.select_region(0, -1)

    def on_delete(self, _button: Gtk.Button) -> None:
        """Delete the selected command and select its nearest neighbor."""
        index = self._visible_index()
        if index is None or self.selected_category is None:
            return
        visible = commands_in(self.commands, self.selected_category)
        target = (
            visible[min(index, len(visible) - 2)] if len(visible) > 1 else None
        )
        stored_index = self._global_index(self.selected_command)
        if stored_index is not None:
            del self.commands[stored_index]
        self._rebuild_commands(select_command=target)

    def on_up(self, _button: Gtk.Button) -> None:
        """Move the selected command one position earlier in its category."""
        self._move(-1)

    def on_down(self, _button: Gtk.Button) -> None:
        """Move the selected command one position later in its category."""
        self._move(1)

    def _move(self, delta: int) -> None:
        """Swap the selected command with its category neighbor."""
        index = self._visible_index()
        if index is None or self.selected_category is None:
            return
        visible = commands_in(self.commands, self.selected_category)
        target_index = index + delta
        if not 0 <= target_index < len(visible):
            return
        source = visible[index]
        target = visible[target_index]
        source_index = self._global_index(source)
        target_index_global = self._global_index(target)
        if source_index is None or target_index_global is None:
            return
        self.commands[source_index], self.commands[target_index_global] = (
            self.commands[target_index_global],
            self.commands[source_index],
        )
        self._rebuild_commands(select_command=source)

    def _prompt(
        self,
        title: str,
        label: str,
        default: str = "",
    ) -> str | None:
        """Ask for a category name, returning None when cancelled."""
        dialog = Gtk.Dialog(title=title, transient_for=self, modal=True)
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button("OK", Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.OK)

        content = dialog.get_content_area()
        content.set_spacing(8)
        content.set_border_width(12)

        message = Gtk.Label(label=label)
        message.set_xalign(0)
        content.pack_start(message, False, False, 0)

        entry = Gtk.Entry()
        entry.set_text(default or "")
        entry.select_region(0, -1)
        entry.set_activates_default(True)
        content.pack_start(entry, False, False, 0)

        dialog.show_all()
        response = dialog.run()
        text = entry.get_text()
        dialog.destroy()
        return text if response == Gtk.ResponseType.OK else None

    def _show_error(self, title: str, detail: str) -> None:
        """Display a modal validation error."""
        dialog = Gtk.MessageDialog(
            transient_for=self,
            modal=True,
            message_type=Gtk.MessageType.ERROR,
            buttons=Gtk.ButtonsType.OK,
            text=title,
        )
        dialog.format_secondary_text(detail)
        dialog.run()
        dialog.destroy()

    def get_data(self) -> CommandDatabase:
        """Commit pending edits and return independent copies for saving."""
        self.form.commit()
        categories = merge_categories(list(self.categories), self.commands)
        return CommandDatabase(
            categories=categories,
            commands=[command.clone() for command in self.commands],
        )
