"""Dialog for managing categories and the commands inside them.

The dialog edits clones of the caller's database. Nothing is written to disk
here: :meth:`ConfigDialog.get_data` returns the edited copies and ``MainWindow``
persists them after the dialog closes with OK.

The UI is a single stacked flow: choose a category, work with that category's
commands, then edit one command. Only one of those pages is visible at a time.
"""

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")

from gi.repository import Gdk, Gtk

from ..core.categories import (
    DEFAULT_CATEGORY,
    CommandDatabase,
    add_category,
    commands_in,
    count_commands,
    delete_category,
    find_name,
    merge_categories,
)
from ..core.models import Command, normalize_name
from .command_form import CommandForm


class ConfigDialog(Gtk.Dialog):
    """Stacked editor: categories, commands in one category, entry details."""

    def __init__(self, parent: Gtk.Window, database: CommandDatabase):
        super().__init__(title="Configure Quick Help")
        self.set_transient_for(parent)
        self.set_modal(True)
        self.set_keep_above(True)
        self.set_default_size(760, 680)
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

        self.stack = Gtk.Stack()
        self.stack.set_homogeneous(True)
        self.stack.set_transition_type(Gtk.StackTransitionType.SLIDE_LEFT_RIGHT)
        self.stack.set_transition_duration(160)
        self.stack.add_named(self._build_categories_page(), "categories")
        self.stack.add_named(self._build_commands_page(), "commands")
        self.stack.add_named(self._build_editor_page(), "editor")
        content.pack_start(self.stack, True, True, 0)

        self._rebuild_categories()
        self._rebuild_commands()
        self._show_page("categories")
        self.show_all()

    def _build_categories_page(self) -> Gtk.Box:
        """Build the stacked page that lists categories and their actions."""
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        title = Gtk.Label(label="Categories")
        title.set_xalign(0)
        title.set_hexpand(True)
        title.get_style_context().add_class("command-title")
        header.pack_start(title, True, True, 0)
        self.new_category_button = self._tool_button(
            header, "Add category", self.on_new_category, expand=False
        )
        page.pack_start(header, False, False, 0)

        hint = Gtk.Label(label="Choose a category, add one, or delete one.")
        hint.set_xalign(0)
        hint.get_style_context().add_class("dim-label")
        page.pack_start(hint, False, False, 0)

        frame = Gtk.Frame(label="  Choose a category  ")
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_propagate_natural_width(False)
        scroll.set_propagate_natural_height(False)

        self.category_listbox = Gtk.ListBox()
        self.category_listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.category_listbox.connect("row-activated", self.on_category_activated)
        scroll.add(self.category_listbox)
        frame.add(scroll)
        page.pack_start(frame, True, True, 0)
        return page

    def _build_commands_page(self) -> Gtk.Box:
        """Build the stacked page listing commands in the open category."""
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.back_to_categories_button = self._tool_button(
            header, "‹ Categories", self.on_back_to_categories, expand=False
        )
        self.command_header = Gtk.Label(label="Commands")
        self.command_header.set_xalign(0)
        self.command_header.set_hexpand(True)
        header.pack_start(self.command_header, True, True, 0)
        page.pack_start(header, False, False, 0)

        frame = Gtk.Frame(label="  Commands  ")
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_propagate_natural_width(False)
        scroll.set_propagate_natural_height(False)

        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.listbox.connect("row-selected", self.on_row_selected)
        self.listbox.connect("button-press-event", self.on_command_button_press)
        scroll.add(self.listbox)
        frame.add(scroll)
        page.pack_start(frame, True, True, 0)

        tools = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.add_command_button = self._tool_button(tools, "Add", self.on_add)
        self.configure_button = self._tool_button(
            tools, "Configure", self.on_configure
        )
        self.delete_button = self._tool_button(tools, "Delete", self.on_delete)
        self.up_button = self._tool_button(tools, "Up", self.on_up)
        self.down_button = self._tool_button(tools, "Down", self.on_down)
        page.pack_start(tools, False, False, 0)
        return page

    def _build_editor_page(self) -> Gtk.Box:
        """Build the stacked page that edits one selected command."""
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.back_to_commands_button = self._tool_button(
            header, "‹ Commands", self.on_back_to_commands, expand=False
        )
        self.editor_header = Gtk.Label(label="Entry details")
        self.editor_header.set_xalign(0)
        self.editor_header.set_hexpand(True)
        header.pack_start(self.editor_header, True, True, 0)
        page.pack_start(header, False, False, 0)

        frame = Gtk.Frame(label="  Entry details  ")
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_propagate_natural_width(False)
        scroll.set_propagate_natural_height(False)

        self.form = CommandForm()
        scroll.add(self.form)
        frame.add(scroll)
        page.pack_start(frame, True, True, 0)
        return page

    def _tool_button(
        self,
        box: Gtk.Box,
        label: str,
        callback,
        expand: bool = True,
    ) -> Gtk.Button:
        """Create a button, wire its handler, and pack it into ``box``."""
        button = Gtk.Button(label=label)
        button.connect("clicked", callback)
        box.pack_start(button, expand, expand, 0)
        return button

    def _show_page(self, name: str) -> None:
        """Make one page of the stack visible."""
        self.stack.set_visible_child_name(name)

    def _add_category_row(self, category: str) -> None:
        """Add one category row with its count and a delete button."""
        row = Gtk.ListBoxRow()
        row.category = category
        row.set_activatable(True)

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

        delete = Gtk.Button(label="Delete")
        delete.connect("clicked", self.on_delete_category, row)
        delete.set_sensitive(find_name([category], DEFAULT_CATEGORY) is None)
        delete.set_tooltip_text(f"Delete {category}")
        row.delete_button = delete

        box.pack_start(name, True, True, 0)
        box.pack_end(delete, False, False, 0)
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
        row.set_activatable(False)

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
        self, select_category: str | None = None
    ) -> None:
        """Regenerate the category list and optionally highlight a category."""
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
            self.command_header.set_text("Commands")
            self.listbox.show_all()
            self.form.load(None)
            self._updating = False
            self._update_command_sensitivity()
            return

        self.command_header.set_text(f"Commands in {self.selected_category}")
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

    def _update_command_sensitivity(self) -> None:
        """Enable command actions only when the selection allows them."""
        index = self._visible_index()
        count = len(commands_in(self.commands, self.selected_category or ""))
        self.add_command_button.set_sensitive(self.selected_category is not None)
        self.configure_button.set_sensitive(index is not None)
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
        self._rebuild_commands(
            select_command=select_command, select_first=select_first
        )
        self._show_page("categories" if category is None else "commands")

    def on_category_activated(
        self, _listbox: Gtk.ListBox, row: Gtk.ListBoxRow
    ) -> None:
        """Open the activated category and show its commands."""
        if self._updating:
            return
        self._open_category(getattr(row, "category", None))

    def on_row_selected(
        self, _listbox: Gtk.ListBox, row: Gtk.ListBoxRow | None
    ) -> None:
        """Commit edits to the previous row and track the newly selected one."""
        if self._updating:
            return
        if self.selected_row is not None and self.selected_row is not row:
            self.form.commit()
            self._refresh_row(self.selected_row)
        self.selected_row = row
        self.selected_command = getattr(row, "command", None) if row else None
        self.form.load(self.selected_command)
        self._update_command_sensitivity()

    def on_command_button_press(
        self, _listbox: Gtk.ListBox, event: Gdk.EventButton
    ) -> bool:
        """Open the selected command's details only on a double click."""
        if event.type not in (
            Gdk.EventType._2BUTTON_PRESS,
            Gdk.EventType.DOUBLE_BUTTON_PRESS,
        ):
            return False
        self.on_configure()
        return True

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
        self._open_category(created)

    def on_delete_category(
        self, _button: Gtk.Button | None, row: Gtk.ListBoxRow
    ) -> None:
        """Delete a category from its row, moving commands to the fallback."""
        category = getattr(row, "category", None)
        if category is None:
            return
        stored = find_name(self.categories, category)
        if stored is None or find_name([stored], DEFAULT_CATEGORY) is not None:
            return
        count = count_commands(self.commands, stored)
        detail = (
            "It has no commands."
            if count == 0
            else (
                f"Its {count} command{'s' if count != 1 else ''} will move to "
                f"{DEFAULT_CATEGORY}."
            )
        )
        if not self._confirm(f'Delete category "{stored}"?', detail):
            return
        try:
            delete_category(self.categories, self.commands, stored)
        except ValueError as exc:
            self._show_error("Could not delete category", str(exc))
            return
        self.selected_category = None
        self.selected_command = None
        self.selected_row = None
        self.form.load(None)
        self._rebuild_categories()
        self._rebuild_commands()
        self._show_page("categories")

    def on_back_to_categories(self, _button: Gtk.Button | None = None) -> None:
        """Commit edits and return to the category list."""
        self.form.commit()
        self._refresh_row(self.selected_row)
        self.selected_category = None
        self.selected_command = None
        self.selected_row = None
        self.form.load(None)
        self._show_page("categories")

    def on_back_to_commands(self, _button: Gtk.Button | None = None) -> None:
        """Commit edits and return to the open category's command list."""
        self.form.commit()
        self._refresh_row(self.selected_row)
        self._show_page("commands")

    def on_configure(
        self, _source=None, row: Gtk.ListBoxRow | None = None
    ) -> None:
        """Open the editor page for the selected or activated command."""
        if row is not None and getattr(row, "command", None) is not None:
            if self.selected_row is not None and self.selected_row is not row:
                self.form.commit()
                self._refresh_row(self.selected_row)
            self.selected_row = row
            self.selected_command = row.command
            self.form.load(self.selected_command)
        if self.selected_command is None:
            return
        self.form.commit()
        self._refresh_row(self.selected_row)
        self.editor_header.set_text(f"Configure · {self.selected_command.title}")
        self._show_page("editor")
        self.form.title_entry.grab_focus()

    def on_add(self, _button: Gtk.Button) -> None:
        """Append a command to the open category and open its editor page."""
        if self.selected_category is None:
            return
        command = Command(category=self.selected_category, title="New command")
        self.commands.append(command)
        self._rebuild_commands(select_command=command)
        self.editor_header.set_text(f"Configure · {command.title}")
        self._show_page("editor")
        self.form.title_entry.grab_focus()
        self.form.title_entry.select_region(0, -1)

    def on_delete(self, _button: Gtk.Button) -> None:
        """Delete the selected command and select its nearest neighbor."""
        index = self._visible_index()
        if index is None or self.selected_category is None:
            return
        command = self.selected_command
        if command is None:
            return
        if not self._confirm(
            f'Delete command "{command.title}"?',
            f"It will be removed from {self.selected_category}.",
        ):
            return
        visible = commands_in(self.commands, self.selected_category)
        target = (
            visible[min(index, len(visible) - 2)] if len(visible) > 1 else None
        )
        stored_index = self._global_index(self.selected_command)
        if stored_index is not None:
            del self.commands[stored_index]
        self._rebuild_commands(select_command=target)
        self._show_page("commands")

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

    def _confirm(self, title: str, detail: str) -> bool:
        """Ask the user to confirm a destructive action."""
        dialog = Gtk.MessageDialog(
            transient_for=self,
            modal=True,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.NONE,
            text=title,
        )
        dialog.format_secondary_text(detail)
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button("Delete", Gtk.ResponseType.YES)
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        dialog.show_all()
        response = dialog.run()
        dialog.destroy()
        return response == Gtk.ResponseType.YES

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
