import re

class Subtitle:
    def __init__(self, index, start_time, end_time, text):
        self.index = index
        self.start_time = start_time  # in seconds (float)
        self.end_time = end_time      # in seconds (float)
        self.text = text

class SubtitleParser:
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
        h, m, s_ms = time_str.split(':')
        s, ms = s_ms.split(',')
        return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0

    @staticmethod
    def seconds_to_time(seconds):
        h = int(seconds // 3600)
        m = int((seconds % 3600) // 60)
        s = int(seconds % 60)
        ms = int((seconds * 1000) % 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
