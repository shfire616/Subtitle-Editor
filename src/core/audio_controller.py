import os
from PyQt6.QtWidgets import QMessageBox
from PyQt6.QtCore import QTimer, QSignalBlocker
from core.workers import AudioOnlyExtractionWorker, media_cache_key

class AudioController:
    def __init__(self, main_window):
        self.window = main_window
        self.settings = main_window.settings
        self.audio_only_enabled = False
        self.audio_only_path = None
        self.worker = None
        self._generation = 0
        self._pending_seek = None
        self._pending_play = False

    def toggle_audio_only(self, checked):
        w = self.window
        if not w.video_path or not os.path.isfile(w.video_path):
            self.reset()
            QMessageBox.warning(w, 'Audio-Only', 'No video loaded.')
            return
        self._generation += 1
        self.audio_only_enabled = checked
        self.settings.setValue('audio_only_enabled', checked)
        self._pending_seek = w.player.get_current_time()
        self._pending_play = w.player.is_playing()
        if not checked:
            self._switch_player_media(w.video_path, self._pending_seek, self._pending_play)
            w.btn_audio_only.setText('Audio-Only: Off')
            return
        video_path = w.video_path
        try:
            key = media_cache_key(video_path)
        except OSError as exc:
            self.reset()
            QMessageBox.warning(w, 'Audio-Only', str(exc))
            return
        name = f'{key}_audio_ar{w.audio_only_sample_rate}_q{w.audio_only_compression_level}.flac'
        self.audio_only_path = os.path.join(os.path.dirname(video_path), '.subeditor_cache', name)
        if os.path.isfile(self.audio_only_path):
            self.on_audio_only_ready(True, self.audio_only_path, '')
            return
        w.btn_audio_only.setEnabled(False)
        w.btn_audio_only.setText('Audio-Only: Building…')
        self.worker = AudioOnlyExtractionWorker(
            video_path, 
            self.audio_only_path, 
            self.window.audio_only_sample_rate, 
            self.window.audio_only_compression_level
        )
        self.worker.finished.connect(self.on_audio_only_ready)
        self.window.project_controller.track_worker(self.worker)

    def on_audio_only_ready(self, success, output_path, error):
        if output_path != self.audio_only_path or not self.audio_only_enabled:
            return
        self.window.btn_audio_only.setEnabled(True)
        self.window.btn_audio_only.setText("Audio-Only: On" if self.audio_only_enabled else "Audio-Only: Off")
        
        if not success:
            QMessageBox.critical(self.window, "Audio-Only Error", f"Failed to extract audio:\n{error}")
            self.reset()
            return
            
        if self.audio_only_enabled:
            seek_time = self._pending_seek or 0.0
            self._switch_player_media(output_path, seek_time, self._pending_play)

    def _switch_player_media(self, media_path, seek_time, was_playing):
        self.window.player.load_video(media_path)
        generation = self._generation

        def resume():
            if generation != self._generation:
                return
            self.window.player.seek(seek_time)
            if was_playing and not self.window.player.is_playing():
                self.window.player.toggle_pause()

        QTimer.singleShot(250, resume)

    def reset(self):
        self._generation += 1
        self.worker = None
        self.audio_only_enabled = False
        self.audio_only_path = None
        button = self.window.btn_audio_only
        with QSignalBlocker(button):
            button.setChecked(False)
        button.setEnabled(True)
        button.setText('Audio-Only: Off')
