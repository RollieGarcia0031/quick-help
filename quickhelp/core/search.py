"""Search and grouping helpers."""

from collections import OrderedDict
from typing import Iterable

from .models import Command


def matches(command: Command, query: str) -> bool:
    """Return True when ``query`` appears in any searchable field.

    Matching is a case-insensitive substring test. An empty or whitespace-only
    query matches everything.
    """
    normalized = query.strip().casefold()
    if not normalized:
        return True
    return normalized in command.searchable_text().casefold()


def search_commands(commands: Iterable[Command], query: str) -> list[Command]:
    """Filter ``commands`` by ``query``, preserving their original order."""
    if not query.strip():
        return list(commands)
    return [command for command in commands if matches(command, query)]


def group_by_category(commands: Iterable[Command]) -> OrderedDict[str, list[Command]]:
    """Group commands by category in first-appearance order.

    The order is intentionally based on the input (i.e. the JSON file), not
    alphabetical, so the database author controls display order.
    """
    grouped: OrderedDict[str, list[Command]] = OrderedDict()
    for command in commands:
        grouped.setdefault(command.category, []).append(command)
    return grouped
