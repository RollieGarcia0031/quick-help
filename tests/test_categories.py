"""Tests for category registry helpers."""

import unittest

from quickhelp.core.categories import (
    DEFAULT_CATEGORY,
    Command,
    CommandDatabase,
    add_category,
    commands_in,
    count_commands,
    delete_category,
    find_name,
    merge_categories,
    move_category,
    normalize_name,
    rename_category,
    validate_new_name,
)


class CategoryHelpersTests(unittest.TestCase):
    def test_normalize_name_collapses_whitespace(self):
        self.assertEqual(normalize_name("  Video   Tools "), "Video Tools")
        self.assertEqual(normalize_name(None), "")

    def test_find_name_is_case_insensitive(self):
        self.assertEqual(find_name(["Video Tools"], " video  tools "), "Video Tools")
        self.assertIsNone(find_name(["Video Tools"], "Audio"))

    def test_add_category_validates_names(self):
        categories = ["Video"]
        self.assertEqual(add_category(categories, " Web "), "Web")
        self.assertEqual(categories, ["Video", "Web"])
        with self.assertRaises(ValueError):
            add_category(categories, "   ")
        with self.assertRaises(ValueError):
            add_category(categories, "video")

    def test_validate_new_name_allows_case_only_self_rename(self):
        self.assertEqual(
            validate_new_name("video", ["Video"], current="Video"),
            "video",
        )
        with self.assertRaises(ValueError):
            validate_new_name("video", ["Video", "Audio"])

    def test_merge_categories_backfills_legacy_commands(self):
        commands = [
            Command(title="One", category="video"),
            Command(title="Two", category=" Web "),
            Command(title="Three", category="   "),
        ]
        categories = merge_categories([" Video "], commands)
        self.assertEqual(categories, ["Video", "Web", DEFAULT_CATEGORY])
        self.assertEqual(
            [command.category for command in commands],
            ["Video", "Web", DEFAULT_CATEGORY],
        )

    def test_commands_in_and_count_are_case_insensitive(self):
        commands = [
            Command(title="One", category="Video"),
            Command(title="Two", category="Web"),
            Command(title="Three", category=" video "),
        ]
        self.assertEqual(
            [command.title for command in commands_in(commands, "VIDEO")],
            ["One", "Three"],
        )
        self.assertEqual(count_commands(commands, "web"), 1)

    def test_rename_category_updates_registry_and_commands(self):
        categories = ["Video", "Web"]
        commands = [
            Command(title="One", category="Video"),
            Command(title="Two", category="Web"),
            Command(title="Three", category=" video "),
        ]
        result = rename_category(categories, commands, "VIDEO", "Film")
        self.assertEqual(result, "Film")
        self.assertEqual(categories, ["Film", "Web"])
        self.assertEqual(
            [command.category for command in commands],
            ["Film", "Web", "Film"],
        )

    def test_rename_category_rejects_unknown_and_duplicates(self):
        with self.assertRaises(ValueError):
            rename_category(["Video"], [], "Audio", "Film")
        with self.assertRaises(ValueError):
            rename_category(["Video", "Web"], [], "Video", "web")

    def test_delete_category_moves_commands_to_fallback(self):
        categories = ["Video", "Web", DEFAULT_CATEGORY]
        commands = [
            Command(title="One", category="Video"),
            Command(title="Two", category="Web"),
        ]
        fallback = delete_category(categories, commands, "video")
        self.assertEqual(fallback, DEFAULT_CATEGORY)
        self.assertEqual(categories, ["Web", DEFAULT_CATEGORY])
        self.assertEqual(commands[0].category, DEFAULT_CATEGORY)
        self.assertEqual(commands[1].category, "Web")

    def test_delete_category_creates_missing_fallback(self):
        categories = ["Web"]
        commands = [Command(title="One", category="Web")]
        delete_category(categories, commands, "Web")
        self.assertEqual(categories, [DEFAULT_CATEGORY])
        self.assertEqual(commands[0].category, DEFAULT_CATEGORY)

    def test_fallback_category_cannot_be_deleted(self):
        with self.assertRaises(ValueError):
            delete_category([DEFAULT_CATEGORY], [], DEFAULT_CATEGORY)

    def test_move_category_swaps_neighbors(self):
        categories = ["Video", "Web", "Text"]
        self.assertTrue(move_category(categories, "VIDEO", 1))
        self.assertEqual(categories, ["Web", "Video", "Text"])
        self.assertFalse(move_category(categories, "Video", 2))
        self.assertFalse(move_category(categories, "Audio", 1))

    def test_database_clone_is_independent(self):
        original = CommandDatabase(
            categories=["Video"],
            commands=[Command(title="One", category="Video", keywords=["a"])],
        )
        clone = original.clone()
        clone.categories.append("Web")
        clone.commands[0].keywords.append("b")

        self.assertEqual(original.categories, ["Video"])
        self.assertEqual(original.commands[0].keywords, ["a"])


if __name__ == "__main__":
    unittest.main()
