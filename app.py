#!/usr/bin/env python3
"""Launcher for Quick Help Center.

The package lives beside this file, so the XFCE F1 shortcut can keep using:

    python3 ~/.local/share/quick-help/app.py
"""

from quickhelp.application import main

if __name__ == "__main__":
    raise SystemExit(main())
