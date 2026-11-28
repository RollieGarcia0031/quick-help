"""Tests for JSON persistence."""

import json
import tempfile
import unittest
from pathlib import Path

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
        commands = self.store.load()
        self.assertEqual([command.title for command in commands], ["One", "Two"])
        self.assertFalse(commands[0].is_url)
        self.assertTrue(commands[1].is_url)

    def test_load_missing_file_raises(self):
        with self.assertRaises(StorageError):
            self.store.load()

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
        original = [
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
        ]
        self.store.save(original)
        loaded = self.store.load()

        self.assertEqual(len(loaded), 2)
        self.assertEqual(loaded[0].title, "Café")
        self.assertEqual(loaded[0].keywords, ["unicode", "coffee"])
        self.assertTrue(loaded[1].is_url)
        self.assertIn("Café", self.path.read_text(encoding="utf-8"))

    def test_save_preserves_extra_keys(self):
        self.store.save([Command(title="Test", extra={"custom": {"a": 1}})])
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(payload["commands"][0]["custom"], {"a": 1})

        loaded = self.store.load()
        self.assertEqual(loaded[0].extra, {"custom": {"a": 1}})

    def test_save_leaves_no_temp_files(self):
        self.store.save([Command(title="Test")])
        self.assertEqual(
            sorted(path.name for path in Path(self.temp_dir.name).iterdir()),
            ["commands.json"],
        )

    def test_save_creates_parent_directory(self):
        nested = Path(self.temp_dir.name) / "nested" / "commands.json"
        CommandStore(nested).save([Command(title="Nested")])
        self.assertTrue(nested.exists())

    def test_save_empty_list(self):
        self.store.save([])
        self.assertEqual(self.store.load(), [])


if __name__ == "__main__":
    unittest.main()
