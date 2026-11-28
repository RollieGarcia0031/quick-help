"""Application startup, single-instance lock, and GTK main loop."""

import sys

import gi

gi.require_version("Gtk", "3.0")

from gi.repository import Gtk

from . import settings
from .core.storage import CommandStore, StorageError
from .ui.main_window import MainWindow


def _acquire_instance_lock():
    """Try to take an exclusive, non-blocking lock for this process.

    Returns an open file object holding the lock, or ``None`` when another
    instance already owns it (or ``fcntl`` is unavailable on this platform).
    The caller is responsible for closing the returned file.
    """
    try:
        import fcntl
    except ImportError:
        # Non-POSIX platforms simply skip single-instance protection.
        return None

    lock_file = open(settings.LOCK_FILE, "w")
    try:
        fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        # Another process holds the lock; release our handle and bail out.
        lock_file.close()
        return None
    return lock_file


def main(argv: list[str] | None = None) -> int:
    """Run the application and return a process exit code.

    Exits quietly with 0 if an instance is already running, and returns 1 for
    startup problems such as a missing or invalid database.
    """
    lock_file = _acquire_instance_lock()
    if lock_file is None:
        return 0

    try:
        store = CommandStore()
        if not store.path.exists():
            print(
                f"Missing command database: {store.path}",
                file=sys.stderr,
            )
            print(
                "Restore commands.json or set QUICK_HELP_DATA to a valid database path.",
                file=sys.stderr,
            )
            return 1

        try:
            commands = store.load()
        except StorageError as exc:
            print(f"Could not load command database: {exc}", file=sys.stderr)
            return 1

        window = MainWindow(store, commands)
        # Closing the window ends the GTK loop; the lock is released below.
        window.connect("destroy", Gtk.main_quit)
        window.show_all()
        Gtk.main()
        return 0
    finally:
        lock_file.close()
