# AGENTS

Guidance for agentic contributors working in this repository.

## Repository Overview
- Language: Python 3.
- UI framework: PyQt6.
- Entry point: `src/main.py`.
- Core logic in `src/core`.
- UI widgets in `src/ui`.
- Utilities in `src/utils`.
- Packaging docs in `PACKAGING.md`.

## Setup
- Create venv: `python3 -m venv venv`.
- Activate: `source venv/bin/activate` (macOS/Linux) or `venv\Scripts\activate` (Windows).
- Install deps: `pip install -r requirements.txt`.

## Run
- Start app: `python src/main.py`.

## Build (PyInstaller)
- Install tool: `pip install pyinstaller`.
- macOS/Linux one-folder:
  `pyinstaller --noconfirm --onedir --windowed --name "Sub Editor" --icon "assets/icon.icns" --hidden-import "PyQt6" --hidden-import "mpv" --hidden-import "ffmpeg" src/main.py`
- Windows PowerShell one-folder:
  `pyinstaller --noconfirm --onedir --windowed --name "Sub Editor" --icon "assets/icon.ico" --hidden-import "PyQt6" --hidden-import "mpv" --hidden-import "ffmpeg" src/main.py`
- Single-file: replace `--onedir` with `--onefile`.
- Notes: macOS requires `assets/icon.icns`.
- Notes: FFmpeg and mpv/libmpv must be installed unless bundled.

## Lint
- No linter configured.
- No `.editorconfig`, `ruff`, `black`, or `flake8` config detected.
- If you add a linter, update this file and keep changes minimal.

## Tests
- No test suite found.
- No `pytest` config present.
- Single-test command: N/A (no tests).

## Cursor/Copilot Rules
- No `.cursor/rules`, `.cursorrules`, or `.github/copilot-instructions.md` found.

## Code Style (Observed)
- Indentation: 4 spaces.
- Imports grouped by stdlib, third-party, local; no strict sorter.
- Avoid wildcard imports; use explicit symbols.
- Class names: PascalCase.
- Function and method names: snake_case.
- Constants: UPPER_CASE at module level.
- PyQt signals: `pyqtSignal` defined as class attributes.
- Signals named with verb or noun phrases (e.g., `split_requested`).
- UI strings are inline; avoid unnecessary localization.
- Docstrings used sparingly for class intent.
- Comments used for clarifying UI behavior and edge cases.

## Error Handling
- Prefer simple guards and early returns.
- Use `try/except` with concrete error messages.
- Print warnings for recoverable errors.
- Avoid empty `except` blocks.

## File and Path Handling
- Use `resource_path` from `src/utils/system.py` for packaged assets.
- Use `os.path.join` for paths.
- When bundled (PyInstaller), respect `_MEIPASS`.

## Audio Processing
- Waveform extraction uses `ffmpeg-python` and NumPy.
- Audio-only extraction uses system `ffmpeg` binary.
- Keep audio tasks in background threads (`QThread`).

## UI Patterns
- Qt widgets live in `src/ui` and `src/ui/widgets`.
- Delegate editing logic via `QStyledItemDelegate`.
- Use signals for cross-component communication.
- Maintain selection sync between timeline and list.
- Do not block the UI thread with heavy work.

## Subtitle Model
- `Subtitle` is a lightweight data holder in `src/core/subtitle_parser.py`.
- Times stored as seconds (float).
- SRT parsing uses `SubtitleParser` static methods.

## Formatting Rules
- Subtitle text formatting uses `auto_format_text` in `src/utils/text_formatter.py`.
- Avoid inserting spaces between CJK and ASCII when formatting.
- Preserve user line breaks in subtitles.

## Logging and Debug
- Project uses `print` for warnings and errors.
- Keep debug prints short and actionable.

## Dependencies
- Python packages listed in `requirements.txt`.
- External tools: mpv/libmpv and FFmpeg.
- Do not add new dependencies without strong need.

## Packaging Notes
- PyInstaller commands are source of truth in `PACKAGING.md`.
- When adding assets, ensure they are included in build.
- Use `resource_path` for runtime asset resolution.

## Contribution Guidelines
- Keep changes minimal and focused.
- Avoid refactors during bug fixes.
- Do not change UI layout unless explicitly requested.
- Match existing patterns in nearby code.

## Common Entry Points
- App startup: `src/main.py`.
- Timeline UI: `src/ui/timeline_view.py`.
- Video player: `src/ui/video_player.py`.
- Subtitle list: `src/ui/subtitle_list.py`.

## Project Data
- Project files use `.sep` extension.
- `.sep` is JSON with `version`, `video_path`, `subtitles`.
- Optional view state: `playhead_time`, `timeline_zoom`.

## Expectations for Agents
- Read relevant files before editing.
- Prefer small diffs.
- Do not invent APIs.
- Confirm assumptions when unclear.
- Update this file if workflow changes.

## Quick Command Summary
- Run app: `python src/main.py`.
- Build (macOS/Linux): see Build section.
- Build (Windows): see Build section.
- Lint: N/A.
- Tests: N/A.

## Files to Check First
- `README.md` for setup and run.
- `PACKAGING.md` for build.
- `requirements.txt` for deps.
- `src/utils/system.py` for resource paths.

## Single Test Guidance
- There is no test harness.
- If tests are added later, document single-test commands here.

## Style Summary
- 4-space indent, explicit imports, simple guards, signal-driven UI.
- Keep UI logic in widgets and heavy work in threads.

## End
