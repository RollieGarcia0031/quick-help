"""Tests for search and category grouping."""

import unittest

from quickhelp.core.models import Command
from quickhelp.core.search import (
    RegexTimeout,
    group_by_category,
    match_score,
    match_spans,
    matches,
    parse_query,
    ranked_groups,
    search_commands,
)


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

    def test_title_matches_rank_above_notes_matches(self):
        commands = [
            Command(title="Unrelated", notes="merge audio"),
            Command(title="Merge audio", notes="unrelated"),
        ]
        self.assertEqual(
            [command.title for command in search_commands(commands, "merge")],
            ["Merge audio", "Unrelated"],
        )

    def test_tag_matches_rank_above_description_matches(self):
        commands = [
            Command(title="One", description="compress mp3"),
            Command(title="Two", keywords=["mp3"]),
        ]
        self.assertEqual(
            [command.title for command in search_commands(commands, "mp3")],
            ["Two", "One"],
        )

    def test_all_tokens_must_match_and_phrase_gets_a_bonus(self):
        commands = [
            Command(title="Merge video", description="nothing else"),
            Command(title="Merge audio", description="using video streams"),
            Command(title="Video", description="merge streams"),
        ]
        ranked = search_commands(commands, "merge video")
        self.assertEqual(len(ranked), 3)
        self.assertEqual(ranked[0].title, "Merge video")
        self.assertTrue(all(matches(command, "merge video") for command in commands))

    def test_quoted_phrase_is_one_token(self):
        self.assertEqual(parse_query('"merge video"').tokens, ("merge video",))
        command = Command(title="How to merge video files")
        self.assertTrue(matches(command, '"merge video"'))

    def test_apostrophes_are_literal_not_quote_characters(self):
        command = Command(title="Don't lose the file")
        self.assertTrue(matches(command, "don't"))
        self.assertFalse(matches(command, 'tag:"audio files"'))

    def test_tag_filter_requires_a_matching_tag(self):
        tagged = Command(title="One", keywords=["MP3"])
        untagged = Command(title="Two", description="mp3 conversion")
        self.assertEqual(search_commands([tagged, untagged], "tag:mp3"), [tagged])
        self.assertEqual(search_commands([tagged, untagged], "tag:pdf"), [])

    def test_tags_alias_is_searchable(self):
        command = Command.from_dict({"title": "One", "tags": ["audio"]})
        self.assertTrue(matches(command, "audio"))
        self.assertEqual(search_commands([command], "tag:audio"), [command])

    def test_regex_syntax_is_opt_in(self):
        command = Command(title="Convert media", command="ffmpeg -i in.mp4")
        self.assertTrue(matches(command, "re:^ffmpeg"))
        self.assertTrue(matches(command, "/FFMPEG/i"))
        self.assertFalse(matches(command, "re:^zzz"))
        # Plain punctuation is literal, not a regex.
        self.assertTrue(matches(command, "in.mp4"))
        self.assertFalse(matches(command, "inXmp4"))

    def test_regex_spanning_fields_is_a_positive_match_below_field_hits(self):
        direct = Command(title="alpha beta")
        spanning = Command(title="alpha", description="beta")

        self.assertGreater(match_score(spanning, "re:alpha.*beta"), 0)
        self.assertTrue(matches(spanning, "re:alpha.*beta"))
        self.assertEqual(
            [command.title for command in search_commands(
                [spanning, direct], "re:alpha.*beta"
            )],
            ["alpha beta", "alpha"],
        )
        self.assertEqual(search_commands([spanning], "re:alpha.*gamma"), [])

    def test_invalid_regex_falls_back_to_literal_text(self):
        command = Command(title="Range [a-z] help")
        self.assertTrue(matches(command, "re:[a-z]"))
        self.assertEqual(match_spans(command.title, "re:["), [(6, 7)])
        self.assertEqual(match_spans("abc", "re:^"), [])

    def test_catastrophic_regex_times_out_instead_of_hanging(self):
        command = Command(title="a" * 5000 + "!")
        with self.assertRaises(RegexTimeout):
            search_commands([command], "re:(a+)+$")
        with self.assertRaises(RegexTimeout):
            match_spans(command.title, "re:(a+)+$")

    def test_fuzzy_title_match_finds_small_typos(self):
        self.assertTrue(matches(Command(title="ffmpeg merge"), "ffmeg"))
        self.assertFalse(matches(Command(title="merge"), "xyzq"))

    def test_ranked_groups_order_categories_by_best_match(self):
        commands = [
            Command(title="Unrelated", category="Web", notes="merge"),
            Command(title="Merge video", category="Video"),
        ]
        ranked = search_commands(commands, "merge")
        grouped = ranked_groups(ranked, ["Web", "Video"])
        self.assertEqual(list(grouped), ["Video", "Web"])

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
