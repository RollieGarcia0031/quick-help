"""Search and grouping helpers."""

from collections import OrderedDict
from typing import Iterable

from .categories import find_name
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
