import os
import shutil
import subprocess
import hashlib
import tempfile
import zipfile
from pathlib import Path

import numpy as np

from PyQt6.QtCore import QThread, pyqtSignal
from core.audio_processor import AudioProcessor


def media_cache_key(path):
    # Replacing a render in place must invalidate both waveform and audio-only caches.
    src = Path(path).resolve()
    info = src.stat()
    identity = (str(src), info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_ino)
    return hashlib.sha256(repr(identity).encode()).hexdigest()[:32]


class AudioExtractionWorker(QThread):
    finished = pyqtSignal(int, object, float) # sample_rate, waveform_data, duration

    def __init__(self, video_path):
        super().__init__()
        self.video_path = video_path

    def run(self):
        spp, max_points = 100, 50000
        try:
            key = media_cache_key(self.video_path)
        except OSError:
            self.finished.emit(44100, None, 0.0)
            return
        cache = Path(self.video_path).parent / '.subeditor_cache' / f'{key}_{spp}_{max_points}.npz'
        try:
            with np.load(cache, allow_pickle=False) as archive:
                rate, data, duration = int(archive['rate']), archive['data'], float(archive['duration'])
            if data.ndim == 2 and data.shape[1] == 2 and 0 < len(data) <= max_points and duration > 0:
                self.finished.emit(rate, data, duration)
                return
        except (OSError, ValueError, KeyError, EOFError, zipfile.BadZipFile):
            pass
        rate, data, duration = AudioProcessor.extract_waveform(
            self.video_path, samples_per_pixel=spp, max_points=max_points)
        if duration > 0 and len(data):
            try:
                cache.parent.mkdir(exist_ok=True)
                with tempfile.TemporaryDirectory(dir=cache.parent) as tmp:
                    output = Path(tmp) / 'waveform.npz'
                    np.savez(output, rate=rate, data=data, duration=duration)
                    os.replace(output, cache)
            except OSError as exc:
                print(f'Waveform cache unavailable: {exc}')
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
            folder = Path(self.output_path).parent
            folder.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=folder) as tmp:
                cmd[-1] = str(Path(tmp) / 'audio.flac')
                subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
                os.replace(cmd[-1], self.output_path)
            self.finished.emit(True, self.output_path, '')
        except (OSError, subprocess.CalledProcessError) as exc:
            stderr = getattr(exc, 'stderr', None)
            message = stderr.decode('utf-8', errors='replace') if stderr else str(exc)
            self.finished.emit(False, self.output_path, message)
