"""Focused tests for the category-first Configure dialog."""

import tempfile
import unittest
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")

from gi.repository import Gtk

from quickhelp.core.categories import DEFAULT_CATEGORY, CommandDatabase
from quickhelp.core.models import Command
from quickhelp.core.storage import CommandStore
from quickhelp.ui.config_dialog import ConfigDialog


class ConfigDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not Gtk.init_check()[0]:
            raise unittest.SkipTest("GTK display unavailable")

    def make_dialog(self, database=None):
        if database is None:
            database = CommandDatabase(
                categories=["Video", "Web", DEFAULT_CATEGORY],
                commands=[
                    Command(title="Merge", category="Video"),
                    Command(title="Open", category="Web"),
                    Command(title="Trim", category="Video"),
                ],
            )
        parent = Gtk.Window()
        dialog = ConfigDialog(parent, database)
        self.addCleanup(dialog.destroy)
        self.addCleanup(parent.destroy)
        return dialog, database

    def open_category(self, dialog, category):
        row = next(row for row in dialog.category_rows if row.category == category)
        dialog.on_category_selected(dialog.category_listbox, row)

    def test_opens_with_categories_only(self):
        dialog, _ = self.make_dialog()
        self.assertEqual(len(dialog.category_rows), 3)
        self.assertEqual(dialog.listbox.get_children(), [])
        self.assertIsNone(dialog.selected_category)
        self.assertFalse(dialog.add_command_button.get_sensitive())
        self.assertFalse(dialog.form.category_entry.get_editable())

    def test_opening_category_filters_commands(self):
        dialog, _ = self.make_dialog()
        self.open_category(dialog, "Video")
        self.assertEqual(dialog.selected_category, "Video")
        self.assertEqual(
            [row.command.title for row in dialog.rows], ["Merge", "Trim"]
        )

    def test_empty_category_offers_add_and_disables_form(self):
        database = CommandDatabase(
            categories=["Empty", DEFAULT_CATEGORY],
            commands=[],
        )
        dialog, _ = self.make_dialog(database)
        self.open_category(dialog, "Empty")
        self.assertEqual(dialog.rows, [])
        self.assertEqual(len(dialog.listbox.get_children()), 1)
        self.assertFalse(dialog.form.get_sensitive())
        self.assertTrue(dialog.add_command_button.get_sensitive())

    def test_add_uses_open_category(self):
        dialog, _ = self.make_dialog()
        self.open_category(dialog, "Web")
        dialog.on_add(None)
        data = dialog.get_data()
        self.assertEqual(data.commands[-1].title, "New command")
        self.assertEqual(data.commands[-1].category, "Web")
        self.assertEqual(len(dialog.rows), 2)

    def test_create_category_opens_empty_list(self):
        dialog, original = self.make_dialog()
        dialog._prompt = lambda *args, **kwargs: "Audio"
        dialog.on_new_category(None)
        self.assertEqual(dialog.selected_category, "Audio")
        self.assertEqual(dialog.rows, [])
        self.assertIn("Audio", dialog.get_data().categories)
        self.assertEqual(original.categories, ["Video", "Web", DEFAULT_CATEGORY])

    def test_rename_updates_commands(self):
        dialog, _ = self.make_dialog()
        self.open_category(dialog, "Video")
        dialog._prompt = lambda *args, **kwargs: "Film"
        dialog.on_rename_category(None)
        data = dialog.get_data()
        self.assertIn("Film", data.categories)
        self.assertNotIn("Video", data.categories)
        self.assertEqual(
            [command.category for command in data.commands],
            ["Film", "Web", "Film"],
        )

    def test_delete_moves_commands_to_fallback(self):
        dialog, _ = self.make_dialog()
        self.open_category(dialog, "Video")
        dialog.on_delete_category(None)
        data = dialog.get_data()
        self.assertNotIn("Video", data.categories)
        self.assertEqual(
            [command.category for command in data.commands],
            [DEFAULT_CATEGORY, "Web", DEFAULT_CATEGORY],
        )

    def test_fallback_category_cannot_be_deleted(self):
        dialog, _ = self.make_dialog()
        self.open_category(dialog, DEFAULT_CATEGORY)
        self.assertFalse(dialog.delete_category_button.get_sensitive())

    def test_move_category_changes_registry_order(self):
        dialog, _ = self.make_dialog()
        self.open_category(dialog, "Web")
        dialog.on_category_down(None)
        self.assertEqual(dialog.categories, ["Video", DEFAULT_CATEGORY, "Web"])

    def test_saved_changes_survive_reload(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        store = CommandStore(Path(temp_dir.name) / "commands.json")
        dialog, _ = self.make_dialog()

        dialog._prompt = lambda *args, **kwargs: "Audio"
        dialog.on_new_category(None)
        dialog.on_add(None)
        dialog.form.title_entry.set_text("Play file")
        store.save(dialog.get_data())
        reloaded = store.load()

        self.assertIn("Audio", reloaded.categories)
        self.assertTrue(
            any(
                command.title == "Play file" and command.category == "Audio"
                for command in reloaded.commands
            )
        )


if __name__ == "__main__":
    unittest.main()
