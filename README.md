# Quick Help Center for XFCE

## Install dependencies (Linux Mint XFCE)

```bash
sudo apt update
sudo apt install python3-gi gir1.2-gtk-3.0 xclip
```

`xclip` is included as a useful clipboard utility, although the GTK app uses GTK's clipboard API.

## Install

```bash
mkdir -p ~/.local/share/quick-help
cp app.py commands.json ~/.local/share/quick-help/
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
python3 /home/ YOUR_USERNAME /.local/share/quick-help/app.py
```

Replace the path with your actual home path. A simpler command that works without hardcoding your username is:

```bash
sh -c 'python3 "$HOME/.local/share/quick-help/app.py"'
```

4. When prompted, press **F1**.

The popup filters results as you type. With an empty search box, all entries appear grouped by category. Select an entry to view its details. Use **Copy** to copy the command or URL, **Open link** for web resources, and **Esc** to close.

## Editing commands

Edit `commands.json`. Each entry supports:
- `category`
- `title`
- `description`
- `command`
- optional `notes`
- optional `kind: "url"` for web links
- optional `keywords` (a list of extra search terms)

The GitHub command's trailing `m` was treated as a likely typo and removed.
