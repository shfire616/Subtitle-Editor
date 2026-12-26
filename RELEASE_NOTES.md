## Sub Editor 1.0.27

- **macOS (Apple Silicon):** Fix startup after Homebrew upgrades by loading the media libraries bundled with Sub Editor.
- **Project safety:** Confirm changes before switching projects, protect existing `.sep` files on first save, preserve recovery data after a failed restore, and reopen subtitle-only projects.
- **Subtitle editing:** Keep the list aligned after retiming, commit new text before splitting or merging, handle UTF-8 BOM and millisecond timestamps, and recover from invalid time input without quitting.
- **Playback:** Invalidate stale waveform caches, reset audio-only mode when switching clips, seek to the final scrub position and restore timeline zoom.
- **Performance:** Refresh only the affected rows and timeline items on text edits and text-only undo/redo. Rescale visible labels as you scroll and zoom.
- **Shortcuts and packaging:** Restore Ctrl+E export and the Windows x64 build.

### Downloads

- **macOS Apple Silicon:** `Sub-Editor-macOS-ARM.dmg` — open the disk image and drag Sub Editor to Applications.
- **Windows x64:** `Sub-Editor-Windows.zip` — extract the entire folder before launching.
- **Linux amd64 (Debian/Ubuntu):** `Sub-Editor-Linux.deb`.
