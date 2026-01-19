import os
import shutil
import subprocess
import pickle
import hashlib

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
        # Optimization: Reduce max_points from 200k to 50k for 4x faster rendering
        max_points = 50000
        
        print(f"Starting waveform extraction: {self.video_path}")
        
        # Check cache
        cache_dir = os.path.join(os.path.dirname(self.video_path), ".subeditor_cache")
        video_hash = hashlib.md5(self.video_path.encode()).hexdigest()
        cache_file = os.path.join(cache_dir, f"{video_hash}_{spp}_{max_points}.pkl")
        
        try:
            if os.path.exists(cache_file):
                print(f"Loading waveform from cache: {cache_file}")
                with open(cache_file, 'rb') as f:
                    rate, data, duration = pickle.load(f)
                print(f"Cache loaded: {len(data)} points, {duration}s")
                self.finished.emit(rate, data, duration)
                return
        except Exception as e:
            print(f"Cache load failed: {e}")

        try:
            rate, data, duration = AudioProcessor.extract_waveform(
                self.video_path,
                samples_per_pixel=spp,
                max_points=max_points,
            )
            print(f"Extraction finished: {len(data)} points, {duration}s")
            
            # Save cache
            try:
                os.makedirs(cache_dir, exist_ok=True)
                with open(cache_file, 'wb') as f:
                    pickle.dump((rate, data, duration), f)
                print("Waveform cached")
            except Exception as e:
                print(f"Cache save failed: {e}")
                
            self.finished.emit(rate, data, duration)
        except Exception as e:
            print(f"Waveform extraction failed: {e}")
            self.finished.emit(44100, [], 0.0)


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
