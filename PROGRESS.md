# Progress Log

## v1.0.27

- Fix macOS startup after Homebrew upgrades by keeping the bundled media libraries relocatable. Restore the Windows build with a verified libmpv archive.
- Protect existing projects, preserve unresolved recovery files, and track unsaved state across undo/redo. Support projects without media and read matching SRT sidecars on direct media open.
- Keep rows in sync after retiming, commit pending text before a split or merge, validate timestamps, and preserve millisecond precision and UTF-8 BOM input.
- Reset audio-only state across clips, invalidate stale caches, seek on scrub release, restore zoom after the waveform loads, and keep one Ctrl+E binding.
- Refresh only affected items for text changes and text-only undo/redo. Scale visible timeline labels as the viewport changes.

Run from the project root with Python 3.10, libmpv, ffmpeg and ffprobe available:

```sh
uv sync --frozen --no-dev
uv run --frozen --no-dev python src/main.py
```

Regression suite (isolated settings and fixtures, headless Qt):

```sh
uv run --frozen --no-dev python -m unittest discover -s tests -v
```

## Previous notes
- Persisted playhead position and timeline zoom in `.sep` projects and restored on load.
- Synced timeline block clicks to list view selection and added live subtitle preview while scrubbing.
- Refined preview edit box selection (double-click ASCII word, triple-click select-all).
- Added non-blocking save toast feedback.
- Disabled subtitle overlay auto-wrapping so only explicit newlines break lines.
