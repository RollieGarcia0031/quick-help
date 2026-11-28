"""Main Quick Help window.

The window has three modes, driven by :meth:`MainWindow.populate_results`:

* **Category browse** (no search, no active category): list categories.
* **Category detail** (no search, active category): list that category's
  commands with a "back" row.
* **Search results** (non-empty search): flat list grouped by category.

The left panel is a ``Gtk.ListBox`` whose rows carry ad-hoc attributes
(``command``, ``category``, ``back``) so the selection handler can tell what
kind of row was clicked.
"""

import subprocess

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Pango", "1.0")

from gi.repository import Gdk, GLib, Gtk, Pango

from .. import settings
from ..core.categories import CommandDatabase
from ..core.models import Command
from ..core.search import group_by_category, search_commands
from ..core.storage import CommandStore, StorageError
from .config_dialog import ConfigDialog
from .styles import apply_css


class MainWindow(Gtk.Window):
    """Top-level window: search box, result list, and detail pane."""

    def __init__(self, store: CommandStore, database: CommandDatabase):
        super().__init__(title=settings.APP_NAME)
        self.store = store
        self.categories = list(database.categories)
        self.commands = list(database.commands)
        # Currently shown command, or None when the detail pane shows help.
        self.current_command: Command | None = None
        # Category being browsed, or None when showing the category overview.
        self.active_category: str | None = None

        self._configure_window()
        self._build_ui()

        apply_css()
        self.populate_results("")
        self.show_all()
        # The "Open link" button only applies to URL entries, so start hidden.
        self.open_button.hide()
        self.search.grab_focus()

    def _configure_window(self) -> None:
        """Apply fixed size, centering, and window-level key handling."""
        self.set_default_size(settings.WINDOW_WIDTH, settings.WINDOW_HEIGHT)
        self.set_size_request(settings.WINDOW_WIDTH, settings.WINDOW_HEIGHT)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_keep_above(True)
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        self.set_border_width(14)
        self.connect("key-press-event", self.on_key_press)

        # Pin both min and max size to the same values so the window cannot
        # be resized by the window manager.
        geometry = Gdk.Geometry()
        geometry.min_width = settings.WINDOW_WIDTH
        geometry.min_height = settings.WINDOW_HEIGHT
        geometry.max_width = settings.WINDOW_WIDTH
        geometry.max_height = settings.WINDOW_HEIGHT
        self.set_geometry_hints(
            self,
            geometry,
            Gdk.WindowHints.MIN_SIZE | Gdk.WindowHints.MAX_SIZE,
        )
        self.set_resizable(False)

    def _build_ui(self) -> None:
        """Construct the heading, search entry, paned body, and status bar."""
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.add(root)

        root.pack_start(self._build_heading(), False, False, 0)

        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text(
            "Search all commands, tools, topics, or descriptions…"
        )
        self.search.set_activates_default(False)
        self.search.connect("search-changed", self.on_search_changed)
        root.pack_start(self.search, False, False, 0)

        # Horizontal split: results on the left, details on the right.
        paned = Gtk.Paned.new(Gtk.Orientation.HORIZONTAL)
        paned.set_position(390)
        root.pack_start(paned, True, True, 0)
        paned.pack1(self._build_results_panel(), True, False)
        paned.pack2(self._build_detail_panel(), True, False)

        self.status = Gtk.Label(
            label=f"{len(self.commands)} entries · Local reference"
        )
        self.status.set_xalign(0)
        self.status.get_style_context().add_class("dim-label")
        root.pack_end(self.status, False, False, 0)

    def _build_heading(self) -> Gtk.Box:
        """Build the app title plus the hint and Configure button."""
        heading = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)

        title = Gtk.Label()
        title.set_markup(
            f"<span size='x-large' weight='bold'>{settings.APP_NAME}</span>"
        )
        title.set_xalign(0)
        heading.pack_start(title, True, True, 0)

        hint = Gtk.Label(label="F1  ·  Esc to close")
        hint.get_style_context().add_class("dim-label")
        heading.pack_end(hint, False, False, 0)

        self.config_button = Gtk.Button(label="Configure")
        self.config_button.set_tooltip_text(
            "Add, edit, reorder, or delete entries (Ctrl+,)"
        )
        self.config_button.connect("clicked", self.open_config)
        heading.pack_end(self.config_button, False, False, 0)
        return heading

    def _build_results_panel(self) -> Gtk.Frame:
        """Build the scrollable list of categories or commands."""
        frame = Gtk.Frame()
        frame.set_label("  Commands & Categories  ")

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroll.set_propagate_natural_height(False)
        scroll.set_propagate_natural_width(False)

        self.results = Gtk.ListBox()
        self.results.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.results.connect("row-selected", self.on_result_selected)
        scroll.add(self.results)
        frame.add(scroll)
        return frame

    def _build_detail_panel(self) -> Gtk.Frame:
        """Build the read-only detail pane for the selected entry."""
        frame = Gtk.Frame()
        frame.set_label("  Details  ")

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_propagate_natural_width(False)
        scroll.set_propagate_natural_height(False)
        scroll.set_shadow_type(Gtk.ShadowType.NONE)

        detail_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9)
        detail_box.set_border_width(12)
        scroll.add(detail_box)
        frame.add(scroll)

        self.detail_title = Gtk.Label()
        self.detail_title.set_xalign(0)
        self.detail_title.set_line_wrap(True)
        self.detail_title.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.detail_title.set_markup(
            "<span size='large' weight='bold'>Select a command</span>"
        )
        detail_box.pack_start(self.detail_title, False, False, 0)

        self.detail_category = Gtk.Label()
        self.detail_category.set_xalign(0)
        self.detail_category.set_line_wrap(True)
        self.detail_category.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.detail_category.get_style_context().add_class("dim-label")
        detail_box.pack_start(self.detail_category, False, False, 0)

        self.description = Gtk.Label(
            label="Choose an item from the list to see its explanation and usage."
        )
        self.description.set_xalign(0)
        self.description.set_yalign(0)
        self.description.set_line_wrap(True)
        self.description.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.description.set_selectable(True)
        detail_box.pack_start(self.description, False, False, 0)

        command_label = Gtk.Label()
        command_label.set_markup("<b>Command / Link</b>")
        command_label.set_xalign(0)
        detail_box.pack_start(command_label, False, False, 0)

        # Read-only text view so long commands wrap and stay selectable.
        command_scroll = Gtk.ScrolledWindow()
        command_scroll.set_policy(
            Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC
        )
        command_scroll.set_min_content_height(105)
        command_scroll.set_propagate_natural_width(False)
        command_scroll.set_propagate_natural_height(False)
        self.command_view = Gtk.TextView()
        self.command_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.command_view.set_editable(False)
        self.command_view.set_cursor_visible(False)
        self.command_view.set_monospace(True)
        self.command_view.set_left_margin(8)
        self.command_view.set_right_margin(8)
        self.command_view.set_top_margin(8)
        self.command_view.set_bottom_margin(8)
        command_scroll.add(self.command_view)
        detail_box.pack_start(command_scroll, False, True, 0)

        notes_label = Gtk.Label()
        notes_label.set_markup("<b>Notes</b>")
        notes_label.set_xalign(0)
        detail_box.pack_start(notes_label, False, False, 0)

        self.notes = Gtk.Label(label="")
        self.notes.set_xalign(0)
        self.notes.set_yalign(0)
        self.notes.set_line_wrap(True)
        self.notes.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.notes.set_selectable(True)
        detail_box.pack_start(self.notes, True, True, 0)

        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.copy_button = Gtk.Button(label="Copy")
        self.copy_button.set_sensitive(False)
        self.copy_button.connect("clicked", self.copy_current)
        actions.pack_start(self.copy_button, False, False, 0)

        self.open_button = Gtk.Button(label="Open link")
        # no_show_all keeps show_all() from revealing this URL-only button.
        self.open_button.set_no_show_all(True)
        self.open_button.hide()
        self.open_button.connect("clicked", self.open_current_link)
        actions.pack_start(self.open_button, False, False, 0)
        detail_box.pack_end(actions, False, False, 0)
        return frame

    def on_search_changed(self, _entry: Gtk.SearchEntry) -> None:
        """Re-render results whenever the query changes."""
        self.populate_results(self.search.get_text())

    def _clear_results(self) -> None:
        """Remove every row from the results list."""
        for child in self.results.get_children():
            self.results.remove(child)

    def _add_header(self, text: str) -> None:
        """Add a non-selectable category heading row."""
        header = Gtk.ListBoxRow()
        header.set_selectable(False)
        header.set_activatable(False)

        label = Gtk.Label()
        # Escape because category names come from user-supplied JSON.
        label.set_markup(f"<b>{GLib.markup_escape_text(text)}</b>")
        label.set_xalign(0)
        label.set_margin_top(7)
        label.set_margin_bottom(3)
        label.set_margin_start(8)
        header.add(label)
        self.results.add(header)

    def _add_command_row(self, command: Command) -> Gtk.ListBoxRow:
        """Add a selectable row for one command; attach it for lookup."""
        row = Gtk.ListBoxRow()
        row.command = command

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        name = Gtk.Label(label=command.title)
        name.set_xalign(0)
        name.set_line_wrap(True)
        name.get_style_context().add_class("command-title")

        description = Gtk.Label(label=command.description)
        description.set_xalign(0)
        description.set_line_wrap(True)
        description.set_max_width_chars(48)
        description.get_style_context().add_class("dim-label")

        box.pack_start(name, False, False, 0)
        box.pack_start(description, False, False, 0)
        box.set_margin_start(8)
        box.set_margin_end(8)
        row.add(box)
        self.results.add(row)
        return row

    def _add_category_row(self, category: str, count: int) -> Gtk.ListBoxRow:
        """Add a selectable row that opens a category."""
        row = Gtk.ListBoxRow()
        row.category = category

        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        name = Gtk.Label(label=category)
        name.set_xalign(0)
        name.get_style_context().add_class("category-title")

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
        row.add(box)
        self.results.add(row)
        return row

    def _add_back_row(self) -> Gtk.ListBoxRow:
        """Add a row that returns from a category to the overview."""
        row = Gtk.ListBoxRow()
        row.back = True

        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        arrow = Gtk.Label(label="‹")
        arrow.get_style_context().add_class("dim-label")
        label = Gtk.Label(label="All categories")
        label.set_xalign(0)
        label.get_style_context().add_class("dim-label")

        box.pack_start(arrow, False, False, 0)
        box.pack_start(label, False, False, 0)
        box.set_margin_start(8)
        box.set_margin_end(8)
        row.add(box)
        self.results.add(row)
        return row

    def populate_results(self, query: str) -> None:
        """Render the left list according to the current query/category state.

        A non-empty query always wins and shows grouped search results. With
        no query, an active category shows its commands, otherwise the
        category overview is shown. The first command row is auto-selected so
        the detail pane is populated immediately.
        """
        self._clear_results()

        # Mode 1: active search overrides category browsing.
        if query.strip():
            matches = search_commands(self.commands, query)
            grouped = group_by_category(matches)
            first_item_row = None
            for category, entries in grouped.items():
                self._add_header(category)
                for command in entries:
                    row = self._add_command_row(command)
                    if first_item_row is None:
                        first_item_row = row

            self.results.show_all()
            self.status.set_text(
                f"{len(matches)} of {len(self.commands)} entries"
            )
            if first_item_row is not None:
                self.results.select_row(first_item_row)
            else:
                self.show_empty_details()
            return

        # Mode 2: browsing a single category.
        if self.active_category:
            entries = [
                command
                for command in self.commands
                if command.category == self.active_category
            ]
            self._add_back_row()
            self._add_header(self.active_category)
            first_item_row = None
            for command in entries:
                row = self._add_command_row(command)
                if first_item_row is None:
                    first_item_row = row

            self.results.show_all()
            self.status.set_text(
                f"{len(entries)} entries in {self.active_category}"
            )
            if first_item_row is not None:
                self.results.select_row(first_item_row)
            else:
                self.show_empty_details()
            return

        # Mode 3: category overview.
        categories = group_by_category(self.commands)
        for category, entries in categories.items():
            self._add_category_row(category, len(entries))

        self.results.show_all()
        self.status.set_text(
            f"{len(categories)} categories · {len(self.commands)} entries"
        )
        self.show_category_prompt()

    def show_category_prompt(self) -> None:
        """Reset the detail pane to the "browse by category" hint."""
        self.current_command = None
        self.detail_title.set_markup(
            "<span size='large' weight='bold'>Browse by category</span>"
        )
        self.detail_category.set_text("")
        self.description.set_text(
            "Pick a category on the left to see its commands, "
            "or search above to find anything instantly."
        )
        self.command_view.get_buffer().set_text("")
        self.notes.set_text("")
        self.copy_button.set_sensitive(False)
        self.open_button.hide()

    def on_result_selected(
        self, _listbox: Gtk.ListBox, row: Gtk.ListBoxRow | None
    ) -> None:
        """Dispatch a selection to back, category, or command handling."""
        if row is None:
            return
        # "Back" row: leave category browsing.
        if getattr(row, "back", False):
            self.active_category = None
            self.search.set_text("")
            self.populate_results("")
            return
        # Category row: enter that category.
        if getattr(row, "category", None):
            self.active_category = row.category
            self.search.set_text("")
            self.populate_results("")
            return

        command = getattr(row, "command", None)
        if command is None:
            return

        # Command row: fill the detail pane. Escape user text before markup.
        self.current_command = command
        self.detail_title.set_markup(
            "<span size='x-large' weight='bold'>"
            f"{GLib.markup_escape_text(command.title)}</span>"
        )
        self.detail_category.set_text(command.category)
        self.description.set_text(command.description)
        self.command_view.get_buffer().set_text(command.command)
        self.notes.set_text(command.notes)
        self.open_button.set_visible(command.is_url)
        self.copy_button.set_sensitive(bool(command.command))

    def show_empty_details(self) -> None:
        """Show a "no matches" message and disable command actions."""
        self.current_command = None
        self.detail_title.set_markup(
            "<span size='large' weight='bold'>No matching entries</span>"
        )
        self.detail_category.set_text("")
        self.description.set_text(
            "Try another keyword, command name, category, or tool."
        )
        self.command_view.get_buffer().set_text("")
        self.notes.set_text("")
        self.copy_button.set_sensitive(False)
        self.open_button.hide()

    def copy_current(self, _button: Gtk.Button) -> None:
        """Copy the selected entry's command/link to the clipboard."""
        if self.current_command is None:
            return
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clipboard.set_text(self.current_command.command, -1)
        # store() makes the contents persist after the app exits.
        clipboard.store()
        self.status.set_text("Copied to clipboard")

    def open_current_link(self, _button: Gtk.Button) -> None:
        """Open the selected URL in the user's default browser."""
        if self.current_command is not None and self.current_command.is_url:
            subprocess.Popen(["xdg-open", self.current_command.command])

    def open_config(self, _button: Gtk.Button | None) -> None:
        """Run the Configure dialog and persist changes on OK.

        The dialog edits cloned commands; the main window only writes to disk
        after the user confirms, keeping I/O out of the dialog.
        """
        dialog = ConfigDialog(self, self.commands)
        response = dialog.run()
        commands = (
            dialog.get_commands()
            if response == Gtk.ResponseType.OK
            else None
        )
        dialog.destroy()

        if commands is None:
            return

        database = CommandDatabase(
            categories=self.categories,
            commands=commands,
        )
        try:
            self.store.save(database)
        except StorageError as exc:
            self._show_error("Could not save commands.json", str(exc))
            return

        self.set_commands(database)
        self.status.set_text("Saved changes")

    def set_commands(self, database: CommandDatabase) -> None:
        """Replace the in-memory data and reset to the category overview."""
        self.categories = list(database.categories)
        self.commands = list(database.commands)
        self.active_category = None
        self.current_command = None
        if self.search.get_text():
            self.search.set_text("")
        self.populate_results("")

    def _show_error(self, text: str, detail: str) -> None:
        """Display a modal error dialog with primary and secondary text."""
        dialog = Gtk.MessageDialog(
            transient_for=self,
            modal=True,
            message_type=Gtk.MessageType.ERROR,
            buttons=Gtk.ButtonsType.OK,
            text=text,
        )
        dialog.format_secondary_text(detail)
        dialog.run()
        dialog.destroy()

    def on_key_press(self, _widget: Gtk.Widget, event: Gdk.EventKey) -> bool:
        """Handle app-wide shortcuts: Esc, Ctrl+F, and Ctrl+,."""
        if event.keyval == Gdk.KEY_Escape:
            self.destroy()
            return True
        if event.keyval == Gdk.KEY_f and event.state & Gdk.ModifierType.CONTROL_MASK:
            self.search.grab_focus()
            return True
        if (
            event.keyval == Gdk.KEY_comma
            and event.state & Gdk.ModifierType.CONTROL_MASK
        ):
            self.open_config(None)
            return True
        return False
