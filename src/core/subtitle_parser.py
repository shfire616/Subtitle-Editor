import re
import json

class Subtitle:
    def __init__(self, index, start_time, end_time, text):
        self.index = index
        self.start_time = start_time  # in seconds (float)
        self.end_time = end_time      # in seconds (float)
        self.text = text
    
    def to_dict(self):
        return {
            "index": self.index,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "text": self.text
        }
    
    @staticmethod
    def from_dict(data):
        return Subtitle(
            index=data.get("index", 0),
            start_time=data.get("start_time", 0.0),
            end_time=data.get("end_time", 0.0),
            text=data.get("text", "")
        )

class SubtitleParser:
    @staticmethod
    def save_project(file_path, video_path, subtitles, playhead_time=None, timeline_zoom=None):
        data = {
            "version": "1.1",
            "video_path": video_path,
            "subtitles": [s.to_dict() for s in subtitles]
        }
        if playhead_time is not None:
            data["playhead_time"] = playhead_time
        if timeline_zoom is not None:
            data["timeline_zoom"] = timeline_zoom
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    @staticmethod
    def load_project(file_path):
        """
        Returns a tuple: (video_path, subtitles_list, view_state)
        """
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            
        video_path = data.get("video_path")
        subs_data = data.get("subtitles", [])
        subtitles = [Subtitle.from_dict(s) for s in subs_data]
        view_state = {
            "playhead_time": data.get("playhead_time", 0.0),
            "timeline_zoom": data.get("timeline_zoom", 1.0)
        }
        return video_path, subtitles, view_state

    @staticmethod
    def parse_srt(file_path):
        """
        Parses an SRT file into a list of Subtitle objects.
        """
        subtitles = []
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read().strip()
            
        # Split by empty lines
        blocks = re.split(r'\n\s*\n', content)
        
        for block in blocks:
            lines = block.split('\n')
            if len(lines) >= 3:
                try:
                    index = int(lines[0])
                    # Parse time: 00:00:20,000 --> 00:00:24,400
                    times = re.findall(r'(\d+:\d+:\d+,\d+)', lines[1])
                    if len(times) == 2:
                        start = SubtitleParser.time_to_seconds(times[0])
                        end = SubtitleParser.time_to_seconds(times[1])
                        text = "\n".join(lines[2:])
                        subtitles.append(Subtitle(index, start, end, text))
                except Exception as e:
                    print(f"Error parsing block: {e}")
                    
        return subtitles

    @staticmethod
    def time_to_seconds(time_str):
        # 00:00:20,000 -> 20.0
        hms, ms = time_str.rsplit(',', 1)
        h, m, s = hms.split(':')
        return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0

    @staticmethod
    def seconds_to_time(seconds):
        h = int(seconds // 3600)
        m = int((seconds % 3600) // 60)
        s = int(seconds % 60)
        ms = int((seconds * 1000) % 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    @staticmethod
    def to_srt(subtitles):
        """
        Converts a list of Subtitle objects back to SRT formatted string.
        """
        output = []
        for i, sub in enumerate(subtitles, 1):
            start_str = SubtitleParser.seconds_to_time(sub.start_time)
            end_str = SubtitleParser.seconds_to_time(sub.end_time)
            output.append(f"{i}")
            output.append(f"{start_str} --> {end_str}")
            output.append(sub.text)
            output.append("") # Empty line after each block
        return "\n".join(output)

    @staticmethod
    def to_txt(subtitles):
        """
        Exports only the text content, one block per line (or preserved newlines).
        """
        output = []
        for sub in subtitles:
            # Replace internal newlines with spaces or keep them? 
            # Usually for script export, we just want the raw text.
            # Let's keep the block structure.
            output.append(sub.text)
        return "\n".join(output)
