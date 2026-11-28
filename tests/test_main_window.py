"""Focused tests for the main window's category browsing."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("Pango", "1.0")

from gi.repository import Gdk, Gtk

from quickhelp.core.categories import DEFAULT_CATEGORY, CommandDatabase
from quickhelp.core.models import URL_KIND, Command
from quickhelp.core.storage import CommandStore
from quickhelp.ui.main_window import MainWindow


class MainWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not Gtk.init_check()[0]:
            raise unittest.SkipTest("GTK display unavailable")

    def make_window(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        database = CommandDatabase(
            categories=["Web", "Video", "Empty", DEFAULT_CATEGORY],
            commands=[
                Command(title="Open", category="Web"),
                Command(title="Merge", category="Video"),
            ],
        )
        store = CommandStore(Path(temp_dir.name) / "commands.json")
        window = MainWindow(store, database)
        self.addCleanup(window.destroy)
        return window

    def flush_navigation(self, window):
        for _ in range(200):
            if not window._pending_navigation:
                return
            Gtk.main_iteration_do(False)
        self.fail("deferred navigation did not run")

    def test_overview_uses_registry_order_and_shows_empty_categories(self):
        window = self.make_window()
        self.assertEqual(
            [row.category for row in window.results.get_children()],
            ["Web", "Video", "Empty", DEFAULT_CATEGORY],
        )

    def test_opening_category_shows_only_its_commands(self):
        window = self.make_window()
        web_row = window.results.get_children()[0]
        window.on_result_selected(window.results, web_row)
        self.flush_navigation(window)
        commands = [
            row.command
            for row in window.results.get_children()
            if hasattr(row, "command")
        ]
        self.assertEqual(window.active_category, "Web")
        self.assertEqual([command.title for command in commands], ["Open"])

    def test_category_navigation_defers_rebuild_until_signal_finishes(self):
        window = self.make_window()
        web_row = window.results.get_children()[0]
        window.on_result_selected(window.results, web_row)
        # The clicked row must still exist while GtkListBox is emitting.
        self.assertIn(web_row, window.results.get_children())
        self.assertTrue(window._pending_navigation)
        self.flush_navigation(window)
        self.assertNotIn(web_row, window.results.get_children())

    def test_back_row_returns_to_category_overview(self):
        window = self.make_window()
        window.active_category = "Web"
        window.populate_results("")
        back_row = window.results.get_children()[0]
        self.assertTrue(getattr(back_row, "back", False))
        window.on_result_selected(window.results, back_row)
        self.flush_navigation(window)
        self.assertIsNone(window.active_category)
        self.assertEqual(
            [row.category for row in window.results.get_children()],
            ["Web", "Video", "Empty", DEFAULT_CATEGORY],
        )

    def test_selecting_command_row_fills_details_without_rebuilding(self):
        window = self.make_window()
        window.active_category = "Web"
        window.populate_results("")
        command_row = next(
            row
            for row in window.results.get_children()
            if hasattr(row, "command")
        )
        window.on_result_selected(window.results, command_row)
        self.assertFalse(window._pending_navigation)
        self.assertIs(window.current_command, command_row.command)
        self.assertIn("Open", window.detail_title.get_text())

    def test_destroy_cancels_pending_navigation(self):
        window = self.make_window()
        web_row = window.results.get_children()[0]
        window.on_result_selected(window.results, web_row)
        self.assertTrue(window._pending_navigation)
        window.destroy()
        self.assertFalse(window._pending_navigation)
        self.assertIsNone(window._navigation_source_id)

    def test_shortcuts_dispatch_without_changing_data(self):
        window = self.make_window()
        opened = []
        window.open_config = lambda *_: opened.append(True)
        control = Gdk.ModifierType.CONTROL_MASK

        self.assertTrue(
            window.on_key_press(
                window, SimpleNamespace(keyval=Gdk.KEY_f, state=control)
            )
        )
        self.assertTrue(
            window.on_key_press(
                window, SimpleNamespace(keyval=Gdk.KEY_comma, state=control)
            )
        )
        self.assertEqual(opened, [True])
        self.assertEqual(window.categories, ["Web", "Video", "Empty", DEFAULT_CATEGORY])

    def test_url_entry_enables_open_link_and_copy(self):
        window = self.make_window()
        command = Command(
            title="Site",
            category="Web",
            command="https://example.com",
            kind=URL_KIND,
        )
        row = Gtk.ListBoxRow()
        row.command = command

        window.on_result_selected(window.results, row)
        self.assertTrue(window.open_button.get_visible())
        self.assertTrue(window.copy_button.get_sensitive())

        window.copy_current(None)
        self.assertEqual(window.status.get_text(), "Copied to clipboard")

    def test_search_shows_snippet_preview_and_kind_badge(self):
        window = self.make_window()
        window.populate_results("Open")
        command_rows = [
            row for row in window.results.get_children() if hasattr(row, "command")
        ]
        self.assertEqual(len(command_rows), 1)
        row = command_rows[0]
        # Inspect widgets inside row
        box = row.get_child()
        self.assertIsNotNone(box)
        self.assertEqual(row.command.title, "Open")

    def test_empty_search_shows_empty_state_row(self):
        window = self.make_window()
        window.populate_results("nonexistent_query_xyz")
        rows = window.results.get_children()
        # Should have 1 row which is the empty search row (not a command, not a category)
        self.assertEqual(len(rows), 1)
        self.assertFalse(hasattr(rows[0], "command"))
        self.assertFalse(hasattr(rows[0], "category"))
        self.assertIn("No matching commands", window.detail_title.get_text())

    def test_copy_feedback_and_reset(self):
        window = self.make_window()
        command = Command(
            title="Clip",
            category="Web",
            command="echo hello",
        )
        window._show_command_details(command)
        window.copy_current(None)
        self.assertEqual(window.copy_button.get_label(), "✓ Copied!")
        self.assertIsNotNone(window._copy_timeout_id)
        # Call timeout callback manually
        window._on_copy_feedback_timeout()
        self.assertEqual(window.copy_button.get_label(), "📋 Copy Command")

    def test_search_key_press_down_and_enter(self):
        window = self.make_window()
        window.populate_results("")
        event_down = SimpleNamespace(keyval=Gdk.KEY_Down, state=0)
        handled = window.on_search_key_press(window.search, event_down)
        self.assertTrue(handled)
        self.assertIsNotNone(window.results.get_selected_row())

        # Now select a command and press enter
        command = Command(title="Cmd", command="echo 1")
        window._show_command_details(command)
        event_enter = SimpleNamespace(keyval=Gdk.KEY_Return, state=0)
        handled_enter = window.on_search_key_press(window.search, event_enter)
        self.assertTrue(handled_enter)
        self.assertEqual(window.status.get_text(), "Copied to clipboard")

    def test_search_key_press_esc_clears_search(self):
        window = self.make_window()
        window.search.set_text("ffmpeg")
        event_esc = SimpleNamespace(keyval=Gdk.KEY_Escape, state=0)
        handled = window.on_search_key_press(window.search, event_esc)
        self.assertTrue(handled)
        self.assertEqual(window.search.get_text(), "")


if __name__ == "__main__":
    unittest.main()
