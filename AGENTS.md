# AGENTS.md

## What this is
- Two-file GTK 3 desktop app: `app.py` (PyGObject GUI) + `commands.json` (searchable command database). No build system, package manifest, test suite, lint, or typecheck config.

## Run and verify
- Launch: `python3 ~/.local/share/quick-help/app.py`
- Quick checks after edits: `python3 -m py_compile app.py` and `python3 -m json.tool commands.json > /dev/null`. There is no automated test runner; final verification is launching the GUI.
- Runtime deps are apt packages, not pip: `python3-gi`, `gir1.2-gtk-3.0` (`xclip` is optional — GTK's clipboard API is used).

## Gotchas
- `app.py` locates its data via `Path.home() / ".local/share/quick-help/commands.json"`, not relative to the script. Editing a checkout elsewhere will not affect the running app.
- Only one instance can run: `main()` takes a nonblocking `flock` on `/tmp/quick-help-center.lock` and silently exits if held. If the GUI "won't start", check for an existing instance.
- F1 is not handled in code; it is an XFCE keyboard shortcut bound to the Python command. In-app keys: Esc closes, Ctrl+F focuses search (`app.py:299`).

## Data format (`commands.json`)
- Top level is `{"commands": [...]}`; `load_items()` reads only the `commands` key.
- Search matches a case-insensitive substring across `title`, `category`, `description`, `command`, `notes`, and `keywords` (list).
- Results are grouped by `category` in first-appearance order from the JSON, not alphabetically.
- Entries with `kind: "url"` show an "Open link" button that runs `xdg-open`; all entries use `command` for the displayed/copied text.
