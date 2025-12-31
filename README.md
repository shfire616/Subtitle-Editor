# Sub Editor

A professional, cross-platform subtitle editor built with Python and PyQt6, designed for efficiency and visual precision.

## Key Features
*   **Visual Timeline**: Waveform visualization, drag-and-drop editing, and professional ruler.
*   **Smart Editing**: Arctime-style "Right-Click Snap", visual text splitting, and merge tools.
*   **Performance**: High-speed rendering with NumPy and VLC engine.
*   **WYSIWYG**: Real-time video overlay for subtitles.

## Prerequisites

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

For detailed specifications and roadmap, see [SPEC.md](SPEC.md).