from PyQt6.QtWidgets import QLineEdit, QApplication
import time

class SubtitleEditField(QLineEdit):
    """QLineEdit with word-only double-click selection and triple-click select-all."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self._last_click_ts = 0.0
        self._click_count = 0

    def mousePressEvent(self, event):
        interval = QApplication.doubleClickInterval() / 1000.0
        now = time.monotonic()
        if now - self._last_click_ts <= interval:
            self._click_count += 1
        else:
            self._click_count = 1
        self._last_click_ts = now

        if self._click_count >= 3:
            self.selectAll()
            self._click_count = 0
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        text = self.text()
        if not text:
            super().mouseDoubleClickEvent(event)
            return

        cursor_idx = self.cursorPositionAt(event.pos())
        if cursor_idx < 0 or cursor_idx >= len(text):
            super().mouseDoubleClickEvent(event)
            return

        if not (text[cursor_idx].isascii() and text[cursor_idx].isalnum()):
            self.setCursorPosition(cursor_idx)
            event.accept()
            return

        start = cursor_idx
        while start > 0 and text[start - 1].isascii() and text[start - 1].isalnum():
            start -= 1
        end = cursor_idx
        while end < len(text) and text[end].isascii() and text[end].isalnum():
            end += 1
        self.setSelection(start, end - start)
        event.accept()
