# Sub Editor

A professional, cross-platform subtitle editor built with Python and PyQt6, designed for efficiency and visual precision.

## Key Features

- **Visual Timeline**: Waveform visualization, drag-and-drop block editing, and professional ruler with zoom
- **Smart List View**: Single-click to edit, pro-rata text splitting, and seamless block merging
- **Dual-Language Detection**: Automatic CJK/Latin ratio detection with independent character length limits
- **Customizable UI**: Independent font size settings for Interface, List View, and Timeline
- **Session Restore**: Playhead position and timeline zoom persist in `.sep` projects
- **Crash Protection**: Auto-save recovery and unsaved changes protection
- **Performance**: High-speed waveform rendering with NumPy and mpv engine

## Download & Install

Pre-built binaries for each platform are available on the [Releases](../../releases) page.

### macOS (Apple Silicon)

1. Download `Sub-Editor-macOS-ARM.dmg`
2. Open the DMG and drag **Sub Editor** into your Applications folder
3. On first launch, right-click the app → **Open** (macOS may block unsigned apps)

### Windows (x64)

1. Download `Sub-Editor-Windows.zip`
2. Extract the zip and run `Sub Editor.exe` inside the extracted folder

### Linux (Ubuntu / Debian)

1. Download `Sub-Editor-Linux.deb`
2. Install:
   ```bash
   sudo apt install ./Sub-Editor-Linux.deb
   ```
3. Launch from your app menu or run `sub-editor` in terminal

All required libraries (libmpv, ffmpeg, xcb) are bundled — no extra packages needed.

## Running from Source

### Prerequisites

- **Python 3.10+** and [uv](https://docs.astral.sh/uv/)
- **mpv / libmpv**: required for video playback
  - macOS: `brew install mpv`
  - Linux: `sudo apt install libmpv-dev`
  - Windows: install [mpv](https://mpv.io/) and ensure the DLL is on PATH
- **FFmpeg**: required for waveform extraction
  - macOS: `brew install ffmpeg`
  - Linux: `sudo apt install ffmpeg`
  - Windows: download from [ffmpeg.org](https://ffmpeg.org/download.html) and add to PATH

### Setup & Run

```bash
git clone https://github.com/shfire616/Subtitle-Editor.git
cd Subtitle-Editor
uv run python src/main.py
```

uv automatically creates a virtual environment and installs all dependencies from `pyproject.toml`.

## Usage Guide

### Getting Started

- **Open a file**: Drag & drop a video file onto the window, or use `File → Open`
- Matching `.srt` files in the same folder are loaded automatically

### List View Editing

| Action | How |
|--------|-----|
| Edit text | Left-click any text cell |
| Navigate rows | Arrow Keys (playhead follows) |
| Play/Pause | `Space` (when not editing) |
| Pro-rata split | `Enter` inside text (splits block at cursor, divides duration proportionally) |
| Merge with previous | `Backspace` at start of text |
| Merge with next | `Delete` at end of text |

### Timeline Tools

- **Right-click snap**: Arctime-style snapping of block edges to mouse position
- **Drag & resize**: Move blocks or drag edges to adjust timing
- **Split Mode**: Press `S` to activate split at playhead position
- **Zoom**: `Ctrl + Scroll` or `Cmd/Ctrl + = / -`
- **Live preview**: Scrubbing updates subtitle overlay in real time

### Settings

- **Character Limits**: `Options → Set Character Limits` — independent limits for CJK and Latin text (Len column turns red when exceeded)
- **Font Sizes**: `Options → Set Font Sizes` — adjust UI, List View, and Timeline independently
- **Advanced Settings**: `Options → Advanced Settings` — pre-roll timing and playback parameters

## Hotkeys

| Key | Action |
|-----|--------|
| `Space` | Play / Pause |
| `S` | Toggle Split Mode (Timeline) |
| `Enter` | Pro-rata Split (editing) |
| `Backspace` | Merge with Previous (cursor at start) |
| `Delete` | Merge with Next (cursor at end) |
| `D` | Add Blank Subtitle at playhead |
| `Cmd/Ctrl + M` | Merge Selected blocks |
| `Cmd/Ctrl + E` | Export SRT |
| `Cmd/Ctrl + F` | Find & Replace |
| `Cmd/Ctrl + Z / Y` | Undo / Redo |
| `Cmd/Ctrl + = / -` | Zoom Timeline In / Out |
| `T` | Toggle List View |
| `K / L` | Nudge Playback Speed (−/+ 0.25×) |
