"""Tests for search and category grouping."""

import unittest

from quickhelp.core.models import Command
from quickhelp.core.search import group_by_category, matches, search_commands


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.commands = [
            Command(
                title="Merge video",
                category="Video",
                description="Combine streams",
                command="ffmpeg -i film.mp4",
                notes="Fast",
                keywords=["audio"],
            ),
            Command(
                title="Open site",
                category="Web",
                description="Browse the web",
                command="https://example.com",
                notes="",
                keywords=[],
            ),
            Command(
                title="Trim audio",
                category="Video",
                description="Cut a clip",
                command="ffmpeg -ss 0",
                notes="",
                keywords=["mp3"],
            ),
        ]

    def test_empty_query_matches_everything(self):
        self.assertTrue(all(matches(command, "") for command in self.commands))
        self.assertEqual(search_commands(self.commands, "   "), self.commands)

    def test_matches_each_searchable_field(self):
        cases = [
            "merge",  # title
            "video",  # category
            "combine",  # description
            "film.mp4",  # command
            "fast",  # notes
            "audio",  # keyword
        ]
        for query in cases:
            with self.subTest(query=query):
                self.assertTrue(matches(self.commands[0], query))

    def test_search_is_case_insensitive(self):
        self.assertEqual(
            [command.title for command in search_commands(self.commands, "MERGE")],
            ["Merge video"],
        )

    def test_search_returns_no_matches(self):
        self.assertEqual(search_commands(self.commands, "missing"), [])

    def test_group_by_category_preserves_first_appearance_order(self):
        grouped = group_by_category(self.commands)
        self.assertEqual(list(grouped), ["Video", "Web"])
        self.assertEqual(len(grouped["Video"]), 2)
        self.assertEqual(len(grouped["Web"]), 1)

    def test_group_by_category_honors_stored_order(self):
        grouped = group_by_category(self.commands, ["Web", "Video", "Empty"])
        self.assertEqual(list(grouped), ["Web", "Video"])
        self.assertEqual(len(grouped["Web"]), 1)
        self.assertEqual(len(grouped["Video"]), 2)

    def test_group_by_category_folds_case_variants(self):
        commands = [Command(title="One", category="video")]
        grouped = group_by_category(commands, ["Video"])
        self.assertEqual(list(grouped), ["Video"])
        self.assertEqual(len(grouped["Video"]), 1)


if __name__ == "__main__":
    unittest.main()
