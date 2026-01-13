import os
import sys
import time

import vlc
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QLabel, QFrame, QMessageBox
from PyQt6.QtCore import pyqtSignal, Qt, QTimer, QPoint
from PyQt6.QtGui import QFont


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
    drift_measured = pyqtSignal(int)
    drift_failed = pyqtSignal(str)
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        
        # --- Video surface ---
        self.video_container = QFrame(self)
        self.video_container.setStyleSheet("background-color: black;")
        self.video_container.setAttribute(Qt.WidgetAttribute.WA_NativeWindow)
        self.video_container.setAttribute(Qt.WidgetAttribute.WA_DontCreateNativeAncestors)
        self.layout.addWidget(self.video_container)
        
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
        
        # Font settings
        font = self.font()
        font.setWeight(QFont.Weight.Bold)
        self._base_font_family = font.family()
        self._base_font_weight = font.weight()
        self._base_size = 36
        self._base_font_ratio = self._base_size / 720
        
        # VLC backend
        self.instance = None
        self.player = None
        try:
            self.instance = vlc.Instance()
            self.player = self.instance.media_player_new()
        except Exception as e:
            QMessageBox.critical(self, "VLC Error", f"Failed to init VLC: {e}")
        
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

    def _poll_status(self):
        if not self.player:
            return
        try:
            raw_ms = self.player.get_time()
            if raw_ms is not None and raw_ms >= 0:
                ms = raw_ms
                if ms != int(self._cached_pos * 1000):
                    self._cached_pos = ms / 1000.0
                    self.pos_changed.emit(self._cached_pos)
                self._check_pre_roll(ms)
                self._check_drift(ms)
            else:
                self._check_drift_timeout()
            dur = self.player.get_length()
            if dur and dur > 0 and dur != self._duration_ms:
                self._duration_ms = dur
                self.duration_changed.emit(dur / 1000.0)
        except Exception:
            self._check_drift_timeout()

    def load_video(self, file_path):
        if not self.player or not os.path.exists(file_path):
            return
        try:
            media = self.instance.media_new(file_path)
            media.add_option(":no-sub-autodetect-file")
            self.player.set_media(media)
            
            wid = int(self.video_container.winId())
            if sys.platform.startswith('linux'):
                self.player.set_xwindow(wid)
            elif sys.platform == "win32":
                self.player.set_hwnd(wid)
            elif sys.platform == "darwin":
                self.player.set_nsobject(wid)
            # Start then pause to render first frame without audio pop
            self.player.audio_set_mute(True)
            self.player.play()
            def freeze():
                try:
                    self.player.set_pause(1)
                    self.player.set_time(0)
                    self.player.audio_set_mute(False)
                except Exception:
                    pass
            QTimer.singleShot(150, freeze)
        except Exception as e:
            QMessageBox.critical(self, "VLC Error", f"Failed to load video: {e}")

    def toggle_pause(self):
        if not self.player:
            return
        try:
            if self.player.is_playing():
                self.player.pause()
                self._pre_roll_active = False
                try:
                    current = self.player.get_time()
                    if current is not None and current >= 0:
                        self._last_seek_ms = current
                except Exception:
                    pass
            else:
                target = self._last_seek_ms
                try:
                    current = self.player.get_time()
                    if current is not None and current >= 0:
                        target = current
                except Exception:
                    pass
                self._start_pre_roll(target)
        except Exception:
            pass

    def seek(self, seconds):
        if not self.player:
            return
        try:
            ms = int(seconds * 1000)
            self._last_seek_ms = ms
            self.player.set_time(ms)
            self._cached_pos = ms / 1000.0
        except Exception:
            pass

    def set_speed(self, speed):
        if not self.player:
            return
        try:
            self._playback_rate = speed
            self.player.set_rate(speed)
        except Exception:
            pass

    def is_playing(self):
        if not self.player:
            return False
        try:
            return bool(self.player.is_playing())
        except Exception:
            return False

    def measure_drift(self, auto_pause=True):
        if not self.player:
            return
        self._drift_active = False
        try:
            current = self.player.get_time()
        except Exception:
            current = None
        if current is None or current < 0:
            current = int(self._cached_pos * 1000)
        offset = max(200, int(self.pre_roll_base_ms))
        self._drift_start_ms = int(max(0, current))
        self._drift_target_ms = int(max(0, current + offset))
        rate = self._playback_rate if self._playback_rate > 0 else 1.0
        self._drift_expected_ms = (self._drift_target_ms - self._drift_start_ms) / rate
        self._drift_start_ts = time.monotonic()
        self._drift_auto_pause = bool(auto_pause)
        self._drift_timeout_ts = time.monotonic() + 2.0
        self._drift_active = True
        if not self.player.is_playing():
            self._start_pre_roll(self._drift_target_ms)

    def _start_pre_roll(self, target_ms):
        if not self.player:
            return
        self._pre_roll_target_ms = max(0, int(target_ms))
        pre_roll = max(0, int(self.pre_roll_base_ms * max(1.0, self._playback_rate)))
        seek_ms = max(0, self._pre_roll_target_ms - pre_roll)
        self._pre_roll_active = True
        self._pre_roll_end_ts = time.monotonic() + (self.pre_roll_timeout_ms / 1000.0)
        try:
            self.player.audio_set_mute(True)
        except Exception:
            pass
        try:
            self.player.set_time(seek_ms)
        except Exception:
            pass
        self.player.play()
        if self._playback_rate != 1.0:
            self.player.set_rate(self._playback_rate)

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
                self.player.audio_set_mute(False)
            except Exception:
                pass
            return
        if time.monotonic() >= self._pre_roll_end_ts:
            self._pre_roll_active = False
            try:
                self.player.audio_set_mute(False)
            except Exception:
                pass

    def _check_drift(self, current_ms):
        if not self._drift_active:
            return
        if time.monotonic() >= self._drift_timeout_ts:
            self._finish_drift(False, reason="timeout")
            return
        if current_ms >= self._drift_target_ms:
            elapsed_ms = (time.monotonic() - self._drift_start_ts) * 1000.0
            drift_ms = int(round(elapsed_ms - self._drift_expected_ms))
            self._finish_drift(True, delta_ms=drift_ms)
            if self._drift_auto_pause:
                try:
                    self.player.pause()
                    self._last_seek_ms = int(current_ms)
                except Exception:
                    pass

    def _check_drift_timeout(self):
        if self._drift_active and time.monotonic() >= self._drift_timeout_ts:
            self._finish_drift(False, reason="timeout")

    def _finish_drift(self, success, delta_ms=0, reason=""):
        self._drift_active = False
        if success:
            self.drift_measured.emit(int(delta_ms))
        else:
            self.drift_failed.emit(reason or "timeout")

    def get_current_time(self):
        return self._cached_pos

    def set_subtitle_text(self, text):
        self._current_text = text
        self._update_overlay_visibility()

    def reset(self):
        """Stops playback and resets state."""
        if self.player:
            self.player.stop()
        self.set_subtitle_text("")
        self._cached_pos = 0.0
        self._duration_ms = 0
        self.pos_changed.emit(0.0)
        self.duration_changed.emit(0.0)

    def _update_overlay_visibility(self):
        should_show = bool(self._current_text)
        main_win = self.window()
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
        if self.player:
            try:
                self.player.stop()
            except Exception:
                pass
        super().closeEvent(event)
