import json
import os
import re
import tempfile
from pathlib import Path


def atomic_write(path, text, *, replace=True):
    """Publish only a complete sibling file; never truncate an existing project."""
    path = Path(path)
    temp = tempfile.NamedTemporaryFile(dir=path.parent, prefix='.subeditor-',
                                       mode='w', encoding='utf-8', delete=False)
    try:
        with temp:
            temp.write(text)
            temp.flush()
            os.fsync(temp.fileno())
        if replace:
            os.replace(temp.name, path)
        else:
            os.link(temp.name, path)  # exclusive first save, even if a file just appeared
    finally:
        Path(temp.name).unlink(missing_ok=True)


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
        return Subtitle(data['index'], data['start_time'], data['end_time'], data['text'])


class SubtitleParser:
    @staticmethod
    def save_project(file_path, video_path, subtitles, playhead_time=None, timeline_zoom=None, *, replace=True):
        data = {
            "version": "1.1",
            "video_path": video_path,
            "subtitles": [s.to_dict() for s in subtitles]
        }
        if playhead_time is not None:
            data["playhead_time"] = playhead_time
        if timeline_zoom is not None:
            data["timeline_zoom"] = timeline_zoom
        atomic_write(file_path, json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False),
                     replace=replace)

    @staticmethod
    def load_project(file_path):
        """
        Returns a tuple: (video_path, subtitles_list, view_state)
        """
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            
        video_path = data.get("video_path")
        subs_data = data["subtitles"]
        if not isinstance(subs_data, list) or (video_path is not None and not isinstance(video_path, str)):
            raise ValueError('Invalid project data')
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
        with open(file_path, 'r', encoding='utf-8-sig') as f:
            content = f.read().strip()
        if not content:
            raise ValueError('The SRT file contains no subtitles.')
        subtitles = []
        for number, block in enumerate(re.split(r'\n\s*\n', content), 1):
            lines = block.split('\n')
            try:
                index = int(lines[0])
                left, right = lines[1].split('-->', 1)
                start = SubtitleParser.time_to_seconds(left)
                end = SubtitleParser.time_to_seconds(right.split()[0])
                if start is None or end is None or end <= start:
                    raise ValueError('invalid time range')
                subtitles.append(Subtitle(index, start, end, '\n'.join(lines[2:])))
            except (ValueError, IndexError) as error:
                raise ValueError(f'Invalid SRT block {number}: {error}') from error
        return subtitles

    @staticmethod
    def time_to_seconds(time_str):
        match = re.fullmatch(r'(\d{1,6}):([0-5]\d):([0-5]\d)[,.](\d{1,3})', time_str.strip())
        if not match:
            return None
        hours, minutes, seconds, ms = match.groups()
        return int(hours)*3600 + int(minutes)*60 + int(seconds) + int(ms.ljust(3, '0')) / 1000

    @staticmethod
    def seconds_to_time(seconds):
        whole, ms = divmod(max(0, round(seconds * 1000)), 1000)
        minutes, s = divmod(whole, 60)
        h, m = divmod(minutes, 60)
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