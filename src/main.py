import sys
import os
import locale

# 1. CRITICAL: Set locale before anything else to prevent MPV crash
try:
    locale.setlocale(locale.LC_NUMERIC, 'C')
except Exception as e:
    print(f"Warning: Could not set locale: {e}")

from PyQt6.QtWidgets import (QApplication, QMainWindow, QVBoxLayout, QWidget, 
                             QPushButton, QHBoxLayout, QSplitter, QSplitterHandle, QLineEdit, QComboBox, 
                             QLabel, QFileDialog, QMessageBox, QMenu)
from PyQt6.QtGui import QKeySequence, QShortcut, QAction
from PyQt6.QtCore import Qt, QTimer

from ui.video_player import VideoPlayer
from ui.timeline_view import TimelineView
from ui.widgets.subtitle_item import SubtitleItem  # Import needed for isinstance check
from ui.widgets.split_dialog import SplitDialog
from core.workers import AudioExtractionWorker
from core.subtitle_parser import SubtitleParser, Subtitle
from core.history_manager import HistoryManager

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
        self.setHandleWidth(1)

    def createHandle(self):
        return NoDragSplitterHandle(self.orientation(), self)

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Sub Editor")
        self.setGeometry(100, 100, 1200, 800)
        
        # Data & State
        self.subtitles = [] 
        self.history = HistoryManager()
        self.selected_sub_item = None # Track currently selected block
        self._last_preview_index = None  # cache to avoid full scan every tick
        self.current_file_path = None
        self.is_dirty = False
        
        # Auto-Save Timer
        self.autosave_timer = QTimer(self)
        self.autosave_timer.interval = 60000 # 60 seconds
        self.autosave_timer.timeout.connect(self.perform_autosave)
        self.autosave_timer.start()

        self.create_menu_bar()
        
        # Central Widget & Layout
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        
        # Splitter (locked)
        splitter = NoDragSplitter(Qt.Orientation.Vertical)
        main_layout.addWidget(splitter)
        
        # 1. Top Area (Video + Controls)
        top_container = QWidget()
        top_layout = QVBoxLayout(top_container)
        
        self.player = VideoPlayer()
        self.player.pos_changed.connect(self.on_player_time_changed)
        top_layout.addWidget(self.player, stretch=1)
        
        # Text Editor Row
        editor_layout = QHBoxLayout()
        self.edit_field = QLineEdit()
        self.edit_field.setPlaceholderText("Select a subtitle block to edit text...")
        self.edit_field.textChanged.connect(self.on_text_edited)
        self.edit_field.editingFinished.connect(self.commit_history)
        editor_layout.addWidget(self.edit_field)
        top_layout.addLayout(editor_layout)

        # Controls Row
        controls_layout = QHBoxLayout()
        self.btn_play = QPushButton("Play/Pause")
        self.btn_play.clicked.connect(self.player.toggle_pause)
        
        # Speed Selection
        self.lbl_speed = QLabel("Speed:")
        self.combo_speed = QComboBox()
        self.speed_options = ["1.0x", "1.25x", "1.5x", "1.75x", "2.0x", "2.25x", "2.5x"]
        self.combo_speed.addItems(self.speed_options)
        self.combo_speed.currentTextChanged.connect(self.change_speed)
        
        controls_layout.addWidget(self.btn_play)
        controls_layout.addStretch()
        controls_layout.addWidget(self.lbl_speed)
        controls_layout.addWidget(self.combo_speed)
        
        top_layout.addLayout(controls_layout)
        splitter.addWidget(top_container)
        
        # 2. Bottom: Timeline Area
        timeline_container = QWidget()
        timeline_layout = QVBoxLayout(timeline_container)
        timeline_layout.setContentsMargins(0, 0, 0, 0)
        timeline_layout.setSpacing(0)
        
        # Timeline View
        self.timeline = TimelineView()
        self.timeline.setFixedHeight(250)
        self.timeline.time_seek_request.connect(self.player.seek)
        self.timeline.data_changed.connect(self.commit_history)
        self.timeline.edit_request.connect(lambda: self.edit_field.setFocus())
        # Selection signal
        self.timeline.scene.selectionChanged.connect(self.on_selection_changed)
        self.timeline.subtitle_split_request.connect(self.perform_split)
        
        timeline_layout.addWidget(self.timeline)
        splitter.addWidget(timeline_container)
        
        # Fixed proportions (Video : Timeline = 4 : 1) and locked handle
        splitter.setStretchFactor(0, 4)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([800, 250])
        
        # Shortcuts
        self.shortcut_undo = QShortcut(QKeySequence.StandardKey.Undo, self)
        self.shortcut_undo.activated.connect(self.undo)
        self.shortcut_redo = QShortcut(QKeySequence.StandardKey.Redo, self)
        self.shortcut_redo.activated.connect(self.redo)
        self.shortcut_delete = QShortcut(QKeySequence.StandardKey.Delete, self)
        self.shortcut_delete.activated.connect(self.delete_selected)
        self.shortcut_backspace = QShortcut(QKeySequence(Qt.Key.Key_Backspace), self)
        self.shortcut_backspace.activated.connect(self.delete_selected)
        
        # Split & Merge Shortcuts
        self.shortcut_split = QShortcut(QKeySequence("S"), self)
        self.shortcut_split.activated.connect(self.timeline.toggle_split_mode) 
        
        # Merge with modifier (Ctrl/Cmd + M) also merges selected
        merge_mod_sequences = ["Ctrl+M", "Meta+M"]
        self.shortcuts_merge_mod = []
        for seq in merge_mod_sequences:
            sc = QShortcut(QKeySequence(seq), self)
            sc.activated.connect(self.merge_subtitles)
            self.shortcuts_merge_mod.append(sc)

        # Timeline Zoom Shortcuts (Cmd/Ctrl + =/-)
        zoom_in_sequences = ["Ctrl++", "Ctrl+=", "Meta++", "Meta+="]
        self.shortcuts_zoom_in = []
        for seq in zoom_in_sequences:
            sc = QShortcut(QKeySequence(seq), self)
            sc.activated.connect(self.timeline.zoom_in)
            self.shortcuts_zoom_in.append(sc)

        zoom_out_sequences = ["Ctrl+-", "Meta+-"]
        self.shortcuts_zoom_out = []
        for seq in zoom_out_sequences:
            sc = QShortcut(QKeySequence(seq), self)
            sc.activated.connect(self.timeline.zoom_out)
            self.shortcuts_zoom_out.append(sc)

        # Selection shortcuts
        select_after_sequences = ["Ctrl+L", "Meta+L"]
        self.shortcuts_select_after = []
        for seq in select_after_sequences:
            sc = QShortcut(QKeySequence(seq), self)
            sc.activated.connect(self.timeline.select_blocks_after_playhead)
            self.shortcuts_select_after.append(sc)

        select_before_sequences = ["Ctrl+K", "Meta+K"]
        self.shortcuts_select_before = []
        for seq in select_before_sequences:
            sc = QShortcut(QKeySequence(seq), self)
            sc.activated.connect(self.timeline.select_blocks_before_playhead)
            self.shortcuts_select_before.append(sc)

        select_all_sequences = ["Ctrl+A", "Meta+A"]
        self.shortcuts_select_all = []
        for seq in select_all_sequences:
            sc = QShortcut(QKeySequence(seq), self)
            sc.activated.connect(self.timeline.select_all_blocks)
            self.shortcuts_select_all.append(sc)

        # Playback speed controls via K/L (without modifiers)
        self.shortcut_speed_down = QShortcut(QKeySequence("K"), self)
        self.shortcut_speed_down.setContext(Qt.ShortcutContext.ApplicationShortcut)
        self.shortcut_speed_down.activated.connect(lambda: self.nudge_speed(-0.25))

        self.shortcut_speed_up = QShortcut(QKeySequence("L"), self)
        self.shortcut_speed_up.setContext(Qt.ShortcutContext.ApplicationShortcut)
        self.shortcut_speed_up.activated.connect(lambda: self.nudge_speed(0.25))

        # Add blank subtitle block at playhead
        self.shortcut_add_blank = QShortcut(QKeySequence("D"), self)
        self.shortcut_add_blank.setContext(Qt.ShortcutContext.ApplicationShortcut)
        self.shortcut_add_blank.activated.connect(self.add_blank_subtitle)
        
        # Support Drag and Drop
        self.setAcceptDrops(True)
        self.worker = None

    def on_selection_changed(self):
        selected = self.timeline.scene.selectedItems()
        if selected and isinstance(selected[0], SubtitleItem):
            self.selected_sub_item = selected[0]
            self.edit_field.blockSignals(True)
            self.edit_field.setText(self.selected_sub_item.subtitle.text)
            self.edit_field.blockSignals(False)
        else:
            self.selected_sub_item = None
            self.edit_field.clear()

    def on_text_edited(self, text):
        if self.selected_sub_item:
            self.selected_sub_item.subtitle.text = text
            self.selected_sub_item.refresh()
            if self.player.player:
                 current_time = self.player.player.get_time() / 1000.0
                 self.update_preview_subtitle(current_time)
                 
    def change_speed(self, text):
        if text:
            try:
                val = float(text.replace("x", ""))
                self.player.set_speed(val)
                self.player.setFocus() 
            except ValueError:
                pass

    def nudge_speed(self, delta):
        """Adjust speed in 0.25x steps within the preset combo range."""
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
        """Insert a blank block (~8px wide) at the current playhead time."""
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

    def perform_split(self, item, char_index):
        target_sub = item.subtitle
        if not target_sub: return
        if not self.player.player: return
        split_time = self.player.player.get_time() / 1000.0
        if not (target_sub.start_time < split_time < target_sub.end_time):
            return
        full_text = target_sub.text
        text_part1 = full_text[:char_index]
        text_part2 = full_text[char_index:]
        original_end = target_sub.end_time
        target_sub.end_time = split_time
        target_sub.text = text_part1.strip()
        new_sub = Subtitle(
            index=len(self.subtitles) + 1,
            start_time=split_time,
            end_time=original_end,
            text=text_part2.strip()
        )
        idx = self.subtitles.index(target_sub)
        self.subtitles.insert(idx + 1, new_sub)
        self.timeline.set_subtitles(self.subtitles)
        self.commit_history()

    def merge_subtitles(self):
        selected_items = [i for i in self.timeline.scene.selectedItems() if isinstance(i, SubtitleItem)]
        if len(selected_items) < 2:
            return
        selected_items.sort(key=lambda i: i.subtitle.start_time)
        first_sub = selected_items[0].subtitle
        last_sub = selected_items[-1].subtitle
        new_end = last_sub.end_time
        merged_text = " ".join([item.subtitle.text.strip() for item in selected_items])
        first_sub.end_time = new_end
        first_sub.text = merged_text
        for item in selected_items[1:]:
            if item.subtitle in self.subtitles:
                self.subtitles.remove(item.subtitle)
        self.timeline.set_subtitles(self.subtitles)
        self.commit_history()

    def delete_selected(self):
        selected = self.timeline.scene.selectedItems()
        if selected:
            for item in selected:
                if isinstance(item, SubtitleItem):
                    if item.subtitle in self.subtitles:
                        self.subtitles.remove(item.subtitle)
            self.timeline.set_subtitles(self.subtitles)
            self.commit_history()

    def keyPressEvent(self, event):
        # If user is editing text, ignore global shortcuts like Space
        if self.edit_field.hasFocus():
            super().keyPressEvent(event)
            return

        if event.key() == Qt.Key.Key_Space:
            self.player.toggle_pause()
        else:
            super().keyPressEvent(event)

    def create_menu_bar(self):
        menubar = self.menuBar()
        file_menu = menubar.addMenu("File")

        # Open
        open_action = QAction("Open...", self)
        open_action.setShortcut("Ctrl+O")
        open_action.triggered.connect(self.open_file_dialog)
        file_menu.addAction(open_action)

        # Save
        save_action = QAction("Save", self)
        save_action.setShortcut("Ctrl+S")
        save_action.triggered.connect(self.save_file)
        file_menu.addAction(save_action)

        # Save As
        save_as_action = QAction("Save As...", self)
        save_as_action.setShortcut("Ctrl+Shift+S")
        save_as_action.triggered.connect(self.save_file_as)
        file_menu.addAction(save_as_action)

        file_menu.addSeparator()

        # Export Text
        export_txt_action = QAction("Export Plain Text...", self)
        export_txt_action.triggered.connect(self.export_txt)
        file_menu.addAction(export_txt_action)

        # Export Final SRT
        export_final_action = QAction("Export Final SRT", self)
        export_final_action.triggered.connect(self.export_final_srt)
        file_menu.addAction(export_final_action)

    def open_file_dialog(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Open File", "", "Sub Editor Project (*.sep);;Video or Subtitles (*.mp4 *.mkv *.avi *.mov *.srt)"
        )
        if file_path:
            self.handle_file_open(file_path)

    def handle_file_open(self, file_path):
        ext = os.path.splitext(file_path)[1].lower()
        
        if ext == '.sep':
            # Load Project
            try:
                vid_path, subs = SubtitleParser.load_project(file_path)
                self.current_file_path = file_path
                
                # 1. Restore Subtitles
                self.subtitles = subs
                self.timeline.set_subtitles(self.subtitles)
                self.history.set_initial_state(self.subtitles)
                
                # 2. Restore Video (if exists and valid)
                if vid_path and os.path.exists(vid_path):
                    self.video_path = vid_path
                    self.player.load_video(vid_path)
                    self.worker = AudioExtractionWorker(vid_path)
                    self.worker.finished.connect(self.on_waveform_ready)
                    self.worker.start()
                else:
                    self.video_path = None
                    QMessageBox.warning(self, "Project Load", f"Linked video not found:\n{vid_path}\nPlease load video manually.")

                self.is_dirty = False
                self.setWindowTitle(f"Sub Editor - {os.path.basename(file_path)}")
                
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Could not load project:\n{e}")
                
        elif ext in ['.mp4', '.mkv', '.avi', '.mov']:
            self.video_path = file_path # Store for export logic
            self.player.load_video(file_path)
            self.worker = AudioExtractionWorker(file_path)
            self.worker.finished.connect(self.on_waveform_ready)
            self.worker.start()
            
            # Try to load companion SRT
            srt_path = os.path.splitext(file_path)[0] + ".srt"
            if os.path.exists(srt_path):
                self.load_subtitles(srt_path, is_import=True)
            else:
                self.current_file_path = None # New video, no srt associated yet
                self.is_dirty = False # technically clean slate
                self.setWindowTitle(f"Sub Editor - Untitled")
                
        elif ext == '.srt':
            self.load_subtitles(file_path, is_import=True)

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
            SubtitleParser.save_project(file_path, vid_path, self.subtitles)
            
            self.current_file_path = file_path
            self.is_dirty = False
            self.setWindowTitle(f"Sub Editor - {os.path.basename(file_path)}")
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
                SubtitleParser.save_project(autosave_path, vid_path, self.subtitles)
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
        self.handle_file_open(files[0])

    def load_subtitles(self, srt_path, is_import=True):
        subs = SubtitleParser.parse_srt(srt_path)
        self.subtitles = subs
        self.timeline.set_subtitles(self.subtitles)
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
        self.is_dirty = True
        self.setWindowTitle(f"Sub Editor - {os.path.basename(self.current_file_path) if self.current_file_path else 'Untitled'} *")
        
        # Force refresh subtitle overlay as data structure might have changed (Merge/Split/Delete)
        if self.player.player:
            current_time = self.player.player.get_time() / 1000.0
            self._last_preview_index = None # Invalidate cache
            self.update_preview_subtitle(current_time)

    def undo(self):
        state = self.history.undo(self.subtitles)
        if state is not None:
            self.subtitles = state
            self.timeline.set_subtitles(self.subtitles)
            # Refresh overlay
            if self.player.player:
                current_time = self.player.player.get_time() / 1000.0
                self._last_preview_index = None
                self.update_preview_subtitle(current_time)

    def redo(self):
        state = self.history.redo()
        if state is not None:
            self.subtitles = state
            self.timeline.set_subtitles(self.subtitles)
            # Refresh overlay
            if self.player.player:
                current_time = self.player.player.get_time() / 1000.0
                self._last_preview_index = None
                self.update_preview_subtitle(current_time)

    def on_waveform_ready(self, rate, data, duration):
        self.timeline.set_waveform_data(rate, data, duration)
        if self.subtitles:
            self.timeline.set_subtitles(self.subtitles)

    def on_player_time_changed(self, seconds):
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

def main():
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
