"""JSON persistence for command entries.

The on-disk format is ``{"commands": [...]}``. Saves are atomic: data is
written to a sibling temp file, fsynced, then moved into place with
``os.replace`` so a crash can never leave a half-written database.
"""

import json
import os
import tempfile
from pathlib import Path
from typing import Sequence

from .. import settings
from .models import Command


class StorageError(Exception):
    """Raised when the command database cannot be read or written."""


class CommandStore:
    """Load and save the command list at a single JSON path."""

    def __init__(self, path: Path | None = None):
        # Default to the installed data location unless a path is supplied
        # (tests and development pass an explicit temporary path).
        self.path = Path(path) if path is not None else settings.DATA_FILE

    def load(self) -> list[Command]:
        """Read the database and return its commands.

        Raises ``StorageError`` with a descriptive message for any problem:
        unreadable file, invalid JSON, wrong top-level shape, or a malformed
        entry.
        """
        try:
            raw = self.path.read_text(encoding="utf-8")
        except OSError as exc:
            raise StorageError(f"Could not read {self.path}: {exc}") from exc

        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise StorageError(f"{self.path} is not valid JSON: {exc}") from exc

        # The file must be a JSON object containing a "commands" list.
        if not isinstance(data, dict):
            raise StorageError(f"{self.path} must contain a JSON object")

        entries = data.get("commands")
        if not isinstance(entries, list):
            raise StorageError(f"{self.path} is missing a 'commands' list")

        commands = []
        for index, entry in enumerate(entries, start=1):
            if not isinstance(entry, dict):
                raise StorageError(f"Entry {index} in {self.path} is not an object")
            try:
                commands.append(Command.from_dict(entry))
            except (TypeError, ValueError) as exc:
                raise StorageError(
                    f"Entry {index} in {self.path} is invalid: {exc}"
                ) from exc
        return commands

    def save(self, commands: Sequence[Command]) -> None:
        """Persist ``commands`` atomically, creating parent dirs if needed."""
        payload = {"commands": [command.to_dict() for command in commands]}

        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            # Match the existing file's permission bits when possible so we
            # do not silently tighten or loosen access on rewrite.
            mode = self._existing_mode()
            descriptor, temp_name = tempfile.mkstemp(
                prefix=f"{self.path.name}.",
                suffix=".tmp",
                dir=str(self.path.parent),
            )
            try:
                with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                    json.dump(payload, handle, indent=2, ensure_ascii=False)
                    handle.write("\n")
                    # Flush to disk before the atomic rename.
                    handle.flush()
                    os.fsync(handle.fileno())
                os.chmod(temp_name, mode)
                os.replace(temp_name, self.path)
            except BaseException:
                # Never leave a stray temp file behind, even on interrupt.
                try:
                    os.unlink(temp_name)
                except OSError:
                    pass
                raise
        except OSError as exc:
            raise StorageError(f"Could not save {self.path}: {exc}") from exc

    def _existing_mode(self) -> int:
        """Return the current file mode, or 0o644 when the file is new."""
        try:
            return self.path.stat().st_mode & 0o777
        except OSError:
            return 0o644
