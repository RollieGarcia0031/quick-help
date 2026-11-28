"""Category registry helpers.

Categories are a first-class, ordered list of names. Commands reference a
category by name, so renaming or deleting a category must update the commands
that point at it. Everything here is pure Python so it can be tested without
GTK.
"""

from dataclasses import dataclass, field
from typing import Any, Iterable

from .models import DEFAULT_CATEGORY, Command, normalize_name


@dataclass
class CommandDatabase:
    """The ordered category registry and the commands that reference it."""

    categories: list[str] = field(
        default_factory=lambda: [DEFAULT_CATEGORY]
    )
    commands: list[Command] = field(default_factory=list)

    def clone(self) -> "CommandDatabase":
        """Return independent copies of the registry and every command."""
        return CommandDatabase(
            categories=list(self.categories),
            commands=[command.clone() for command in self.commands],
        )


def _key(name: Any) -> str:
    """Return the comparison key for a category name."""
    return normalize_name(name).casefold()


def find_name(categories: Iterable[str], name: Any) -> str | None:
    """Return the stored spelling of ``name``, or None when absent."""
    key = _key(name)
    for category in categories:
        if _key(category) == key:
            return category
    return None


def validate_new_name(
    name: Any,
    categories: Iterable[str],
    current: Any = None,
) -> str:
    """Validate a new or renamed category and return its normalized name."""
    normalized = normalize_name(name)
    if not normalized:
        raise ValueError("Category name cannot be empty.")

    existing = find_name(categories, normalized)
    if existing is not None:
        if current is not None and _key(existing) == _key(current):
            return normalized
        raise ValueError(f'Category "{existing}" already exists.')
    return normalized


def add_category(categories: list[str], name: Any) -> str:
    """Append a validated category and return its normalized name."""
    normalized = validate_new_name(name, categories)
    categories.append(normalized)
    return normalized


def merge_categories(
    categories: Iterable[str],
    commands: Iterable[Command],
) -> list[str]:
    """Build a clean registry from stored categories and legacy commands.

    Duplicate names are collapsed case-insensitively while preserving first
    appearance order. The fallback category is always present, and commands
    are rewritten to use the registry's exact spelling.
    """
    merged: list[str] = []
    for category in categories:
        name = normalize_name(category)
        if name and find_name(merged, name) is None:
            merged.append(name)

    fallback = find_name(merged, DEFAULT_CATEGORY)
    if fallback is None:
        merged.append(DEFAULT_CATEGORY)
        fallback = DEFAULT_CATEGORY

    for command in commands:
        name = normalize_name(command.category) or fallback
        stored = find_name(merged, name)
        if stored is None:
            merged.append(name)
            stored = name
        command.category = stored
    return merged


def commands_in(commands: Iterable[Command], category: Any) -> list[Command]:
    """Return commands whose category matches ``name``, ignoring case."""
    key = _key(category)
    return [command for command in commands if _key(command.category) == key]


def count_commands(commands: Iterable[Command], category: Any) -> int:
    """Return how many commands belong to ``category``."""
    return len(commands_in(commands, category))


def rename_category(
    categories: list[str],
    commands: Iterable[Command],
    old: Any,
    new: Any,
) -> str:
    """Rename a category and rewrite every command that references it."""
    stored_old = find_name(categories, old)
    if stored_old is None:
        raise ValueError(f'Category "{normalize_name(old)}" does not exist.')

    normalized_new = validate_new_name(new, categories, current=stored_old)
    categories[categories.index(stored_old)] = normalized_new
    for command in commands:
        if _key(command.category) == _key(stored_old):
            command.category = normalized_new
    return normalized_new


def delete_category(
    categories: list[str],
    commands: Iterable[Command],
    name: Any,
    fallback: Any = DEFAULT_CATEGORY,
) -> str:
    """Delete a category, moving its commands to the fallback category."""
    stored = find_name(categories, name)
    if stored is None:
        raise ValueError(f'Category "{normalize_name(name)}" does not exist.')
    if _key(stored) == _key(fallback):
        raise ValueError(f'"{normalize_name(fallback)}" cannot be deleted.')

    remaining = [
        category for category in categories if _key(category) != _key(stored)
    ]
    fallback_name = find_name(remaining, fallback)
    if fallback_name is None:
        fallback_name = normalize_name(fallback)
        remaining.append(fallback_name)

    for command in commands:
        if _key(command.category) == _key(stored):
            command.category = fallback_name

    categories[:] = remaining
    return fallback_name


def move_category(categories: list[str], name: Any, delta: int) -> bool:
    """Swap a category with its neighbor; return False when out of range."""
    stored = find_name(categories, name)
    if stored is None:
        return False
    index = categories.index(stored)
    target = index + delta
    if not 0 <= target < len(categories):
        return False
    categories[index], categories[target] = categories[target], categories[index]
    return True
