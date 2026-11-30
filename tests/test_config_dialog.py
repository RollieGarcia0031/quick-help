"""Focused tests for the stacked Configure dialog."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")

from gi.repository import Gdk, Gtk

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
        dialog._confirm = lambda *args, **kwargs: True
        self.addCleanup(dialog.destroy)
        self.addCleanup(parent.destroy)
        return dialog, database

    def category_row(self, dialog, category):
        return next(
            row for row in dialog.category_rows if row.category == category
        )

    def open_category(self, dialog, category):
        row = self.category_row(dialog, category)
        dialog.on_category_activated(dialog.category_listbox, row)

    def select_category_row(self, dialog, category):
        row = self.category_row(dialog, category)
        dialog.category_listbox.select_row(row)
        dialog.on_category_row_selected(dialog.category_listbox, row)
        return row

    def click_category_row(self, dialog, category):
        """Click a row the way GTK dispatches pointer presses."""
        row = self.category_row(dialog, category)
        if dialog.category_listbox.get_activate_on_single_click():
            row.activate()
        else:
            dialog.category_listbox.select_row(row)
            dialog.on_category_row_selected(dialog.category_listbox, row)
        return row

    def test_opens_with_categories_only(self):
        dialog, _ = self.make_dialog()
        self.assertEqual(dialog.stack.get_visible_child_name(), "categories")
        self.assertEqual(len(dialog.category_rows), 3)
        self.assertEqual(dialog.listbox.get_children(), [])
        self.assertIsNone(dialog.selected_category)
        self.assertFalse(dialog.add_command_button.get_sensitive())
        self.assertFalse(dialog.configure_button.get_sensitive())
        self.assertFalse(dialog.form.category_entry.get_editable())

    def test_opening_category_filters_commands(self):
        dialog, _ = self.make_dialog()
        self.open_category(dialog, "Video")
        self.assertEqual(dialog.stack.get_visible_child_name(), "commands")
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
        self.assertFalse(dialog.configure_button.get_sensitive())

    def test_add_opens_editor_in_open_category(self):
        dialog, _ = self.make_dialog()
        self.open_category(dialog, "Web")
        dialog.on_add(None)
        data = dialog.get_data()
        self.assertEqual(data.commands[-1].title, "New command")
        self.assertEqual(data.commands[-1].category, "Web")
        self.assertEqual(len(dialog.rows), 2)
        self.assertEqual(dialog.stack.get_visible_child_name(), "editor")

    def test_configure_commits_editor_changes_to_row(self):
        dialog, _ = self.make_dialog()
        self.open_category(dialog, "Video")
        dialog.on_configure()
        self.assertEqual(dialog.stack.get_visible_child_name(), "editor")
        dialog.form.title_entry.set_text("Remux")
        dialog.on_back_to_commands()
        self.assertEqual(dialog.stack.get_visible_child_name(), "commands")
        self.assertEqual(dialog.rows[0].title_label.get_text(), "Remux")
        self.assertEqual(dialog.get_data().commands[0].title, "Remux")

    def test_single_click_only_selects_command(self):
        dialog, _ = self.make_dialog()
        self.open_category(dialog, "Video")
        row = dialog.rows[1]
        self.assertFalse(row.get_activatable())
        dialog.on_row_selected(dialog.listbox, row)
        self.assertEqual(dialog.stack.get_visible_child_name(), "commands")
        self.assertIs(dialog.selected_command, row.command)
        self.assertTrue(dialog.configure_button.get_sensitive())

    def test_double_click_opens_command_details(self):
        dialog, _ = self.make_dialog()
        self.open_category(dialog, "Video")
        row = dialog.rows[1]
        dialog.on_row_selected(dialog.listbox, row)
        dialog.on_command_button_press(
            dialog.listbox,
            SimpleNamespace(type=Gdk.EventType._2BUTTON_PRESS),
        )
        self.assertEqual(dialog.stack.get_visible_child_name(), "editor")
        self.assertIs(dialog.selected_command, row.command)

    def test_single_button_press_does_not_open_details(self):
        dialog, _ = self.make_dialog()
        self.open_category(dialog, "Video")
        dialog.on_command_button_press(
            dialog.listbox,
            SimpleNamespace(type=Gdk.EventType.BUTTON_PRESS),
        )
        self.assertEqual(dialog.stack.get_visible_child_name(), "commands")

    def test_back_to_categories_returns_to_first_page(self):
        dialog, _ = self.make_dialog()
        self.open_category(dialog, "Video")
        dialog.on_back_to_categories()
        self.assertEqual(dialog.stack.get_visible_child_name(), "categories")
        self.assertIsNone(dialog.selected_category)
        self.assertFalse(dialog.form.get_sensitive())

    def test_reorder_and_delete_commands_stay_in_category(self):
        dialog, _ = self.make_dialog()
        confirmations = []
        dialog._confirm = lambda title, detail: confirmations.append(
            (title, detail)
        ) or True
        self.open_category(dialog, "Video")
        dialog.on_down(None)
        self.assertEqual(
            [row.command.title for row in dialog.rows], ["Trim", "Merge"]
        )
        dialog.on_up(None)
        self.assertEqual(
            [row.command.title for row in dialog.rows], ["Merge", "Trim"]
        )
        dialog.on_down(None)
        dialog.on_delete(None)
        self.assertEqual(
            [row.command.title for row in dialog.rows], ["Trim"]
        )
        self.assertEqual(dialog.stack.get_visible_child_name(), "commands")
        self.assertEqual(len(confirmations), 1)
        self.assertIn("Merge", confirmations[0][0])
        self.assertIn("Video", confirmations[0][1])

    def test_delete_command_can_be_cancelled(self):
        dialog, _ = self.make_dialog()
        dialog._confirm = lambda *args, **kwargs: False
        self.open_category(dialog, "Video")
        dialog.on_delete(None)
        self.assertEqual(
            [row.command.title for row in dialog.rows], ["Merge", "Trim"]
        )
        self.assertEqual(dialog.stack.get_visible_child_name(), "commands")

    def test_create_category_opens_empty_list(self):
        dialog, original = self.make_dialog()
        dialog._prompt = lambda *args, **kwargs: "Audio"
        dialog.on_new_category(None)
        self.assertEqual(dialog.selected_category, "Audio")
        self.assertEqual(dialog.rows, [])
        self.assertEqual(dialog.stack.get_visible_child_name(), "commands")
        self.assertIn("Audio", dialog.get_data().categories)
        self.assertEqual(original.categories, ["Video", "Web", DEFAULT_CATEGORY])

    def test_delete_row_moves_commands_to_fallback(self):
        dialog, _ = self.make_dialog()
        confirmations = []
        dialog._confirm = lambda title, detail: confirmations.append(
            (title, detail)
        ) or True
        row = self.category_row(dialog, "Video")
        dialog.on_delete_category(None, row)
        data = dialog.get_data()
        self.assertNotIn("Video", data.categories)
        self.assertEqual(
            [command.category for command in data.commands],
            [DEFAULT_CATEGORY, "Web", DEFAULT_CATEGORY],
        )
        self.assertEqual(dialog.stack.get_visible_child_name(), "categories")
        self.assertEqual(len(confirmations), 1)
        self.assertIn("Video", confirmations[0][0])
        self.assertIn(DEFAULT_CATEGORY, confirmations[0][1])

    def test_delete_category_can_be_cancelled(self):
        dialog, _ = self.make_dialog()
        dialog._confirm = lambda *args, **kwargs: False
        row = self.category_row(dialog, "Video")
        dialog.on_delete_category(None, row)
        data = dialog.get_data()
        self.assertIn("Video", data.categories)
        self.assertEqual(
            [command.category for command in data.commands],
            ["Video", "Web", "Video"],
        )
        self.assertEqual(dialog.stack.get_visible_child_name(), "categories")

    def test_fallback_category_row_cannot_be_deleted(self):
        dialog, _ = self.make_dialog()
        row = self.category_row(dialog, DEFAULT_CATEGORY)
        self.assertFalse(row.delete_button.get_sensitive())

    def test_single_click_selects_category_without_opening_commands(self):
        dialog, _ = self.make_dialog()
        self.assertFalse(dialog.category_listbox.get_activate_on_single_click())

        self.click_category_row(dialog, "Web")
        self.assertEqual(dialog.stack.get_visible_child_name(), "categories")
        self.assertIsNone(dialog.selected_category)
        self.assertTrue(dialog.category_up_button.get_sensitive())
        self.assertTrue(dialog.category_down_button.get_sensitive())

        self.category_row(dialog, "Web").activate()
        self.assertEqual(dialog.stack.get_visible_child_name(), "commands")
        self.assertEqual(dialog.selected_category, "Web")

    def test_category_move_buttons_respect_boundaries(self):
        dialog, _ = self.make_dialog()
        self.assertFalse(dialog.category_up_button.get_sensitive())
        self.assertFalse(dialog.category_down_button.get_sensitive())

        self.select_category_row(dialog, "Video")
        self.assertFalse(dialog.category_up_button.get_sensitive())
        self.assertTrue(dialog.category_down_button.get_sensitive())

        self.select_category_row(dialog, DEFAULT_CATEGORY)
        self.assertTrue(dialog.category_up_button.get_sensitive())
        self.assertFalse(dialog.category_down_button.get_sensitive())

    def test_category_reorder_updates_registry_and_keeps_selection(self):
        dialog, original = self.make_dialog()
        self.select_category_row(dialog, "Web")

        dialog.on_category_down(None)
        expected = ["Video", DEFAULT_CATEGORY, "Web"]
        self.assertEqual(
            [row.category for row in dialog.category_rows], expected
        )
        self.assertEqual(dialog.get_data().categories, expected)
        selected = dialog.category_listbox.get_selected_row()
        self.assertEqual(selected.category, "Web")
        self.assertTrue(dialog.category_up_button.get_sensitive())
        self.assertFalse(dialog.category_down_button.get_sensitive())

        dialog.on_category_up(None)
        self.assertEqual(
            dialog.get_data().categories, ["Video", "Web", DEFAULT_CATEGORY]
        )
        self.assertEqual(
            [command.category for command in dialog.get_data().commands],
            ["Video", "Web", "Video"],
        )
        self.assertEqual(original.categories, ["Video", "Web", DEFAULT_CATEGORY])

    def test_category_buttons_stay_current_after_back_navigation(self):
        dialog, _ = self.make_dialog()
        self.select_category_row(dialog, "Web")
        self.open_category(dialog, "Web")
        dialog.on_back_to_categories()
        self.assertTrue(dialog.category_up_button.get_sensitive())
        self.assertTrue(dialog.category_down_button.get_sensitive())

    def test_category_reorder_survives_save_and_reload(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        store = CommandStore(Path(temp_dir.name) / "commands.json")
        dialog, _ = self.make_dialog()
        self.select_category_row(dialog, "Web")
        dialog.on_category_down(None)
        store.save(dialog.get_data())
        self.assertEqual(
            store.load().categories, ["Video", DEFAULT_CATEGORY, "Web"]
        )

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

    def test_command_row_has_snippet_preview_and_kind_badge(self):
        database = CommandDatabase(
            categories=["Video", DEFAULT_CATEGORY],
            commands=[
                Command(
                    title="Remux",
                    category="Video",
                    command="ffmpeg -i in.mkv out.mp4",
                    description="Convert container format",
                ),
            ],
        )
        dialog, _ = self.make_dialog(database)
        self.open_category(dialog, "Video")
        self.assertEqual(len(dialog.rows), 1)
        row = dialog.rows[0]
        self.assertEqual(row.title_label.get_text(), "Remux")
        self.assertEqual(row.kind_badge.get_text(), "CLI")
        self.assertEqual(row.snippet_label.get_text(), "ffmpeg -i in.mkv out.mp4")
        self.assertTrue(row.snippet_label.get_visible())

    def test_command_row_refreshes_snippet_and_kind_on_edit(self):
        database = CommandDatabase(
            categories=["Web", DEFAULT_CATEGORY],
            commands=[
                Command(
                    title="Doc",
                    category="Web",
                    command="echo test",
                ),
            ],
        )
        dialog, _ = self.make_dialog(database)
        self.open_category(dialog, "Web")
        dialog.on_configure()
        dialog.form.kind_combo.set_active_id("url")
        dialog.form.command_view.get_buffer().set_text("https://example.com/docs")
        dialog.on_back_to_commands()

        row = dialog.rows[0]
        self.assertEqual(row.kind_badge.get_text(), "URL")
        self.assertEqual(row.snippet_label.get_text(), "https://example.com/docs")

    def test_category_row_has_count_badge(self):
        database = CommandDatabase(
            categories=["Video", DEFAULT_CATEGORY],
            commands=[
                Command(title="A", category="Video"),
                Command(title="B", category="Video"),
            ],
        )
        dialog, _ = self.make_dialog(database)
        row = self.category_row(dialog, "Video")
        self.assertTrue(hasattr(row, "delete_button"))
        # Verify box children
        box = row.get_child()
        labels = [c for c in box.get_children() if isinstance(c, Gtk.Label)]
        label_texts = [lbl.get_text() for lbl in labels]
        self.assertIn("📁", label_texts)
        self.assertIn("Video", label_texts)
        self.assertIn("2 commands", label_texts)


if __name__ == "__main__":
    unittest.main()
