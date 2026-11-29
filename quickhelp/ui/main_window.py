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
from ..core.categories import (
    CommandDatabase,
    commands_in,
    count_commands,
    merge_categories,
)
from ..core.models import Command
from ..core.search import (
    RegexTimeout,
    match_spans,
    ranked_groups,
    search_commands,
)
from ..core.storage import CommandStore, StorageError
from .config_dialog import ConfigDialog
from .styles import apply_css


def highlight_markup(text: str, query: str) -> str:
    """Return text escaped for Pango markup, highlighting query matches."""
    if not text:
        return ""
    if not query.strip():
        return GLib.markup_escape_text(text)

    try:
        spans = match_spans(text, query)
    except RegexTimeout:
        # Highlighting is optional; never let a slow regex block the results.
        return GLib.markup_escape_text(text)

    parts: list[str] = []
    last_end = 0
    for start, end in spans:
        if start > last_end:
            parts.append(GLib.markup_escape_text(text[last_end:start]))
        matched_str = text[start:end]
        parts.append(
            f"<span weight='heavy'><u>{GLib.markup_escape_text(matched_str)}</u></span>"
        )
        last_end = end
    if last_end < len(text):
        parts.append(GLib.markup_escape_text(text[last_end:]))
    return "".join(parts)


class MainWindow(Gtk.Window):
    """Top-level window: search box, result list, and detail pane."""

    def __init__(self, store: CommandStore, database: CommandDatabase):
        super().__init__(title=settings.APP_NAME)
        self.store = store
        self.commands = list(database.commands)
        self.categories = merge_categories(database.categories, self.commands)
        # Currently shown command, or None when the detail pane shows help.
        self.current_command: Command | None = None
        # Category being browsed, or None when showing the category overview.
        self.active_category: str | None = None
        # Guards against re-entrant rebuilds while results are being rendered.
        self._updating = False
        # Coalesces deferred navigation triggered from row-selected.
        self._pending_navigation = False
        self._navigation_source_id: int | None = None
        self._copy_timeout_id: int | None = None

        self._configure_window()
        self._build_ui()

        apply_css()
        self.populate_results("")
        self.show_all()
        # The "Open link" button only applies to URL entries, so start hidden.
        self.open_button.hide()
        self.search.grab_focus()
        self.connect("destroy", self._on_destroy)

    def _configure_window(self) -> None:
        """Apply fixed size, centering, and window-level key handling."""
        self.set_default_size(settings.WINDOW_WIDTH, settings.WINDOW_HEIGHT)
        self.set_size_request(settings.WINDOW_WIDTH, settings.WINDOW_HEIGHT)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_keep_above(True)
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        self.set_border_width(14)
        self.connect("key-press-event", self.on_key_press)

        # Pin both min and max size so the window cannot be resized.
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
            "Search titles, tags, commands…  re:regex  tag:name  (↓ navigate, Enter copy)"
        )
        self.search.set_tooltip_text(
            "All words must match. Use \"quoted phrases\", re:pattern (or "
            "/pattern/i) for regex, and tag:name to filter by tag."
        )
        self.search.set_activates_default(False)
        self.search.connect("search-changed", self.on_search_changed)
        self.search.connect("key-press-event", self.on_search_key_press)
        root.pack_start(self.search, False, False, 0)

        # Horizontal split: results on the left, details on the right.
        paned = Gtk.Paned.new(Gtk.Orientation.HORIZONTAL)
        paned.set_position(410)
        root.pack_start(paned, True, True, 0)
        paned.pack1(self._build_results_panel(), True, False)
        paned.pack2(self._build_detail_panel(), True, False)

        # Bottom bar: status on left, hints on right
        bottom_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.status = Gtk.Label(
            label=f"{len(self.commands)} entries · Local reference"
        )
        self.status.set_xalign(0)
        self.status.get_style_context().add_class("dim-label")
        bottom_bar.pack_start(self.status, True, True, 0)

        shortcuts_hint = Gtk.Label(label="↵ Copy   ↓ Browse   Ctrl+F Search   Esc Close")
        shortcuts_hint.get_style_context().add_class("dim-label")
        shortcuts_hint.get_style_context().add_class("category-count")
        bottom_bar.pack_end(shortcuts_hint, False, False, 0)

        root.pack_end(bottom_bar, False, False, 0)

    def _build_heading(self) -> Gtk.Box:
        """Build the app title plus the hint and Configure button."""
        heading = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)

        title = Gtk.Label()
        title.set_markup(
            f"<span size='x-large' weight='bold'>{settings.APP_NAME}</span>"
        )
        title.set_xalign(0)
        heading.pack_start(title, True, True, 0)

        hint = Gtk.Label(label="F1 Quick Toggle")
        hint.get_style_context().add_class("dim-label")
        heading.pack_end(hint, False, False, 0)

        self.config_button = Gtk.Button(label="Configure")
        self.config_button.set_tooltip_text(
            "Manage categories and commands (Ctrl+,)"
        )
        self.config_button.connect("clicked", self.open_config)
        heading.pack_end(self.config_button, False, False, 0)
        return heading

    def _build_results_panel(self) -> Gtk.Frame:
        """Build the scrollable list of categories or commands."""
        frame = Gtk.Frame()
        frame.set_shadow_type(Gtk.ShadowType.IN)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroll.set_propagate_natural_height(False)
        scroll.set_propagate_natural_width(False)

        self.results = Gtk.ListBox()
        self.results.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self._row_selected_id = self.results.connect(
            "row-selected", self.on_result_selected
        )
        scroll.add(self.results)
        frame.add(scroll)
        return frame

    def _build_detail_panel(self) -> Gtk.Frame:
        """Build the clean detail pane for the selected entry."""
        frame = Gtk.Frame()
        frame.set_shadow_type(Gtk.ShadowType.IN)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_propagate_natural_width(False)
        scroll.set_propagate_natural_height(False)
        scroll.set_shadow_type(Gtk.ShadowType.NONE)

        self.detail_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.detail_box.set_border_width(14)
        scroll.add(self.detail_box)
        frame.add(scroll)

        # 1. Header: Title
        self.detail_title = Gtk.Label()
        self.detail_title.set_xalign(0)
        self.detail_title.set_line_wrap(True)
        self.detail_title.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.detail_title.set_markup(
            "<span size='large' weight='bold'>Select a command</span>"
        )
        self.detail_box.pack_start(self.detail_title, False, False, 0)

        # 2. Metadata bar: Category badge, Kind badge, and Keywords container
        self.metadata_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        
        self.detail_category = Gtk.Label()
        self.detail_category.set_xalign(0)
        self.detail_category.get_style_context().add_class("badge")
        self.detail_category.get_style_context().add_class("badge-cat")
        self.metadata_bar.pack_start(self.detail_category, False, False, 0)

        self.detail_kind_badge = Gtk.Label(label="CLI")
        self.detail_kind_badge.get_style_context().add_class("badge")
        self.detail_kind_badge.get_style_context().add_class("badge-cli")
        self.metadata_bar.pack_start(self.detail_kind_badge, False, False, 0)

        self.keywords_container = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self.metadata_bar.pack_start(self.keywords_container, False, False, 0)

        self.detail_box.pack_start(self.metadata_bar, False, False, 0)

        # 3. Action bar: Prominent Copy & Open Link buttons
        self.actions_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.copy_button = Gtk.Button(label="📋 Copy Command")
        self.copy_button.get_style_context().add_class("action-primary")
        self.copy_button.set_sensitive(False)
        self.copy_button.connect("clicked", self.copy_current)
        self.actions_bar.pack_start(self.copy_button, False, False, 0)

        self.open_button = Gtk.Button(label="↗ Open in Browser")
        self.open_button.get_style_context().add_class("action-secondary")
        self.open_button.set_no_show_all(True)
        self.open_button.hide()
        self.open_button.connect("clicked", self.open_current_link)
        self.actions_bar.pack_start(self.open_button, False, False, 0)

        self.detail_box.pack_start(self.actions_bar, False, False, 0)

        # 4. Description section
        self.desc_header = Gtk.Label()
        self.desc_header.set_markup("<b>Description</b>")
        self.desc_header.set_xalign(0)
        self.detail_box.pack_start(self.desc_header, False, False, 0)

        self.description = Gtk.Label(
            label="Choose an item from the list to see its explanation and usage."
        )
        self.description.set_xalign(0)
        self.description.set_yalign(0)
        self.description.set_line_wrap(True)
        self.description.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.description.set_selectable(True)
        self.detail_box.pack_start(self.description, False, False, 0)

        # 5. Code / Command box
        self.cmd_header = Gtk.Label()
        self.cmd_header.set_markup("<b>Command / Snippet</b>")
        self.cmd_header.set_xalign(0)
        self.detail_box.pack_start(self.cmd_header, False, False, 0)

        code_frame = Gtk.Frame()
        code_frame.get_style_context().add_class("code-container")
        code_frame.set_shadow_type(Gtk.ShadowType.NONE)

        command_scroll = Gtk.ScrolledWindow()
        command_scroll.set_policy(
            Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC
        )
        command_scroll.set_min_content_height(90)
        command_scroll.set_propagate_natural_width(False)
        command_scroll.set_propagate_natural_height(False)

        self.command_view = Gtk.TextView()
        self.command_view.get_style_context().add_class("code-view")
        self.command_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.command_view.set_editable(False)
        self.command_view.set_cursor_visible(False)
        self.command_view.set_monospace(True)
        self.command_view.set_left_margin(10)
        self.command_view.set_right_margin(10)
        self.command_view.set_top_margin(10)
        self.command_view.set_bottom_margin(10)
        command_scroll.add(self.command_view)
        code_frame.add(command_scroll)
        self.detail_box.pack_start(code_frame, False, True, 0)

        # 6. Usage notes callout card
        self.notes_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.notes_card.get_style_context().add_class("notes-card")

        notes_header = Gtk.Label()
        notes_header.set_markup("<b>💡 Notes &amp; Tips</b>")
        notes_header.set_xalign(0)
        self.notes_card.pack_start(notes_header, False, False, 0)

        self.notes = Gtk.Label(label="")
        self.notes.set_xalign(0)
        self.notes.set_yalign(0)
        self.notes.set_line_wrap(True)
        self.notes.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.notes.set_selectable(True)
        self.notes_card.pack_start(self.notes, True, True, 0)
        self.detail_box.pack_start(self.notes_card, False, False, 0)

        return frame

    def on_search_changed(self, _entry: Gtk.SearchEntry) -> None:
        """Re-render results whenever the query changes."""
        self.populate_results(self.search.get_text())

    def on_search_key_press(self, _widget: Gtk.Widget, event: Gdk.EventKey) -> bool:
        """Quick keyboard handling from the search entry."""
        # Down Arrow: jump focus into results list
        if event.keyval == Gdk.KEY_Down:
            rows = [
                row for row in self.results.get_children()
                if getattr(row, "command", None) or getattr(row, "category", None) or getattr(row, "back", False)
            ]
            if rows:
                selected = self.results.get_selected_row()
                target = rows[0]
                if selected in rows:
                    idx = rows.index(selected)
                    if idx + 1 < len(rows):
                        target = rows[idx + 1]
                self.results.select_row(target)
                target.grab_focus()
                return True

        # Enter / Return: copy or open current selected item
        if event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            if self.current_command is not None:
                if self.current_command.is_url and not self.current_command.command:
                    self.open_current_link(None)
                else:
                    self.copy_current(None)
                return True

        # Esc: if query has text, clear query first
        if event.keyval == Gdk.KEY_Escape:
            if self.search.get_text():
                self.search.set_text("")
                return True

        return False

    def _clear_results(self) -> None:
        """Remove every row from the results list safely."""
        self.results.unselect_all()
        self.results.handler_block(self._row_selected_id)
        try:
            for child in self.results.get_children():
                self.results.remove(child)
        finally:
            self.results.handler_unblock(self._row_selected_id)

    def _add_header(self, text: str, count: int | None = None) -> None:
        """Add a non-selectable category heading row with optional item count."""
        header = Gtk.ListBoxRow()
        header.set_selectable(False)
        header.set_activatable(False)

        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        box.get_style_context().add_class("header-row")

        label = Gtk.Label()
        label.set_markup(f"<span weight='bold'>{GLib.markup_escape_text(text)}</span>")
        label.set_xalign(0)
        label.get_style_context().add_class("header-title")
        box.pack_start(label, True, True, 0)

        if count is not None:
            count_badge = Gtk.Label(label=f"{count}")
            count_badge.get_style_context().add_class("badge-count")
            box.pack_end(count_badge, False, False, 0)

        header.add(box)
        self.results.add(header)

    def _add_command_row(self, command: Command, query: str = "") -> Gtk.ListBoxRow:
        """Add a rich selectable row for one command with snippet preview."""
        row = Gtk.ListBoxRow()
        row.command = command

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)

        # Header: Title + Kind Badge
        header_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        name = Gtk.Label()
        if query.strip():
            name.set_markup(highlight_markup(command.title, query))
        else:
            name.set_markup(f"<span weight='bold'>{GLib.markup_escape_text(command.title)}</span>")
        name.set_xalign(0)
        name.set_line_wrap(True)
        name.get_style_context().add_class("command-title")
        header_box.pack_start(name, True, True, 0)

        kind_badge = Gtk.Label(label="URL" if command.is_url else "CLI")
        kind_badge.get_style_context().add_class("badge")
        kind_badge.get_style_context().add_class("badge-url" if command.is_url else "badge-cli")
        header_box.pack_end(kind_badge, False, False, 0)
        box.pack_start(header_box, False, False, 0)

        # Command Snippet Preview (single-line monospace)
        cmd_text = command.command.strip().replace("\n", "  ;  ")
        if cmd_text:
            snippet_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
            snippet = Gtk.Label()
            if query.strip():
                snippet.set_markup(highlight_markup(cmd_text, query))
            else:
                snippet.set_text(cmd_text)
            snippet.set_xalign(0)
            snippet.set_ellipsize(Pango.EllipsizeMode.END)
            snippet.get_style_context().add_class("snippet-preview")
            snippet_box.pack_start(snippet, False, False, 0)
            box.pack_start(snippet_box, False, False, 0)

        # Description
        if command.description:
            description = Gtk.Label()
            if query.strip():
                description.set_markup(highlight_markup(command.description, query))
            else:
                description.set_text(command.description)
            description.set_xalign(0)
            description.set_line_wrap(True)
            description.set_max_width_chars(52)
            description.get_style_context().add_class("dim-label")
            box.pack_start(description, False, False, 0)

        row.add(box)
        self.results.add(row)
        return row

    def _add_category_row(self, category: str, count: int) -> Gtk.ListBoxRow:
        """Add a selectable row that opens a category."""
        row = Gtk.ListBoxRow()
        row.category = category

        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)

        icon = Gtk.Label(label="📁")
        icon.get_style_context().add_class("dim-label")
        box.pack_start(icon, False, False, 0)

        name = Gtk.Label(label=category)
        name.set_xalign(0)
        name.get_style_context().add_class("category-title")
        box.pack_start(name, True, True, 0)

        count_label = Gtk.Label(
            label=f"{count} {'item' if count == 1 else 'items'}"
        )
        count_label.set_xalign(1)
        count_label.get_style_context().add_class("badge-count")
        box.pack_end(count_label, False, False, 0)

        arrow = Gtk.Label(label="›")
        arrow.get_style_context().add_class("dim-label")
        box.pack_end(arrow, False, False, 0)

        row.add(box)
        self.results.add(row)
        return row

    def _add_back_row(self) -> Gtk.ListBoxRow:
        """Add a row that returns from a category to the overview."""
        row = Gtk.ListBoxRow()
        row.back = True

        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        box.get_style_context().add_class("back-row")

        arrow = Gtk.Label(label="‹")
        arrow.get_style_context().add_class("dim-label")
        label = Gtk.Label(label="All categories")
        label.set_xalign(0)
        label.get_style_context().add_class("dim-label")

        box.pack_start(arrow, False, False, 0)
        box.pack_start(label, False, False, 0)
        row.add(box)
        self.results.add(row)
        return row

    def _add_empty_search_row(
        self,
        query: str,
        title_text: str | None = None,
        hint_text: str | None = None,
        icon_text: str = "🔍",
    ) -> None:
        """Add a friendly empty search placeholder row."""
        row = Gtk.ListBoxRow()
        row.set_selectable(False)
        row.set_activatable(False)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_margin_top(20)
        box.set_margin_bottom(20)

        icon = Gtk.Label()
        icon.set_markup(f"<span size='xx-large'>{icon_text}</span>")
        box.pack_start(icon, False, False, 0)

        if title_text is None:
            title_text = f"No commands found for '{query.strip()}'"
        title = Gtk.Label()
        title.set_markup(f"<b>{GLib.markup_escape_text(title_text)}</b>")
        box.pack_start(title, False, False, 0)

        hint = Gtk.Label(
            label=hint_text
            or "Press Esc to clear search, or browse categories."
        )
        hint.get_style_context().add_class("dim-label")
        box.pack_start(hint, False, False, 0)

        row.add(box)
        self.results.add(row)

    def populate_results(self, query: str) -> None:
        """Rebuild the results list safely."""
        if self._updating:
            return
        self._updating = True
        try:
            self._populate_results(query)
        finally:
            self._updating = False

    def _populate_results(self, query: str) -> None:
        """Render the left list according to the query or category state."""
        self._clear_results()

        # Mode 1: active search
        if query.strip():
            try:
                matches = search_commands(self.commands, query)
            except RegexTimeout:
                # Stay interactive: the user can edit the pattern and retry.
                self._add_empty_search_row(
                    query,
                    title_text="Regex search timed out",
                    hint_text="Simplify the pattern, or remove re: to search literally.",
                    icon_text="⏱",
                )
                self.results.show_all()
                self.status.set_text(
                    "Regex search timed out — simplify the pattern"
                )
                self.show_empty_details(
                    title="Search timed out",
                    hint="The regex took too long. Simplify it, or remove re: to search literally.",
                )
                return
            grouped = ranked_groups(matches, self.categories)
            first_item_row = None

            if not matches:
                self._add_empty_search_row(query)
                self.results.show_all()
                self.status.set_text(f"0 matches for '{query.strip()}'")
                self.show_empty_details()
                return

            for category, entries in grouped.items():
                self._add_header(category, len(entries))
                for command in entries:
                    row = self._add_command_row(command, query)
                    if first_item_row is None:
                        first_item_row = row

            self.results.show_all()
            self.status.set_text(
                f"{len(matches)} matching of {len(self.commands)} total entries"
            )
            if first_item_row is not None:
                self.results.select_row(first_item_row)
                self._show_command_details(first_item_row.command)
            else:
                self.show_empty_details()
            return

        # Mode 2: browsing a single category
        if self.active_category:
            entries = commands_in(self.commands, self.active_category)
            self._add_back_row()
            self._add_header(self.active_category, len(entries))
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
                self._show_command_details(first_item_row.command)
            else:
                self.show_empty_details()
            return

        # Mode 3: category overview
        for category in self.categories:
            self._add_category_row(
                category, count_commands(self.commands, category)
            )

        self.results.show_all()
        self.status.set_text(
            f"{len(self.categories)} categories · {len(self.commands)} entries"
        )
        self.show_category_prompt()

    def show_category_prompt(self) -> None:
        """Reset the detail pane to the welcoming overview guide."""
        self.current_command = None
        self.detail_title.set_markup(
            "<span size='large' weight='bold'>Quick Help Center</span>"
        )
        self.metadata_bar.hide()
        self.actions_bar.hide()
        self.desc_header.hide()
        self.cmd_header.hide()
        self.notes_card.hide()
        self.command_view.get_parent().get_parent().hide()

        welcome_text = (
            "Browse categories on the left or search above to quickly copy "
            "commands, scripts, and tool reference links.\n\n"
            "<b>Keyboard Shortcuts:</b>\n"
            " • <b>↓ / ↑</b> : Navigate items in list\n"
            " • <b>Enter</b> : Copy selected command to clipboard\n"
            " • <b>Ctrl + F</b> : Focus search bar\n"
            " • <b>Esc</b> : Clear search / Close window\n"
            " • <b>Ctrl + ,</b> : Open Configure dialog"
        )
        self.description.set_markup(welcome_text)
        self.command_view.get_buffer().set_text("")
        self.notes.set_text("")
        self.copy_button.set_sensitive(False)
        self.open_button.hide()

    def on_result_selected(
        self, _listbox: Gtk.ListBox, row: Gtk.ListBoxRow | None
    ) -> None:
        """Dispatch a selection to back, category, or command handling."""
        if self._updating or row is None:
            return
        # "Back" row
        if getattr(row, "back", False):
            self.active_category = None
            self._queue_navigation()
            return
        # Category row
        if getattr(row, "category", None):
            self.active_category = row.category
            self._queue_navigation()
            return

        command = getattr(row, "command", None)
        if command is None:
            return

        self._show_command_details(command)

    def _show_command_details(self, command: Command) -> None:
        """Fill the detail pane for ``command``."""
        self.current_command = command
        self.detail_title.set_markup(
            "<span size='x-large' weight='bold'>"
            f"{GLib.markup_escape_text(command.title)}</span>"
        )
        
        # Category badge
        self.detail_category.set_text(command.category)
        
        # Kind badge
        is_url = command.is_url
        self.detail_kind_badge.set_text("🌐 Web Link" if is_url else "⚡ CLI Command")
        ctx = self.detail_kind_badge.get_style_context()
        if is_url:
            ctx.remove_class("badge-cli")
            ctx.add_class("badge-url")
        else:
            ctx.remove_class("badge-url")
            ctx.add_class("badge-cli")

        # Keywords chips
        for child in self.keywords_container.get_children():
            self.keywords_container.remove(child)
        for kw in getattr(command, "keywords", []):
            chip = Gtk.Label(label=f"#{kw}")
            chip.get_style_context().add_class("badge")
            chip.get_style_context().add_class("badge-cat")
            self.keywords_container.pack_start(chip, False, False, 0)
        self.keywords_container.show_all()

        self.metadata_bar.show()
        self.actions_bar.show()
        self.desc_header.show()
        self.cmd_header.show()
        self.command_view.get_parent().get_parent().show()

        # Description
        self.description.set_text(command.description)

        # Code block
        self.command_view.get_buffer().set_text(command.command)

        # Notes
        if command.notes.strip():
            self.notes.set_text(command.notes)
            self.notes_card.show_all()
        else:
            self.notes.set_text("")
            self.notes_card.hide()

        # Action buttons
        self._reset_copy_button_state()
        self.copy_button.set_sensitive(bool(command.command))
        self.open_button.set_visible(is_url)

    def _queue_navigation(self) -> None:
        """Schedule one rebuild once GTK finishes emitting ``row-selected``."""
        if self._pending_navigation:
            return
        self._pending_navigation = True
        self._navigation_source_id = GLib.idle_add(
            self._run_pending_navigation
        )

    def _run_pending_navigation(self) -> bool:
        """Clear search or rebuild the list exactly once."""
        self._navigation_source_id = None
        self._pending_navigation = False
        if self.search.get_text():
            self.search.set_text("")
        else:
            self.populate_results("")
        return GLib.SOURCE_REMOVE

    def _cancel_pending_navigation(self, _widget: Gtk.Widget | None = None) -> None:
        """Drop a queued rebuild so it cannot touch a destroyed window."""
        if self._navigation_source_id is not None:
            GLib.source_remove(self._navigation_source_id)
            self._navigation_source_id = None
        self._pending_navigation = False

    def _on_destroy(self, widget: Gtk.Widget) -> None:
        """Clean up timeouts and signals on window destroy."""
        self._cancel_pending_navigation(widget)
        if self._copy_timeout_id is not None:
            GLib.source_remove(self._copy_timeout_id)
            self._copy_timeout_id = None

    def show_empty_details(
        self,
        title: str = "No matching commands",
        hint: str = "Try another keyword, tool name, or category.",
    ) -> None:
        """Show a 'no matches' or recoverable-error message."""
        self.current_command = None
        self.detail_title.set_markup(
            f"<span size='large' weight='bold'>{GLib.markup_escape_text(title)}</span>"
        )
        self.metadata_bar.hide()
        self.actions_bar.hide()
        self.desc_header.hide()
        self.cmd_header.hide()
        self.notes_card.hide()
        self.command_view.get_parent().get_parent().hide()

        self.description.set_text(hint)
        self.command_view.get_buffer().set_text("")
        self.notes.set_text("")
        self.copy_button.set_sensitive(False)
        self.open_button.hide()

    def _reset_copy_button_state(self) -> None:
        """Restore default copy button label and style."""
        if self._copy_timeout_id is not None:
            GLib.source_remove(self._copy_timeout_id)
            self._copy_timeout_id = None
        self.copy_button.set_label("📋 Copy Command")
        ctx = self.copy_button.get_style_context()
        ctx.remove_class("action-copied")
        ctx.add_class("action-primary")

    def copy_current(self, _button: Gtk.Button | None = None) -> None:
        """Copy the selected entry's command to the clipboard with instant feedback."""
        if self.current_command is None or not self.current_command.command:
            return
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clipboard.set_text(self.current_command.command, -1)
        clipboard.store()
        
        # Instant visual feedback on button
        self.copy_button.set_label("✓ Copied!")
        ctx = self.copy_button.get_style_context()
        ctx.remove_class("action-primary")
        ctx.add_class("action-copied")
        
        if self._copy_timeout_id is not None:
            GLib.source_remove(self._copy_timeout_id)
        self._copy_timeout_id = GLib.timeout_add(1500, self._on_copy_feedback_timeout)

        self.status.set_text("Copied to clipboard")

    def _on_copy_feedback_timeout(self) -> bool:
        """Reset copy button after feedback duration."""
        self._copy_timeout_id = None
        self.copy_button.set_label("📋 Copy Command")
        ctx = self.copy_button.get_style_context()
        ctx.remove_class("action-copied")
        ctx.add_class("action-primary")
        return GLib.SOURCE_REMOVE

    def open_current_link(self, _button: Gtk.Button | None = None) -> None:
        """Open the selected URL in the user's default browser."""
        if self.current_command is not None and self.current_command.is_url:
            subprocess.Popen(["xdg-open", self.current_command.command])

    def open_config(self, _button: Gtk.Button | None = None) -> None:
        """Run the Configure dialog and persist changes on OK."""
        dialog = ConfigDialog(
            self,
            CommandDatabase(categories=self.categories, commands=self.commands),
        )
        response = dialog.run()
        data = dialog.get_data() if response == Gtk.ResponseType.OK else None
        dialog.destroy()

        if data is None:
            return

        try:
            self.store.save(data)
        except StorageError as exc:
            self._show_error("Could not save commands.json", str(exc))
            return

        self.set_commands(data)
        self.status.set_text("Saved changes")

    def set_commands(self, database: CommandDatabase) -> None:
        """Replace the in-memory data and reset to the category overview."""
        self.commands = list(database.commands)
        self.categories = merge_categories(database.categories, self.commands)
        self.active_category = None
        self.current_command = None
        if self.search.get_text():
            self.search.set_text("")
        else:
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
            if self.search.get_text():
                self.search.set_text("")
                return True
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
