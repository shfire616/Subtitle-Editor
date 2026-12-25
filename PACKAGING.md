# Packaging Sub Editor

This guide explains how to package **Sub Editor** into a standalone executable for Linux, Windows, or macOS using **PyInstaller**.

## Prerequisites

1.  **Install PyInstaller:**
    ```bash
    pip install pyinstaller
    ```
2.  **Ensure Dependencies are Installed:**
    -   **FFmpeg:** Must be installed on the system (or bundled, see Advanced).
    -   **mpv/libmpv:** Required on the build machine. The macOS release bundles it.

## Basic Packaging (One-Folder Mode)

This is the recommended method for development and testing. It creates a directory containing the executable and all dependencies.

### macOS (Apple Silicon)

In a clean checkout with Python 3.10 and Xcode Command Line Tools, run:

```bash
brew install mpv ffmpeg
python -m pip install -r requirements.txt pyinstaller pillow
bash scripts/build_macos.sh
```

The build verifies the ad-hoc signature, checks the media dependency tree, loads
libmpv and runs both FFmpeg tools before the release job creates the DMG.
To repeat the checks on a trusted build, run `python scripts/verify_macos.py "dist/Sub Editor.app"`.
Do not copy Homebrew libraries into the finished app: doing so restores absolute
load paths and makes playback depend on the build machine's library versions.

### Linux
```bash
pyinstaller --noconfirm --onedir --windowed --name "Sub Editor" \
    --icon "assets/icon.icns" \
    --hidden-import "PyQt6" \
    --hidden-import "mpv" \
    --hidden-import "ffmpeg" \
    src/main.py
```
*Note: For Linux, you can remove the `--icon` flag or point it to the png, but usually the desktop entry handles the icon.*

### Windows (PowerShell)
```powershell
pyinstaller --noconfirm --onedir --windowed --name "Sub Editor" `
    --icon "assets/icon.ico" `
    --hidden-import "PyQt6" `
    --hidden-import "mpv" `
    --hidden-import "ffmpeg" `
    src/main.py
```

## Single File Executable

To create a single `.exe` or executable file (slower startup, but easier distribution):

Replace `--onedir` with `--onefile`.

## Handling External Binaries (Advanced)

### Bundling FFmpeg
If you want to bundle `ffmpeg` inside the app so users don't need to install it:

1.  Download the `ffmpeg` binary for your platform.
2.  Add it to the PyInstaller command using `--add-binary`.
    *   **Linux:** `--add-binary "/path/to/ffmpeg:."`
    *   **Windows:** `--add-binary "C:\path\to\ffmpeg.exe;."`
3.  The application code is already set up to detect bundled binaries in `src/utils/system.py`.

### mpv/libmpv
For macOS use the build script above. On other platforms, bundling libmpv is complex and platform-specific. We recommend instructing users to install mpv (or libmpv) separately. The application detects if MPV is missing and shows a helpful error message.

## Common Issues
- **Missing Imports:** If the app crashes with `ModuleNotFoundError`, add `--hidden-import "module_name"` to the command.
- **Paths:** Always use `os.path.join` and the `resource_path` helper (in `src/utils/system.py`) when loading assets.
- **macOS:** If `dyld` reports a missing Homebrew library, rebuild using the macOS script rather than changing system libraries.
