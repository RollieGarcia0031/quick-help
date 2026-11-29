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

## Configuration

By default the app reads and writes `commands.json` in the app root (the
directory containing `app.py`). To keep the database somewhere else, create a
`.env` file next to `app.py`:

```bash
cp .env.example ~/.local/share/quick-help/.env
```

Then edit `QUICK_HELP_DATA` in `.env`. Relative paths are resolved from the app
root, absolute paths are used as-is, and `~` expands to your home directory.
The `.env` file is optional; without it the default `commands.json` is used. A
real environment variable of the same name overrides `.env`, which is handy for
temporary databases:

```bash
QUICK_HELP_DATA=/tmp/quick-help-commands.json python3 app.py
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

- Type in the search box to filter across titles, tags, categories, descriptions, commands, and notes. All words must match; results are ranked by relevance (title and tags first) and then grouped by category.
- Search syntax: `"quoted phrase"` keeps words together, `tag:name` filters by tag, and `re:pattern` or `/pattern/i` runs a regex (flags: `i`, `m`, `s`, `x`). Without a regex prefix, punctuation is literal.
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
The environment variable takes precedence over `.env`, so the temporary path is
used even when a local configuration exists.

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
- optional `keywords` (a list of extra search terms); `tags` is accepted as an alias and saved back as `keywords`

Unknown keys are preserved when the Configure dialog saves the file. The data
path comes from `QUICK_HELP_DATA` in the process environment, then from `.env`
in the app root, and otherwise defaults to `commands.json` in the app root. If
the database is missing, the app creates an empty one; an unreadable or invalid
existing file reports the problem on stderr and exits without overwriting it.
