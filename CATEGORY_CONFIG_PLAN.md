# Plan: Category-first Configure Screen and Consistent Categories

## Goal

Make the Configure screen category-driven: opening it presents a category chooser (create a new category or open an existing one), and only commands from the opened category are shown. Categories become managed, ordered, reusable values instead of free text duplicated and hardcoded on every command.

## Current UI analysis (Configure screen)

- `quickhelp/ui/config_dialog.py:18-50`: a modal `Gtk.Dialog` ("Configure Quick Help") with a horizontal `Gtk.Paned` and a default size of 980x660. It clones the caller's commands and performs no disk I/O; `get_commands()` returns copies for `MainWindow` to save.
- `quickhelp/ui/config_dialog.py:52-75`: the left pane is a single framed "Entries" `Gtk.ListBox` with four tool buttons: Add, Delete, Up, Down.
- `quickhelp/ui/config_dialog.py:100-128`: each row shows the command title plus a dimmed category sub-label. The list is flat, in JSON order, with no grouping, filtering, or category navigation.
- `quickhelp/ui/config_dialog.py:130-235`: all selection and index bookkeeping (`_rebuild`, `_selected_index`, `_update_tool_sensitivity`, `on_row_selected`, `_move`) assumes one flat `self.commands` list. On open, the first command is auto-selected; Add appends to the end of the flat list.
- `quickhelp/ui/config_dialog.py:190-199`: Add always creates `Command(category=DEFAULT_CATEGORY, title="New command")`, so the category is hardcoded at creation time.
- `quickhelp/ui/command_form.py:42,72,95-97,117`: Category is a plain free-text `Gtk.Entry`. Any spelling can be typed; blank input silently falls back to `DEFAULT_CATEGORY`. There is no list of valid categories, no validation, and no guidance that a category already exists.
- `quickhelp/core/models.py:14,75,102-105,137`: `DEFAULT_CATEGORY = "Uncategorized"` is the only category constant. Each command carries a bare string; `from_dict` only strips whitespace, so `"Video"`, `"video"`, and `" Video "` become distinct categories.
- `quickhelp/core/search.py:28-37`: grouping uses the exact category string in first-appearance order; there is no explicit category order or normalization.
- `quickhelp/core/storage.py:51-65,69`: load/save handle only the top-level `commands` list. A top-level `categories` list would currently be ignored/dropped.
- `quickhelp/ui/main_window.py:491-516`: `open_config` passes only commands into the dialog and saves only the returned command list; the app has no category-list concept to pass through.
- `commands.json`: 19 entries repeat 8 category strings literally; the same category appears multiple times with no shared definition.
- Tests: `tests/test_models.py`, `tests/test_search.py`, `tests/test_storage.py` cover defaults, grouping order, and round-trips, but there is no Qt/GTK-free category-management module and no Configure UI test coverage.

### Problems to solve

1. No single source of truth for category names; values are hardcoded and duplicated per command.
2. Free-text entry allows typos, case variants, and whitespace variants, producing accidental duplicate categories.
3. Renaming or deleting a category is impossible without hand-editing every command.
4. Opening Configure immediately shows every command in one flat list, so there is no category-first workflow and no place to create or open a category.
5. Adding a command always assigns a hardcoded fallback category rather than the category the user is working in.

## Recommendation (design summary)

- Introduce an explicit ordered category registry as a first-class, pure-Python core concept (`quickhelp/core/categories.py`, no `gi` imports) with operations to normalize names, validate uniqueness, merge legacy command categories into the registry, list/filter/count commands per category, rename (propagating to commands), delete (reassigning commands to a fallback), and reorder.
- Persist the registry in `commands.json` as a top-level ordered `categories` list alongside `commands`, while keeping a `category` string on each command for the existing search/grouping logic. The registry is authoritative; every command category must resolve to a registered name.
- Rework the Configure dialog into three stages: category list first, then the commands belonging to the selected category, then the edit form for the selected command. On open, show only the category list with a clear "New category" action and existing categories with command counts; never show all commands by default.
- Add new commands into the currently selected category. Restrict the form's Category control to known categories (ideally read-only for the selected category) so inconsistent values cannot be typed.

## Task checklist

### 1. Establish the category core (pure Python)

- [x] Create `quickhelp/core/categories.py` with no `gi` imports and documented helpers for: whitespace/case normalization, case-insensitive lookup, validation of new/renamed names (empty and duplicate checks), ordered category listing, merging categories discovered in legacy commands, filtering/counting commands by category, rename with propagation to all referencing commands, delete with fallback reassignment, and neighbor-swap reordering.
- [x] Treat `DEFAULT_CATEGORY` as the single fallback constant: import it from `models.py` rather than redefining it, and ensure the fallback category always exists in the registry.
- [x] Define the rule that a command's category is a normalized name that must exist in the registry; case-only differences and leading/trailing whitespace are not valid ways to create a second category.
- [x] Decide and document the fallback behavior for deleting a category that still contains commands (move its commands to `DEFAULT_CATEGORY`, never silently orphan them).

### 2. Data model, storage, and backward compatibility

- [x] Extend `CommandStore.load()` to read an optional top-level `categories` array, validate it as a list of strings, normalize/deduplicate it, and merge in categories referenced by commands that are missing from it.
- [x] Extend `CommandStore.save()` to write both `categories` and `commands`, preserving the existing atomic temp-file + `os.replace` write path, file permissions, and cleanup behavior.
- [x] Ensure legacy files with no `categories` key load without error and gain a sensible ordered registry derived from first appearance of categories in `commands`.
- [ ] Normalize category values in `Command.from_dict()`, `Command.to_dict()`, and `CommandForm.commit()` through the same rule used by the registry, so unregistered or malformed values cannot be introduced via a different code path.
- [x] Keep unknown command keys in `Command.extra` round-tripping unchanged, and keep `DEFAULT_TITLE`/`DEFAULT_CATEGORY` behavior for blank fields.
- [x] Seed the current installed `commands.json` with the eight existing categories plus the fallback category in first-appearance order when it is next saved, without altering command data or search behavior.

### 3. App wiring

- [ ] Change `application.main()` / `MainWindow` / `ConfigDialog` / `open_config` / `set_commands` to pass and return both the ordered category list and the command list (or a small wrapper object), instead of passing commands alone.
- [ ] Keep all disk I/O in `MainWindow`; the Configure dialog must continue to edit clones in memory and only return data on OK.
- [ ] Preserve Cancel behavior: no category create/rename/delete/reorder or command edit may leak back to the main window when the dialog is cancelled.

### 4. Configure screen redesign (category-first)

- [ ] Replace the flat two-pane layout with a three-stage flow: category navigation pane, command list pane for the selected category, and the existing entry-details form pane.
- [ ] On dialog open, show no commands. Show the category list (with per-category command counts) plus a prominent "New category" action; leave the command list empty and the form disabled until a category is opened.
- [ ] Selecting/activating a category "opens" it: populate the command list with only that category's commands and load the first command (or show a clear empty state when the category has none).
- [ ] Provide category actions in the navigation pane: New category, Rename, Delete, Move Up, Move Down, with sensitivity rules that prevent deleting the fallback category and disable rename/delete/move when no category is selected.
- [ ] Creating a category prompts for a name, validates it (non-empty, no case-insensitive duplicate), appends it to the ordered registry, selects/opens it, and leaves its command list empty and ready for Add.
- [ ] Renaming a category updates the registry entry and rewrites every command that references it; refresh the category list, command rows, and the open form without losing pending edits.
- [ ] Deleting a category reassigns its commands to the fallback category, removes it from the registry, and selects a sensible neighboring category; do not leave the dialog showing a stale selection.
- [ ] Moving a category up/down changes only its position in the ordered registry (and therefore the Configure/main-window overview order), not command data.
- [ ] Change command Add to create the new command in the currently selected category instead of hardcoding `DEFAULT_CATEGORY`; disable Add until a category is selected.
- [ ] Keep command Delete/Up/Down scoped to the currently open category's command subset; commit pending form edits before any structural change and refresh row labels in place as today.
- [ ] Update all selection/index bookkeeping (`_rebuild`, `_selected_index`, `_update_tool_sensitivity`, `on_row_selected`, `_move`, `get_commands`) to work with a selected category plus a per-category command view, while preserving global JSON order on save.
- [ ] Update the form so Category is chosen from the known categories rather than typed freely; for the selected-category workflow, prefer showing it as read-only text so a command cannot drift from the open category.
- [ ] Update pane titles/labels (for example "Categories", "Commands in <category>", "Entry details") and the dialog tooltip/help text to describe the category-first flow.
- [ ] Adjust the dialog default size if the third pane needs more width, and reuse existing `ListBox`/tool-button/CSS patterns so the new panes match the current look.

### 5. Main window alignment

- [ ] Drive the main-window category overview from the stored ordered category list rather than deriving it solely from `group_by_category`, so empty categories are still visible and order is consistent with Configure.
- [ ] Use the shared category helpers for filtering and counting so exact-string comparisons cannot split case/whitespace variants.
- [ ] Keep search results grouped by category in the same order, including normalized category names, and preserve case-insensitive substring matching across all fields.
- [ ] Confirm `Esc`, `Ctrl+F`, `Ctrl+,`, and the F1 launch path are unaffected by the new dialog state.

### 6. Tests

- [x] Add pure-Python tests for the category helpers: normalization, case-insensitive duplicate validation, merge/backfill from legacy commands, filtering/counting, rename propagation, delete with fallback reassignment, fallback protection, and reorder.
- [x] Extend `tests/test_storage.py` with a round-trip that includes the ordered `categories` key, a legacy file without it, malformed category data, and confirmation that unknown command keys still survive.
- [x] Keep all existing assertions in `tests/test_models.py`, `tests/test_search.py` (including first-appearance grouping order), and `tests/test_storage.py` passing.
- [ ] Add focused UI-level tests where practical (or a documented manual QA checklist if GTK widgets are not unit-testable here) for: opening Configure with no command shown, creating a category, opening a category and adding a command into it, renaming propagation, deleting with reassignment, reordering, and Cancel leaving data untouched.

### 7. Documentation

- [ ] Update `README.md` data-format and usage sections to document the `categories` key, the fallback category, and the category-first Configure workflow.
- [ ] Update `AGENTS.md` gotchas/data-format notes so future work preserves the category registry, normalization rules, and "keep disk I/O out of the dialog" constraint.

### 8. Verification and acceptance

- [ ] Run `make check` and `make test`; all existing and new tests pass.
- [ ] Launch with a temporary database (`QUICK_HELP_DATA=/tmp/quick-help-commands.json python3 app.py`) and open Configure: confirm only categories are shown initially, with a New category action.
- [ ] Create a category, add a command inside it, edit/save, and confirm the command appears under that exact category in the main window and stays there after reload.
- [ ] Rename a category and confirm every command in it follows the new name; delete a category and confirm its commands move to the fallback and remain searchable.
- [ ] Reorder categories and confirm the overview order changes to match.
- [ ] Cancel a Configure session after edits and confirm nothing changed on disk or in the main window.
- [ ] Test with the existing installed `commands.json` (no `categories` key) and confirm a one-time backfill preserves all 19 commands and their search/grouping behavior.
- [ ] Confirm search, categories view, copy/open-link actions, `Esc`, `Ctrl+F`, and `Ctrl+,` still work after the change.
