import os
import sys
import time
import locale

import mpv
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QLabel, QFrame, QMessageBox
from PyQt6.QtCore import pyqtSignal, Qt, QTimer, QPoint
from PyQt6.QtGui import QFont

from ui.widgets.mpv_widget import MpvWidget


class SubtitleOverlay(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        
        self.label = QLabel(self)
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setWordWrap(False)
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.label.setStyleSheet("""
            QLabel {
                color: white;
                background-color: rgba(0, 0, 0, 0.6);
                border-radius: 4px;
                padding: 4px 10px;
            }
        """)

    def set_text(self, text, font_size, font_weight, font_family):
        if not text:
            self.hide()
            return
        font = QFont(font_family)
        font.setPixelSize(font_size)
        font.setWeight(font_weight)
        self.label.setFont(font)
        self.label.setText(text)
        self.label.adjustSize()
        self.resize(self.label.size())


class VideoPlayer(QWidget):
    pos_changed = pyqtSignal(float)
    duration_changed = pyqtSignal(float)
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        
        # --- Video surface ---
        # Initialize with placeholder until MPV is ready
        self.mpv_container = QWidget(self)
        self.mpv_container.setStyleSheet("background-color: black;")
        self.mpv_layout = QVBoxLayout(self.mpv_container)
        self.mpv_layout.setContentsMargins(0, 0, 0, 0)
        self.layout.addWidget(self.mpv_container)
        
        self.video_container = self.mpv_container  # Compatibility alias
        
        # Subtitle overlay
        self.subtitle_overlay = SubtitleOverlay(self)
        
        # State
        self._current_text = ""
        self._cached_pos = 0.0
        self._playback_rate = 1.0
        self._duration_ms = 0
        self._last_seek_ms = 0
        self._pre_roll_active = False
        self._pre_roll_target_ms = 0
        self._pre_roll_end_ts = 0.0
        self.pre_roll_base_ms = int(os.environ.get("SUBEDITOR_PRE_ROLL_MS", "300"))
        self.pre_roll_timeout_ms = int(os.environ.get("SUBEDITOR_PRE_ROLL_TIMEOUT_MS", "1500"))
        self._drift_active = False
        self._drift_target_ms = 0
        self._drift_timeout_ts = 0.0
        self._drift_auto_pause = True
        self._drift_start_ts = 0.0
        self._drift_start_ms = 0
        self._drift_expected_ms = 0.0
        
        self.mpv_gl_widget = None
        
        # Font settings
        font = self.font()
        font.setWeight(QFont.Weight.Bold)
        self._base_font_family = font.family()
        self._base_font_weight = font.weight()
        self._base_size = 36
        self._base_font_ratio = self._base_size / 720
        
        # MPV backend
        self.player = None
        self.mpv_gl_widget = None
        
        # Initialize MPV synchronously to ensure self.player is ready for load_video
        self._init_mpv()
        
        # Poller for playhead/duration sync

        self.poll_timer = QTimer(self)
        self.poll_timer.setInterval(20)  # tighter updates for playhead
        self.poll_timer.timeout.connect(self._poll_status)
        self.poll_timer.start()

        # UI refresh timer for overlay geometry
        self.ui_timer = QTimer(self)
        self.ui_timer.setInterval(33)
        self.ui_timer.timeout.connect(self._update_overlay_geometry)
        self.ui_timer.start()

    def _init_mpv(self):
        try:
            locale.setlocale(locale.LC_NUMERIC, "C")
            
            # Setup mpv options
            mpv_options = {
                "osc": False,
                "input_default_bindings": False,
                "input_vo_keyboard": False,
                "start_event_thread": False,
                # Disable macOS-specific features that crash on latest macOS
                "input_media_keys": False,
                "hr-seek": "yes",
            }
            
            # On macOS, use libmpv VO and OpenGL context
            is_macos = sys.platform == "darwin"
            if is_macos:
                mpv_options["vo"] = "libmpv"
            elif sys.platform == "linux":
                mpv_options["vo"] = "x11"
                mpv_options["wid"] = str(int(self.mpv_container.winId()))
            elif sys.platform == "win32":
                mpv_options["vo"] = "gpu"
                mpv_options["wid"] = str(int(self.mpv_container.winId()))
                
            self.player = mpv.MPV(**mpv_options)
            
            if is_macos:
                # Create OpenGL widget and add to container
                self.mpv_gl_widget = MpvWidget(self.mpv_container, self.player)
                self.mpv_layout.addWidget(self.mpv_gl_widget)
            else:
                # Non-macOS uses embedding via WID, so we don't need MpvWidget
                pass
                
        except Exception as e:
            QMessageBox.critical(self, "MPV Error", f"Failed to init MPV: {e}")

    @staticmethod
    def _as_seconds(value):
        if value is None:
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    def _poll_status(self):
        if not self.player:
            return
        try:
            pos_sec = self._as_seconds(self.player.time_pos)
            if pos_sec is not None and pos_sec >= 0:
                ms = int(pos_sec * 1000)
                if ms != int(self._cached_pos * 1000):
                    self._cached_pos = ms / 1000.0
                    self.pos_changed.emit(self._cached_pos)
                self._check_pre_roll(ms)
            else:
                pass
            dur_sec = self._as_seconds(self.player.duration)
            if dur_sec and dur_sec > 0:
                dur_ms = int(dur_sec * 1000)
                if dur_ms != self._duration_ms:
                    self._duration_ms = dur_ms
                    self.duration_changed.emit(dur_ms / 1000.0)
        except Exception:
            pass

    def load_video(self, file_path):
        if not self.player or not os.path.exists(file_path):
            return
        try:
            player = self.player
            player.play(file_path)
            player.pause = True
            player.mute = True

            def freeze():
                try:
                    player.command("seek", 0, "absolute", "precise")
                    self._last_seek_ms = 0
                    player.mute = False
                except Exception:
                    pass
            QTimer.singleShot(150, freeze)
        except Exception as e:
            QMessageBox.critical(self, "MPV Error", f"Failed to load video: {e}")

    def toggle_pause(self):
        if not self.player:
            return
        try:
            player = self.player
            if not player.pause:
                # PAUSING
                player.pause = True
                self._pre_roll_active = False
                try:
                    current = self._as_seconds(player.time_pos)
                    if current is not None and current >= 0:
                        self._last_seek_ms = int(current * 1000)
                except Exception:
                    pass
                return

            # RESUMING
            target_ms = self._last_seek_ms
            
            if self._playback_rate == 1.0:
                self._start_pre_roll(target_ms)
            else:
                self._pre_roll_active = False
                try:
                    player.mute = False
                except Exception:
                    pass
                try:
                    # MPV seek expects seconds. Ensure we pass a float.
                    # Use command with 'exact' flag for precision
                    player.command("seek", max(0, target_ms) / 1000.0, "absolute", "exact")
                    
                    if self._playback_rate != 1.0:
                        player.speed = self._playback_rate
                except Exception:
                    pass
                
                player.pause = False
        except Exception:
            pass

    def seek(self, seconds):
        if not self.player:
            return
        try:
            ms = int(seconds * 1000)
            self._last_seek_ms = ms
            player = self.player
            if player:
                # Use command-based seek with 'exact' precision
                player.command("seek", ms / 1000.0, "absolute", "exact")
            self._cached_pos = ms / 1000.0
        except Exception:
            pass

    def set_speed(self, speed):
        if not self.player:
            return
        try:
            self._playback_rate = speed
            self.player.speed = speed
            if not self.player.pause:
                try:
                    # MPV seek expects seconds
                    self.player.command("seek", self._cached_pos, "absolute", "exact")
                except Exception:
                    pass
        except Exception:
            pass

    def is_playing(self):
        if not self.player:
            return False
        try:
            return not bool(self.player.pause)
        except Exception:
            return False

    def measure_drift(self, auto_pause=True):
        """Deprecated: Drift measurement removed."""
        pass

    def start_drift_measure(self, target_ms):
        """Deprecated: Drift measurement removed."""
        pass

    def _start_pre_roll(self, target_ms):
        if not self.player:
            return
        self._pre_roll_target_ms = max(0, int(target_ms))
        pre_roll = max(0, int(self.pre_roll_base_ms * max(1.0, self._playback_rate)))
        seek_ms = max(0, self._pre_roll_target_ms - pre_roll)
        self._pre_roll_active = True
        self._pre_roll_end_ts = time.monotonic() + (self.pre_roll_timeout_ms / 1000.0)
        try:
            self.player.mute = True
        except Exception:
            pass
        try:
            # MPV seek expects seconds
            self.player.command("seek", seek_ms / 1000.0, "absolute", "exact")
            if self._playback_rate != 1.0:
                self.player.speed = self._playback_rate
        except Exception:
            pass
        self.player.pause = False

    def set_pre_roll_settings(self, base_ms, timeout_ms):
        try:
            base_val = max(0, int(base_ms))
        except (TypeError, ValueError):
            base_val = 0
        try:
            timeout_val = max(0, int(timeout_ms))
        except (TypeError, ValueError):
            timeout_val = 0
        self.pre_roll_base_ms = base_val
        self.pre_roll_timeout_ms = timeout_val

    def _check_pre_roll(self, current_ms):
        if not self._pre_roll_active:
            return
        if current_ms >= self._pre_roll_target_ms:
            self._pre_roll_active = False
            try:
                player = self.player
                if player:
                    player.mute = False
            except Exception:
                pass
            return
        if time.monotonic() >= self._pre_roll_end_ts:
            self._pre_roll_active = False
            try:
                player = self.player
                if player:
                    player.mute = False
            except Exception:
                pass

    def _check_drift(self, current_ms):
        pass

    def _check_drift_timeout(self):
        pass

    def _finish_drift(self, success, delta_ms=0, reason=""):
        pass

    def get_current_time(self):
        return self._cached_pos

    def set_subtitle_text(self, text):
        self._current_text = text
        self._update_overlay_visibility()

    def reset(self):
        """Stops playback and resets state."""
        if self.player:
            self.player.pause = True
            try:
                self.player.command("seek", 0, "absolute", "precise")
            except Exception:
                pass
        self.set_subtitle_text("")
        self._cached_pos = 0.0
        self._last_seek_ms = 0
        self._duration_ms = 0
        self.pos_changed.emit(0.0)
        self.duration_changed.emit(0.0)

    def _update_overlay_visibility(self):
        should_show = bool(self._current_text)
        main_win = self.window()
        if main_win is None:
            should_show = False
        else:
            if not main_win.isActiveWindow() or main_win.isMinimized() or not main_win.isVisible():
                should_show = False

        if should_show:
            if not self.subtitle_overlay.isVisible():
                self.subtitle_overlay.show()
        else:
            if self.subtitle_overlay.isVisible():
                self.subtitle_overlay.hide()

    def _update_overlay_geometry(self):
        self._update_overlay_visibility()
        if not self.subtitle_overlay.isVisible(): 
            return

        rect = self.video_container.geometry()
        if rect.height() > 0:
            target_size = max(12, int(rect.height() * self._base_font_ratio))
            self.subtitle_overlay.set_text(self._current_text, target_size, self._base_font_weight, self._base_font_family)

        global_pos = self.video_container.mapToGlobal(QPoint(0, 0))
        width = self.video_container.width()
        height = self.video_container.height()
        overlay_w = self.subtitle_overlay.width()
        overlay_h = self.subtitle_overlay.height()
        
        center_x = global_pos.x() + (width // 2) - (overlay_w // 2)
        bottom_y = global_pos.y() + height - overlay_h - 30
        self.subtitle_overlay.move(center_x, bottom_y)

    def closeEvent(self, event):
        if self.mpv_gl_widget:
            self.mpv_gl_widget.shutdown()
        if self.player:
            try:
                self.player.terminate()
            except Exception:
                pass
        super().closeEvent(event)
