"""Application paths and constants.

The database location comes from, in order of precedence:

1. the ``QUICK_HELP_DATA`` environment variable,
2. the ``QUICK_HELP_DATA`` entry in the app's ``.env`` file,
3. ``commands.json`` in the app root (the directory containing ``app.py``).

Relative paths from either source are resolved against the app root, so the
app behaves the same regardless of the current working directory. Environment
overrides are also useful for tests and manual GUI QA, for example:

    QUICK_HELP_DATA=/tmp/quick-help-commands.json python3 app.py
"""

import os
from pathlib import Path
from typing import Mapping

APP_NAME = "Quick Help Center"

# Directory containing app.py and the quickhelp package.
APP_ROOT = Path(__file__).resolve().parent.parent

# Optional per-install configuration file.
ENV_FILE = APP_ROOT / ".env"

# Lock file used to enforce a single running instance. ``QUICK_HELP_LOCK``
# allows tests to use an isolated lock.
LOCK_FILE = Path(os.environ.get("QUICK_HELP_LOCK") or "/tmp/quick-help-center.lock")

# Fixed window size; the main window is intentionally non-resizable.
WINDOW_WIDTH = 900
WINDOW_HEIGHT = 590


def parse_env_file(path: Path) -> dict[str, str]:
    """Read simple ``KEY=VALUE`` pairs from ``path``, ignoring comments.

    The file is optional; a missing or unreadable file yields an empty mapping.
    Surrounding whitespace is stripped and matching single or double quotes are
    removed from values.
    """
    values: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return values

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        key, separator, value = line.partition("=")
        key = key.strip()
        if not separator or not key:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        values[key] = value
    return values


def resolve_data_file(
    app_root: Path,
    env_file: Path,
    environ: Mapping[str, str] | None = None,
) -> Path:
    """Return the database path for ``app_root`` and ``env_file``.

    The process environment wins over the ``.env`` file, and both win over the
    default ``commands.json`` in ``app_root``. Relative values are anchored to
    ``app_root`` so launching from another directory cannot change the target.
    """
    environ = os.environ if environ is None else environ
    configured = environ.get("QUICK_HELP_DATA") or parse_env_file(env_file).get(
        "QUICK_HELP_DATA"
    )
    if not configured:
        return app_root / "commands.json"

    path = Path(configured).expanduser()
    return path if path.is_absolute() else app_root / path


DATA_FILE = resolve_data_file(APP_ROOT, ENV_FILE)
