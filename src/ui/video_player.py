import sys
import os
import vlc
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QFrame, QLabel, QSizePolicy
from PyQt6.QtCore import pyqtSignal, QTimer, Qt
from PyQt6.QtGui import QFont

class VideoPlayer(QWidget):
    """
    A PyQt6 widget that embeds the VLC player with a custom subtitle overlay.
    """
    pos_changed = pyqtSignal(float)  # Emits current time in seconds
    duration_changed = pyqtSignal(float)
    
    def __init__(self, parent=None):
        super().__init__(parent)
        
        # VLC needs a frame to draw into
        self.video_frame = QFrame(self)
        self.video_frame.setStyleSheet("background-color: black;")
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.video_frame)

        # --- Subtitle Overlay ---
        # Make it a child of 'self' (the wrapper), not 'video_frame'
        # This prevents VLC from overwriting it on some platforms
        self.subtitle_label = QLabel(self)
        self.subtitle_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.subtitle_label.setWordWrap(True)
        # Style: White text, black outline/shadow look via background
        self.subtitle_label.setStyleSheet("""
            QLabel {
                color: white;
                background-color: rgba(0, 0, 0, 0.4);
                border-radius: 4px;
                padding: 4px;
            }
        """)
        font = QFont("Arial", 24, QFont.Weight.Bold)
        self.subtitle_label.setFont(font)
        self.subtitle_label.hide() # Hidden by default
        self.subtitle_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents) # Click through
        # ------------------------

        # Initialize VLC
        self.instance = vlc.Instance()
        self.player = self.instance.media_player_new()
        
        # Setup Timer to poll time
        self.timer = QTimer(self)
        self.timer.setInterval(30) # Faster update for smooth subs
        self.timer.timeout.connect(self._update_ui)
        
        # Duration check
        self._duration = 0

    def resizeEvent(self, event):
        # Keep subtitle centered at bottom
        if hasattr(self, 'subtitle_label'):
            w = self.width()
            h = self.height()
            label_w = int(w * 0.8) # 80% width
            label_h = 100
            self.subtitle_label.setGeometry(
                int((w - label_w) / 2), 
                h - label_h - 20, 
                label_w, 
                label_h
            )
            self.subtitle_label.raise_() # Ensure on top
        super().resizeEvent(event)

    def set_subtitle_text(self, text):
        if not text:
            self.subtitle_label.hide()
        else:
            self.subtitle_label.setText(text)
            self.subtitle_label.show()
            self.subtitle_label.adjustSize() # Adjust height based on content
            self.subtitle_label.raise_() # Ensure on top
            # Re-center
            w = self.width()
            h = self.height()
            l_w = max(self.subtitle_label.width(), int(w * 0.6)) # Min width
            l_h = self.subtitle_label.height() + 10
            
            self.subtitle_label.setGeometry(
                int((w - l_w) / 2), 
                h - l_h - 30, # 30px from bottom
                l_w, 
                l_h
            )

    def load_video(self, file_path):
        if os.path.exists(file_path):
            media = self.instance.media_new(file_path)
            # Disable VLC internal subtitles (track -1)
            media.add_option(":no-sub-autodetect-file") 
            self.player.set_media(media)
            self.player.video_set_spu(-1) 
            
            # Embed VLC into Qt Frame
            if sys.platform.startswith('linux'):
                self.player.set_xwindow(self.video_frame.winId())
            elif sys.platform == "win32":
                self.player.set_hwnd(self.video_frame.winId())
            elif sys.platform == "darwin":
                try:
                    import ctypes
                    nsview = int(self.video_frame.winId())
                    self.player.set_nsobject(nsview)
                except Exception as e:
                    print(f"Error embedding VLC on macOS: {e}")

            self.player.play()
            
            # Disable auto-play logic:
            # 1. Mute initially so we don't hear a split-second of audio
            self.player.audio_set_mute(True)
            
            # 2. Define a callback to freeze it
            def freeze_on_first_frame():
                self.player.set_pause(1) # Force pause (don't toggle)
                self.player.audio_set_mute(False) # Unmute
                
            # 3. Wait slightly for VLC to render the first frame, then freeze
            QTimer.singleShot(100, freeze_on_first_frame)
            
            self.timer.start()

    def toggle_pause(self):
        if self.player.is_playing():
            self.player.pause()
        else:
            self.player.play()

    def seek(self, seconds):
        if self.player.is_seekable():
            # VLC uses milliseconds
            self.player.set_time(int(seconds * 1000))

    def set_speed(self, speed):
        self.player.set_rate(speed)

    def _update_ui(self):
        if self.player.is_playing():
            # Get time in ms and convert to seconds
            t = self.player.get_time()
            if t >= 0:
                self.pos_changed.emit(t / 1000.0)
            
            # Check duration if not set
            if self._duration == 0:
                d = self.player.get_length()
                if d > 0:
                    self._duration = d / 1000.0
                    self.duration_changed.emit(self._duration)

    def closeEvent(self, event):
        self.player.stop()
        super().closeEvent(event)