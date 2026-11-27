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

        self.config_button = Gtk.Button(label="Configure")
        self.config_button.set_tooltip_text("Add, edit, reorder, or delete entries (Ctrl+,)")
        self.config_button.connect("clicked", self.open_config)
        heading.pack_end(self.config_button, False, False, 0)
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

    def open_config(self, _button):
        dialog = ConfigDialog(self)
        dialog.run()
        dialog.destroy()

    def reload_from(self, entries):
        self.items = [dict(entry) for entry in entries]
        self.active_category = None
        if self.search.get_text():
            self.search.set_text("")
        self.populate_results("")

    def on_key_press(self, _widget, event):
        if event.keyval == Gdk.KEY_Escape:
            self.destroy()
            return True
        if event.keyval == Gdk.KEY_f and event.state & Gdk.ModifierType.CONTROL_MASK:
            self.search.grab_focus()
            return True
        if event.keyval == Gdk.KEY_comma and event.state & Gdk.ModifierType.CONTROL_MASK:
            self.open_config(None)
            return True
        return False


class ConfigDialog(Gtk.Dialog):
    def __init__(self, parent):
        super().__init__(title="Configure Quick Help")
        self.set_transient_for(parent)
        self.set_modal(True)
        self.set_keep_above(True)
        self.set_default_size(980, 660)
        self.set_border_width(12)
        self.add_button("Cancel", Gtk.ResponseType.CANCEL)
        self.add_button("Save", Gtk.ResponseType.OK)
        self.set_default_response(Gtk.ResponseType.OK)
        self.connect("response", self.on_response)

        self.app = parent
        self.entries = [dict(item) for item in parent.items]
        self.rows = []
        self.selected_entry = None
        self.selected_row = None
        self.loading = False
        self.form_widgets = []

        content = self.get_content_area()
        content.set_spacing(10)

        paned = Gtk.Paned.new(Gtk.Orientation.HORIZONTAL)
        paned.set_position(330)
        content.pack_start(paned, True, True, 0)

        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        list_frame = Gtk.Frame(label="  Entries  ")
        list_scroll = Gtk.ScrolledWindow()
        list_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        list_scroll.set_propagate_natural_width(False)
        list_scroll.set_propagate_natural_height(False)
        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.listbox.connect("row-selected", self.on_row_selected)
        list_scroll.add(self.listbox)
        list_frame.add(list_scroll)
        left.pack_start(list_frame, True, True, 0)

        tools = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        for label, callback in (
            ("Add", self.on_add),
            ("Delete", self.on_delete),
            ("Up", self.on_up),
            ("Down", self.on_down),
        ):
            button = Gtk.Button(label=label)
            button.connect("clicked", callback)
            tools.pack_start(button, True, True, 0)
        left.pack_start(tools, False, False, 0)
        paned.pack1(left, True, False)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        form_frame = Gtk.Frame(label="  Entry details  ")
        form_scroll = Gtk.ScrolledWindow()
        form_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        form_scroll.set_propagate_natural_width(False)
        form_scroll.set_propagate_natural_height(False)
        form = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        form.set_border_width(12)
        form_scroll.add(form)
        form_frame.add(form_scroll)
        right.pack_start(form_frame, True, True, 0)
        paned.pack2(right, True, False)

        self.category_entry = self._add_entry(form, "Category")
        self.title_entry = self._add_entry(form, "Title")
        self.description_view = self._add_text(form, "Description", 78)

        type_label = Gtk.Label()
        type_label.set_markup("<b>Type</b>")
        type_label.set_xalign(0)
        form.pack_start(type_label, False, False, 0)
        self.kind_combo = Gtk.ComboBoxText()
        self.kind_combo.append("command", "Command")
        self.kind_combo.append("url", "Link (URL)")
        self.kind_combo.set_active_id("command")
        form.pack_start(self.kind_combo, False, False, 0)
        self.form_widgets.append(self.kind_combo)

        self.command_view = self._add_text(form, "Command / Link", 96, monospace=True)
        self.keywords_entry = self._add_entry(form, "Keywords (comma separated)")
        self.notes_view = self._add_text(form, "Notes", 96)

        self._rebuild(0 if self.entries else None)
        self.show_all()

    def _add_entry(self, box, label):
        caption = Gtk.Label()
        caption.set_markup(f"<b>{GLib.markup_escape_text(label)}</b>")
        caption.set_xalign(0)
        box.pack_start(caption, False, False, 0)
        entry = Gtk.Entry()
        box.pack_start(entry, False, False, 0)
        self.form_widgets.append(entry)
        return entry

    def _add_text(self, box, label, height, monospace=False):
        caption = Gtk.Label()
        caption.set_markup(f"<b>{GLib.markup_escape_text(label)}</b>")
        caption.set_xalign(0)
        box.pack_start(caption, False, False, 0)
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
        self.form_widgets.append(view)
        return view

    def _text(self, view):
        buffer = view.get_buffer()
        return buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), True).strip()

    def _set_text(self, view, text):
        view.get_buffer().set_text(text or "")

    def _add_row(self, entry):
        row = Gtk.ListBoxRow()
        row.entry = entry
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.set_margin_start(8)
        box.set_margin_end(8)
        box.set_margin_top(5)
        box.set_margin_bottom(5)
        title = Gtk.Label(label=entry.get("title") or "Untitled")
        title.set_xalign(0)
        title.set_line_wrap(True)
        category = Gtk.Label(label=entry.get("category") or "Uncategorized")
        category.set_xalign(0)
        category.set_line_wrap(True)
        category.get_style_context().add_class("dim-label")
        box.pack_start(title, False, False, 0)
        box.pack_start(category, False, False, 0)
        row.title_label = title
        row.category_label = category
        row.add(box)
        self.listbox.add(row)
        self.rows.append(row)

    def _rebuild(self, select_index=None):
        self.selected_entry = None
        self.selected_row = None
        for child in self.listbox.get_children():
            self.listbox.remove(child)
        self.rows = []
        for entry in self.entries:
            self._add_row(entry)
        self.listbox.show_all()
        if select_index is not None and 0 <= select_index < len(self.rows):
            self.listbox.select_row(self.rows[select_index])
        else:
            self._clear_form()
            self._set_form_sensitive(False)

    def _set_form_sensitive(self, sensitive):
        for widget in self.form_widgets:
            widget.set_sensitive(sensitive)

    def _clear_form(self):
        self.loading = True
        self.category_entry.set_text("")
        self.title_entry.set_text("")
        self._set_text(self.description_view, "")
        self._set_text(self.command_view, "")
        self._set_text(self.notes_view, "")
        self.kind_combo.set_active_id("command")
        self.keywords_entry.set_text("")
        self.loading = False

    def _load_form(self, entry):
        self.loading = True
        self.category_entry.set_text(entry.get("category", ""))
        self.title_entry.set_text(entry.get("title", ""))
        self._set_text(self.description_view, entry.get("description", ""))
        self._set_text(self.command_view, entry.get("command", ""))
        self._set_text(self.notes_view, entry.get("notes", ""))
        self.kind_combo.set_active_id("url" if entry.get("kind") == "url" else "command")
        self.keywords_entry.set_text(", ".join(entry.get("keywords", [])))
        self.loading = False

    def _commit_form(self):
        if self.loading or self.selected_entry is None:
            return
        entry = self.selected_entry
        entry["category"] = self.category_entry.get_text().strip() or "Uncategorized"
        entry["title"] = self.title_entry.get_text().strip() or "Untitled"
        entry["description"] = self._text(self.description_view)
        entry["command"] = self._text(self.command_view)
        entry["notes"] = self._text(self.notes_view)
        if self.kind_combo.get_active_id() == "url":
            entry["kind"] = "url"
        else:
            entry.pop("kind", None)
        keywords = [word.strip() for word in self.keywords_entry.get_text().split(",") if word.strip()]
        if keywords:
            entry["keywords"] = keywords
        else:
            entry.pop("keywords", None)
        if self.selected_row is not None:
            self.selected_row.title_label.set_text(entry["title"])
            self.selected_row.category_label.set_text(entry["category"])

    def on_row_selected(self, _listbox, row):
        self._commit_form()
        self.selected_row = row
        self.selected_entry = getattr(row, "entry", None) if row is not None else None
        if self.selected_entry is None:
            self._clear_form()
            self._set_form_sensitive(False)
        else:
            self._load_form(self.selected_entry)
            self._set_form_sensitive(True)

    def on_add(self, _button):
        self._commit_form()
        self.entries.append({
            "category": "Uncategorized",
            "title": "New command",
            "description": "",
            "command": "",
            "notes": "",
        })
        self._rebuild(len(self.entries) - 1)
        self.title_entry.grab_focus()
        self.title_entry.select_region(0, -1)

    def on_delete(self, _button):
        if self.selected_entry is None:
            return
        index = self.entries.index(self.selected_entry)
        del self.entries[index]
        self._rebuild(min(index, len(self.entries) - 1))

    def on_up(self, _button):
        self._move(-1)

    def on_down(self, _button):
        self._move(1)

    def _move(self, delta):
        if self.selected_entry is None:
            return
        self._commit_form()
        index = self.entries.index(self.selected_entry)
        target = index + delta
        if not 0 <= target < len(self.entries):
            return
        self.entries[index], self.entries[target] = self.entries[target], self.entries[index]
        self._rebuild(target)

    def on_response(self, _dialog, response):
        if response != Gtk.ResponseType.OK:
            return
        self._commit_form()
        if self._save():
            self.app.reload_from(self.entries)

    def _save(self):
        data = {"commands": self.entries}
        temp_file = DATA_FILE.with_name(DATA_FILE.name + ".tmp")
        try:
            with temp_file.open("w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2, ensure_ascii=False)
                handle.write("\n")
            os.replace(temp_file, DATA_FILE)
            return True
        except OSError as exc:
            message = Gtk.MessageDialog(
                transient_for=self,
                modal=True,
                message_type=Gtk.MessageType.ERROR,
                buttons=Gtk.ButtonsType.OK,
                text="Could not save commands.json",
            )
            message.format_secondary_text(str(exc))
            message.run()
            message.destroy()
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
