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

from gi.repository import Gdk, Gtk, Pango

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
        self.set_default_size(780, 700)
        self.set_border_width(12)

        cancel_btn = self.add_button("Cancel", Gtk.ResponseType.CANCEL)
        cancel_btn.get_style_context().add_class("btn-tool")
        save_btn = self.add_button("Save Changes", Gtk.ResponseType.OK)
        save_btn.get_style_context().add_class("action-primary")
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
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        title = Gtk.Label(label="Command Categories")
        title.set_xalign(0)
        title.get_style_context().add_class("config-header-title")
        title_box.pack_start(title, False, False, 0)

        hint = Gtk.Label(
            label="Select a category to view and edit its commands, or add a new category."
        )
        hint.set_xalign(0)
        hint.get_style_context().add_class("config-header-desc")
        title_box.pack_start(hint, False, False, 0)
        header.pack_start(title_box, True, True, 0)

        self.new_category_button = Gtk.Button(label="+ Add Category")
        self.new_category_button.connect("clicked", self.on_new_category)
        self.new_category_button.get_style_context().add_class("btn-accent")
        header.pack_end(self.new_category_button, False, False, 0)
        page.pack_start(header, False, False, 0)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_propagate_natural_width(False)
        scroll.set_propagate_natural_height(False)
        scroll.get_style_context().add_class("content-card-frame")

        self.category_listbox = Gtk.ListBox()
        self.category_listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        # A single click only highlights a row for reordering; double click opens it.
        self.category_listbox.set_activate_on_single_click(False)
        self.category_listbox.connect("row-activated", self.on_category_activated)
        self.category_listbox.connect(
            "row-selected", self.on_category_row_selected
        )
        scroll.add(self.category_listbox)
        page.pack_start(scroll, True, True, 0)

        tools = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.category_up_button = Gtk.Button(label="↑ Up")
        self.category_up_button.connect("clicked", self.on_category_up)
        self.category_up_button.get_style_context().add_class("btn-tool")
        tools.pack_start(self.category_up_button, True, True, 0)

        self.category_down_button = Gtk.Button(label="↓ Down")
        self.category_down_button.connect("clicked", self.on_category_down)
        self.category_down_button.get_style_context().add_class("btn-tool")
        tools.pack_start(self.category_down_button, True, True, 0)

        page.pack_start(tools, False, False, 0)
        return page

    def _build_commands_page(self) -> Gtk.Box:
        """Build the stacked page listing commands in the open category."""
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)

        # Breadcrumb header
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        header.get_style_context().add_class("breadcrumb-bar")

        self.back_to_categories_button = Gtk.Button(label="‹ Categories")
        self.back_to_categories_button.connect(
            "clicked", self.on_back_to_categories
        )
        self.back_to_categories_button.get_style_context().add_class("btn-tool")
        header.pack_start(self.back_to_categories_button, False, False, 0)

        sep = Gtk.Label(label="›")
        sep.get_style_context().add_class("dim-label")
        header.pack_start(sep, False, False, 0)

        self.command_header = Gtk.Label(label="Commands")
        self.command_header.set_xalign(0)
        self.command_header.get_style_context().add_class("breadcrumb-active")
        header.pack_start(self.command_header, True, True, 0)

        self.command_count_badge = Gtk.Label()
        self.command_count_badge.get_style_context().add_class("badge-count")
        header.pack_end(self.command_count_badge, False, False, 0)

        page.pack_start(header, False, False, 0)

        # Scrolled list
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_propagate_natural_width(False)
        scroll.set_propagate_natural_height(False)
        scroll.get_style_context().add_class("content-card-frame")

        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.listbox.connect("row-selected", self.on_row_selected)
        self.listbox.connect("button-press-event", self.on_command_button_press)
        scroll.add(self.listbox)
        page.pack_start(scroll, True, True, 0)

        # Tools & hints
        bottom_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)

        tools = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.add_command_button = Gtk.Button(label="+ Add")
        self.add_command_button.connect("clicked", self.on_add)
        self.add_command_button.get_style_context().add_class("btn-accent")
        tools.pack_start(self.add_command_button, True, True, 0)

        self.configure_button = Gtk.Button(label="✎ Configure")
        self.configure_button.connect("clicked", self.on_configure)
        self.configure_button.get_style_context().add_class("btn-tool")
        tools.pack_start(self.configure_button, True, True, 0)

        self.up_button = Gtk.Button(label="↑ Up")
        self.up_button.connect("clicked", self.on_up)
        self.up_button.get_style_context().add_class("btn-tool")
        tools.pack_start(self.up_button, True, True, 0)

        self.down_button = Gtk.Button(label="↓ Down")
        self.down_button.connect("clicked", self.on_down)
        self.down_button.get_style_context().add_class("btn-tool")
        tools.pack_start(self.down_button, True, True, 0)

        self.delete_button = Gtk.Button(label="🗑 Delete")
        self.delete_button.connect("clicked", self.on_delete)
        self.delete_button.get_style_context().add_class("btn-danger-subtle")
        tools.pack_start(self.delete_button, True, True, 0)

        bottom_box.pack_start(tools, False, False, 0)

        hint = Gtk.Label(
            label="Tip: Double-click any command to configure its details."
        )
        hint.set_xalign(0.5)
        hint.get_style_context().add_class("dim-label")
        hint.get_style_context().add_class("form-card-desc")
        bottom_box.pack_start(hint, False, False, 0)

        page.pack_start(bottom_box, False, False, 0)
        return page

    def _build_editor_page(self) -> Gtk.Box:
        """Build the stacked page that edits one selected command."""
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        header.get_style_context().add_class("breadcrumb-bar")

        self.back_to_commands_button = Gtk.Button(label="‹ Commands")
        self.back_to_commands_button.connect(
            "clicked", self.on_back_to_commands
        )
        self.back_to_commands_button.get_style_context().add_class("btn-tool")
        header.pack_start(self.back_to_commands_button, False, False, 0)

        sep = Gtk.Label(label="›")
        sep.get_style_context().add_class("dim-label")
        header.pack_start(sep, False, False, 0)

        self.editor_header = Gtk.Label(label="Configure Entry")
        self.editor_header.set_xalign(0)
        self.editor_header.get_style_context().add_class("breadcrumb-active")
        header.pack_start(self.editor_header, True, True, 0)
        page.pack_start(header, False, False, 0)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_propagate_natural_width(False)
        scroll.set_propagate_natural_height(False)
        scroll.get_style_context().add_class("content-card-frame")

        self.form = CommandForm()
        scroll.add(self.form)
        page.pack_start(scroll, True, True, 0)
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

        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)

        folder_icon = Gtk.Label(label="📁")
        box.pack_start(folder_icon, False, False, 0)

        name = Gtk.Label(label=category)
        name.set_xalign(0)
        name.get_style_context().add_class("category-title")
        box.pack_start(name, True, True, 0)

        delete = Gtk.Button(label="Delete")
        delete.connect("clicked", self.on_delete_category, row)
        delete.set_sensitive(find_name([category], DEFAULT_CATEGORY) is None)
        delete.set_tooltip_text(f"Delete {category}")
        delete.get_style_context().add_class("btn-danger-subtle")
        row.delete_button = delete

        arrow = Gtk.Label(label="›")
        arrow.get_style_context().add_class("dim-label")

        count = count_commands(self.commands, category)
        count_label = Gtk.Label(
            label=f"{count} command{'s' if count != 1 else ''}"
        )
        count_label.set_xalign(1)
        count_label.get_style_context().add_class("badge-count")

        box.pack_end(delete, False, False, 0)
        box.pack_end(arrow, False, False, 0)
        box.pack_end(count_label, False, False, 0)

        box.set_margin_start(10)
        box.set_margin_end(10)
        box.set_margin_top(6)
        box.set_margin_bottom(6)
        row.add(box)

        self.category_listbox.add(row)
        self.category_rows.append(row)

    def _add_placeholder_row(self) -> None:
        """Show a styled hint when the open category has no commands."""
        row = Gtk.ListBoxRow()
        row.set_selectable(False)
        row.set_activatable(False)

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        card.get_style_context().add_class("empty-card")

        title = Gtk.Label(label="No commands in this category yet")
        title.get_style_context().add_class("empty-card-title")
        subtitle = Gtk.Label(
            label="Click '+ Add' below to create your first command."
        )
        subtitle.get_style_context().add_class("empty-card-subtitle")

        card.pack_start(title, False, False, 0)
        card.pack_start(subtitle, False, False, 0)
        card.set_margin_start(16)
        card.set_margin_end(16)
        card.set_margin_top(16)
        card.set_margin_bottom(16)

        row.add(card)
        self.listbox.add(row)

    def _add_row(self, command: Command) -> None:
        """Add one command row with title, badges, and monospace snippet."""
        row = Gtk.ListBoxRow()
        row.command = command
        row.set_activatable(False)

        main_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)

        top_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        title = Gtk.Label(label=command.title)
        title.set_xalign(0)
        title.set_line_wrap(True)
        title.get_style_context().add_class("command-title")
        top_box.pack_start(title, True, True, 0)

        kind_badge = Gtk.Label(label="URL" if command.is_url else "CLI")
        kind_badge.get_style_context().add_class("badge")
        kind_badge.get_style_context().add_class(
            "badge-url" if command.is_url else "badge-cli"
        )
        top_box.pack_end(kind_badge, False, False, 0)
        main_box.pack_start(top_box, False, False, 0)

        first_line = (command.command or "").strip().splitlines()
        snippet_text = first_line[0] if first_line else ""
        snippet_label = Gtk.Label(label=snippet_text)
        snippet_label.set_xalign(0)
        snippet_label.set_ellipsize(Pango.EllipsizeMode.END)
        snippet_label.set_max_width_chars(65)
        snippet_label.get_style_context().add_class("snippet-preview")
        snippet_label.set_visible(bool(snippet_text))
        main_box.pack_start(snippet_label, False, False, 0)

        description = Gtk.Label(label=command.description)
        description.set_xalign(0)
        description.set_line_wrap(True)
        description.set_max_width_chars(60)
        description.get_style_context().add_class("dim-label")
        main_box.pack_start(description, False, False, 0)

        main_box.set_margin_start(10)
        main_box.set_margin_end(10)
        main_box.set_margin_top(6)
        main_box.set_margin_bottom(6)

        row.title_label = title
        row.kind_badge = kind_badge
        row.snippet_label = snippet_label
        row.description_label = description
        row.add(main_box)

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
        self._update_category_sensitivity()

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
            if hasattr(self, "command_count_badge"):
                self.command_count_badge.set_visible(False)
            self.listbox.show_all()
            self.form.load(None)
            self._updating = False
            self._update_command_sensitivity()
            return

        self.command_header.set_text(f"Commands in {self.selected_category}")
        visible = commands_in(self.commands, self.selected_category)
        if hasattr(self, "command_count_badge"):
            count = len(visible)
            self.command_count_badge.set_text(
                f"{count} command{'s' if count != 1 else ''}"
            )
            self.command_count_badge.set_visible(True)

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
        if hasattr(row, "kind_badge"):
            is_url = row.command.is_url
            row.kind_badge.set_text("URL" if is_url else "CLI")
            ctx = row.kind_badge.get_style_context()
            ctx.remove_class("badge-cli")
            ctx.remove_class("badge-url")
            ctx.add_class("badge-url" if is_url else "badge-cli")
        if hasattr(row, "snippet_label"):
            first_line = (row.command.command or "").strip().splitlines()
            snippet_text = first_line[0] if first_line else ""
            row.snippet_label.set_text(snippet_text)
            row.snippet_label.set_visible(bool(snippet_text))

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

    def _update_category_sensitivity(self) -> None:
        """Enable category moves only when the selection allows them."""
        row = self.category_listbox.get_selected_row()
        index = row.get_index() if row is not None else None
        count = len(self.categories)
        self.category_up_button.set_sensitive(index is not None and index > 0)
        self.category_down_button.set_sensitive(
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

    def on_category_row_selected(
        self, _listbox: Gtk.ListBox, _row: Gtk.ListBoxRow | None
    ) -> None:
        """Refresh the move buttons when the highlighted category changes."""
        if self._updating:
            return
        self._update_category_sensitivity()

    def on_category_up(self, _button: Gtk.Button) -> None:
        """Move the selected category one position earlier."""
        self._move_category(-1)

    def on_category_down(self, _button: Gtk.Button) -> None:
        """Move the selected category one position later."""
        self._move_category(1)

    def _move_category(self, delta: int) -> None:
        """Swap the selected category with its neighbor in the registry."""
        row = self.category_listbox.get_selected_row()
        category = getattr(row, "category", None)
        if category is None:
            return
        if not move_category(self.categories, category, delta):
            return
        stored = find_name(self.categories, category)
        self._rebuild_categories(select_category=stored)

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
        self._update_category_sensitivity()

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
