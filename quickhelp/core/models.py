"""Command data model and JSON normalization.

A ``Command`` is the unit stored in ``commands.json``. The class is
deliberately tolerant of messy input: :meth:`Command.from_dict` coerces
missing or unexpected values into sensible defaults so the rest of the app
can assume every field has the expected type.
"""

import copy
from dataclasses import dataclass, field
from typing import Any, Iterable

# Fallback values used whenever a field is missing, blank, or invalid.
DEFAULT_CATEGORY = "Uncategorized"
DEFAULT_TITLE = "Untitled"

# ``kind`` distinguishes plain shell commands from clickable links.
COMMAND_KIND = "command"
URL_KIND = "url"

# Keys that map to real ``Command`` fields. Anything else is preserved
# verbatim in ``Command.extra`` so unknown metadata survives a load/save cycle.
KNOWN_KEYS = {
    "category",
    "title",
    "description",
    "command",
    "notes",
    "kind",
    "keywords",
    # ``tags`` is a legacy alias for keywords; it is folded in on load and
    # written back as ``keywords``, so it must not survive in ``extra``.
    "tags",
}


def normalize_name(value: Any) -> str:
    """Return a trimmed name with internal whitespace collapsed."""
    if value is None:
        return ""
    return " ".join(str(value).split())


def _as_text(value: Any, default: str = "") -> str:
    """Coerce a JSON value into a string.

    ``None`` becomes ``default``; strings are returned untouched; everything
    else (numbers, booleans, ...) is converted with ``str()``.
    """
    if value is None:
        return default
    if isinstance(value, str):
        return value
    return str(value)


def _as_keywords(*values: Any) -> list[str]:
    """Merge keyword/tag values into a clean, deduplicated list.

    Each value may be a comma-separated string or a JSON list/tuple. Entries
    are stripped, blank entries dropped, and duplicates folded
    case-insensitively while keeping the first-seen spelling.
    """
    keywords: list[str] = []
    seen: set[str] = set()
    for value in values:
        if value is None:
            continue
        if isinstance(value, str):
            candidates: Iterable[Any] = value.split(",")
        elif isinstance(value, (list, tuple)):
            candidates = value
        else:
            continue
        for candidate in candidates:
            text = _as_text(candidate).strip()
            key = text.casefold()
            if text and key not in seen:
                seen.add(key)
                keywords.append(text)
    return keywords


@dataclass
class Command:
    """A single searchable help entry."""

    title: str = DEFAULT_TITLE
    category: str = DEFAULT_CATEGORY
    description: str = ""
    command: str = ""
    notes: str = ""
    kind: str = COMMAND_KIND
    keywords: list[str] = field(default_factory=list)
    # Unrecognized JSON keys, preserved so they round-trip through save().
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def is_url(self) -> bool:
        """True when this entry should offer an "Open link" action."""
        return self.kind == URL_KIND

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Command":
        """Build a ``Command`` from a decoded JSON object.

        Missing or malformed fields fall back to defaults; the only hard
        requirement is that ``data`` is a dict.
        """
        if not isinstance(data, dict):
            raise ValueError("Command entry must be a JSON object")

        # Titles and categories are required for display, so blank values are
        # replaced with the defaults rather than left empty.
        title = _as_text(data.get("title"), DEFAULT_TITLE).strip() or DEFAULT_TITLE
        category = normalize_name(data.get("category")) or DEFAULT_CATEGORY

        # Any kind other than "url" is treated as a plain command.
        kind = _as_text(data.get("kind"), COMMAND_KIND).strip().lower()
        if kind != URL_KIND:
            kind = COMMAND_KIND

        # Keep unknown keys for lossless persistence.
        extra = {
            key: value
            for key, value in data.items()
            if key not in KNOWN_KEYS
        }

        return cls(
            title=title,
            category=category,
            description=_as_text(data.get("description")),
            command=_as_text(data.get("command")),
            notes=_as_text(data.get("notes")),
            kind=kind,
            keywords=_as_keywords(data.get("keywords"), data.get("tags")),
            extra=extra,
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize back to a JSON-friendly dict.

        Optional fields are omitted when empty to keep the file tidy; unknown
        ``extra`` keys are merged back in without overwriting known fields.
        """
        data = {
            "category": normalize_name(self.category) or DEFAULT_CATEGORY,
            "title": self.title or DEFAULT_TITLE,
            "description": self.description,
            "command": self.command,
            "notes": self.notes,
        }
        if self.kind == URL_KIND:
            data["kind"] = URL_KIND
        if self.keywords:
            data["keywords"] = list(self.keywords)
        for key, value in self.extra.items():
            data.setdefault(key, value)
        return data

    def clone(self) -> "Command":
        """Return a deep-enough copy safe for editing without side effects.

        Mutable members (keywords, extra) are copied so changes to the clone
        never leak back to the original.
        """
        return Command(
            title=self.title,
            category=self.category,
            description=self.description,
            command=self.command,
            notes=self.notes,
            kind=self.kind,
            keywords=list(self.keywords),
            extra=copy.deepcopy(self.extra),
        )

    def searchable_text(self) -> str:
        """Concatenate every user-visible field into one search haystack."""
        return " ".join(self.search_fields().values())

    def search_fields(self) -> dict[str, str]:
        """Return searchable fields by name, with tags joined into one value.

        Keeping the fields separate lets the search engine weight a title hit
        above a notes hit instead of treating every match as equal.
        """
        return {
            "title": self.title,
            "category": self.category,
            "description": self.description,
            "command": self.command,
            "notes": self.notes,
            "tags": " ".join(self.keywords),
        }
