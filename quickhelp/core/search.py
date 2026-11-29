"""Query parsing, relevance ranking, and category grouping for search.

Plain queries are tokenized (quoted phrases stay together) and every token
must match. Matches are scored by field importance so titles and tags outrank
notes and raw command text. Regex is opt-in with ``re:pattern`` or
``/pattern/flags``; ``tag:name`` restricts results to tagged entries.
"""

import re
import signal
import threading
import time
from collections import OrderedDict
from contextlib import contextmanager
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import lru_cache
from typing import Iterable

from .categories import find_name
from .models import Command

# Higher weights mean a match in that field is more relevant.
FIELD_WEIGHTS: dict[str, float] = {
    "title": 100.0,
    "tags": 70.0,
    "category": 45.0,
    "description": 30.0,
    "command": 20.0,
    "notes": 10.0,
}

# A regex that only matches across the concatenated haystack (for example a
# pattern spanning the title and description) is still a real match, but it
# ranks below any match in an individual field.
CROSS_FIELD_REGEX_BASELINE = FIELD_WEIGHTS["notes"] * 0.25

# Only titles and tags get fuzzy matching, and only for reasonably long words,
# so a typo still helps without turning every query into a near-match fest.
FUZZY_MIN_RATIO = 0.82
FUZZY_MIN_LENGTH = 4

_REGEX_FLAGS = {
    "i": re.IGNORECASE,
    "m": re.MULTILINE,
    "s": re.DOTALL,
    "x": re.VERBOSE,
}
_SLASH_PATTERN = re.compile(r"/(.*)/([a-z]*)\Z", re.DOTALL)

# User-supplied regexes can backtrack catastrophically. Each evaluation gets
# a small budget, and a whole search gets a larger one, so the GTK main loop
# can recover instead of freezing.
REGEX_TIMEOUT_SECONDS = 0.05
SEARCH_TIMEOUT_SECONDS = 0.5


class RegexTimeout(Exception):
    """Raised when a user-supplied regex exceeds its time budget."""


@contextmanager
def _regex_timeout(seconds: float = REGEX_TIMEOUT_SECONDS):
    """Interrupt a regex operation that runs longer than ``seconds``.

    ``re`` has no built-in timeout, so use ``SIGALRM`` on the main thread.
    Other threads and platforms without ``SIGALRM`` run without a timer; the
    GTK search path always runs on the main thread.
    """
    if not hasattr(signal, "SIGALRM") or (
        threading.current_thread() is not threading.main_thread()
    ):
        yield
        return

    def _raise_timeout(_signum, _frame):
        raise RegexTimeout("regex evaluation timed out")

    previous_handler = signal.getsignal(signal.SIGALRM)
    signal.signal(signal.SIGALRM, _raise_timeout)
    previous_timer = signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous_handler)
        if previous_timer[0] > 0:
            signal.setitimer(signal.ITIMER_REAL, *previous_timer)


def _regex_search(pattern: re.Pattern[str], text: str) -> re.Match[str] | None:
    """Run ``pattern.search`` with a bounded execution time."""
    with _regex_timeout():
        return pattern.search(text)


@dataclass(frozen=True)
class Query:
    """A parsed search query.

    Either ``tokens`` (literal words/phrases) or ``pattern`` (an opt-in regex)
    is used for matching. ``tags`` are additional AND filters.
    """

    raw: str
    tokens: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    pattern: re.Pattern[str] | None = None
    pattern_text: str = ""

    @property
    def empty(self) -> bool:
        """True when this query places no constraints on results."""
        return not self.tokens and not self.tags and self.pattern is None


def _tokenize(text: str) -> list[str]:
    """Split on whitespace, keeping quoted phrases as single tokens."""
    tokens: list[str] = []
    current: list[str] = []
    quote: str | None = None
    for char in text:
        if char in "\"'":
            # Quotes only open at the start of a token (or after a `tag:`
            # prefix), so apostrophes inside words stay literal.
            starts_phrase = not current or "".join(current).endswith(":")
            if quote == char:
                quote = None
            elif quote is None and starts_phrase:
                quote = char
            else:
                current.append(char)
        elif char.isspace() and quote is None:
            if current:
                tokens.append("".join(current))
                current = []
        else:
            current.append(char)
    if current:
        tokens.append("".join(current))
    return tokens


@lru_cache(maxsize=256)
def parse_query(query: str) -> Query:
    """Parse ``query`` into tokens, tag filters, and an optional regex."""
    raw = query or ""
    tags: list[str] = []
    words: list[str] = []
    for token in _tokenize(raw):
        if token[:4].casefold() == "tag:" and len(token) > 4:
            tag = token[4:].strip().casefold()
            if tag:
                tags.append(tag)
        else:
            words.append(token)

    if not words:
        return Query(raw, tags=tuple(tags))

    joined = " ".join(words)
    pattern_text = ""
    flags_text = ""
    slash_syntax = False
    if joined[:3].casefold() == "re:":
        pattern_text = joined[3:].strip()
    else:
        slash_match = _SLASH_PATTERN.fullmatch(joined)
        if slash_match is not None:
            pattern_text, flags_text = slash_match.groups()
            slash_syntax = True

    if pattern_text or flags_text:
        flags = 0
        bad_flag = False
        for flag in flags_text.casefold():
            if flag not in _REGEX_FLAGS:
                bad_flag = True
                break
            flags |= _REGEX_FLAGS[flag]
        try:
            if bad_flag:
                raise re.error("unknown regex flag")
            pattern = re.compile(pattern_text, flags)
        except re.error:
            # A malformed regex or a path such as "/home/file" must never
            # break the UI: search its text literally instead.
            fallback = joined if slash_syntax else pattern_text
            return Query(raw, tuple(_tokenize(fallback)), tuple(tags))
        return Query(raw, (), tuple(tags), pattern, pattern_text)

    # A bare "re:" with no pattern simply places no word constraint.
    if joined[:3].casefold() == "re:":
        return Query(raw, tags=tuple(tags))
    return Query(raw, tuple(words), tuple(tags))


def _word_score(text: str, needle: str, weight: float, fuzzy: bool) -> float:
    """Score one needle against one field value."""
    haystack = text.casefold()
    word = needle.casefold()
    if not haystack or not word:
        return 0.0
    if haystack == word:
        return weight
    # A hit at a word start (including a prefix of a longer word) is better
    # than a match buried in the middle of another word.
    if re.search(r"(?<!\w)" + re.escape(word) + r"\w*", text, re.IGNORECASE):
        return weight * 0.8
    if word in haystack:
        return weight * 0.45
    if fuzzy and len(word) >= FUZZY_MIN_LENGTH:
        for candidate in re.findall(r"\w+", haystack):
            if len(candidate) < FUZZY_MIN_LENGTH - 1:
                continue
            if SequenceMatcher(None, word, candidate).ratio() >= FUZZY_MIN_RATIO:
                return weight * 0.22
    return 0.0


def match_score(command: Command, query: Query | str) -> float:
    """Return a relevance score; zero means the command does not match."""
    parsed = parse_query(query) if isinstance(query, str) else query
    if parsed.empty:
        return 0.0

    fields = command.search_fields()
    total = 0.0

    if parsed.pattern is not None:
        matched_fields = {
            field: _regex_search(parsed.pattern, text) is not None
            for field, text in fields.items()
        }
        matched_any = any(matched_fields.values()) or (
            _regex_search(parsed.pattern, command.searchable_text()) is not None
        )
        if not matched_any:
            return 0.0
        field_total = sum(
            weight * 0.6
            for field, weight in FIELD_WEIGHTS.items()
            if matched_fields[field]
        )
        if field_total > 0:
            total += field_total
            if matched_fields["title"]:
                total += FIELD_WEIGHTS["title"] * 0.2
        else:
            # The pattern only matched when the fields were concatenated.
            total += CROSS_FIELD_REGEX_BASELINE

    for token in parsed.tokens:
        best = _word_score(
            command.title, token, FIELD_WEIGHTS["title"], fuzzy=True
        )
        for tag in command.keywords:
            best = max(best, _word_score(tag, token, FIELD_WEIGHTS["tags"], True))
        for field in ("category", "description", "command", "notes"):
            best = max(
                best,
                _word_score(fields[field], token, FIELD_WEIGHTS[field], False),
            )
        if best <= 0:
            # Every literal token must match somewhere (AND semantics).
            return 0.0
        total += best

    if len(parsed.tokens) > 1:
        phrase = " ".join(parsed.tokens).casefold()
        if phrase in command.title.casefold():
            total += FIELD_WEIGHTS["title"] * 0.3
        elif any(phrase in tag.casefold() for tag in command.keywords):
            total += FIELD_WEIGHTS["tags"] * 0.3

    for tag_filter in parsed.tags:
        if not any(
            _word_score(tag, tag_filter, 1.0, fuzzy=True) > 0
            for tag in command.keywords
        ):
            return 0.0
        total += 10.0

    return total


def matches(command: Command, query: str) -> bool:
    """Return True when ``query`` matches any searchable field.

    An empty query matches everything, including for the boolean API.
    """
    parsed = parse_query(query)
    return parsed.empty or match_score(command, parsed) > 0


def search_commands(commands: Iterable[Command], query: str) -> list[Command]:
    """Return matching commands ordered by relevance, then original order."""
    parsed = parse_query(query)
    if parsed.empty:
        return list(commands)

    deadline = (
        time.monotonic() + SEARCH_TIMEOUT_SECONDS
        if parsed.pattern is not None
        else None
    )
    ranked: list[tuple[float, int, Command]] = []
    for index, command in enumerate(commands):
        if deadline is not None and time.monotonic() > deadline:
            raise RegexTimeout("search timed out")
        score = match_score(command, parsed)
        if score > 0:
            ranked.append((score, index, command))
    ranked.sort(key=lambda item: (-item[0], item[1]))
    return [command for _, _, command in ranked]


def match_spans(text: str, query: Query | str) -> list[tuple[int, int]]:
    """Return merged, non-empty character spans in ``text`` matching ``query``.

    Used by the UI to highlight exactly what was searched. Zero-width regex
    matches (e.g. ``^``) are skipped because Pango markup cannot mark them.
    """
    if not text:
        return []
    parsed = parse_query(query) if isinstance(query, str) else query
    spans: list[tuple[int, int]] = []
    if parsed.pattern is not None:
        with _regex_timeout():
            for match in parsed.pattern.finditer(text):
                if match.end() > match.start():
                    spans.append(match.span())
    else:
        for token in parsed.tokens:
            for match in re.finditer(re.escape(token), text, re.IGNORECASE):
                if match.end() > match.start():
                    spans.append(match.span())

    spans.sort()
    merged: list[tuple[int, int]] = []
    for start, end in spans:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def group_by_category(
    commands: Iterable[Command],
    order: Iterable[str] | None = None,
) -> OrderedDict[str, list[Command]]:
    """Group commands by category, optionally in a stored registry order.

    Without ``order``, groups follow first appearance in the input. With an
    order, empty groups are dropped and case-insensitive category variants are
    folded into the registry's spelling.
    """
    grouped: OrderedDict[str, list[Command]] = OrderedDict()
    if order is not None:
        for category in order:
            grouped[category] = []

    for command in commands:
        stored = find_name(grouped, command.category)
        if stored is None:
            stored = command.category
            grouped[stored] = []
        grouped[stored].append(command)

    if order is None:
        return grouped
    return OrderedDict(
        (category, entries) for category, entries in grouped.items() if entries
    )


def ranked_groups(
    commands: Iterable[Command],
    order: Iterable[str] | None = None,
) -> OrderedDict[str, list[Command]]:
    """Group commands like :func:`group_by_category`, best group first.

    Categories are ordered by the position of their highest-ranked entry in
    ``commands`` (which is expected to be ranked already). Entries inside a
    group keep that ranked order too.
    """
    entries = list(commands)
    grouped = group_by_category(entries, order)
    best_rank: dict[str, int] = {}
    for rank, command in enumerate(entries):
        stored = find_name(grouped, command.category) or command.category
        best_rank.setdefault(stored, rank)
    ordered = sorted(
        grouped.items(),
        key=lambda item: best_rank.get(item[0], len(entries)),
    )
    return OrderedDict(
        (category, commands) for category, commands in ordered if commands
    )
