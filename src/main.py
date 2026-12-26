from utils.system import setup_environment
setup_environment()

import sys
import os
import locale

# macOS specific: ensure libmpv is found in Homebrew paths
if sys.platform == 'darwin':
    os.environ["DYLD_LIBRARY_PATH"] = os.environ.get("DYLD_LIBRARY_PATH", "") + ":/opt/homebrew/lib:/usr/local/lib"

from PyQt6.QtWidgets import (QApplication, QMainWindow, QVBoxLayout, QWidget, 
                             QPushButton, QHBoxLayout, QSplitter, QComboBox, 
                             QLabel, QFileDialog)
from PyQt6.QtGui import QFont
from PyQt6.QtCore import Qt, QTimer, QSettings

from ui.video_player import VideoPlayer
from ui.timeline_view import TimelineView
from ui.subtitle_list import SubtitleListWidget
from ui.widgets.subtitle_item import SubtitleItem
from ui.widgets.custom_splitter import NoDragSplitter
from ui.widgets.subtitle_edit_field import SubtitleEditField
from core.history_manager import HistoryManager
from core.shortcut_manager import ShortcutManager

# Controllers & Managers
from ui.managers.menu_manager import MenuManager
from ui.managers.search_manager import SearchManager
from core.project_controller import ProjectController
from core.audio_controller import AudioController
from core.subtitle_controller import SubtitleController

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Sub Editor")
        self.setGeometry(100, 100, 1200, 800)
        
        # Settings
        self.settings = QSettings("SubEditor", "Configs")
        self.merge_with_space = self.settings.value("merge_with_space", True, type=bool)
        
        # Limits & Fonts
        self.max_chars_latin = int(self.settings.value("max_chars_latin", 40))
        self.max_chars_cjk = int(self.settings.value("max_chars_cjk", 20))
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
        self.selected_sub_item = None
        self._last_preview_index = None
        self.audio_worker = None
        self.current_file_path = None
        self.is_dirty = False
        self.video_path = None
        
        # Pending UI State
        self._pending_playhead_time = None
        self._pending_timeline_zoom = None
        
        # Controllers
        self.menu_manager = MenuManager(self)
        self.project_controller = ProjectController(self)
        self.search_manager = SearchManager(self)
        self.audio_controller = AudioController(self)
        self.subtitle_controller = SubtitleController(self)

        # Auto-Save
        self.autosave_timer = QTimer(self)
        self.autosave_timer.setInterval(60000)
        self.autosave_timer.timeout.connect(self.project_controller.perform_autosave)
        self.autosave_timer.start()

        # UI Construction
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        self.main_splitter = QSplitter(Qt.Orientation.Horizontal)
        main_layout.addWidget(self.main_splitter)
        
        # Left Panel
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(0)
        
        self.v_splitter = NoDragSplitter(Qt.Orientation.Vertical)
        left_layout.addWidget(self.v_splitter)
        
        # Video + Controls
        top_container = QWidget()
        top_layout = QVBoxLayout(top_container)
        
        self.player = VideoPlayer()
        self.player.set_pre_roll_settings(self.pre_roll_ms, self.pre_roll_timeout_ms)
        self.player.pos_changed.connect(self.on_player_time_changed)
        top_layout.addWidget(self.player, stretch=1)

        # Editor Field
        editor_layout = QHBoxLayout()
        self.edit_field = SubtitleEditField()
        self.edit_field.setPlaceholderText("Select a subtitle block to edit text...")
        self.edit_field.textChanged.connect(self.subtitle_controller.on_text_edited)
        self.edit_field.editingFinished.connect(self.commit_history)
        editor_layout.addWidget(self.edit_field)
        top_layout.addLayout(editor_layout)

        # Controls
        controls_layout = QHBoxLayout()
        self.btn_play = QPushButton("Play/Pause")
        self.btn_play.clicked.connect(self.player.toggle_pause)
        self.btn_play.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self.btn_audio_only = QPushButton("Audio-Only: Off")
        self.btn_audio_only.setCheckable(True)
        self.btn_audio_only.setToolTip("Use extracted audio-only playback for tighter timing")
        self.btn_audio_only.toggled.connect(self.audio_controller.toggle_audio_only)
        self.btn_audio_only.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        
        self.lbl_speed = QLabel("Speed:")
        self.combo_speed = QComboBox()
        self.speed_options = ["1.0x", "1.25x", "1.5x", "1.75x", "2.0x", "2.25x", "2.5x"]
        self.combo_speed.addItems(self.speed_options)
        self.combo_speed.currentTextChanged.connect(self.change_speed)
        
        self.btn_toggle_list = QPushButton("<<<")
        self.btn_toggle_list.setFixedWidth(40)
        self.btn_toggle_list.clicked.connect(self.toggle_list_view)

        controls_layout.addWidget(self.btn_play)
        controls_layout.addWidget(self.btn_audio_only)
        controls_layout.addStretch()
        
        self.btn_auto_format = QPushButton("Auto-Format")
        self.btn_auto_format.clicked.connect(self.subtitle_controller.perform_auto_format)
        controls_layout.addWidget(self.btn_auto_format)
        
        self.btn_find_replace = QPushButton("Find & Replace")
        self.btn_find_replace.clicked.connect(self.search_manager.show_find_replace)
        controls_layout.addWidget(self.btn_find_replace)
        
        controls_layout.addWidget(self.lbl_speed)
        controls_layout.addWidget(self.combo_speed)
        controls_layout.addWidget(self.btn_toggle_list)
        
        top_layout.addLayout(controls_layout)
        self.v_splitter.addWidget(top_container)
        
        # Timeline
        timeline_container = QWidget()
        timeline_layout = QVBoxLayout(timeline_container)
        timeline_layout.setContentsMargins(10, 0, 10, 0)
        timeline_layout.setSpacing(0)
        
        self.timeline = TimelineView()
        self.timeline.setFixedHeight(250)
        self.timeline.time_seek_request.connect(self.player.seek)
        self.timeline.playhead_moved.connect(self.update_preview_subtitle)
        self.timeline.subtitle_clicked.connect(self.on_timeline_subtitle_clicked)
        self.timeline.data_changed.connect(self.on_timeline_changed)
        self.timeline.edit_request.connect(lambda: self.edit_field.setFocus())
        self.timeline.scene.selectionChanged.connect(self.on_selection_changed)
        self.timeline.subtitle_split_request.connect(self.subtitle_controller.perform_split)
        
        timeline_layout.addWidget(self.timeline)
        self.v_splitter.addWidget(timeline_container)
        
        self.v_splitter.setStretchFactor(0, 4)
        self.v_splitter.setStretchFactor(1, 1)
        self.v_splitter.setSizes([800, 250])
        
        self.main_splitter.addWidget(left_panel)

        # Right Panel (List)
        self.list_view = SubtitleListWidget()
        self.list_view.set_max_chars_limits(self.max_chars_latin, self.max_chars_cjk)
        self.list_view.set_font_size(self.list_font_size)
        self.list_view.jump_to_time.connect(self.player.seek)
        self.list_view.selection_changed_from_list.connect(self.on_list_selection)
        self.list_view.text_edited.connect(self.subtitle_controller.on_list_text_edited)
        self.list_view.time_edited.connect(self.subtitle_controller.on_list_time_edited)
        self.list_view.split_requested.connect(self.subtitle_controller.on_list_split)
        self.list_view.merge_requested.connect(self.subtitle_controller.on_list_merge)
        self.list_view.merge_next_requested.connect(self.subtitle_controller.on_list_merge_next)
        
        self.main_splitter.addWidget(self.list_view)
        self.main_splitter.setStretchFactor(0, 3)
        self.main_splitter.setStretchFactor(1, 1)
        self.main_splitter.setSizes([900, 300])
        
        self.menu_manager.create_menu_bar()
        
        self.setAcceptDrops(True)
        self.restore_ui_state()
        self.apply_ui_font()
        self._setup_button_styles()

        # Toast
        self._toast = QLabel(self)
        self._toast.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._toast.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._toast.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._toast.setStyleSheet("QLabel { background-color: rgba(0, 0, 0, 180); color: white; border-radius: 6px; padding: 6px 12px; }")
        self._toast.hide()
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self._toast.hide)
        
        # Crash recovery
        was_clean_exit = self.settings.value("clean_exit", True, type=bool)
        if not was_clean_exit or self.project_controller.recovery_dir.is_dir():
            QTimer.singleShot(500, self.project_controller.check_autosave_recovery)
        self.settings.setValue("clean_exit", False)

    # --- Delegated Methods ---
    def open_file_dialog(self): self.project_controller.handle_file_open(QFileDialog.getOpenFileName(self, "Open File", "", "Sub Editor Project (*.sep);;Video/Audio (*.mp4 *.mkv *.wav *.mp3 *.flac *.mov)")[0])
    def save_file(self): self.project_controller.save_file()
    def save_file_as(self): self.project_controller.save_file_as()
    def close_project(self): self.project_controller.close_project()
    def open_recent_file(self, path): 
        self.project_controller.handle_file_open(path)
    def import_srt_dialog(self): self.project_controller.import_srt_dialog()
    def export_final_srt(self): self.project_controller.export_final_srt()
    def export_txt(self): self.project_controller.export_txt()
    def show_about(self): self.menu_manager.show_about()
    def show_help(self): self.menu_manager.show_help()
    def show_max_chars_settings(self): self.menu_manager.show_max_chars_settings()
    def show_font_settings(self): self.menu_manager.show_font_settings()
    def show_advanced_settings(self): self.menu_manager.show_advanced_settings()
    def toggle_merge_space(self, checked):
        self.merge_with_space = checked
        self.settings.setValue("merge_with_space", checked)
    
    # Delegated editing methods (for shortcuts)
    def perform_split(self): self.subtitle_controller.perform_split()
    def merge_subtitles(self): self.subtitle_controller.merge_subtitles()
    def delete_selected(self): self.subtitle_controller.delete_selected()
    def add_blank_subtitle(self): self.subtitle_controller.add_blank_subtitle()
    def perform_auto_format(self): self.subtitle_controller.perform_auto_format()

    # --- UI Logic ---
    def apply_ui_font(self):
        font = QApplication.font()
        font.setPointSize(self.ui_font_size)
        QApplication.instance().setFont(font)
        self.setFont(font)
        for widget in self.findChildren(QWidget):
            if widget == self.list_view: continue
            widget.setFont(font)
        if hasattr(self, 'edit_field'): self.edit_field.setFont(font)

    def _setup_button_styles(self):
        self.btn_play.setStyleSheet("""
            QPushButton {
                background-color: #3B82F6;
                color: white;
                border: none;
                border-radius: 5px;
                padding: 5px 16px;
                min-height: 24px;
            }
            QPushButton:hover { background-color: #2563EB; }
            QPushButton:pressed { background-color: #1D4ED8; }
        """)
        self.btn_audio_only.setStyleSheet("""
            QPushButton {
                background-color: #52525B;
                color: #E4E4E7;
                border: none;
                border-radius: 5px;
                padding: 5px 12px;
                min-height: 24px;
            }
            QPushButton:hover { background-color: #3F3F46; }
            QPushButton:checked { background-color: #16A34A; color: white; }
            QPushButton:checked:hover { background-color: #15803D; }
        """)
        secondary = """
            QPushButton {
                background-color: #52525B;
                color: #E4E4E7;
                border: none;
                border-radius: 5px;
                padding: 5px 12px;
                min-height: 24px;
            }
            QPushButton:hover { background-color: #3F3F46; }
            QPushButton:pressed { background-color: #27272A; }
        """
        self.btn_auto_format.setStyleSheet(secondary)
        self.btn_find_replace.setStyleSheet(secondary)
        self.btn_toggle_list.setStyleSheet("""
            QPushButton {
                background-color: #52525B;
                color: #A1A1AA;
                border: none;
                border-radius: 5px;
                padding: 5px 4px;
                min-height: 24px;
            }
            QPushButton:hover { background-color: #3F3F46; color: #E4E4E7; }
        """)

    def update_window_title(self):
        base = os.path.basename(self.current_file_path) if self.current_file_path else "Untitled"
        dirty_marker = " *" if self.is_dirty else ""
        self.setWindowTitle(f"Sub Editor - {base}{dirty_marker}")

    def finish_editing(self):
        # Ctrl+S and window/menu actions can arrive before delegate focus-out.
        editor = QApplication.focusWidget()
        if editor and (editor is self.edit_field or self.list_view.isAncestorOf(editor)):
            editor.clearFocus()
        self.commit_history()

    def on_timeline_changed(self):
        self.subtitles.sort(key=lambda row: row.start_time)
        previous = self.history.current_snapshot
        for i, sub in enumerate(self.subtitles):
            sub.index = i + 1
            if i >= len(previous) or previous[i] != (sub.index, sub.start_time, sub.end_time, sub.text):
                self.list_view.sync_row(i, sub)
        self.commit_history()

    def commit_history(self):
        if self.history.commit(self.subtitles) or self.is_dirty != self.history.dirty:
            self._update_document_state()

    def _update_document_state(self):
        self.is_dirty = self.history.dirty
        self.update_window_title()
        self._last_preview_index = None
        self.update_preview_subtitle(self.player.get_current_time())

    def closeEvent(self, event):
        if not self.project_controller.confirm_close_project():
            event.ignore()
            return
        self.settings.setValue("window_geometry", self.saveGeometry())
        self.settings.setValue("main_splitter_state", self.main_splitter.saveState())
        self.settings.setValue("v_splitter_state", self.v_splitter.saveState())
        self.settings.setValue("list_header_state", self.list_view.horizontalHeader().saveState())
        self.settings.setValue("list_view_visible", self.list_view.isVisible())
        self.settings.setValue("clean_exit", True)
        
        self.project_controller.clear_autosave()
        for worker in self.project_controller.workers:
            if worker.isRunning():
                worker.wait()
        super().closeEvent(event)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls(): event.accept()
        else: event.ignore()

    def dropEvent(self, event):
        files = [u.toLocalFile() for u in event.mimeData().urls()]
        if not files: return
        self.project_controller.handle_file_open(files[0])
    
    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_toast") and self._toast.isVisible(): self._position_toast()

    def _position_toast(self):
        if not self._toast.isVisible(): self._toast.adjustSize()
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

    def restore_ui_state(self):
        geo = self.settings.value("window_geometry")
        if geo: self.restoreGeometry(geo)
        self.main_splitter.restoreState(self.settings.value("main_splitter_state")) if self.settings.value("main_splitter_state") else None
        self.v_splitter.restoreState(self.settings.value("v_splitter_state")) if self.settings.value("v_splitter_state") else None
        self.list_view.horizontalHeader().restoreState(self.settings.value("list_header_state")) if self.settings.value("list_header_state") else None
        list_visible = self.settings.value("list_view_visible", True, type=bool)
        self.list_view.setVisible(list_visible)
        self.btn_toggle_list.setText("<<<" if list_visible else ">>>")
        self.shortcut_manager.apply_shortcuts()

    # --- Video & Playback Logic ---
    def on_player_time_changed(self, seconds):
        if not self.timeline.is_scrubbing:
            self.timeline.update_playhead(seconds)
        self.update_preview_subtitle(seconds)

    def update_preview_subtitle(self, seconds):
        if not self.subtitles:
            self.player.set_subtitle_text("")
            self._last_preview_index = None
            return
        if self._last_preview_index is not None:
            idx = self._last_preview_index
            if 0 <= idx < len(self.subtitles):
                sub = self.subtitles[idx]
                if sub.start_time <= seconds <= sub.end_time:
                    self.player.set_subtitle_text(sub.text)
                    return
        lo, hi = 0, len(self.subtitles) - 1
        found_idx = None
        while lo <= hi:
            mid = (lo + hi) // 2
            sub = self.subtitles[mid]
            if seconds < sub.start_time: hi = mid - 1
            elif seconds > sub.end_time: lo = mid + 1
            else:
                found_idx = mid
                break
        if found_idx is not None:
            self._last_preview_index = found_idx
            self.player.set_subtitle_text(self.subtitles[found_idx].text)
        else:
            self.player.set_subtitle_text("")
            self._last_preview_index = None

    def change_speed(self, text):
        if text:
            try:
                val = float(text.replace("x", ""))
                self.player.set_speed(val)
                self.player.setFocus()
            except ValueError: pass

    def on_waveform_ready(self, rate, data, duration):
        worker = self.sender()
        if worker is not None and worker is not getattr(self, 'audio_worker', None):
            return
        self.timeline.set_waveform_data(rate, data, duration)
        if self.subtitles: self.timeline.set_subtitles(self.subtitles)
        self._apply_pending_timeline_state()

    def on_list_selection(self, index):
        if 0 <= index < len(self.subtitles):
            target_sub = self.subtitles[index]
            
            self.player.seek(target_sub.start_time)
            
            item = self.timeline.subtitle_items.get(target_sub)
            if item is not None:
                self.timeline.scene.blockSignals(True)
                self.timeline.scene.clearSelection()
                item.setSelected(True)
                self.timeline.scene.blockSignals(False)
                self.selected_sub_item = item
                self.edit_field.blockSignals(True)
                self.edit_field.setText(target_sub.text)
                self.edit_field.blockSignals(False)

    def on_selection_changed(self):
        selected = self.timeline.scene.selectedItems()
        if selected and isinstance(selected[0], SubtitleItem):
            self.selected_sub_item = selected[0]
            self.edit_field.blockSignals(True)
            self.edit_field.setText(self.selected_sub_item.subtitle.text)
            self.edit_field.blockSignals(False)
            try:
                idx = self.subtitles.index(self.selected_sub_item.subtitle)
                self.list_view.select_row_by_index(idx)
            except ValueError: pass
        else:
            self.selected_sub_item = None
            self.edit_field.clear()

    def on_timeline_subtitle_clicked(self, item):
        if not isinstance(item, SubtitleItem): return
        try: self.list_view.select_row_by_index(self.subtitles.index(item.subtitle))
        except ValueError: return

    def toggle_list_view(self):
        if self.list_view.isVisible():
            self.settings.setValue("last_list_view_width", self.list_view.width())
            self.list_view.hide()
            self.btn_toggle_list.setText(">>>")
        else:
            w = int(self.settings.value("last_list_view_width", 300))
            self.resize(self.width() + w, self.height())
            self.list_view.show()
            self.btn_toggle_list.setText("<<<")
            self.main_splitter.setSizes([self.width() - w, w])

    def undo(self):
        self._restore_history(self.history.undo(self.subtitles))

    def redo(self):
        self._restore_history(self.history.redo(self.subtitles))

    def _restore_history(self, state):
        if state is None:
            return
        self.subtitles = state
        if self.history.changed_rows is None:
            self.selected_sub_item = None
            self.edit_field.clear()
            self.timeline.set_subtitles(state)
            self.list_view.populate(state)
        else:
            for row in self.history.changed_rows:
                self.subtitle_controller.refresh_text(row)
        self._update_document_state()

    def nudge_speed(self, delta):
        try:
            current = float(self.combo_speed.currentText().replace("x", ""))
            target = current + delta
            speeds = [float(s.replace("x", "")) for s in self.speed_options]
            nearest = min(speeds, key=lambda s: abs(s - target))
            self.combo_speed.setCurrentIndex(speeds.index(nearest))
        except Exception: pass

    # Wrapper for SearchManager
    def show_find_replace(self): self.search_manager.show_find_replace()

    def _capture_view_state(self):
        return (self.player.get_current_time(), self._pending_timeline_zoom or self.timeline.zoom_level)

    def _apply_pending_timeline_state(self):
        if self._pending_timeline_zoom:
             self.timeline.set_zoom_level(self._pending_timeline_zoom)
             self._pending_timeline_zoom = None
        if self._pending_playhead_time is not None:
             self.timeline.update_playhead(self._pending_playhead_time)
             self._pending_playhead_time = None

def main():
    setup_environment()
    app = QApplication(sys.argv)
    try: locale.setlocale(locale.LC_NUMERIC, 'C')
    except Exception: pass
    
    app.setApplicationName("Sub Editor")
    font = QFont()
    font.setStyleHint(QFont.StyleHint.SansSerif)
    font.setPointSize(10)
    app.setFont(font)

    window = MainWindow()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()