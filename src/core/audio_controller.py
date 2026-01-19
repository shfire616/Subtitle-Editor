import os
import hashlib
from PyQt6.QtWidgets import QMessageBox
from PyQt6.QtCore import QTimer
from core.workers import AudioOnlyExtractionWorker

class AudioController:
    def __init__(self, main_window):
        self.window = main_window
        self.settings = main_window.settings
        self.audio_only_enabled = False
        self.audio_only_path = None
        self.worker = None
        self._pending_seek = None
        self._pending_play = False

    def toggle_audio_only(self, checked):
        if not self.window.video_path or not os.path.exists(self.window.video_path):
            self.window.btn_audio_only.setChecked(False)
            QMessageBox.warning(self.window, "Audio-Only", "No video loaded.")
            return

        self.audio_only_enabled = checked
        self.settings.setValue("audio_only_enabled", checked)
        
        if checked:
            if not self.audio_only_path or not os.path.exists(self.audio_only_path):
                self._generate_audio_only(self.window.video_path, self.window.player.get_current_time(), self.window.player.is_playing())
            else:
                self._switch_player_media(self.audio_only_path, self.window.player.get_current_time(), self.window.player.is_playing())
                self.window.btn_audio_only.setText("Audio-Only: On")
        else:
            self._switch_player_media(self.window.video_path, self.window.player.get_current_time(), self.window.player.is_playing())
            self.window.btn_audio_only.setText("Audio-Only: Off")

    def _generate_audio_only(self, video_path, seek_time, was_playing):
        cache_dir = os.path.join(os.path.dirname(video_path), ".subeditor_cache")
        video_hash = hashlib.md5(video_path.encode()).hexdigest()
        filename = f"{video_hash}_audio_ar{self.window.audio_only_sample_rate}_q{self.window.audio_only_compression_level}.flac"
        self.audio_only_path = os.path.join(cache_dir, filename)
        
        if os.path.exists(self.audio_only_path):
            self.on_audio_only_ready(True, self.audio_only_path, "")
            self._switch_player_media(self.audio_only_path, seek_time, was_playing)
            return

        self.window.btn_audio_only.setEnabled(False)
        self.window.btn_audio_only.setText("Audio-Only: Building…")
        self._pending_seek = seek_time
        self._pending_play = was_playing
        
        self.worker = AudioOnlyExtractionWorker(
            video_path, 
            self.audio_only_path, 
            self.window.audio_only_sample_rate, 
            self.window.audio_only_compression_level
        )
        self.worker.finished.connect(self.on_audio_only_ready)
        self.worker.start()

    def on_audio_only_ready(self, success, output_path, error):
        self.window.btn_audio_only.setEnabled(True)
        self.window.btn_audio_only.setText("Audio-Only: On" if self.audio_only_enabled else "Audio-Only: Off")
        
        if not success:
            QMessageBox.critical(self.window, "Audio-Only Error", f"Failed to extract audio:\n{error}")
            self.audio_only_enabled = False
            self.window.btn_audio_only.setChecked(False)
            return
            
        if self.audio_only_enabled:
            seek_time = self._pending_seek or 0.0
            self._switch_player_media(output_path, seek_time, self._pending_play)

    def _switch_player_media(self, media_path, seek_time, was_playing):
        self.window.player.load_video(media_path)
        QTimer.singleShot(250, lambda: (self.window.player.seek(seek_time), self.window.player.toggle_pause() if was_playing else None))

    def reset(self):
        if self.audio_only_enabled:
            self.window.btn_audio_only.setChecked(False)
            self.audio_only_enabled = False
        self.audio_only_path = None
        self.window.btn_audio_only.setText("Audio-Only: Off")
