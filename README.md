# Quick Help Center for XFCE

A small GTK 3 popup that searches a local JSON database of commands, notes, and links.

## Install dependencies (Linux Mint XFCE)

```bash
sudo apt update
sudo apt install python3-gi gir1.2-gtk-3.0
```

`xclip` is optional; the app uses GTK's clipboard API.

## Install

```bash
mkdir -p ~/.local/share/quick-help
cp -r app.py quickhelp commands.json ~/.local/share/quick-help/
chmod +x ~/.local/share/quick-help/app.py
```

Run it once to test:

```bash
python3 ~/.local/share/quick-help/app.py
```

## Bind F1 in XFCE

1. Open **Settings Manager → Keyboard → Application Shortcuts**.
2. Click **Add**.
3. Use this command:

```bash
sh -c 'python3 "$HOME/.local/share/quick-help/app.py"'
```

4. When prompted, press **F1**.

## Usage

- Type in the search box to filter across titles, categories, descriptions, commands, notes, and keywords.
- With an empty search box, browse entries by category.
- **Copy** copies the command or URL; **Open link** opens URL entries in the browser.
- **Configure** (or `Ctrl+,`) opens a stacked category-first editor: add or delete a category, open one to see only its entries, then add, configure, reorder, and delete those entries.
- In Configure, a single click selects a command; double-click it or press **Configure** to open its details.
- Deleting a category or command asks for confirmation before anything changes.
- `Esc` closes the window; `Ctrl+F` focuses search.

## Project structure

```text
app.py                  Thin launcher; keeps the XFCE F1 command working
quickhelp/
  application.py        Startup, single-instance lock, GTK main loop
  settings.py           Paths and window constants
  core/
    models.py           Command dataclass and JSON normalization
    categories.py       Ordered category registry and rename/delete helpers
    storage.py          CommandStore: load/save with atomic writes
    search.py           Search and category grouping
  ui/
    main_window.py      Main window, search, details, actions
    config_dialog.py    Category-first editor for categories and commands
    command_form.py     Form for one entry
    widgets.py          Shared GTK widget helpers
    styles.py           Application CSS
tests/                  Stdlib unittest suite (no GUI required)
```

`quickhelp/core/` must stay free of GTK imports so it can be tested headlessly.

## Development

```bash
make check    # compile all Python files
make test     # run the unittest suite
make run      # launch the app
```

To exercise the GUI without touching your real database:

```bash
QUICK_HELP_DATA=/tmp/quick-help-commands.json python3 app.py
```

Copy `commands.json` to that temporary path first if you want existing entries.

## Data format (`commands.json`)

The file is `{"categories": [...], "commands": [...]}`. The `categories` list is
an ordered registry of names; commands reference one of those names by
`category`. Older files without `categories` are backfilled from their commands
on load, and `Uncategorized` is always available as the fallback.

Each command entry supports:

- `category` (required; normalized and matched case-insensitively against the registry; defaults to `Uncategorized`)
- `title` (required; defaults to `Untitled`)
- `description`
- `command`
- `notes`
- optional `kind: "url"` for web links
- optional `keywords` (a list of extra search terms)

Unknown keys are preserved when the Configure dialog saves the file. The default
data path is `~/.local/share/quick-help/commands.json`; set `QUICK_HELP_DATA` to
override it for development. If the database is missing, the app reports the
expected path on stderr and exits.
