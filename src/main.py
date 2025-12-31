import sys
import os
import locale

# 1. CRITICAL: Set locale before anything else to prevent MPV crash
try:
    locale.setlocale(locale.LC_NUMERIC, 'C')
except Exception as e:
    print(f"Warning: Could not set locale: {e}")

from PyQt6.QtWidgets import (QApplication, QMainWindow, QVBoxLayout, QWidget, 
                             QPushButton, QHBoxLayout, QSplitter, QLineEdit, QComboBox, QLabel)
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtCore import Qt

from ui.video_player import VideoPlayer
from ui.timeline_view import TimelineView
from ui.widgets.subtitle_item import SubtitleItem  # Import needed for isinstance check
from ui.widgets.split_dialog import SplitDialog
from core.workers import AudioExtractionWorker
from core.subtitle_parser import SubtitleParser, Subtitle
from core.history_manager import HistoryManager

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Sub Editor")
        self.setGeometry(100, 100, 1200, 800)
        
        # Data & State
        self.subtitles = [] 
        self.history = HistoryManager()
        self.selected_sub_item = None # Track currently selected block
        
        # Central Widget & Layout
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        
        # Splitter
        splitter = QSplitter(Qt.Orientation.Vertical)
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
        
        # Set Splitter Proportions (Video : Timeline = 4 : 1)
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
        
        # Split & Merge Shortcuts
        self.shortcut_split = QShortcut(QKeySequence("S"), self)
        self.shortcut_split.activated.connect(self.timeline.toggle_split_mode) 
        
        self.shortcut_merge = QShortcut(QKeySequence("M"), self)
        self.shortcut_merge.activated.connect(self.merge_subtitles)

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
            self.edit_field.setFocus()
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
        merged_text = "\n".join([item.subtitle.text for item in selected_items])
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

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.accept()
        else:
            event.ignore()

    def dropEvent(self, event):
        files = [u.toLocalFile() for u in event.mimeData().urls()]
        if not files: return
        file_path = files[0]
        ext = os.path.splitext(file_path)[1].lower()
        if ext in ['.mp4', '.mkv', '.avi', '.mov']:
            self.player.load_video(file_path)
            self.worker = AudioExtractionWorker(file_path)
            self.worker.finished.connect(self.on_waveform_ready)
            self.worker.start()
            srt_path = os.path.splitext(file_path)[0] + ".srt"
            if os.path.exists(srt_path):
                self.load_subtitles(srt_path)
        elif ext == '.srt':
            self.load_subtitles(file_path)

    def load_subtitles(self, srt_path):
        subs = SubtitleParser.parse_srt(srt_path)
        self.subtitles = subs
        self.timeline.set_subtitles(self.subtitles)
        self.history.set_initial_state(self.subtitles)

    def commit_history(self):
        self.history.commit(self.subtitles)

    def undo(self):
        state = self.history.undo(self.subtitles)
        if state is not None:
            self.subtitles = state
            self.timeline.set_subtitles(self.subtitles)

    def redo(self):
        state = self.history.redo()
        if state is not None:
            self.subtitles = state
            self.timeline.set_subtitles(self.subtitles)

    def on_waveform_ready(self, rate, data, duration):
        self.timeline.set_waveform_data(rate, data, duration)
        if self.subtitles:
            self.timeline.set_subtitles(self.subtitles)

    def on_player_time_changed(self, seconds):
        self.timeline.update_playhead(seconds)
        self.update_preview_subtitle(seconds)

    def update_preview_subtitle(self, seconds):
        active_text = ""
        for sub in self.subtitles:
            if sub.start_time <= seconds <= sub.end_time:
                active_text = sub.text
                break
        self.player.set_subtitle_text(active_text)

def main():
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
