"""Command data model and JSON normalization.

A ``Command`` is the unit stored in ``commands.json``. The class is
deliberately tolerant of messy input: :meth:`Command.from_dict` coerces
missing or unexpected values into sensible defaults so the rest of the app
can assume every field has the expected type.
"""

import copy
from dataclasses import dataclass, field
from typing import Any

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


def _as_keywords(value: Any) -> list[str]:
    """Normalize a keyword value into a clean list of non-empty strings.

    Accepts either a comma-separated string or a JSON list/tuple, then strips
    whitespace and drops blank entries.
    """
    if value is None:
        return []
    if isinstance(value, str):
        candidates = value.split(",")
    elif isinstance(value, (list, tuple)):
        candidates = value
    else:
        return []

    keywords = []
    for candidate in candidates:
        text = _as_text(candidate).strip()
        if text:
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
            keywords=_as_keywords(data.get("keywords")),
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
        return " ".join(
            [
                self.title,
                self.category,
                self.description,
                self.command,
                self.notes,
                " ".join(self.keywords),
            ]
        )
