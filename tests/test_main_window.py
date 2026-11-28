"""Focused tests for the main window's category browsing."""

import tempfile
import unittest
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Pango", "1.0")

from gi.repository import Gtk

from quickhelp.core.categories import DEFAULT_CATEGORY, CommandDatabase
from quickhelp.core.models import Command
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


if __name__ == "__main__":
    unittest.main()
