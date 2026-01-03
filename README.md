# Sub Editor

A professional, cross-platform subtitle editor built with Python and PyQt6, designed for efficiency and visual precision. Version 1.0.2 features enhanced list view interactions, dual-language character limits, and robust crash recovery.

## Key Features
*   **Visual Timeline**: Waveform visualization, drag-and-drop editing, and professional ruler.
*   **Smart List View**: Single-click to edit, pro-rata text splitting, and seamless block merging.
*   **Dual-Language Detection**: Automatic CJK/Latin ratio detection with independent length limits.
*   **Customizable UI**: Independent font size settings for Interface, List View, and Timeline.
*   **Audio-Only Mode**: Optional FLAC extraction (mono, low sample rate) for tighter timing and reduced drift.
*   **Advanced Controls**: Pre-roll tuning, drift measurement, and playback speed nudging.
*   **Session Restore**: Playhead position and timeline zoom persist in `.sep` projects.
*   **Crash Protection**: Auto-save recovery and unsaved changes protection.
*   **Performance**: High-speed rendering with NumPy and VLC engine.

## Prerequisites

### System Requirements
1.  **VLC Media Player**: The application requires VLC to be installed on your system to handle video playback.
    -   Download from: [videolan.org](https://www.videolan.org/vlc/)
2.  **FFmpeg**: Required for audio waveform extraction.
    -   macOS: `brew install ffmpeg`
    -   Linux: `sudo apt install ffmpeg`
    -   Windows: Download from [ffmpeg.org](https://ffmpeg.org/download.html) and add to PATH.

## Setup

1. Create virtual environment:
   ```bash
   python3 -m venv venv
   source venv/bin/activate  # macOS/Linux
   # venv\Scripts\activate   # Windows
   ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

## Running

```bash
python src/main.py
```

## Usage Guide

### Working with Subtitles
- **Drag & Drop**: Drop a video file to start. Matching `.srt` files are loaded automatically.
- **Audio-Only Playback**: Toggle Audio-Only to extract a FLAC copy and improve timing accuracy. MP3 files auto-convert to FLAC on load.
- **List View Interaction**:
  - **Edit**: Left-click any text cell to start editing.
  - **Navigation**: Use Arrow Keys to navigate; the playhead follows your selection.
  - **Playback**: Press `Space` while a row is selected (but not being edited) to Play/Pause.
- **Smart Editing (List View)**:
  - **Pro-rata Split**: Press `Enter` inside a text block. The block splits based on the cursor position and the duration is divided proportionally.
  - **Merge Previous**: Press `Backspace` at the very start of a block to merge it with the one above.
  - **Merge Next**: Press `Delete` at the very end of a block to merge it with the one below.
- **Preview Edit Box**: Double-click selects ASCII word; triple-click selects all.

### Settings & Customization
- **Character Limits**: Go to `Options -> Set Character Limits`. Set independent limits for CJK and Latin-dominant blocks. The "Len" column turns red when limits are exceeded.
- **Font Sizes**: Go to `Options -> Set Font Sizes`. Adjust sizes for the UI, List View, and Timeline blocks independently for better visibility on high-resolution displays.
- **Advanced Settings**: Go to `Options -> Advanced Settings`. Adjust pre-roll timing and audio-only extraction parameters (sample rate, FLAC compression).

### Timeline Tools
- **Right-Click Snap**: Arctime-style snapping of block edges to the mouse position.
- **Drag & Resize**: Move blocks or drag edges to adjust timing.
- **Split Mode**: Press `S` to toggle split mode at the playhead position.
- **Live Preview**: Scrubbing updates the subtitle overlay immediately.
- **Selection Sync**: Click a block to jump the list view to the same row.

## Hotkeys
- **Space**: Play/Pause (when not editing text)
- **S**: Toggle Split Mode (Timeline)
- **Enter**: Pro-rata Split (List View Editing)
- **Backspace**: Merge with Previous (List View Cursor at Start)
- **Delete**: Merge with Next (List View Cursor at End)
- **D**: Add Blank Subtitle at playhead
- **Cmd/Ctrl + M**: Merge Selected blocks
- **Cmd/Ctrl + Z / Y**: Undo / Redo
- **Cmd/Ctrl + = / -**: Zoom Timeline In / Out
- **T**: Toggle List View Visibility
- **K / L**: Nudge Playback Speed (-/+ 0.25x)

## Building for Release
Refer to [PACKAGING.md](PACKAGING.md) for PyInstaller instructions.
