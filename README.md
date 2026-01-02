# Sub Editor

A professional, cross-platform subtitle editor built with Python and PyQt6, designed for efficiency and visual precision.

## Key Features
*   **Visual Timeline**: Waveform visualization, drag-and-drop editing, and professional ruler.
*   **Smart Editing**: Arctime-style "Right-Click Snap", visual text splitting, and merge tools.
*   **Performance**: High-speed rendering with NumPy and VLC engine.
*   **WYSIWYG**: Real-time video overlay for subtitles.

## Prerequisites

### Linux (Ubuntu/Debian/Mint)
```bash
sudo apt install ffmpeg vlc libxcb-cursor0
```

### macOS (Homebrew)
```bash
brew install ffmpeg
# VLC Player application must be installed on your system
```

## Setup

1. Create virtual environment:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

## Running

```bash
python src/main.py
```

## Usage (Quick Guide)
- Drag & drop a video file into the window. The app auto-extracts audio waveform and loads a matching `.srt` if present.
- Edit subtitle text via the input box below the video or directly in the List View.
- **List View Editing**: 
  - Left-click text to edit.
  - Arrow keys navigate and jump playhead.
  - Space toggles Play/Pause (when not editing).
  - Press `Enter` in a text block to split it pro-rata based on cursor position.
  - Press `Backspace` at the start of a block to merge with the previous one.
  - Press `Delete` at the end of a block to merge with the next one.
- Right-click on the timeline for Arctime-style snapping; drag edges to trim; drag blocks to move; rubber-band select with Shift + drag.
- Split: press `S` to enter split mode (locked to playhead), then click the overlay to split at the chosen character.
- Merge: select 2+ blocks and use Cmd/Ctrl+M to merge.
- Delete: select block(s) and press Delete/Backspace.
- Add blank block: press `D` to insert a short empty block at the playhead.
- Auto-scroll: timeline keeps the playhead in view during playback.

## Hotkeys
- Play/Pause: Space
- Undo / Redo: Cmd/Ctrl+Z / Cmd/Ctrl+Shift+Z
- Delete selected: Delete or Backspace
- Split mode toggle: S
- Merge selected: Cmd/Ctrl+M
- Add blank block: D
- Zoom timeline in/out: Cmd/Ctrl+= and Cmd/Ctrl+-
- Select after playhead: Cmd/Ctrl+L (excludes block under playhead)
- Select before playhead: Cmd/Ctrl+K (excludes block under playhead)
- Select all: Cmd/Ctrl+A
- Playback speed down/up: K / L (clamped 1.0x–2.5x; snaps to presets)

## Building for Release

To package the application into a standalone executable for Linux, Windows, or macOS, please refer to the detailed instructions in [PACKAGING.md](PACKAGING.md).

Quick start:
1.  `pip install pyinstaller`
2.  Run the platform-specific `pyinstaller` command listed in `PACKAGING.md`.


