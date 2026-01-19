import sys
import os

# macOS specific: ensure libmpv is found in Homebrew paths
# MUST be done before importing any module that uses python-mpv
if sys.platform == 'darwin':
    os.environ["DYLD_LIBRARY_PATH"] = os.environ.get("DYLD_LIBRARY_PATH", "") + ":/opt/homebrew/lib:/usr/local/lib"

import locale
import time

# 1. Set locale to 'C' for consistent float parsing
try:
    locale.setlocale(locale.LC_NUMERIC, 'C')
except Exception as e:
    print(f"Warning: Could not set locale: {e}")

from PyQt6.QtWidgets import (QApplication, QMainWindow, QVBoxLayout, QWidget, 
                             QPushButton, QHBoxLayout, QSplitter, QSplitterHandle, QLineEdit, QComboBox, 
                             QLabel, QFileDialog, QMessageBox, QMenu, QDialog, QGridLayout)
from PyQt6.QtGui import QAction, QKeySequence, QDesktopServices, QFont, QShortcut
from PyQt6.QtCore import Qt, QTimer, QSettings

from ui.video_player import VideoPlayer
from ui.timeline_view import TimelineView
from ui.subtitle_list import SubtitleListWidget
from ui.widgets.subtitle_item import SubtitleItem  # Import needed for isinstance check
from ui.widgets.split_dialog import SplitDialog
from ui.find_replace_dialog import FindReplaceDialog
from core.workers import AudioExtractionWorker, AudioOnlyExtractionWorker
from core.subtitle_parser import SubtitleParser, Subtitle
from core.history_manager import HistoryManager
from core.shortcut_manager import ShortcutManager
from utils.text_formatter import auto_format_text
from utils.system import setup_environment, resource_path

VERSION = "1.0.2"
COPYRIGHT = "Copyright © 2025 William Tam"

class NoDragSplitterHandle(QSplitterHandle):
    """Splitter handle that ignores drag events (locks layout proportions)."""
    def __init__(self, orientation, parent):
        super().__init__(orientation, parent)

    def mousePressEvent(self, event):
        event.ignore()

    def mouseMoveEvent(self, event):
        event.ignore()

    def mouseReleaseEvent(self, event):
        event.ignore()

class NoDragSplitter(QSplitter):
    """Splitter that cannot be dragged by the user."""
    def __init__(self, orientation, parent=None):
        super().__init__(orientation, parent)
        self.setHandleWidth(0)
        self.setStyleSheet("QSplitter::handle { background: none; border: none; }")

    def createHandle(self):
        return NoDragSplitterHandle(self.orientation(), self)

class SubtitleEditField(QLineEdit):
    """QLineEdit with word-only double-click selection and triple-click select-all."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self._last_click_ts = 0.0
        self._click_count = 0

    def mousePressEvent(self, event):
        interval = QApplication.doubleClickInterval() / 1000.0
        now = time.monotonic()
        if now - self._last_click_ts <= interval:
            self._click_count += 1
        else:
            self._click_count = 1
        self._last_click_ts = now

        if self._click_count >= 3:
            self.selectAll()
            self._click_count = 0
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        text = self.text()
        if not text:
            super().mouseDoubleClickEvent(event)
            return

        cursor_idx = self.cursorPositionAt(event.pos())
        if cursor_idx < 0 or cursor_idx >= len(text):
            super().mouseDoubleClickEvent(event)
            return

        if not (text[cursor_idx].isascii() and text[cursor_idx].isalnum()):
            self.setCursorPosition(cursor_idx)
            event.accept()
            return

        start = cursor_idx
        while start > 0 and text[start - 1].isascii() and text[start - 1].isalnum():
            start -= 1
        end = cursor_idx
        while end < len(text) and text[end].isascii() and text[end].isalnum():
            end += 1
        self.setSelection(start, end - start)
        event.accept()

class MaxCharsDialog(QDialog):
    """Dialog to set CJK and Latin character limits."""
    def __init__(self, cjk_val, latin_val, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Character Limits")
        layout = QVBoxLayout()
        grid = QGridLayout()
        
        grid.addWidget(QLabel("CJK (Chinese/Japanese/Korean) Limit:"), 0, 0)
        self.cjk_input = QLineEdit(str(cjk_val))
        grid.addWidget(self.cjk_input, 0, 1)
        
        grid.addWidget(QLabel("Latin (English/Numbers) Limit:"), 1, 0)
        self.latin_input = QLineEdit(str(latin_val))
        grid.addWidget(self.latin_input, 1, 1)
        
        layout.addLayout(grid)
        btn_layout = QHBoxLayout()
        self.btn_save = QPushButton("Save")
        self.btn_save.clicked.connect(self.accept)
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.clicked.connect(self.reject)
        btn_layout.addStretch()
        btn_layout.addWidget(self.btn_save)
        btn_layout.addWidget(self.btn_cancel)
        layout.addLayout(btn_layout)
        self.setLayout(layout)

    def get_values(self):
        try:
            return int(self.cjk_input.text()), int(self.latin_input.text())
        except ValueError:
            return None, None

class FontSettingsDialog(QDialog):
    """Dialog to set font sizes for UI, List, and Timeline."""
    def __init__(self, ui_val, list_val, timeline_val, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Font Size Settings")
        layout = QVBoxLayout()
        grid = QGridLayout()
        
        grid.addWidget(QLabel("UI Font Size:"), 0, 0)
        self.ui_input = QLineEdit(str(ui_val))
        grid.addWidget(self.ui_input, 0, 1)
        
        grid.addWidget(QLabel("List View Font Size:"), 1, 0)
        self.list_input = QLineEdit(str(list_val))
        grid.addWidget(self.list_input, 1, 1)
        
        grid.addWidget(QLabel("Timeline Block Font Size:"), 2, 0)
        self.timeline_input = QLineEdit(str(timeline_val))
        grid.addWidget(self.timeline_input, 2, 1)
        
        layout.addLayout(grid)
        btn_layout = QHBoxLayout()
        self.btn_save = QPushButton("Save")
        self.btn_save.clicked.connect(self.accept)
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.clicked.connect(self.reject)
        btn_layout.addStretch()
        btn_layout.addWidget(self.btn_save)
        btn_layout.addWidget(self.btn_cancel)
        layout.addLayout(btn_layout)
        self.setLayout(layout)

    def get_values(self):
        try:
            return int(self.ui_input.text()), int(self.list_input.text()), int(self.timeline_input.text())
        except ValueError:
            return None, None, None

class AdvancedSettingsDialog(QDialog):
    """Dialog to set advanced playback and audio extraction settings."""
    def __init__(self, pre_roll_ms, pre_roll_timeout_ms, sample_rate, flac_compression, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Advanced Settings")
        layout = QVBoxLayout()
        grid = QGridLayout()

        grid.addWidget(QLabel("Pre-roll (ms):"), 0, 0)
        self.pre_roll_input = QLineEdit(str(pre_roll_ms))
        grid.addWidget(self.pre_roll_input, 0, 1)

        grid.addWidget(QLabel("Pre-roll Timeout (ms):"), 1, 0)
        self.pre_roll_timeout_input = QLineEdit(str(pre_roll_timeout_ms))
        grid.addWidget(self.pre_roll_timeout_input, 1, 1)

        grid.addWidget(QLabel("Audio-Only Sample Rate (Hz):"), 2, 0)
        self.sample_rate_input = QLineEdit(str(sample_rate))
        grid.addWidget(self.sample_rate_input, 2, 1)

        grid.addWidget(QLabel("FLAC Compression Level (0-12):"), 3, 0)
        self.flac_compression_input = QLineEdit(str(flac_compression))
        grid.addWidget(self.flac_compression_input, 3, 1)

        layout.addLayout(grid)
        btn_layout = QHBoxLayout()
        self.btn_save = QPushButton("Save")
        self.btn_save.clicked.connect(self.accept)
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.clicked.connect(self.reject)
        btn_layout.addStretch()
        btn_layout.addWidget(self.btn_save)
        btn_layout.addWidget(self.btn_cancel)
        layout.addLayout(btn_layout)
        self.setLayout(layout)

    def get_values(self):
        try:
            return (
                int(self.pre_roll_input.text()),
                int(self.pre_roll_timeout_input.text()),
                int(self.sample_rate_input.text()),
                int(self.flac_compression_input.text()),
            )
        except ValueError:
            return None, None, None, None

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Sub Editor")
        self.setGeometry(100, 100, 1200, 800)
        
        # Settings / Persistence (Initialize early)
        self.settings = QSettings("SubEditor", "Configs")
        self.merge_with_space = self.settings.value("merge_with_space", True, type=bool)
        
        # Max Chars Limits (Dual Mode)
        self.max_chars_latin = int(self.settings.value("max_chars_latin", 40))
        self.max_chars_cjk = int(self.settings.value("max_chars_cjk", 20))
        
        # Font Sizes
        self.ui_font_size = int(self.settings.value("ui_font_size", 10))
        self.list_font_size = int(self.settings.value("list_font_size", 10))
        self.timeline_font_size = int(self.settings.value("timeline_font_size", 11))
        
        # Advanced Settings
        default_pre_roll = int(os.environ.get("SUBEDITOR_PRE_ROLL_MS", "300"))
        default_pre_roll_timeout = int(os.environ.get("SUBEDITOR_PRE_ROLL_TIMEOUT_MS", "1500"))
        self.pre_roll_ms = int(self.settings.value("pre_roll_ms", default_pre_roll))
        self.pre_roll_timeout_ms = int(self.settings.value("pre_roll_timeout_ms", default_pre_roll_timeout))
        self.audio_only_sample_rate = int(self.settings.value("audio_only_sample_rate", 16000))
        self.audio_only_compression_level = int(self.settings.value("audio_only_compression_level", 8))

        # Data & State
        self.subtitles = []
        self.history = HistoryManager()
        self.shortcut_manager = ShortcutManager(self)
        self.selected_sub_item = None # Track currently selected block
        self._last_preview_index = None  # cache to avoid full scan every tick
        self.current_file_path = None
        self.is_dirty = False
        self.audio_only_enabled = False
        self.audio_only_path = None
        self.audio_only_worker = None
        self._pending_audio_only_seek = None
        self._pending_audio_only_play = False
        self._current_media_is_audio = False
        self._pending_playhead_time = None
        self._pending_player_seek_time = None
        self._pending_timeline_zoom = None
        
        # Find & Replace State
        self.find_dialog = None
        self.last_find_index = -1

        # Auto-Save Timer
        self.autosave_timer = QTimer(self)
        self.autosave_timer.interval = 60000 # 60 seconds
        self.autosave_timer.timeout.connect(self.perform_autosave)
        self.autosave_timer.start()

        self.create_menu_bar()

        # Central Widget & Layout
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        # Main Layout (Horizontal)
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        # Main Horizontal Splitter (Editor Area | List View)
        self.main_splitter = QSplitter(Qt.Orientation.Horizontal)
        main_layout.addWidget(self.main_splitter)
        
        # --- LEFT PANEL: Video + Timeline ---
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(0)
        
        # Vertical Splitter (Video | Timeline) - Locked
        self.v_splitter = NoDragSplitter(Qt.Orientation.Vertical)
        left_layout.addWidget(self.v_splitter)
        
        # 1. Top Area (Video + Controls)
        top_container = QWidget()
        top_layout = QVBoxLayout(top_container)
        
        self.player = VideoPlayer()
        self.player.set_pre_roll_settings(self.pre_roll_ms, self.pre_roll_timeout_ms)
        self.player.pos_changed.connect(self.on_player_time_changed)
        # Drift signals removed as feature is deprecated
        # self.player.drift_measured.connect(self.on_drift_measured)
        # self.player.drift_failed.connect(self.on_drift_failed)
        top_layout.addWidget(self.player, stretch=1)

        # Text Editor Row
        editor_layout = QHBoxLayout()
        self.edit_field = SubtitleEditField()
        self.edit_field.setPlaceholderText("Select a subtitle block to edit text...")
        self.edit_field.textChanged.connect(self.on_text_edited)
        self.edit_field.editingFinished.connect(self.commit_history)
        editor_layout.addWidget(self.edit_field)
        top_layout.addLayout(editor_layout)

        # Controls Row
        controls_layout = QHBoxLayout()
        self.btn_play = QPushButton("Play/Pause")
        self.btn_play.clicked.connect(self.player.toggle_pause)
        
        # Audio-Only Toggle
        self.btn_audio_only = QPushButton("Audio-Only: Off")
        self.btn_audio_only.setCheckable(True)
        self.btn_audio_only.setChecked(False)
        self.btn_audio_only.setToolTip("Use extracted audio-only playback for tighter timing")
        self.btn_audio_only.toggled.connect(self.toggle_audio_only)
        
        # Speed Selection
        self.lbl_speed = QLabel("Speed:")
        self.combo_speed = QComboBox()
        self.speed_options = ["1.0x", "1.25x", "1.5x", "1.75x", "2.0x", "2.25x", "2.5x"]
        self.combo_speed.addItems(self.speed_options)
        self.combo_speed.currentTextChanged.connect(self.change_speed)
        
        # Toggle List View Button
        self.btn_toggle_list = QPushButton("<<<")
        self.btn_toggle_list.setFixedWidth(40)
        self.btn_toggle_list.setToolTip("Toggle List View")
        self.btn_toggle_list.clicked.connect(self.toggle_list_view)

        controls_layout.addWidget(self.btn_play)
        controls_layout.addWidget(self.btn_audio_only)
        controls_layout.addStretch()
        
        # Auto-Format Button
        self.btn_auto_format = QPushButton("Auto-Format")
        self.btn_auto_format.setToolTip("Smart Format: Remove spaces between CJK and Alphanumeric")
        self.btn_auto_format.clicked.connect(self.perform_auto_format)
        controls_layout.addWidget(self.btn_auto_format)
        
        # Find & Replace Button
        self.btn_find_replace = QPushButton("Find & Replace")
        self.btn_find_replace.clicked.connect(self.show_find_replace)
        controls_layout.addWidget(self.btn_find_replace)
        
        controls_layout.addWidget(self.lbl_speed)
        controls_layout.addWidget(self.combo_speed)
        controls_layout.addWidget(self.btn_toggle_list)
        
        top_layout.addLayout(controls_layout)
        self.v_splitter.addWidget(top_container)
        
        # 2. Bottom: Timeline Area
        timeline_container = QWidget()
        timeline_layout = QVBoxLayout(timeline_container)
        timeline_layout.setContentsMargins(10, 0, 10, 0)
        timeline_layout.setSpacing(0)
        
        # Timeline View
        self.timeline = TimelineView()
        self.timeline.setFixedHeight(250)
        self.timeline.time_seek_request.connect(self.player.seek)
        self.timeline.playhead_moved.connect(self.update_preview_subtitle)
        self.timeline.subtitle_clicked.connect(self.on_timeline_subtitle_clicked)
        self.timeline.data_changed.connect(self.commit_history)
        self.timeline.edit_request.connect(lambda: self.edit_field.setFocus())
        # Selection signal
        self.timeline.scene.selectionChanged.connect(self.on_selection_changed)
        self.timeline.subtitle_split_request.connect(self.perform_split)
        
        timeline_layout.addWidget(self.timeline)
        self.v_splitter.addWidget(timeline_container)
        
        # Fixed proportions (Video : Timeline = 4 : 1)
        self.v_splitter.setStretchFactor(0, 4)
        self.v_splitter.setStretchFactor(1, 1)
        self.v_splitter.setSizes([800, 250])
        
        self.main_splitter.addWidget(left_panel)

        # --- RIGHT PANEL: List View ---
        self.list_view = SubtitleListWidget()
        self.list_view.set_max_chars_limits(self.max_chars_latin, self.max_chars_cjk)
        self.list_view.set_font_size(self.list_font_size)
        self.list_view.jump_to_time.connect(self.player.seek)
        self.list_view.selection_changed_from_list.connect(self.on_list_selection)
        self.list_view.text_edited.connect(self.on_list_text_edited)
        self.list_view.time_edited.connect(self.on_list_time_edited)
        self.list_view.split_requested.connect(self.on_list_split)
        self.list_view.merge_requested.connect(self.on_list_merge)
        self.list_view.merge_next_requested.connect(self.on_list_merge_next)
        
        self.main_splitter.addWidget(self.list_view)
        
        # Main Splitter Ratios (3 : 1)
        self.main_splitter.setStretchFactor(0, 3)
        self.main_splitter.setStretchFactor(1, 1)
        self.main_splitter.setSizes([900, 300]) # Initial sizes hint
        

        # Support Drag and Drop
        self.setAcceptDrops(True)
        self.worker = None
        
        # Restore UI State (Window size, etc.)
        self.restore_ui_state()
        
        # Apply fonts after all UI is ready
        self.apply_ui_font()

        # Non-blocking toast for status updates
        self._toast = QLabel(self)
        self._toast.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._toast.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._toast.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._toast.setStyleSheet(
            "QLabel { background-color: rgba(0, 0, 0, 180); color: white; "
            "border-radius: 6px; padding: 6px 12px; }"
        )
        self._toast.hide()
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self._toast.hide)
        
        # Crash recovery logic
        was_clean_exit = self.settings.value("clean_exit", True, type=bool)
        if not was_clean_exit:
            QTimer.singleShot(500, self.check_autosave_recovery)
        
        # Mark as not clean exit until closeEvent is called
        self.settings.setValue("clean_exit", False)

    def check_autosave_recovery(self):
        """Checks if an auto-save file exists from a previous crash."""
        temp_dir = os.path.join(os.getcwd(), "temp")
        autosave_path = os.path.join(temp_dir, "autosave.sep")
        
        if os.path.exists(autosave_path):
            reply = QMessageBox.question(
                self, "Auto-Save Recovery",
                "The application was not closed properly. Would you like to recover your unsaved work?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            
            if reply == QMessageBox.StandardButton.Yes:
                self.handle_file_open(autosave_path)
                self.current_file_path = None
                self.is_dirty = True
                self.setWindowTitle("Sub Editor - Recovered Project *")
            
            # Clean up the file after decision
            try:
                os.remove(autosave_path)
            except:
                pass

    def restore_ui_state(self):
        """Restore window geometry and layout state."""
        # Window Geometry
        geometry = self.settings.value("window_geometry")
        if geometry:
            self.restoreGeometry(geometry)
        
        # Main Splitter (Editor | List)
        state = self.settings.value("main_splitter_state")
        if state:
            self.main_splitter.restoreState(state)

        # Vertical Splitter (Video | Timeline)
        v_state = self.settings.value("v_splitter_state")
        if v_state:
            self.v_splitter.restoreState(v_state)

        # List View Columns
        header_state = self.settings.value("list_header_state")
        if header_state:
            self.list_view.horizontalHeader().restoreState(header_state)

        # Restore List View Visibility
        list_visible = self.settings.value("list_view_visible", True, type=bool)
        self.list_view.setVisible(list_visible)

        # Sync Toggle Button Text
        if not list_visible:
            self.btn_toggle_list.setText(">>>")
        else:
            self.btn_toggle_list.setText("<<<")

        # Apply shortcuts after all UI is ready
        self.shortcut_manager.apply_shortcuts()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_toast") and self._toast.isVisible():
            self._position_toast()

    def _position_toast(self):
        if not self._toast.isVisible():
            self._toast.adjustSize()
        margin = 24
        x = max(0, (self.width() - self._toast.width()) // 2)
        y = max(0, self.height() - self._toast.height() - margin)
        self._toast.move(x, y)

    def _show_toast(self, message, timeout_ms=1500):
        self._toast.setText(message)
        self._toast.adjustSize()
        self._position_toast()
        self._toast.show()
        self._toast.raise_()
        self._toast_timer.start(timeout_ms)

    def _capture_view_state(self):
        playhead_time = 0.0
        if self.player:
            playhead_time = self.player.get_current_time()
        elif self.timeline:
            playhead_time = self.timeline.current_time
        timeline_zoom = self.timeline.zoom_level if self.timeline else 1.0
        return playhead_time, timeline_zoom

    def _apply_pending_timeline_state(self):
        if self._pending_timeline_zoom is not None:
            self.timeline.set_zoom_level(self._pending_timeline_zoom)
            self._pending_timeline_zoom = None
        if self._pending_playhead_time is not None:
            playhead_time = self._pending_playhead_time
            if self.timeline.duration_seconds > 0:
                playhead_time = max(0.0, min(playhead_time, self.timeline.duration_seconds))
            self.timeline.update_playhead(playhead_time)
            self.update_preview_subtitle(playhead_time)
            self._pending_playhead_time = None

    def _apply_pending_playhead_to_player(self):
        if self._pending_player_seek_time is None or not self.player:
            return
        self.player.seek(self._pending_player_seek_time)
        self._pending_player_seek_time = None

    def closeEvent(self, event):
        """Handle application close with unsaved changes check."""
        if self.is_dirty and self.subtitles:
            reply = QMessageBox.question(
                self, "Unsaved Changes",
                "You have unsaved changes. Would you like to save them before exiting?",
                QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Save
            )

            if reply == QMessageBox.StandardButton.Save:
                self.save_file()
                # If save_file fails or user cancels the save dialog inside save_file_as, 
                # we should check again if it's still dirty
                if self.is_dirty:
                    event.ignore()
                    return
            elif reply == QMessageBox.StandardButton.Cancel:
                event.ignore()
                return
            # If Discard, we just proceed to close

        """Save UI state and clean up on exit."""
        self.settings.setValue("window_geometry", self.saveGeometry())
        self.settings.setValue("main_splitter_state", self.main_splitter.saveState())
        self.settings.setValue("v_splitter_state", self.v_splitter.saveState())
        self.settings.setValue("list_header_state", self.list_view.horizontalHeader().saveState())
        self.settings.setValue("list_view_visible", self.list_view.isVisible())
        
        # Mark as clean exit
        self.settings.setValue("clean_exit", True)
        
        # Clean up auto-save on clean exit
        temp_dir = os.path.join(os.getcwd(), "temp")
        autosave_path = os.path.join(temp_dir, "autosave.sep")
        if os.path.exists(autosave_path):
            try:
                os.remove(autosave_path)
            except:
                pass
                
        super().closeEvent(event)

    def on_list_selection(self, index):
        """Syncs selection from List View -> Timeline."""
        if 0 <= index < len(self.subtitles):
            target_sub = self.subtitles[index]
            # Find corresponding item in scene
            for item in self.timeline.scene.items():
                if isinstance(item, SubtitleItem) and item.subtitle == target_sub:
                    self.timeline.scene.blockSignals(True) # Prevent feedback loop
                    self.timeline.scene.clearSelection()
                    item.setSelected(True)
                    self.timeline.scene.blockSignals(False)
                    # Also update edit field manually since we blocked signals
                    self.selected_sub_item = item
                    self.edit_field.blockSignals(True)
                    self.edit_field.setText(target_sub.text)
                    self.edit_field.blockSignals(False)
                    break

    def on_list_time_edited(self, index, type_str, new_seconds):
        """Handle start/end time editing from List View."""
        if 0 <= index < len(self.subtitles):
            sub = self.subtitles[index]
            changed = False
            
            if type_str == "start":
                # Ensure start is before end
                if new_seconds < sub.end_time: 
                    sub.start_time = new_seconds
                    changed = True
            elif type_str == "end":
                # Ensure end is after start
                if new_seconds > sub.start_time:
                    sub.end_time = new_seconds
                    changed = True
            
            if changed:
                # Re-sort and re-index in case order changed
                self.subtitles.sort(key=lambda s: s.start_time)
                for i, s in enumerate(self.subtitles, 1):
                    s.index = i
                
                # Full refresh of timeline and list
                self.timeline.set_subtitles(self.subtitles)
                self.commit_history()

    def on_list_text_edited(self, index, new_text):
        """Handle text editing directly in the List View table."""
        if 0 <= index < len(self.subtitles):
            sub = self.subtitles[index]
            if sub.text != new_text:
                sub.text = new_text
                # Update length in list view (color check based on text content)
                self.list_view.update_len_display(index, new_text)
                
                self.timeline.update_items_scale() # Refresh visual text on timeline
                self.commit_history()
                
                # Sync back to Edit Field if selected
                if self.selected_sub_item and self.selected_sub_item.subtitle == sub:
                     self.edit_field.setText(new_text)

    def on_selection_changed(self):
        selected = self.timeline.scene.selectedItems()
        if selected and isinstance(selected[0], SubtitleItem):
            self.selected_sub_item = selected[0]
            self.edit_field.blockSignals(True)
            self.edit_field.setText(self.selected_sub_item.subtitle.text)
            self.edit_field.blockSignals(False)
            
            # Sync to List View
            try:
                idx = self.subtitles.index(self.selected_sub_item.subtitle)
                self.list_view.select_row_by_index(idx)
            except ValueError:
                pass
        else:
            self.selected_sub_item = None
            self.edit_field.clear()

    def on_timeline_subtitle_clicked(self, item):
        if not isinstance(item, SubtitleItem):
            return
        try:
            idx = self.subtitles.index(item.subtitle)
        except ValueError:
            return
        self.list_view.select_row_by_index(idx)

    def on_text_edited(self, text):
        if self.selected_sub_item:
            self.selected_sub_item.subtitle.text = text
            self.selected_sub_item.refresh()
            
            # Sync to List View (Find row by index)
            # This assumes list view is in sync with self.subtitles list order
            if 0 <= self.selected_sub_item.subtitle.index - 1 < self.list_view.rowCount():
                 # subtitle.index is 1-based usually, need to be careful
                 # Actually, better to use list index
                 try:
                     idx = self.subtitles.index(self.selected_sub_item.subtitle)
                     item = self.list_view.item(idx, 3) # Column 3 is Text
                     if item:
                         item.setText(text.replace('\n', ' '))
                         # Update length column with content-aware color logic
                         self.list_view.update_len_display(idx, text)
                 except ValueError:
                     pass

            if self.player:
                 current_time = self.player.get_current_time()
                 self.update_preview_subtitle(current_time)

    def show_find_replace(self):
        if not self.find_dialog:
            self.find_dialog = FindReplaceDialog(self)
            self.find_dialog.find_next.connect(self.perform_find_next)
            self.find_dialog.replace_current.connect(self.perform_replace_current)
            self.find_dialog.replace_all.connect(self.perform_replace_all)
        
        self.find_dialog.show()
        self.find_dialog.activateWindow()
        self.find_dialog.raise_()

    def perform_find_next(self, text, case_sensitive):
        if not self.subtitles:
            return

        start_idx = self.last_find_index + 1
        count = len(self.subtitles)
        
        for i in range(count):
            idx = (start_idx + i) % count
            sub = self.subtitles[idx]
            content = sub.text
            
            if not case_sensitive:
                content = content.lower()
                search_term = text.lower()
            else:
                search_term = text
            
            if search_term in content:
                self.last_find_index = idx
                # Select in list view (which syncs to timeline)
                self.list_view.select_row_by_index(idx)
                # Also ensure we jump there to see it
                self.player.seek(sub.start_time)
                return
        
        QMessageBox.information(self, "Find", f"'{text}' not found.")

    def perform_replace_current(self, find_text, replace_text, case_sensitive):
        # We need a currently selected item
        if not self.selected_sub_item:
            self.perform_find_next(find_text, case_sensitive)
            return

        sub = self.selected_sub_item.subtitle
        content = sub.text
        
        # Check if current selection actually matches
        check_content = content if case_sensitive else content.lower()
        check_find = find_text if case_sensitive else find_text.lower()
        
        if check_find in check_content:
            # Perform replacement
            # Note: simple string replace might replace multiple in the same block, which is usually desired
            if not case_sensitive:
                # Case insensitive replace is trickier in Python standard lib
                import re
                pattern = re.compile(re.escape(find_text), re.IGNORECASE)
                new_text = pattern.sub(replace_text, content)
            else:
                new_text = content.replace(find_text, replace_text)
            
            if new_text != content:
                sub.text = new_text
                self.selected_sub_item.refresh()
                self.commit_history()
                
                # Move to next
                self.perform_find_next(find_text, case_sensitive)
        else:
            # Current doesn't match, just find next
            self.perform_find_next(find_text, case_sensitive)

    def perform_replace_all(self, find_text, replace_text, case_sensitive):
        count = 0
        import re
        pattern = re.compile(re.escape(find_text), re.IGNORECASE) if not case_sensitive else None
        
        changed = False
        for sub in self.subtitles:
            if not case_sensitive:
                new_text, n = pattern.subn(replace_text, sub.text)
            else:
                new_text = sub.text.replace(find_text, replace_text)
                n = sub.text.count(find_text) # Approximation for count if changed
            
            if sub.text != new_text:
                sub.text = new_text
                count += n
                changed = True
        
        if changed:
            self.timeline.set_subtitles(self.subtitles) # Refresh all visuals
            self.commit_history()
            QMessageBox.information(self, "Replace All", f"Replaced {count} occurrences.")
        else:
            QMessageBox.information(self, "Replace All", "No matches found.")

    def toggle_list_view(self):
        # 1. Handle Maximized/Fullscreen (don't resize window)
        if self.isMaximized() or self.isFullScreen():
            if self.list_view.isVisible():
                self.list_view.hide()
                self.btn_toggle_list.setText(">>>")
            else:
                self.list_view.show()
                self.btn_toggle_list.setText("<<<")
            return

        # 2. Normal Mode
        if self.list_view.isVisible():
            # HIDING
            width_to_save = self.list_view.width()
            # Only save if it's a reasonable width (e.g. not 0)
            if width_to_save > 10:
                self.settings.setValue("last_list_view_width", width_to_save)
            
            self.list_view.hide()
            self.btn_toggle_list.setText(">>>")
            
            # Shrink Window
            # Ensure we don't shrink below a minimum useful width
            new_win_width = max(400, self.width() - width_to_save)
            self.resize(new_win_width, self.height())
            
        else:
            # SHOWING
            saved_width = int(self.settings.value("last_list_view_width", 300))
            
            # Expand Window
            self.resize(self.width() + saved_width, self.height())
            
            self.list_view.show()
            self.btn_toggle_list.setText("<<<")
            
            # Distribute space: Left keeps its effective size, Right gets saved_width
            # We assume the new space added to window should go to the list view.
            self.main_splitter.setSizes([self.width() - saved_width, saved_width])

    def change_speed(self, text):
        if text:
            try:
                val = float(text.replace("x", ""))
                self.player.set_speed(val)
                self.player.setFocus() 
            except ValueError:
                pass

    def confirm_close_project(self):

        """Checks for unsaved changes before closing/opening project. Returns True if safe to proceed."""
        if self.is_dirty and self.subtitles:
            reply = QMessageBox.question(
                self, "Unsaved Changes",
                "You have unsaved changes. Would you like to save them?",
                QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Save
            )

            if reply == QMessageBox.StandardButton.Save:
                self.save_file()
                if self.is_dirty: # Save failed or cancelled
                    return False
            elif reply == QMessageBox.StandardButton.Cancel:
                return False
        return True

    def close_project(self):
        """Closes the current project and resets the application state."""
        if not self.confirm_close_project():
            return

        # Stop Playback & Reset Player
        self.player.reset()
        
        # Reset Audio-Only
        if self.audio_only_enabled:
            self.btn_audio_only.blockSignals(True)
            self.btn_audio_only.setChecked(False)
            self.btn_audio_only.setText("Audio-Only: Off")
            self.btn_audio_only.blockSignals(False)
            self.audio_only_enabled = False
        self.audio_only_path = None
        self._current_media_is_audio = False
        self.btn_audio_only.setEnabled(True)

        # Clear Data
        self.subtitles = []
        self.history = HistoryManager()
        self.current_file_path = None
        self.video_path = None
        self.is_dirty = False
        
        # Clear Views
        self.timeline.set_waveform_data(0, [], 0)
        self.timeline.set_subtitles([])
        self.list_view.populate([])
        self.edit_field.clear()
        self.lbl_drift.setText("Drift: —")
        
        # Reset Window
        self.setWindowTitle("Sub Editor")
        self._show_toast("Project Closed")

    def toggle_audio_only(self, checked):
        if not self.video_path or not os.path.exists(self.video_path):
            self.btn_audio_only.setChecked(False)
            QMessageBox.warning(self, "Audio-Only", "No video loaded.")
            return

        self.audio_only_enabled = checked
        self.settings.setValue("audio_only_enabled", checked)
        
        if checked:
            if not self.audio_only_path or not os.path.exists(self.audio_only_path):
                self._generate_audio_only(self.video_path, self.player.get_current_time(), self.player.is_playing())
            else:
                self._switch_player_media(self.audio_only_path, self.player.get_current_time(), self.player.is_playing())
                self.btn_audio_only.setText("Audio-Only: On")
        else:
            self._switch_player_media(self.video_path, self.player.get_current_time(), self.player.is_playing())
            self.btn_audio_only.setText("Audio-Only: Off")

    def _switch_to_audio_only(self, video_path, seek_time, was_playing):
        if not self.audio_only_path or not os.path.exists(self.audio_only_path):
            self._generate_audio_only(video_path, seek_time, was_playing)
        else:
            self._switch_player_media(self.audio_only_path, seek_time, was_playing)

    def _generate_audio_only(self, video_path, seek_time, was_playing):
        cache_dir = os.path.join(os.path.dirname(video_path), ".subeditor_cache")
        video_hash = hashlib.md5(video_path.encode()).hexdigest()
        filename = f"{video_hash}_audio_ar{self.audio_only_sample_rate}_q{self.audio_only_compression_level}.flac"
        self.audio_only_path = os.path.join(cache_dir, filename)
        
        if os.path.exists(self.audio_only_path):
            self.on_audio_only_ready(True, self.audio_only_path, "")
            # Apply seek since ready event might not trigger seek if we short-circuit
            self._switch_player_media(self.audio_only_path, seek_time, was_playing)
            return

        self.btn_audio_only.setEnabled(False)
        self.btn_audio_only.setText("Audio-Only: Building…")
        self._pending_audio_only_seek = seek_time
        self._pending_audio_only_play = was_playing
        self.audio_only_worker = AudioOnlyExtractionWorker(
            video_path,
            self.audio_only_path,
            self.audio_only_sample_rate,
            self.audio_only_compression_level,
        )
        self.audio_only_worker.finished.connect(self.on_audio_only_ready)
        self.audio_only_worker.start()

    def _switch_player_media(self, media_path, seek_time, was_playing):
        self.player.load_video(media_path)
        def _resume():
            self.player.seek(seek_time)
            if was_playing:
                self.player.toggle_pause()
        QTimer.singleShot(250, _resume)

    def on_audio_only_ready(self, success, output_path, error):
        self.btn_audio_only.setEnabled(True)
        self.btn_audio_only.setText("Audio-Only: On" if self.audio_only_enabled else "Audio-Only: Off")
        if not success:
            QMessageBox.critical(self, "Audio-Only Error", f"Failed to extract audio:\n{error}")
            if self.audio_only_enabled:
                self.audio_only_enabled = False
                self.btn_audio_only.blockSignals(True)
                self.btn_audio_only.setChecked(False)
                self.btn_audio_only.blockSignals(False)
            return
        if self.audio_only_enabled:
            seek_time = self._pending_audio_only_seek or 0.0
            was_playing = self._pending_audio_only_play
            self._switch_player_media(output_path, seek_time, was_playing)

    def perform_auto_format(self):
        """Applies text formatting rules to all subtitles."""
        if not self.subtitles:
            return

        count = 0
        changed = False
        
        for sub in self.subtitles:
            original = sub.text
            formatted = auto_format_text(original)
            
            if formatted != original:
                sub.text = formatted
                count += 1
                changed = True
        
        if changed:
            self.timeline.set_subtitles(self.subtitles) # Refresh visuals
            self.commit_history()
            QMessageBox.information(self, "Auto-Format", f"Formatted {count} subtitles.")
        else:
            QMessageBox.information(self, "Auto-Format", "No text changes needed.")

    def nudge_speed(self, delta):
        current_text = self.combo_speed.currentText()
        try:
            current = float(current_text.replace("x", ""))
        except ValueError:
            current = 1.0
        target = current + delta
        # Clamp to available options and bounds
        speeds = [float(opt.replace("x", "")) for opt in self.speed_options]
        min_speed, max_speed = min(speeds), max(speeds)
        target = max(min_speed, min(max_speed, target))
        # Find nearest allowed speed and set via exact option string
        nearest = min(speeds, key=lambda s: abs(s - target))
        idx = speeds.index(nearest)
        self.combo_speed.setCurrentIndex(idx)

    def add_blank_subtitle(self):
        if self.timeline.waveform_data is None or self.timeline.duration_seconds <= 0:
            return
        sec_per_px = self.timeline.duration_seconds / len(self.timeline.waveform_data)
        length_sec = sec_per_px * 24  # default ~24px wide
        start = max(0.0, self.timeline.current_time)
        end = min(self.timeline.duration_seconds, start + length_sec)
        if end <= start:
            end = min(self.timeline.duration_seconds, start + max(length_sec, 0.05))
        new_sub = Subtitle(index=len(self.subtitles) + 1, start_time=start, end_time=end, text="")
        self.subtitles.append(new_sub)
        # Keep list ordered and reindex
        self.subtitles.sort(key=lambda s: s.start_time)
        for i, sub in enumerate(self.subtitles, start=1):
            sub.index = i
        self.timeline.set_subtitles(self.subtitles)
        self.commit_history()

    def on_list_split(self, row, cursor_pos):
        if 0 <= row < len(self.subtitles):
            target_sub = self.subtitles[row]
            full_text = target_sub.text
            total_chars = len(full_text)
            
            if total_chars == 0 or cursor_pos <= 0 or cursor_pos >= total_chars:
                return

            # Pro-rata time calculation
            duration = target_sub.end_time - target_sub.start_time
            ratio = cursor_pos / total_chars
            split_time = target_sub.start_time + (duration * ratio)
            
            text_part1 = full_text[:cursor_pos]
            text_part2 = full_text[cursor_pos:]
            original_end = target_sub.end_time
            
            target_sub.text = text_part1
            target_sub.end_time = split_time
            
            new_sub = Subtitle(index=target_sub.index + 1, start_time=split_time, end_time=original_end, text=text_part2)
            
            idx = self.subtitles.index(target_sub)
            self.subtitles.insert(idx + 1, new_sub)
            self.timeline.set_subtitles(self.subtitles)
            self.commit_history()

    def handle_merge_request(self, item):
        pass

    def handle_merge_next_request(self, item):
        pass

    def on_list_merge(self, row):
        if 0 <= row < len(self.subtitles):
            if row > 0:
                # Merge with previous
                prev_row = row - 1
                # Select both rows
                self.list_view.select_row(prev_row)
                self.list_view.select_row(row, add=True)
                self.merge_subtitles()

    def on_list_merge_next(self, row):
        if 0 <= row < len(self.subtitles):
            if row < len(self.subtitles) - 1:
                # Merge with next
                next_row = row + 1
                # Select both rows
                self.list_view.select_row(row)
                self.list_view.select_row(next_row, add=True)
                self.merge_subtitles()

    def handle_split_request(self, item):
        pass

    def show_max_chars_settings(self):
        dialog = MaxCharsDialog(self.max_chars_cjk, self.max_chars_latin, self)
        if dialog.exec():
            cjk_val, latin_val = dialog.get_values()
            if cjk_val is not None and latin_val is not None:
                self.max_chars_cjk = cjk_val
                self.max_chars_latin = latin_val
                self.settings.setValue("max_chars_cjk", cjk_val)
                self.settings.setValue("max_chars_latin", latin_val)
                self.list_view.set_max_chars_limits(latin_val, cjk_val)

    def show_font_settings(self):
        dialog = FontSettingsDialog(self.ui_font_size, self.list_font_size, self.timeline_font_size, self)
        if dialog.exec():
            ui_val, list_val, timeline_val = dialog.get_values()
            if ui_val is not None:
                self.ui_font_size = ui_val
                self.list_font_size = list_val
                self.timeline_font_size = timeline_val

                # Save
                self.settings.setValue("ui_font_size", ui_val)
                self.settings.setValue("list_font_size", list_val)
                self.settings.setValue("timeline_font_size", timeline_val)

                # Apply
                self.apply_ui_font()
                self.list_view.set_font_size(list_val)
                for item in self.timeline.scene.items():
                    if isinstance(item, SubtitleItem):
                        item.set_font_size(timeline_val)

    def apply_ui_font(self):
        font = QApplication.font()
        font.setPointSize(self.ui_font_size)
        QApplication.instance().setFont(font)

        # Explicitly set font on the main window and all child widgets
        self.setFont(font)
        for widget in self.findChildren(QWidget):
            # Skip list_view and timeline items as they have their own font logic
            if widget == self.list_view:
                continue
            widget.setFont(font)

        # Ensure the edit field also gets it
        if hasattr(self, 'edit_field'):
            self.edit_field.setFont(font)

    def show_advanced_settings(self):
        dialog = AdvancedSettingsDialog(
            self.pre_roll_ms,
            self.pre_roll_timeout_ms,
            self.audio_only_sample_rate,
            self.audio_only_compression_level,
            self,
        )
        if dialog.exec():
            pre_roll_ms, pre_roll_timeout_ms, sample_rate, flac_compression = dialog.get_values()
            if None in (pre_roll_ms, pre_roll_timeout_ms, sample_rate, flac_compression):
                QMessageBox.warning(self, "Advanced Settings", "Please enter valid integer values.")
                return
            if pre_roll_ms < 0 or pre_roll_timeout_ms < 0 or sample_rate <= 0:
                QMessageBox.warning(self, "Advanced Settings", "Values must be non-negative, and sample rate must be positive.")
                return
            flac_compression = max(0, min(12, flac_compression))
            
            self.pre_roll_ms = pre_roll_ms
            self.pre_roll_timeout_ms = pre_roll_timeout_ms
            self.audio_only_sample_rate = sample_rate
            self.audio_only_compression_level = flac_compression
            
            self.settings.setValue("pre_roll_ms", pre_roll_ms)
            self.settings.setValue("pre_roll_timeout_ms", pre_roll_timeout_ms)
            self.settings.setValue("audio_only_sample_rate", sample_rate)
            self.settings.setValue("audio_only_compression_level", flac_compression)
            
            self.player.set_pre_roll_settings(pre_roll_ms, pre_roll_timeout_ms)

    def handle_file_open(self, file_path):
        ext = os.path.splitext(file_path)[1].lower()
        if file_path.endswith('.sep'):
            self.load_project(file_path)
        elif ext in ['.mp4', '.mkv', '.avi', '.mov', '.mp3', '.wav', '.flac', '.aac', '.m4a', '.ogg']:
            self.load_video_new_project(file_path)
        elif ext == '.srt':
            self.load_subtitles(file_path, is_import=True)
        else:
            # Unknown file type
            QMessageBox.warning(self, "Unsupported File", f"File type '{ext}' is not supported.")
            return
        self.add_recent_file(file_path)

    def save_file(self):
        if self.current_file_path and self.current_file_path.endswith('.sep'):
            self._write_project(self.current_file_path)
        else:
            # First time save: Try to auto-name based on video
            if hasattr(self, 'video_path') and self.video_path:
                video_dir = os.path.dirname(self.video_path)
                video_name = os.path.splitext(os.path.basename(self.video_path))[0]
                auto_path = os.path.join(video_dir, f"{video_name}.sep")
                
                # Check if file exists to avoid silent overwrite of an existing project
                if os.path.exists(auto_path):
                    # If it exists, maybe better to ask or just use it? 
                    # For professional workflow, usually we use it if it's the "associated" project.
                    self._write_project(auto_path)
                else:
                    self._write_project(auto_path)
            else:
                # No video loaded, must ask for name
                self.save_file_as()

    def save_file_as(self):
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Save Project", "", "Sub Editor Project (*.sep)"
        )
        if file_path:
            # Ensure extension
            if not file_path.endswith('.sep'):
                file_path += '.sep'
            self._write_project(file_path)

    def _write_project(self, file_path):
        try:
            vid_path = self.video_path if hasattr(self, 'video_path') else None
            playhead_time, timeline_zoom = self._capture_view_state()
            SubtitleParser.save_project(
                file_path,
                vid_path,
                self.subtitles,
                playhead_time=playhead_time,
                timeline_zoom=timeline_zoom,
            )
            
            self.current_file_path = file_path
            self.add_recent_file(file_path)
            self.is_dirty = False
            self.setWindowTitle(f"Sub Editor - {os.path.basename(file_path)}")
            self._show_toast("Saved")
            # print(f"Project saved to {file_path}")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Could not save project:\n{e}")

    def _write_srt(self, file_path):
        try:
            content = SubtitleParser.to_srt(self.subtitles)
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(content)
            self.current_file_path = file_path
            self.is_dirty = False
            self.setWindowTitle(f"Sub Editor - {os.path.basename(file_path)}")
            print(f"Saved to {file_path}")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Could not save file:\n{e}")

    def export_txt(self):
        # 1. Try Auto-Export if Video is Loaded
        video_path = getattr(self, 'video_path', None)
        
        if video_path:
            try:
                video_dir = os.path.dirname(video_path)
                video_filename = os.path.basename(video_path)
                video_name_no_ext = os.path.splitext(video_filename)[0]
                
                # Create Folder: /path/to/Movie/
                export_dir = os.path.join(video_dir, video_name_no_ext)
                os.makedirs(export_dir, exist_ok=True)
                
                # Target File: /path/to/Movie/Movie.txt
                export_path = os.path.join(export_dir, f"{video_name_no_ext}.txt")
                
                content = SubtitleParser.to_txt(self.subtitles)
                with open(export_path, 'w', encoding='utf-8') as f:
                    f.write(content)
                QMessageBox.information(self, "Export Successful", f"Saved plain text to:\n{export_path}")
                return
            except Exception as e:
                QMessageBox.critical(self, "Export Error", f"Could not auto-export:\n{e}")
                return

        # 2. Fallback: Manual Save Dialog (if no video loaded)
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Export Text", "", "Text File (*.txt)"
        )
        if file_path:
            try:
                content = SubtitleParser.to_txt(self.subtitles)
                with open(file_path, 'w', encoding='utf-8') as f:
                    f.write(content)
                QMessageBox.information(self, "Success", "Exported successfully.")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Could not export file:\n{e}")

    def export_final_srt(self):
        """
        Exports SRT to a folder named after the video file, inside the video's directory.
        e.g. Video: /path/to/Movie.mp4
             Export: /path/to/Movie/Movie.srt
        """
        # We need to know the video path. 
        # Currently VideoPlayer doesn't expose it directly back to MainWindow, 
        # but AudioExtractionWorker (self.worker) has it, or we can check our history/logic.
        # Ideally, we should store video_path in MainWindow.
        
        video_path = None
        if hasattr(self, 'video_path') and self.video_path:
             video_path = self.video_path
        
        if not video_path:
            QMessageBox.warning(self, "Export Error", "No video loaded. Cannot determine export folder.")
            return

        try:
            video_dir = os.path.dirname(video_path)
            video_filename = os.path.basename(video_path)
            video_name_no_ext = os.path.splitext(video_filename)[0]
            
            # Create Folder: /path/to/Movie/
            export_dir = os.path.join(video_dir, video_name_no_ext)
            os.makedirs(export_dir, exist_ok=True)
            
            # Target File: /path/to/Movie/Movie.srt
            export_path = os.path.join(export_dir, f"{video_name_no_ext}.srt")
            
            content = SubtitleParser.to_srt(self.subtitles)
            with open(export_path, 'w', encoding='utf-8') as f:
                f.write(content)
                
            QMessageBox.information(self, "Export Successful", f"Saved to:\n{export_path}")
            
        except Exception as e:
            QMessageBox.critical(self, "Export Error", f"Could not export:\n{e}")

    def perform_autosave(self):
        if self.is_dirty and self.subtitles:
            temp_dir = os.path.join(os.getcwd(), "temp")
            os.makedirs(temp_dir, exist_ok=True)
            autosave_path = os.path.join(temp_dir, "autosave.sep")
            try:
                vid_path = self.video_path if hasattr(self, 'video_path') else None
                playhead_time, timeline_zoom = self._capture_view_state()
                SubtitleParser.save_project(
                    autosave_path,
                    vid_path,
                    self.subtitles,
                    playhead_time=playhead_time,
                    timeline_zoom=timeline_zoom,
                )
            except Exception as e:
                print(f"Auto-save failed: {e}")

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.accept()
        else:
            event.ignore()

    def dropEvent(self, event):
        files = [u.toLocalFile() for u in event.mimeData().urls()]
        if not files: return
        if not self.confirm_close_project(): return
        self.handle_file_open(files[0])

    def load_subtitles(self, srt_path, is_import=True):
        subs = SubtitleParser.parse_srt(srt_path)
        self.subtitles = subs
        self.timeline.set_subtitles(self.subtitles)
        self.list_view.populate(self.subtitles) # Refresh List View
        self.history.set_initial_state(self.subtitles)
        
        if is_import:
            # Treated as an import: Don't link to the original file for saving
            self.current_file_path = None
            self.is_dirty = True # Consider it "unsaved changes" relative to a blank project
            self.setWindowTitle(f"Sub Editor - Untitled (Imported from {os.path.basename(srt_path)}) *")
        else:
            # Treated as opening a project file
            self.current_file_path = srt_path
            self.is_dirty = False
            self.setWindowTitle(f"Sub Editor - {os.path.basename(srt_path)}")

    def commit_history(self):
        self.history.commit(self.subtitles)
        self.list_view.populate(self.subtitles) # Refresh List View
        self.is_dirty = True
        self.setWindowTitle(f"Sub Editor - {os.path.basename(self.current_file_path) if self.current_file_path else 'Untitled'} *")
        
        # Force refresh subtitle overlay as data structure might have changed (Merge/Split/Delete)
        if self.player:
            current_time = self.player.get_current_time()
            self._last_preview_index = None # Invalidate cache
            self.update_preview_subtitle(current_time)

    def perform_split(self):
        """Splits the current subtitle at playhead time."""
        current_time = self.timeline.current_time
        if not self.subtitles:
            return
            
        target_sub = None
        for sub in self.subtitles:
            if sub.start_time <= current_time <= sub.end_time:
                target_sub = sub
                break
        
        if not target_sub:
            return
            
        # Split logic
        split_time = current_time
        
        # Prevent tiny splits
        if (split_time - target_sub.start_time < 0.1) or (target_sub.end_time - split_time < 0.1):
            return
            
        text = target_sub.text
        # Naive text split? No, keep full text in first part or duplicate?
        # Usually split implies cutting text too.
        # But without cursor pos, we just duplicate text or empty second?
        # Let's keep text in first part, empty in second? Or full in both?
        # Standard: Full text in first, empty in second. User edits.
        
        original_end = target_sub.end_time
        target_sub.end_time = split_time
        
        new_sub = Subtitle(
            index=target_sub.index + 1,
            start_time=split_time,
            end_time=original_end,
            text="" # Empty text for new block
        )
        
        idx = self.subtitles.index(target_sub)
        self.subtitles.insert(idx + 1, new_sub)
        
        # Reindex
        for i, s in enumerate(self.subtitles):
            s.index = i + 1
            
        self.timeline.set_subtitles(self.subtitles)
        self.list_view.populate(self.subtitles)
        self.commit_history()

    def merge_subtitles(self):
        selected_items = [i for i in self.timeline.scene.selectedItems() if isinstance(i, SubtitleItem)]
        if len(selected_items) < 2:
            # If no selection on timeline, check list selection?
            # Or just merge current + next?
            # Let's stick to timeline selection for explicit merge
            QMessageBox.information(self, "Merge", "Please select at least 2 subtitles on the timeline to merge.")
            return
            
        selected_items.sort(key=lambda i: i.subtitle.start_time)
        first_sub = selected_items[0].subtitle
        last_sub = selected_items[-1].subtitle
        
        # Merge text
        texts = [i.subtitle.text for i in selected_items]
        separator = " " if self.merge_with_space else ""
        merged_text = separator.join(texts)
        
        first_sub.end_time = last_sub.end_time
        first_sub.text = merged_text
        
        # Remove others
        for item in selected_items[1:]:
            if item.subtitle in self.subtitles:
                self.subtitles.remove(item.subtitle)
                
        # Reindex
        for i, s in enumerate(self.subtitles):
            s.index = i + 1
            
        self.timeline.set_subtitles(self.subtitles)
        self.list_view.populate(self.subtitles)
        self.commit_history()

    def delete_selected(self):
        selected_items = self.timeline.scene.selectedItems()
        if not selected_items:
            return
            
        params_changed = False
        for item in selected_items:
            if isinstance(item, SubtitleItem):
                if item.subtitle in self.subtitles:
                    self.subtitles.remove(item.subtitle)
                    params_changed = True
        
        if params_changed:
            for i, s in enumerate(self.subtitles):
                s.index = i + 1
            self.timeline.set_subtitles(self.subtitles)
            self.list_view.populate(self.subtitles)
            self.commit_history()

    def find_next_subtitle(self, text, match_case):
        start_idx = self.last_find_index + 1
        if start_idx >= len(self.subtitles):
            start_idx = 0
            
        for i in range(start_idx, len(self.subtitles)):
            sub = self.subtitles[i]
            content = sub.text
            if not match_case:
                content = content.lower()
                text = text.lower()
                
            if text in content:
                self.last_find_index = i
                self.list_view.select_row(i)
                self.player.seek(sub.start_time)
                return
        
        QMessageBox.information(self, "Find", "Text not found.")
        self.last_find_index = -1

    def replace_next_subtitle(self, find_text, replace_text, match_case):
        self.find_next_subtitle(find_text, match_case)
        if self.last_find_index != -1:
            sub = self.subtitles[self.last_find_index]
            if match_case:
                sub.text = sub.text.replace(find_text, replace_text)
            else:
                import re
                pattern = re.compile(re.escape(find_text), re.IGNORECASE)
                sub.text = pattern.sub(replace_text, sub.text)
            
            self.timeline.set_subtitles(self.subtitles)
            self.list_view.update_item(self.last_find_index, sub)
            self.commit_history()

    def replace_all_subtitles(self, find_text, replace_text, match_case):
        count = 0
        import re
        pattern = None
        if not match_case:
            pattern = re.compile(re.escape(find_text), re.IGNORECASE)
            
        for sub in self.subtitles:
            old_text = sub.text
            new_text = old_text
            if match_case:
                new_text = old_text.replace(find_text, replace_text)
            else:
                new_text = pattern.sub(replace_text, old_text)
            
            if new_text != old_text:
                sub.text = new_text
                count += 1
        
        if count > 0:
            self.timeline.set_subtitles(self.subtitles)
            self.list_view.populate(self.subtitles)
            self.commit_history()
            QMessageBox.information(self, "Replace All", f"Replaced {count} occurrences.")
        else:
            QMessageBox.information(self, "Replace All", "No matches found.")


    def undo(self):
        state = self.history.undo(self.subtitles)
        if state is not None:
            self.subtitles = state
            self.timeline.set_subtitles(self.subtitles)
            self.list_view.populate(self.subtitles) # Refresh List View
            # Refresh overlay
            if self.player:
                current_time = self.player.get_current_time()
                self._last_preview_index = None
                self.update_preview_subtitle(current_time)

    def redo(self):
        state = self.history.redo()
        if state is not None:
            self.subtitles = state
            self.timeline.set_subtitles(self.subtitles)
            self.list_view.populate(self.subtitles) # Refresh List View
            # Refresh overlay
            if self.player:
                current_time = self.player.get_current_time()
                self._last_preview_index = None
                self.update_preview_subtitle(current_time)

    def on_waveform_ready(self, rate, data, duration):
        self.timeline.set_waveform_data(rate, data, duration)
        if self.subtitles:
            self.timeline.set_subtitles(self.subtitles)
        self._apply_pending_timeline_state()

    def on_player_time_changed(self, seconds):
        if not self.timeline.is_scrubbing:
            self.timeline.update_playhead(seconds)
        self.update_preview_subtitle(seconds)

    def update_preview_subtitle(self, seconds):
        if not self.subtitles:
            self.player.set_subtitle_text("")
            self._last_preview_index = None
            return

        # Fast path: use cached index if still valid
        if self._last_preview_index is not None:
            idx = self._last_preview_index
            if 0 <= idx < len(self.subtitles):
                sub = self.subtitles[idx]
                if sub.start_time <= seconds <= sub.end_time:
                    self.player.set_subtitle_text(sub.text)
                    return
                # Try adjacent subtitle before full search
                if idx + 1 < len(self.subtitles):
                    nxt = self.subtitles[idx + 1]
                    if nxt.start_time <= seconds <= nxt.end_time:
                        self._last_preview_index = idx + 1
                        self.player.set_subtitle_text(nxt.text)
                        return
                if idx - 1 >= 0:
                    prev = self.subtitles[idx - 1]
                    if prev.start_time <= seconds <= prev.end_time:
                        self._last_preview_index = idx - 1
                        self.player.set_subtitle_text(prev.text)
                        return

        # Fallback: binary search for current subtitle
        lo, hi = 0, len(self.subtitles) - 1
        found_idx = None
        while lo <= hi:
            mid = (lo + hi) // 2
            sub = self.subtitles[mid]
            if seconds < sub.start_time:
                hi = mid - 1
            elif seconds > sub.end_time:
                lo = mid + 1
            else:
                found_idx = mid
                break

        if found_idx is None:
            self.player.set_subtitle_text("")
            self._last_preview_index = None
        else:
            self._last_preview_index = found_idx
            self.player.set_subtitle_text(self.subtitles[found_idx].text)

    def create_menu_bar(self):
        menubar = self.menuBar()
        file_menu = menubar.addMenu("File")
        
        open_action = QAction("Open Project...", self)
        open_action.setShortcut("Ctrl+O")
        open_action.triggered.connect(self.open_file_dialog)
        file_menu.addAction(open_action)
        
        self.recent_menu = file_menu.addMenu("Open Recent")
        self.update_recent_files_menu()
        
        file_menu.addSeparator()
        
        save_action = QAction("Save Project", self)
        save_action.setShortcut("Ctrl+S")
        save_action.triggered.connect(self.save_file)
        file_menu.addAction(save_action)
        
        save_as_action = QAction("Save Project As...", self)
        save_as_action.setShortcut("Ctrl+Shift+S")
        save_as_action.triggered.connect(self.save_file_as)
        file_menu.addAction(save_as_action)
        
        file_menu.addSeparator()
        
        import_srt_action = QAction("Import SRT...", self)
        import_srt_action.triggered.connect(self.import_srt_dialog)
        file_menu.addAction(import_srt_action)
        
        export_action = QAction("Export Final SRT...", self)
        export_action.triggered.connect(self.export_final_srt)
        file_menu.addAction(export_action)
        
        file_menu.addSeparator()
        
        close_action = QAction("Close Project", self)
        close_action.triggered.connect(self.close_project)
        file_menu.addAction(close_action)

        options_menu = menubar.addMenu("Options")
        
        self.action_merge_space = QAction("Add Space when Merging", self)
        self.action_merge_space.setCheckable(True)
        self.action_merge_space.setChecked(self.merge_with_space)
        self.action_merge_space.triggered.connect(self.toggle_merge_space)
        options_menu.addAction(self.action_merge_space)
        
        options_menu.addSeparator()
        
        chars_action = QAction("Set Character Limits...", self)
        chars_action.triggered.connect(self.show_max_chars_settings)
        options_menu.addAction(chars_action)
        
        fonts_action = QAction("Set Font Sizes...", self)
        fonts_action.triggered.connect(self.show_font_settings)
        options_menu.addAction(fonts_action)
        
        adv_action = QAction("Advanced Settings...", self)
        adv_action.triggered.connect(self.show_advanced_settings)
        options_menu.addAction(adv_action)

        help_menu = menubar.addMenu("Help")
        
        about_action = QAction("About Sub Editor", self)
        about_action.triggered.connect(self.show_about)
        help_menu.addAction(about_action)
        
        help_action = QAction("Shortcuts & Controls", self)
        help_action.triggered.connect(self.show_help)
        help_menu.addAction(help_action)

    def show_about(self):
        QMessageBox.about(self, "About Sub Editor", f"Sub Editor v{VERSION}\n{COPYRIGHT}")

    def show_help(self):
        msg = ("Shortcuts:\nSpace: Play/Pause\nS: Split\nD: Add Blank\n"
               "Ctrl+M: Merge\nCtrl+F: Find/Replace\nCtrl+Z/Y: Undo/Redo\n"
               "Ctrl+A: Select All\nT: Toggle List\nK/L: Speed -/+\nDel: Delete")
        QMessageBox.information(self, "Controls", msg)

    def open_file_dialog(self):
        if not self.confirm_close_project():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Open File", "", "Sub Editor Project (*.sep);;Video/Audio (*.mp4 *.mkv *.wav *.mp3 *.flac *.mov)")
        if path:
            self.handle_file_open(path)

    def load_project(self, path):
        try:
            import json
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            video_path = data.get('video_path', '')
            if not os.path.exists(video_path):
                # Try relative
                rel = os.path.join(os.path.dirname(path), os.path.basename(video_path))
                if os.path.exists(rel):
                    video_path = rel
                else:
                    QMessageBox.warning(self, "Error", f"Video file not found:\n{video_path}")
                    return

            self.load_video_new_project(video_path, reset=True)
            self.current_file_path = path
            
            subs = []
            for s in data.get('subtitles', []):
                subs.append(Subtitle(s['index'], s['start_time'], s['end_time'], s['text']))
            self.subtitles = subs
            self.timeline.set_subtitles(self.subtitles)
            self.list_view.populate(self.subtitles)
            self.history.clear()
            self.history.push(self.subtitles)
            self.is_dirty = False
            
            if 'playhead_time' in data:
                self.player.seek(data['playhead_time'])
            
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to load project: {e}")

    def load_video_new_project(self, video_path, reset=True):
        if reset:
            self.player.reset()
            self.subtitles = []
            self.timeline.set_subtitles([])
            self.list_view.populate([])
            self.history.clear()
            self.current_file_path = None
            self.is_dirty = False
            
        self.player.load_video(video_path)
        self.audio_worker = AudioExtractionWorker(video_path)
        self.audio_worker.finished.connect(self.on_waveform_ready)
        self.audio_worker.start()

    def save_file(self):
        if self.current_file_path:
            self.do_save(self.current_file_path)
        else:
            self.save_file_as()

    def save_file_as(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save Project", "", "Sub Editor Project (*.sep)")
        if path:
            self.do_save(path)

    def do_save(self, path):
        try:
            import json
            data = {
                'version': VERSION,
                'video_path': self.player.player.path if self.player.player else "", # MPV path
                'subtitles': [s.to_dict() for s in self.subtitles],
                'playhead_time': self.timeline.current_time
            }
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2)
            self.current_file_path = path
            self.is_dirty = False
            self.setWindowTitle(f"Sub Editor - {os.path.basename(path)}")
            self.add_recent_file(path)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Save failed: {e}")

    def import_srt_dialog(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import SRT", "", "SRT Files (*.srt)")
        if path:
            try:
                print(f"Importing SRT: {path}")
                new_subs = SubtitleParser.parse_srt(path)
                print(f"Parsed {len(new_subs)} subtitles from SRT")
                for sub in new_subs[:3]:  # Show first 3
                    print(f"  Sub {sub.index}: {sub.start_time:.1f}s - {sub.end_time:.1f}s: {repr(sub.text[:50])}")
                self.subtitles.extend(new_subs)
                print(f"Total subtitles after extend: {len(self.subtitles)}")
                self.subtitles.sort(key=lambda s: s.start_time)
                # Reindex
                for i, s in enumerate(self.subtitles):
                    s.index = i + 1
                print("Setting subtitles to timeline and list view")
                self.timeline.set_subtitles(self.subtitles)
                self.list_view.populate(self.subtitles)
                self.commit_history()
                print("SRT import completed")
            except Exception as e:
                print(f"SRT import failed: {e}")
                QMessageBox.critical(self, "Error", f"Import failed: {e}")

    def export_final_srt(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export SRT", "", "SRT Files (*.srt)")
        if path:
            try:
                SubtitleParser.export_srt(self.subtitles, path)
                QMessageBox.information(self, "Success", "SRT exported successfully.")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Export failed: {e}")

    def close_project(self):
        if self.confirm_close_project():
            self.player.reset()
            self.subtitles = []
            self.timeline.set_subtitles([])
            self.list_view.populate([])
            self.current_file_path = None
            self.is_dirty = False
            self.setWindowTitle("Sub Editor")

    def confirm_close_project(self):
        if self.is_dirty and self.subtitles:
            res = QMessageBox.question(self, "Unsaved Changes", "Save changes?", 
                                     QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel)
            if res == QMessageBox.StandardButton.Save:
                self.save_file()
                if self.is_dirty: return False
            elif res == QMessageBox.StandardButton.Cancel:
                return False
        return True

    def perform_autosave(self):
        if self.is_dirty and self.current_file_path:
            self.do_save(self.current_file_path)
            print("Autosaved")

    def commit_history(self):
        self.history.push(self.subtitles)
        self.is_dirty = True
        base = os.path.basename(self.current_file_path) if self.current_file_path else "Untitled"
        self.setWindowTitle(f"Sub Editor - {base}*")

    def toggle_list_view(self):
        if self.list_view.isVisible():
            self.list_view.hide()
        else:
            self.list_view.show()

    def show_find_replace(self):
        if not self.find_dialog:
            self.find_dialog = FindReplaceDialog(self)
            self.find_dialog.find_next.connect(self.find_next_subtitle)
            self.find_dialog.replace_next.connect(self.replace_next_subtitle)
            self.find_dialog.replace_all.connect(self.replace_all_subtitles)
        self.find_dialog.show()
        self.find_dialog.raise_()
        self.find_dialog.activateWindow()

    # Stub methods for find/replace signals (implement logic if missing)
    def find_next_subtitle(self, text, match_case): pass
    def replace_next_subtitle(self, find_text, replace_text, match_case): pass
    def replace_all_subtitles(self, find_text, replace_text, match_case): pass

    def update_recent_files_menu(self):
        if not hasattr(self, 'recent_menu'): return
        self.recent_menu.clear()
        files = self.settings.value("recent_files", [], type=list)
        for f in files:
            a = QAction(os.path.basename(f), self)
            a.triggered.connect(lambda ch, p=f: self.open_recent_file(p))
            self.recent_menu.addAction(a)
        self.recent_menu.addSeparator()
        clear_a = QAction("Clear Recent", self)
        clear_a.triggered.connect(lambda: (self.settings.remove("recent_files"), self.update_recent_files_menu()))
        self.recent_menu.addAction(clear_a)

    def add_recent_file(self, path):
        files = self.settings.value("recent_files", [], type=list)
        if path in files: files.remove(path)
        files.insert(0, path)
        self.settings.setValue("recent_files", files[:10])
        self.update_recent_files_menu()

    def open_recent_file(self, path):
        if self.confirm_close_project():
            self.handle_file_open(path)

    # Missing small methods
    def on_text_edited(self):
        # Update current subtitle text from edit field
        if self.selected_sub_item:
            self.selected_sub_item.subtitle.text = self.edit_field.text()
            self.selected_sub_item.update_text(self.edit_field.text())
            # List view update?
            self.is_dirty = True

    def toggle_merge_space(self, checked):
        self.merge_with_space = checked
        self.settings.setValue("merge_with_space", checked)

    def show_max_chars_settings(self): pass
    def show_font_settings(self): pass
    def show_advanced_settings(self): pass

def main():
    setup_environment() # Configure environment for bundled apps
    if sys.platform == "darwin":
        # Keep native backend default for system dialogs, but MPV handles its own video
        pass
        
    # macOS specific: ensure libmpv is found in Homebrew paths
    if sys.platform == 'darwin':
        os.environ["DYLD_LIBRARY_PATH"] = os.environ.get("DYLD_LIBRARY_PATH", "") + ":/opt/homebrew/lib:/usr/local/lib"

    app = QApplication(sys.argv)
    
    # Ensure LC_NUMERIC is 'C' for consistent float parsing and MPV stability
    try:
        locale.setlocale(locale.LC_NUMERIC, 'C')
    except Exception as e:
        print(f"Locale Error: {e}")
        
    app.setApplicationName("Sub Editor")
    app.setApplicationDisplayName("Sub Editor")
    
    # Set Global Font Strategy
    # This ensures a consistent look across platforms
    font = QFont()
    font.setStyleHint(QFont.StyleHint.SansSerif)
    font.setPointSize(10) # Standard UI size
    app.setFont(font)

    window = MainWindow()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
