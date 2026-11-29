"""Tests for the Command model."""

import unittest

from quickhelp.core.models import (
    COMMAND_KIND,
    DEFAULT_CATEGORY,
    DEFAULT_TITLE,
    URL_KIND,
    Command,
)


class CommandModelTests(unittest.TestCase):
    def test_defaults(self):
        command = Command()
        self.assertEqual(command.title, DEFAULT_TITLE)
        self.assertEqual(command.category, DEFAULT_CATEGORY)
        self.assertEqual(command.kind, COMMAND_KIND)
        self.assertFalse(command.is_url)
        self.assertEqual(command.keywords, [])

    def test_from_dict_fills_defaults_and_normalizes(self):
        command = Command.from_dict(
            {
                "title": "  ",
                "category": None,
                "description": 42,
                "kind": "URL",
                "keywords": "one, two, ,three",
            }
        )
        self.assertEqual(command.title, DEFAULT_TITLE)
        self.assertEqual(command.category, DEFAULT_CATEGORY)
        self.assertEqual(command.description, "42")
        self.assertTrue(command.is_url)
        self.assertEqual(command.keywords, ["one", "two", "three"])

    def test_tags_are_merged_into_keywords_and_canonicalized_on_save(self):
        command = Command.from_dict(
            {
                "title": "Test",
                "keywords": "One, two",
                "tags": ["one", "TWO", "three", "", "Three"],
            }
        )
        self.assertEqual(command.keywords, ["One", "two", "three"])
        self.assertNotIn("tags", command.extra)
        data = command.to_dict()
        self.assertEqual(data["keywords"], ["One", "two", "three"])
        self.assertNotIn("tags", data)

    def test_from_dict_preserves_unknown_keys(self):
        command = Command.from_dict({"title": "Test", "custom": {"a": 1}})
        self.assertEqual(command.extra, {"custom": {"a": 1}})
        self.assertEqual(command.to_dict()["custom"], {"a": 1})

    def test_to_dict_omits_command_kind_and_empty_keywords(self):
        data = Command(title="Test").to_dict()
        self.assertEqual(
            set(data),
            {"category", "title", "description", "command", "notes"},
        )
        self.assertNotIn("kind", data)
        self.assertNotIn("keywords", data)

    def test_to_dict_includes_url_kind_and_keywords(self):
        data = Command(
            title="Site",
            command="https://example.com",
            kind=URL_KIND,
            keywords=["web"],
        ).to_dict()
        self.assertEqual(data["kind"], URL_KIND)
        self.assertEqual(data["keywords"], ["web"])

    def test_clone_is_independent(self):
        original = Command(title="Original", keywords=["a"], extra={"x": [1]})
        clone = original.clone()
        clone.title = "Clone"
        clone.keywords.append("b")
        clone.extra["x"].append(2)

        self.assertEqual(original.title, "Original")
        self.assertEqual(original.keywords, ["a"])
        self.assertEqual(original.extra, {"x": [1]})

    def test_searchable_text_includes_all_fields(self):
        command = Command(
            title="Title",
            category="Category",
            description="Description",
            command="Command",
            notes="Notes",
            keywords=["keyword"],
        )
        text = command.searchable_text()
        for value in (
            "Title",
            "Category",
            "Description",
            "Command",
            "Notes",
            "keyword",
        ):
            self.assertIn(value, text)


if __name__ == "__main__":
    unittest.main()
