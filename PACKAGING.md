# Packaging Sub Editor

This guide explains how to package **Sub Editor** into a standalone executable for Linux, Windows, or macOS using **PyInstaller**.

## Prerequisites

1.  **Install PyInstaller:**
    ```bash
    pip install pyinstaller
    ```
2.  **Ensure Dependencies are Installed:**
    -   **FFmpeg:** Must be installed on the system (or bundled, see Advanced).
    -   **VLC:** Must be installed on the system.

## Basic Packaging (One-Folder Mode)

This is the recommended method for development and testing. It creates a directory containing the executable and all dependencies.

### Linux / macOS
```bash
pyinstaller --noconfirm --onedir --windowed --name "Sub Editor" \
    --add-data "src/utils:utils" \
    --add-data "src/ui:ui" \
    --add-data "src/core:core" \
    --hidden-import "PyQt6" \
    --hidden-import "vlc" \
    --hidden-import "ffmpeg" \
    src/main.py
```

### Windows (PowerShell)
```powershell
pyinstaller --noconfirm --onedir --windowed --name "Sub Editor" `
    --add-data "src/utils;utils" `
    --add-data "src/ui;ui" `
    --add-data "src/core;core" `
    --hidden-import "PyQt6" `
    --hidden-import "vlc" `
    --hidden-import "ffmpeg" `
    src/main.py
```
*Note the semicolon `;` for data separator on Windows.*

## Single File Executable

To create a single `.exe` or executable file (slower startup, but easier distribution):

Replace `--onedir` with `--onefile`.

## Handling External Binaries (Advanced)

### Bundling FFmpeg
If you want to bundle `ffmpeg` inside the app so users don't need to install it:

1.  Download the `ffmpeg` binary for your platform.
2.  Add it to the PyInstaller command:
    `--add-binary "/path/to/ffmpeg:." ` (Linux/Mac)
    `--add-binary "C:\path\to\ffmpeg.exe;. "` (Windows)
3.  The application code is already set up to detect bundled binaries in `src/utils/system.py`.

### VLC
Bundling VLC is complex due to its size and plugins. We recommend instructing users to install VLC separately. The application detects if VLC is missing and shows a helpful error message.

## Common Issues
- **Missing Imports:** If the app crashes with `ModuleNotFoundError`, add `--hidden-import "module_name"` to the command.
- **Paths:** Always use `os.path.join` and the `resource_path` helper (in `src/utils/system.py`) when loading assets.
