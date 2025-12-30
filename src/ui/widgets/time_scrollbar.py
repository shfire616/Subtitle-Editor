from PyQt6.QtWidgets import QScrollBar
from PyQt6.QtGui import QPainter, QColor, QPen
from PyQt6.QtCore import Qt

class TimeScrollBar(QScrollBar):
    def __init__(self, parent=None):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.playhead_progress = 0.0 # 0.0 to 1.0

    def set_playhead_progress(self, progress):
        self.playhead_progress = progress
        self.update() # Trigger repaint

    def paintEvent(self, event):
        super().paintEvent(event)
        
        painter = QPainter(self)
        
        # Draw Playhead Indicator
        # The scrollbar represents the full duration (0 to 1.0)
        # So we just map progress to width
        
        x = int(self.width() * self.playhead_progress)
        
        # Draw a visible red mark
        painter.setPen(QPen(QColor("red"), 3))
        painter.drawLine(x, 0, x, self.height())
