#!/usr/bin/env python3
"""
Quick Help Center for XFCE.
Requires GTK 3 / PyGObject. Searches a local JSON command database.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Pango", "1.0")
from gi.repository import Gtk, Gdk, GLib, Pango

APP_DIR = Path.home() / ".local/share/quick-help"
DATA_FILE = APP_DIR / "commands.json"
WINDOW_WIDTH = 900
WINDOW_HEIGHT = 590


class QuickHelp(Gtk.Window):
    def __init__(self):
        super().__init__(title="Quick Help Center")
        self.set_default_size(WINDOW_WIDTH, WINDOW_HEIGHT)
        self.set_size_request(WINDOW_WIDTH, WINDOW_HEIGHT)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_keep_above(True)
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        self.set_border_width(14)
        self.connect("key-press-event", self.on_key_press)

        # Fix window size to prevent resizing when content grows
        geometry = Gdk.Geometry()
        geometry.min_width = WINDOW_WIDTH
        geometry.min_height = WINDOW_HEIGHT
        geometry.max_width = WINDOW_WIDTH
        geometry.max_height = WINDOW_HEIGHT
        self.set_geometry_hints(
            self,
            geometry,
            Gdk.WindowHints.MIN_SIZE | Gdk.WindowHints.MAX_SIZE
        )
        self.set_resizable(False)

        self.items = self.load_items()
        self.current_item = None
        self.active_category = None

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.add(root)

        heading = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        title = Gtk.Label()
        title.set_markup("<span size='x-large' weight='bold'>Quick Help Center</span>")
        title.set_xalign(0)
        heading.pack_start(title, True, True, 0)

        hint = Gtk.Label(label="F1  ·  Esc to close")
        hint.get_style_context().add_class("dim-label")
        heading.pack_end(hint, False, False, 0)
        root.pack_start(heading, False, False, 0)

        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text("Search all commands, tools, topics, or descriptions…")
        self.search.set_activates_default(False)
        self.search.connect("search-changed", self.on_search_changed)
        root.pack_start(self.search, False, False, 0)

        paned = Gtk.Paned.new(Gtk.Orientation.HORIZONTAL)
        paned.set_position(390)
        root.pack_start(paned, True, True, 0)

        # Left: live results grouped by category.
        results_frame = Gtk.Frame()
        results_frame.set_label("  Commands & Categories  ")
        results_scroll = Gtk.ScrolledWindow()
        results_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        results_scroll.set_propagate_natural_height(False)
        results_scroll.set_propagate_natural_width(False)
        self.results = Gtk.ListBox()
        self.results.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.results.connect("row-selected", self.on_result_selected)
        results_scroll.add(self.results)
        results_frame.add(results_scroll)
        paned.pack1(results_frame, True, False)

        # Right: selected command details.
        detail_frame = Gtk.Frame()
        detail_frame.set_label("  Details  ")
        detail_scroll = Gtk.ScrolledWindow()
        detail_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        detail_scroll.set_propagate_natural_width(False)
        detail_scroll.set_propagate_natural_height(False)
        detail_scroll.set_shadow_type(Gtk.ShadowType.NONE)

        detail_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9)
        detail_box.set_border_width(12)
        detail_scroll.add(detail_box)
        detail_frame.add(detail_scroll)
        paned.pack2(detail_frame, True, False)

        self.detail_title = Gtk.Label()
        self.detail_title.set_xalign(0)
        self.detail_title.set_line_wrap(True)
        self.detail_title.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.detail_title.set_markup("<span size='large' weight='bold'>Select a command</span>")
        detail_box.pack_start(self.detail_title, False, False, 0)

        self.detail_category = Gtk.Label()
        self.detail_category.set_xalign(0)
        self.detail_category.set_line_wrap(True)
        self.detail_category.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.detail_category.get_style_context().add_class("dim-label")
        detail_box.pack_start(self.detail_category, False, False, 0)

        self.description = Gtk.Label(label="Choose an item from the list to see its explanation and usage.")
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

        command_scroll = Gtk.ScrolledWindow()
        command_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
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
        self.open_button.set_no_show_all(True)
        self.open_button.hide()
        self.open_button.connect("clicked", self.open_current_link)
        actions.pack_start(self.open_button, False, False, 0)
        detail_box.pack_end(actions, False, False, 0)

        self.status = Gtk.Label(label=f"{len(self.items)} entries · Local reference")
        self.status.set_xalign(0)
        self.status.get_style_context().add_class("dim-label")
        root.pack_end(self.status, False, False, 0)

        self.apply_css()
        self.populate_results("")
        self.show_all()
        self.open_button.hide()
        self.search.grab_focus()

    def load_items(self):
        try:
            with DATA_FILE.open("r", encoding="utf-8") as f:
                data = json.load(f)
            return data.get("commands", [])
        except (OSError, json.JSONDecodeError) as exc:
            print(f"Could not load {DATA_FILE}: {exc}", file=sys.stderr)
            return []

    def apply_css(self):
        css = b"""
        window {
            background: @theme_bg_color;
        }
        searchentry {
            padding: 7px;
            font-size: 12pt;
        }
        listbox row {
            padding: 9px;
            border-bottom: 1px solid alpha(@theme_fg_color, 0.10);
        }
        listbox row:selected {
            background: @theme_selected_bg_color;
            color: @theme_selected_fg_color;
        }
        .command-title {
            font-size: 14pt;
            font-weight: bold;
        }
        .category-title {
            font-size: 12pt;
            font-weight: bold;
        }
        .category-count {
            font-size: 10pt;
        }
        textview {
            background: alpha(@theme_fg_color, 0.06);
        }
        """
        provider = Gtk.CssProvider()
        provider.load_from_data(css)
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(),
            provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

    def on_search_changed(self, _entry):
        self.populate_results(self.search.get_text())

    def _clear_results(self):
        for child in self.results.get_children():
            self.results.remove(child)

    def _add_header(self, text):
        header = Gtk.ListBoxRow()
        header.set_selectable(False)
        header.set_activatable(False)
        label = Gtk.Label()
        label.set_markup(f"<b>{GLib.markup_escape_text(text)}</b>")
        label.set_xalign(0)
        label.set_margin_top(7)
        label.set_margin_bottom(3)
        label.set_margin_start(8)
        header.add(label)
        self.results.add(header)

    def _add_command_row(self, item):
        row = Gtk.ListBoxRow()
        row.item = item
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        name = Gtk.Label(label=item.get("title", "Untitled"))
        name.set_xalign(0)
        name.set_line_wrap(True)
        name.get_style_context().add_class("command-title")
        desc = Gtk.Label(label=item.get("description", ""))
        desc.set_xalign(0)
        desc.set_line_wrap(True)
        desc.set_max_width_chars(48)
        desc.get_style_context().add_class("dim-label")
        box.pack_start(name, False, False, 0)
        box.pack_start(desc, False, False, 0)
        box.set_margin_start(8)
        box.set_margin_end(8)
        row.add(box)
        self.results.add(row)
        return row

    def _add_category_row(self, category, count):
        row = Gtk.ListBoxRow()
        row.category = category
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        name = Gtk.Label(label=category)
        name.set_xalign(0)
        name.get_style_context().add_class("category-title")
        count_label = Gtk.Label(label=f"{count} command{'s' if count != 1 else ''}")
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

    def _add_back_row(self, category):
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

    def populate_results(self, query):
        self._clear_results()

        q = query.strip().casefold()
        if q:
            matches = []
            for item in self.items:
                searchable = " ".join([
                    item.get("title", ""),
                    item.get("category", ""),
                    item.get("description", ""),
                    item.get("command", ""),
                    item.get("notes", ""),
                    " ".join(item.get("keywords", []))
                ]).casefold()
                if q in searchable:
                    matches.append(item)

            grouped = {}
            for item in matches:
                grouped.setdefault(item.get("category", "Uncategorized"), []).append(item)

            first_item_row = None
            for category, entries in grouped.items():
                self._add_header(category)
                for item in entries:
                    row = self._add_command_row(item)
                    if first_item_row is None:
                        first_item_row = row

            self.results.show_all()
            self.status.set_text(f"{len(matches)} of {len(self.items)} entries")
            if first_item_row:
                self.results.select_row(first_item_row)
            else:
                self.show_empty_details()
            return

        if self.active_category:
            entries = [i for i in self.items if i.get("category", "Uncategorized") == self.active_category]
            self._add_back_row(self.active_category)
            self._add_header(self.active_category)
            first_item_row = None
            for item in entries:
                row = self._add_command_row(item)
                if first_item_row is None:
                    first_item_row = row

            self.results.show_all()
            self.status.set_text(f"{len(entries)} entries in {self.active_category}")
            if first_item_row:
                self.results.select_row(first_item_row)
            else:
                self.show_empty_details()
            return

        categories = {}
        for item in self.items:
            categories.setdefault(item.get("category", "Uncategorized"), []).append(item)

        for category, entries in categories.items():
            self._add_category_row(category, len(entries))

        self.results.show_all()
        self.status.set_text(f"{len(categories)} categories · {len(self.items)} entries")
        self.show_category_prompt()

    def show_category_prompt(self):
        self.current_item = None
        self.detail_title.set_markup("<span size='large' weight='bold'>Browse by category</span>")
        self.detail_category.set_text("")
        self.description.set_text("Pick a category on the left to see its commands, or search above to find anything instantly.")
        self.command_view.get_buffer().set_text("")
        self.notes.set_text("")
        self.copy_button.set_sensitive(False)
        self.open_button.hide()

    def on_result_selected(self, _listbox, row):
        if row is None:
            return
        if getattr(row, "back", False):
            self.active_category = None
            self.search.set_text("")
            self.populate_results("")
            return
        if getattr(row, "category", None):
            self.active_category = row.category
            self.search.set_text("")
            self.populate_results("")
            return
        if not hasattr(row, "item"):
            return
        item = row.item
        self.current_item = item
        self.detail_title.set_markup(
            f"<span size='x-large' weight='bold'>{GLib.markup_escape_text(item.get('title', 'Untitled'))}</span>"
        )
        self.detail_category.set_text(item.get("category", ""))
        self.description.set_text(item.get("description", ""))
        self.command_view.get_buffer().set_text(item.get("command", ""))
        self.notes.set_text(item.get("notes", ""))
        is_url = item.get("kind") == "url"
        self.open_button.set_visible(is_url)
        self.copy_button.set_sensitive(bool(item.get("command")))

    def show_empty_details(self):
        self.current_item = None
        self.detail_title.set_markup("<span size='large' weight='bold'>No matching entries</span>")
        self.detail_category.set_text("")
        self.description.set_text("Try another keyword, command name, category, or tool.")
        self.command_view.get_buffer().set_text("")
        self.notes.set_text("")
        self.copy_button.set_sensitive(False)
        self.open_button.hide()

    def copy_current(self, _button):
        if not self.current_item:
            return
        text = self.current_item.get("command", "")
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clipboard.set_text(text, -1)
        clipboard.store()
        self.status.set_text("Copied to clipboard")

    def open_current_link(self, _button):
        if self.current_item and self.current_item.get("kind") == "url":
            subprocess.Popen(["xdg-open", self.current_item["command"]])

    def on_key_press(self, _widget, event):
        if event.keyval == Gdk.KEY_Escape:
            self.destroy()
            return True
        if event.keyval == Gdk.KEY_f and event.state & Gdk.ModifierType.CONTROL_MASK:
            self.search.grab_focus()
            return True
        return False


def main():
    # Prevent multiple popup instances if F1 is pressed repeatedly.
    lock_path = Path("/tmp/quick-help-center.lock")
    lock_file = open(lock_path, "w")
    try:
        import fcntl
        fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except (ImportError, BlockingIOError):
        return

    if not DATA_FILE.exists():
        print(f"Missing command database: {DATA_FILE}", file=sys.stderr)
        print("Place commands.json beside app.py.", file=sys.stderr)
        return

    app = QuickHelp()
    app.connect("destroy", Gtk.main_quit)
    app.show_all()
    app.open_button.set_visible(bool(app.current_item and app.current_item.get("kind") == "url"))
    Gtk.main()


if __name__ == "__main__":
    main()
