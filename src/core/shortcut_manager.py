from PyQt6.QtGui import QShortcut
from PyQt6.QtGui import QKeySequence

class ShortcutManager:
    def __init__(self, main_window):
        self.main_window = main_window
        self.shortcuts = []

    def apply_shortcuts(self):
        """Apply all shortcuts to the main window."""
        # Clear existing shortcuts
        for shortcut in self.shortcuts:
            shortcut.setParent(None)
        self.shortcuts.clear()

        # Playback shortcuts
        self._add_shortcut("Space", self.main_window.player.toggle_pause, "Play/Pause")

        # Editing shortcuts
        self._add_shortcut("S", self.main_window.perform_split, "Split subtitle at playhead")
        self._add_shortcut("D", self.main_window.add_blank_subtitle, "Add blank subtitle")
        self._add_shortcut("Ctrl+M", self.main_window.merge_subtitles, "Merge selected subtitles")
        self._add_shortcut("Ctrl+F", self.main_window.search_manager.show_find_replace, "Find & Replace")
        self._add_shortcut("Delete", self.main_window.delete_selected, "Delete selected subtitles")
        self._add_shortcut("Backspace", self.main_window.delete_selected, "Delete selected subtitles")

        # History shortcuts
        self._add_shortcut("Ctrl+Z", self.main_window.undo, "Undo")
        self._add_shortcut("Ctrl+Y", self.main_window.redo, "Redo")

        # Selection shortcuts
        self._add_shortcut("Ctrl+A", lambda: self._select_all(), "Select all subtitles")

        # Navigation shortcuts
        self._add_shortcut("T", self.main_window.toggle_list_view, "Toggle list view")

        # Export shortcut
        self._add_shortcut("Ctrl+E", self.main_window.project_controller.export_final_srt, "Export SRT")

        # Speed shortcuts
        self._add_shortcut("K", lambda: self.main_window.nudge_speed(-0.25), "Decrease speed")
        self._add_shortcut("L", lambda: self.main_window.nudge_speed(0.25), "Increase speed")

        # Timeline shortcuts
        self._add_shortcut("Ctrl+=", self.main_window.timeline.zoom_in, "Zoom in timeline")
        self._add_shortcut("Ctrl+-", self.main_window.timeline.zoom_out, "Zoom out timeline")
        self._add_shortcut("Ctrl+Shift+A", self.main_window.timeline.select_blocks_after_playhead, "Select blocks after playhead")
        self._add_shortcut("Ctrl+Shift+B", self.main_window.timeline.select_blocks_before_playhead, "Select blocks before playhead")

    def _add_shortcut(self, key_sequence, callback, description=""):
        """Add a shortcut to the manager."""
        shortcut = QShortcut(QKeySequence(key_sequence), self.main_window)
        shortcut.activated.connect(callback)
        if description:
            shortcut.setWhatsThis(description)
        self.shortcuts.append(shortcut)

    def _select_all(self):
        """Select all subtitle items in the timeline."""
        for item in self.main_window.timeline.scene.items():
            if hasattr(item, 'setSelected'):
                item.setSelected(True)