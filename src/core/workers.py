import os
import shutil
import subprocess

from PyQt6.QtCore import QThread, pyqtSignal
from core.audio_processor import AudioProcessor

class AudioExtractionWorker(QThread):
    finished = pyqtSignal(int, object, float) # sample_rate, waveform_data, duration

    def __init__(self, video_path):
        super().__init__()
        self.video_path = video_path

    def run(self):
        # We assume 48000Hz.
        # samples_per_pixel=100 gives approx 480 pixels per second (48000/100).
        # This provides high detail for precise editing.
        spp = 100
        max_points = 200000
        rate, data, duration = AudioProcessor.extract_waveform(
            self.video_path,
            samples_per_pixel=spp,
            max_points=max_points,
        )
        
        self.finished.emit(rate, data, duration)


class AudioOnlyExtractionWorker(QThread):
    finished = pyqtSignal(bool, str, str)  # success, output_path, error

    def __init__(self, video_path, output_path, sample_rate=16000, compression_level=8):
        super().__init__()
        self.video_path = video_path
        self.output_path = output_path
        self.sample_rate = sample_rate
        self.compression_level = compression_level

    def run(self):
        ffmpeg_bin = shutil.which("ffmpeg")
        if not ffmpeg_bin:
            self.finished.emit(False, self.output_path, "FFmpeg not found in PATH.")
            return

        os.makedirs(os.path.dirname(self.output_path), exist_ok=True)
        cmd = [
            ffmpeg_bin,
            "-y",
            "-i",
            self.video_path,
            "-vn",
            "-ac",
            "1",
            "-ar",
            str(self.sample_rate),
            "-sample_fmt",
            "s16",
            "-c:a",
            "flac",
            "-compression_level",
            str(self.compression_level),
            self.output_path,
        ]
        try:
            subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
            self.finished.emit(True, self.output_path, "")
        except subprocess.CalledProcessError as e:
            err = e.stderr.decode("utf-8", errors="replace") if e.stderr else str(e)
            self.finished.emit(False, self.output_path, err)
