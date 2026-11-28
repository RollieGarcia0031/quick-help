"""Application paths and constants.

The defaults preserve the original installed layout. Environment overrides are
primarily useful for development and tests, for example:

    QUICK_HELP_DATA=/tmp/quick-help-commands.json python3 app.py
"""

import os
from pathlib import Path

APP_NAME = "Quick Help Center"

# Installed data directory. Note that it is anchored to the home directory,
# not to the location of the source checkout.
APP_DIR = Path.home() / ".local/share/quick-help"

# Path to the JSON database. ``QUICK_HELP_DATA`` overrides it, which is how
# tests and manual GUI QA avoid touching the real database.
DATA_FILE = Path(os.environ.get("QUICK_HELP_DATA") or APP_DIR / "commands.json")

# Lock file used to enforce a single running instance. ``QUICK_HELP_LOCK``
# allows tests to use an isolated lock.
LOCK_FILE = Path(os.environ.get("QUICK_HELP_LOCK") or "/tmp/quick-help-center.lock")

# Fixed window size; the main window is intentionally non-resizable.
WINDOW_WIDTH = 900
WINDOW_HEIGHT = 590
