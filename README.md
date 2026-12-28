# Fortune Wheel

A native Windows desktop app for choosing between options with a customizable spinning wheel.

## Features

- Enter options one per line, remove duplicates, or clear the list.
- Spin a color-segmented wheel. At least two options are required to spin.
- Optionally remove the selected option after each spin and restore removed options later.
- View spin results with the local Windows time.
- Browse up to 50 recent list versions using the history rail: hover to preview a version and click to restore it.
- Save a new list version after two seconds without non-whitespace changes.
- Switch the interface between English and Russian; the selected language is saved between launches.
- Use standard editing shortcuts: Ctrl+X, Ctrl+C, Ctrl+V, Ctrl+A, Ctrl+Z, and Ctrl+Y.
- Automatically save the current list, history and preferences between launches in `%APPDATA%\FortuneWheel\list.json`.

## Build the Windows executable

Requires Python with Tkinter, Pillow, and PyInstaller. Open PowerShell in the project directory and run:

```powershell
python -m pip install --upgrade pillow pyinstaller
.\build.ps1
```

The executable will be created in the `dist` directory.
