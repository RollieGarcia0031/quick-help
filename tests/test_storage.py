"""Tests for JSON persistence."""

import json
import tempfile
import unittest
from pathlib import Path

from quickhelp.core.categories import DEFAULT_CATEGORY, CommandDatabase
from quickhelp.core.models import URL_KIND, Command
from quickhelp.core.storage import CommandStore, StorageError


class CommandStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.path = Path(self.temp_dir.name) / "commands.json"
        self.store = CommandStore(self.path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def write_json(self, payload):
        self.path.write_text(json.dumps(payload), encoding="utf-8")

    def test_load_valid_file(self):
        self.write_json(
            {
                "commands": [
                    {"title": "One", "category": "Cat", "command": "cmd"},
                    {
                        "title": "Two",
                        "category": "Cat",
                        "command": "https://example.com",
                        "kind": "url",
                    },
                ]
            }
        )
        database = self.store.load()
        self.assertEqual(
            [command.title for command in database.commands], ["One", "Two"]
        )
        self.assertFalse(database.commands[0].is_url)
        self.assertTrue(database.commands[1].is_url)
        self.assertEqual(database.categories, ["Cat", DEFAULT_CATEGORY])

    def test_load_reads_categories_and_backfills(self):
        self.write_json(
            {
                "categories": [" Web ", "web", "Video"],
                "commands": [{"title": "Audio", "category": "Audio"}],
            }
        )
        database = self.store.load()
        self.assertEqual(
            database.categories,
            ["Web", "Video", "Audio", DEFAULT_CATEGORY],
        )
        self.assertEqual(database.commands[0].category, "Audio")

    def test_load_rejects_invalid_categories(self):
        self.write_json({"categories": "nope", "commands": []})
        with self.assertRaises(StorageError):
            self.store.load()

        self.write_json({"categories": [1], "commands": []})
        with self.assertRaises(StorageError):
            self.store.load()

    def test_load_missing_file_raises(self):
        with self.assertRaises(StorageError):
            self.store.load()

    def test_load_or_create_creates_empty_database(self):
        database = self.store.load_or_create()
        self.assertTrue(self.path.exists())
        self.assertEqual(database.commands, [])
        self.assertEqual(database.categories, [DEFAULT_CATEGORY])
        self.assertEqual(self.store.load().commands, [])

    def test_load_or_create_uses_supplied_default(self):
        default = CommandDatabase(
            categories=["Web"],
            commands=[Command(title="Open", category="Web")],
        )
        database = self.store.load_or_create(default)
        self.assertEqual([command.title for command in database.commands], ["Open"])
        self.assertTrue(self.path.exists())
        self.assertEqual(
            [command.title for command in self.store.load().commands],
            ["Open"],
        )

    def test_load_or_create_keeps_existing_database(self):
        self.write_json({"commands": [{"title": "Keep", "category": "Cat"}]})
        database = self.store.load_or_create()
        self.assertEqual([command.title for command in database.commands], ["Keep"])

    def test_load_or_create_does_not_overwrite_invalid_json(self):
        self.path.write_text("{not json", encoding="utf-8")
        with self.assertRaises(StorageError):
            self.store.load_or_create()
        self.assertEqual(self.path.read_text(encoding="utf-8"), "{not json")

    def test_load_invalid_json_raises(self):
        self.path.write_text("{not json", encoding="utf-8")
        with self.assertRaises(StorageError):
            self.store.load()

    def test_load_requires_commands_list(self):
        self.write_json({"commands": "nope"})
        with self.assertRaises(StorageError):
            self.store.load()

    def test_load_rejects_non_object_entry(self):
        self.write_json({"commands": ["nope"]})
        with self.assertRaises(StorageError):
            self.store.load()

    def test_save_round_trip(self):
        original = CommandDatabase(
            categories=["Text", "Web"],
            commands=[
                Command(
                    title="Café",
                    category="Text",
                    description="Description",
                    command="echo café",
                    notes="Notes",
                    keywords=["unicode", "coffee"],
                ),
                Command(
                    title="Link",
                    category="Web",
                    command="https://example.com",
                    kind=URL_KIND,
                ),
            ],
        )
        self.store.save(original)
        database = self.store.load()

        self.assertEqual(
            database.categories, ["Text", "Web", DEFAULT_CATEGORY]
        )
        self.assertEqual(len(database.commands), 2)
        self.assertEqual(database.commands[0].title, "Café")
        self.assertEqual(database.commands[0].keywords, ["unicode", "coffee"])
        self.assertTrue(database.commands[1].is_url)
        self.assertIn("Café", self.path.read_text(encoding="utf-8"))

    def test_save_merges_categories_from_commands(self):
        self.store.save(
            CommandDatabase(commands=[Command(title="Test", category="Video")])
        )
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(payload["categories"], [DEFAULT_CATEGORY, "Video"])
        self.assertEqual(self.store.load().commands[0].category, "Video")

    def test_save_preserves_extra_keys(self):
        self.store.save(
            CommandDatabase(
                commands=[Command(title="Test", extra={"custom": {"a": 1}})]
            )
        )
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(payload["commands"][0]["custom"], {"a": 1})

        database = self.store.load()
        self.assertEqual(database.commands[0].extra, {"custom": {"a": 1}})

    def test_save_leaves_no_temp_files(self):
        self.store.save(CommandDatabase(commands=[Command(title="Test")]))
        self.assertEqual(
            sorted(path.name for path in Path(self.temp_dir.name).iterdir()),
            ["commands.json"],
        )

    def test_save_creates_parent_directory(self):
        nested = Path(self.temp_dir.name) / "nested" / "commands.json"
        CommandStore(nested).save(
            CommandDatabase(commands=[Command(title="Nested")])
        )
        self.assertTrue(nested.exists())

    def test_save_empty_list(self):
        self.store.save(CommandDatabase())
        database = self.store.load()
        self.assertEqual(database.commands, [])
        self.assertEqual(database.categories, [DEFAULT_CATEGORY])


if __name__ == "__main__":
    unittest.main()
