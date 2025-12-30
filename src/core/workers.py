from PyQt6.QtCore import QThread, pyqtSignal
from core.audio_processor import AudioProcessor

class AudioExtractionWorker(QThread):
    finished = pyqtSignal(int, object, float) # sample_rate, waveform_data, duration

    def __init__(self, video_path):
        super().__init__()
        self.video_path = video_path

    def run(self):
        # We assume 48000Hz.
        # samples_per_pixel=4000 gives approx 12 pixels per second (48000/4000).
        # A 1200px screen will show ~100 seconds (1.5 mins).
        spp = 4000
        rate, data = AudioProcessor.extract_waveform(self.video_path, samples_per_pixel=spp)
        
        # Get duration
        duration = (len(data) * spp) / rate
        
        self.finished.emit(rate, data, duration)
