# AGENTS.md

## What this is
- GTK 3 desktop app (`PyGObject`) with a searchable JSON command database.
- `app.py` is a thin launcher. Real code lives in the `quickhelp/` package.
- No pip dependencies; runtime deps are apt packages: `python3-gi`, `gir1.2-gtk-3.0`. `xclip` is optional because GTK's clipboard API is used.

## Structure
- `quickhelp/core/` is pure Python and must not import `gi`:
  - `models.py`: `Command` dataclass, defaults, JSON serialization.
  - `categories.py`: ordered category registry, normalization, rename/delete helpers, `CommandDatabase`.
  - `storage.py`: `CommandStore` load/save with atomic writes and `StorageError`.
  - `search.py`: case-insensitive matching and category grouping.
- `quickhelp/ui/` contains all GTK code:
  - `main_window.py`: main window, search, details, copy/open actions.
  - `config_dialog.py`: stacked category-first editor (add/delete categories from the first page, then add/configure/reorder/delete commands in the opened category); command rows select on single click and open details on double click.
  - `command_form.py`: load/commit one `Command`.
  - `widgets.py`, `styles.py`: shared helpers and CSS.
- `quickhelp/application.py` wires storage and UI, takes the single-instance lock, and runs `Gtk.main()`.
- `quickhelp/settings.py` owns paths, `.env` parsing, and window constants.

## Run and verify
- Launch installed app: `python3 ~/.local/share/quick-help/app.py`
- Dev launch from repo root: `make run` (or `python3 app.py`)
- Compile check: `make check` (`python3 -m compileall -q app.py quickhelp tests`)
- Tests: `make test` (`python3 -m unittest discover -s tests -v`)
- Final verification is launching the GUI and exercising search, categories, copy/open link, Configure add/delete category (with confirmation), page Back navigation, add/edit/reorder/delete command (with confirmation), save/reload, `Esc`, `Ctrl+F`, `Ctrl+,`, and the F1 path.
- Use a temporary database for manual GUI QA: `QUICK_HELP_DATA=/tmp/quick-help-commands.json python3 app.py`.

## Gotchas
- Data path precedence is `QUICK_HELP_DATA` from the process environment, then `QUICK_HELP_DATA` from `.env` in the app root, then `commands.json` in the app root. Relative values resolve against the app root; `QUICK_HELP_LOCK` overrides the lock path. Editing a checkout elsewhere will not affect the installed app unless that data path is overridden.
- A missing database is created automatically as an empty `CommandDatabase` (just `Uncategorized`) on launch; an unreadable or invalid existing file still exits with an error and is never overwritten.
- Only one instance can run: `application.main()` takes a nonblocking `flock` on `/tmp/quick-help-center.lock` and silently exits if held. If the GUI "won't start", check for an existing instance.
- F1 is not handled in code; it is an XFCE keyboard shortcut bound to the Python command. In-app keys: `Esc` closes, `Ctrl+F` focuses search, `Ctrl+,` opens Configure.
- Configure edits a cloned `CommandDatabase`; `MainWindow` persists it through `CommandStore` and then refreshes the list. Keep disk I/O out of the dialog.
- Saving uses a temp file plus `os.replace`; do not switch to direct writes.

## Data format (`commands.json`)
- Top level is `{"categories": [...], "commands": [...]}`. `CommandStore.load()` reads both keys; files without `categories` are backfilled from command categories.
- Categories are an ordered registry of normalized names. Commands store a category name; case/whitespace variants are folded into the registry spelling and `Uncategorized` is the fallback.
- Search matches a case-insensitive substring across `title`, `category`, `description`, `command`, `notes`, and `keywords` (list).
- Category browsing and search groups follow the stored category order; without a stored order, grouping falls back to first appearance in the JSON.
- Entries with `kind: "url"` show an "Open link" button that runs `xdg-open`; all entries use `command` for the displayed/copied text.
- Unknown keys are preserved in `Command.extra` and written back on save.
