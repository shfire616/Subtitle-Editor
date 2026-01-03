import ffmpeg
import numpy as np
import os
import math

class AudioProcessor:
    """
    Handles audio extraction and waveform data generation using FFmpeg and NumPy.
    """
    
    @staticmethod
    def extract_waveform(video_path, samples_per_pixel=100, max_points=None):
        """
        Extracts audio from video and computes min/max values for visualization.
        
        :param video_path: Path to the video file.
        :param samples_per_pixel: How much to downsample. Higher = less detail but faster.
                                  Typical audio is 48000Hz. 
                                  If we want 1 pixel = 0.1s, we need to condense 4800 samples.
                                  For a smooth zoomable view, we might want 1 pixel = 0.01s (480 samples).
        :return: (sample_rate, waveform_data, duration_seconds)
                 waveform_data is a numpy array of shape (N, 2) containing [min, max] pairs.
        """
        if not os.path.exists(video_path):
            print(f"File not found: {video_path}")
            return 44100, np.zeros((0, 2)), 0.0

        try:
            # 1. Probe the file to get duration/sample rate (optional but good for validation)
            probe = ffmpeg.probe(video_path)
            audio_stream = next((s for s in probe['streams'] if s['codec_type'] == 'audio'), None)
            if not audio_stream:
                print("No audio stream found.")
                return 44100, np.zeros((0, 2)), 0.0

            sample_rate = int(audio_stream.get('sample_rate', 44100))
            channels = int(audio_stream.get('channels', 2))

            # 2. Extract Raw PCM data using FFmpeg pipe
            # We convert to mono (ac=1) to simplify visualization
            # f='s16le' means signed 16-bit little endian
            out, _ = (
                ffmpeg
                .input(video_path)
                .output('pipe:', format='s16le', acodec='pcm_s16le', ac=1, ar=sample_rate)
                .run(capture_stdout=True, capture_stderr=True)
            )

            # 3. Convert bytes to numpy array
            raw_audio = np.frombuffer(out, np.int16)
            total_samples = len(raw_audio)
            duration = (total_samples / sample_rate) if sample_rate else 0.0

            # 4. Downsample (Calculate Min/Max for each chunk)
            # This is the key optimization for rendering large files.
            # We reshape into chunks and take min/max of each chunk.
            
            # Handle case where total_samples is not perfectly divisible
            padding = samples_per_pixel - (total_samples % samples_per_pixel)
            if padding != samples_per_pixel:
                raw_audio = np.pad(raw_audio, (0, padding), 'constant')
            
            reshaped = raw_audio.reshape(-1, samples_per_pixel)
            
            # Calculate min and max for each chunk
            # This gives us the "envelope" of the sound
            min_vals = np.min(reshaped, axis=1)
            max_vals = np.max(reshaped, axis=1)
            
            # Stack them: [[min, max], [min, max], ...]
            waveform_data = np.column_stack((min_vals, max_vals))

            if max_points and len(waveform_data) > max_points:
                factor = int(math.ceil(len(waveform_data) / max_points))
                pad = (-len(waveform_data)) % factor
                if pad:
                    last = waveform_data[-1:]
                    waveform_data = np.vstack([waveform_data, np.repeat(last, pad, axis=0)])
                reshaped = waveform_data.reshape(-1, factor, 2)
                min_vals = np.min(reshaped[:, :, 0], axis=1)
                max_vals = np.max(reshaped[:, :, 1], axis=1)
                waveform_data = np.column_stack((min_vals, max_vals))
            
            return sample_rate, waveform_data, duration

        except ffmpeg.Error as e:
            print(f"FFmpeg Error: {e.stderr.decode('utf-8')}")
            return 44100, np.zeros((0, 2)), 0.0
        except FileNotFoundError:
            print("FFmpeg not found. Please ensure FFmpeg is installed and added to your system PATH.")
            return 44100, np.zeros((0, 2)), 0.0
        except Exception as e:
            print(f"Error processing audio: {e}")
            return 44100, np.zeros((0, 2)), 0.0

if __name__ == "__main__":
    # Test script
    import sys
    if len(sys.argv) > 1:
        print(f"Processing {sys.argv[1]}...")
        rate, data, duration = AudioProcessor.extract_waveform(sys.argv[1], samples_per_pixel=1000)
        print(f"Done. Sample Rate: {rate}, Duration: {duration:.2f}s, Data Shape: {data.shape}")
        print(f"First 5 points: {data[:5]}")
