import sys
import os
# Try to import vlc, but handle failure gracefully for GUI feedback
try:
    import vlc
    VLC_AVAILABLE = True
except ImportError:
    VLC_AVAILABLE = False
    
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QFrame, QLabel, QSizePolicy, QMessageBox
from PyQt6.QtCore import pyqtSignal, QTimer, Qt, QRect, QUrl
from PyQt6.QtGui import QFont, QDesktopServices

class VideoPlayer(QWidget):
    """
    A PyQt6 widget that embeds the VLC player with a custom subtitle overlay.
    """
    pos_changed = pyqtSignal(float)  # Emits current time in seconds
    duration_changed = pyqtSignal(float)
    
    def __init__(self, parent=None):
        super().__init__(parent)
        
        # Check VLC Availability immediately
        if not VLC_AVAILABLE:
            QTimer.singleShot(0, self.show_vlc_error)
        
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
        self.subtitle_label.setWordWrap(False)
        self.subtitle_label.setTextFormat(Qt.TextFormat.PlainText)
        self.subtitle_label.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        # Style: White text, black outline/shadow look via background
        self.subtitle_label.setStyleSheet("""
            QLabel {
                color: white;
                background-color: rgba(0, 0, 0, 0.6);
                border-radius: 4px;
                padding: 4px 10px;
            }
        """)
        self.subtitle_label.setWordWrap(True)
        
        # Use system/application font instead of hardcoded Arial
        font = self.font() 
        font.setWeight(QFont.Weight.Bold)
        # Increased base size from 24 -> 36 to address "too small" complaint
        base_size = 36 
        font.setPixelSize(base_size)
        
        self.subtitle_label.setFont(font)
        self._base_font_family = font.family()
        self._base_font_weight = font.weight()
        self._base_font_ratio = base_size / 720  # scale font size with video height
        self.subtitle_label.hide() # Hidden by default
        self.subtitle_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents) # Click through
        # ------------------------

        # Initialize VLC
        self.instance = None
        self.player = None
        
        if VLC_AVAILABLE:
            try:
                self.instance = vlc.Instance()
                self.player = self.instance.media_player_new()
            except NameError:
                 # This happens if 'import vlc' worked but libvlc dynamic library is missing
                self.player = None
                QTimer.singleShot(0, self.show_vlc_error)
            except Exception as e:
                print(f"Error initializing VLC: {e}")
                
        self._video_size = None  # (w, h) from VLC for aspect calculations
        
        # Setup Timer to poll time
        self.timer = QTimer(self)
        self.timer.setInterval(16) # ~60fps for smoother playhead/sub updates
        self.timer.timeout.connect(self._update_ui)
        
        # Duration check
        self._duration = 0

    def show_vlc_error(self):
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Icon.Critical)
        msg.setWindowTitle("VLC Player Required")
        msg.setText("VLC Media Player was not found on your system.")
        msg.setInformativeText("This application requires VLC to play video.\n\nPlease install VLC and restart the application.")
        
        btn_download = msg.addButton("Download VLC", QMessageBox.ButtonRole.ActionRole)
        msg.addButton(QMessageBox.StandardButton.Close)
        
        msg.exec()
        
        if msg.clickedButton() == btn_download:
            QDesktopServices.openUrl(QUrl("https://www.videolan.org/vlc/"))
            sys.exit(1) # Close app as it's unusable without player
        else:
            sys.exit(1)

    def resizeEvent(self, event):
        # Keep subtitle centered at bottom
        if hasattr(self, 'subtitle_label'):
            self._update_subtitle_geometry()
        super().resizeEvent(event)

    def set_subtitle_text(self, text):
        if not text:
            self.subtitle_label.hide()
        else:
            self.subtitle_label.setText(text)
            self.subtitle_label.show()
            self.subtitle_label.raise_() # Ensure on top
            self._update_subtitle_geometry()

    def load_video(self, file_path):
        if not self.player: return
        
        if os.path.exists(file_path):
            media = self.instance.media_new(file_path)
            # Disable VLC internal subtitles (track -1)
            media.add_option(":no-sub-autodetect-file") 
            self.player.set_media(media)
            self.player.video_set_spu(-1) 
            
            # Embed VLC into Qt Frame
            if sys.platform.startswith('linux'):
                self.player.set_xwindow(int(self.video_frame.winId()))
            elif sys.platform == "win32":
                self.player.set_hwnd(int(self.video_frame.winId()))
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
        if not self.player: return
        if self.player.is_playing():
            self.player.pause()
        else:
            self.player.play()

    def seek(self, seconds):
        if not self.player: return
        if self.player.is_seekable():
            # VLC uses milliseconds
            self.player.set_time(int(seconds * 1000))

    def set_speed(self, speed):
        if not self.player: return
        self.player.set_rate(speed)

    def _update_ui(self):
        if not self.player: return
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

            # Update cached video size (for aspect ratio)
            if self._video_size is None:
                try:
                    size = self.player.video_get_size(0)
                    if size and size[0] > 0 and size[1] > 0:
                        self._video_size = size
                except Exception:
                    pass
        # Keep subtitle aligned on resize/size changes
        if self.subtitle_label.isVisible():
            self._update_subtitle_geometry()

    def closeEvent(self, event):
        self.player.stop()
        super().closeEvent(event)

    def _compute_video_rect(self):
        """Compute displayed video rect inside video_frame, preserving aspect."""
        frame_w = self.video_frame.width()
        frame_h = self.video_frame.height()
        if frame_w <= 0 or frame_h <= 0:
            return QRect(0, 0, 0, 0)

        vid_w, vid_h = self._video_size if self._video_size else (frame_w, frame_h)
        if vid_w <= 0 or vid_h <= 0:
            return QRect(0, 0, frame_w, frame_h)

        scale = min(frame_w / vid_w, frame_h / vid_h)
        disp_w = int(vid_w * scale)
        disp_h = int(vid_h * scale)
        x = (frame_w - disp_w) // 2
        y = (frame_h - disp_h) // 2
        return QRect(x, y, disp_w, disp_h)

    def _update_subtitle_geometry(self):
        """Position subtitle bar across the displayed video width (inside letterbox)."""
        rect = self._compute_video_rect()
        frame_geo = self.video_frame.geometry()
        if rect.width() <= 0 or rect.height() <= 0 or frame_geo.width() <= 0:
            return

        # Scale font with video height so text size follows video scaling
        target_size = max(12, int(rect.height() * self._base_font_ratio))
        
        # Use setPixelSize to ensure strict scaling with video frame pixels
        font = QFont(self._base_font_family)
        font.setPixelSize(target_size)
        font.setWeight(self._base_font_weight)
        
        self.subtitle_label.setFont(font)

        fm = self.subtitle_label.fontMetrics()
        
        # Internal Padding (must match stylesheet: padding: 4px 10px;)
        pad_in_x = 20
        pad_in_y = 8
        
        # Side Margin (white space from video edge)
        margin_x = 40
        
        # Max width available for text content
        max_text_width = max(10, rect.width() - (margin_x * 2) - pad_in_x)
        
        text = self.subtitle_label.text()
        
        # Calculate bounding rect for text given constraints
        # Use simple WordWrap measurement to get tightest bounding box
        bounds = fm.boundingRect(QRect(0, 0, max_text_width, 0), 
                                 Qt.TextFlag.TextWordWrap, text)
        
        # Final Box Dimensions
        final_w = bounds.width() + pad_in_x
        final_h = bounds.height() + pad_in_y
        
        # Center Horizontally
        center_x = rect.x() + (rect.width() // 2)
        x = frame_geo.x() + center_x - (final_w // 2)
        y = frame_geo.y() + rect.y() + rect.height() - final_h - 30

        self.subtitle_label.setFixedSize(final_w, final_h)
        self.subtitle_label.setGeometry(x, y, final_w, final_h)
        self.subtitle_label.raise_()
