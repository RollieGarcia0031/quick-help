"""Tests for .env-driven data path resolution."""

import tempfile
import unittest
from pathlib import Path

from quickhelp import settings


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name)
        self.env_file = self.root / ".env"

    def write_env(self, text):
        self.env_file.write_text(text, encoding="utf-8")

    def resolve(self, environ=None):
        return settings.resolve_data_file(
            self.root, self.env_file, environ if environ is not None else {}
        )

    def test_defaults_to_app_root_when_env_file_missing(self):
        self.assertEqual(self.resolve(), self.root / "commands.json")

    def test_reads_relative_path_from_env_file(self):
        self.write_env("QUICK_HELP_DATA=data/help.json\n")
        self.assertEqual(self.resolve(), self.root / "data" / "help.json")

    def test_reads_absolute_path_from_env_file(self):
        self.write_env("QUICK_HELP_DATA=/tmp/help.json\n")
        self.assertEqual(self.resolve(), Path("/tmp/help.json"))

    def test_ignores_comments_blank_lines_and_export(self):
        self.write_env(
            "# database path\n"
            "\n"
            'export QUICK_HELP_DATA = "help.json"  \n'
        )
        self.assertEqual(self.resolve(), self.root / "help.json")

    def test_process_environment_overrides_env_file(self):
        self.write_env("QUICK_HELP_DATA=from-file.json\n")
        self.assertEqual(
            self.resolve({"QUICK_HELP_DATA": "/tmp/override.json"}),
            Path("/tmp/override.json"),
        )

    def test_empty_environment_value_falls_back_to_env_file(self):
        self.write_env("QUICK_HELP_DATA=from-file.json\n")
        self.assertEqual(
            self.resolve({"QUICK_HELP_DATA": ""}),
            self.root / "from-file.json",
        )

    def test_unrelated_keys_are_ignored(self):
        self.write_env("OTHER=value\nQUICK_HELP_DATA=help.json\n")
        self.assertEqual(self.resolve(), self.root / "help.json")


if __name__ == "__main__":
    unittest.main()
