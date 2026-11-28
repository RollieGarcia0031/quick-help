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
        commands = [
            row.command
            for row in window.results.get_children()
            if hasattr(row, "command")
        ]
        self.assertEqual(window.active_category, "Web")
        self.assertEqual([command.title for command in commands], ["Open"])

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


if __name__ == "__main__":
    unittest.main()
