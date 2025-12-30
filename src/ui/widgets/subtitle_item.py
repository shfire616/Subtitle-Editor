from PyQt6.QtWidgets import QGraphicsRectItem, QGraphicsTextItem, QGraphicsItem
from PyQt6.QtCore import Qt, QRectF, QPointF
from PyQt6.QtGui import QColor, QPen, QBrush, QCursor, QFontMetrics, QTransform

class SubtitleItem(QGraphicsRectItem):
    def __init__(self, subtitle, x_scale_factor):
        super().__init__()
        self.subtitle = subtitle
        self.x_scale_factor = x_scale_factor
        
        self.setBrush(QBrush(QColor(0, 255, 0, 80)))
        self.setPen(QPen(QColor(0, 255, 0, 200), 1))
        self.setFlags(
            QGraphicsItem.GraphicsItemFlag.ItemIsMovable |
            QGraphicsItem.GraphicsItemFlag.ItemIsSelectable |
            QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        self.setAcceptHoverEvents(True)
        
        self.text_item = QGraphicsTextItem(subtitle.text, self)
        self.text_item.setDefaultTextColor(Qt.GlobalColor.white)
        font = self.text_item.font()
        font.setPointSize(19) # 80% of 24 approx
        font.setBold(True)
        self.text_item.setFont(font)
        
        self.resizing_edge = None
        self.margin = 10 
        
        # Split Mode State
        self.split_mode = False
        self.split_index = -1
        self.split_line_x = 0
        
        self.refresh()

    def update_text_scale(self, view_scale_x):
        """Counteract view zoom on text and handle elision"""
        if view_scale_x <= 0: return
            
        # 1. Anti-scale transform
        self.text_item.setTransform(QTransform().scale(1.0 / view_scale_x, 1.0))
        
        # 2. Dynamic Elision
        # Calculate width in screen pixels available for text
        # rect().width() is in scene units. view_scale_x converts scene units to pixels (roughly).
        screen_width = self.rect().width() * view_scale_x
        
        # Padding allowance (e.g. 10px padding total)
        available_width = max(0, screen_width - 10)
        
        font = self.text_item.font()
        fm = QFontMetrics(font)
        
        # Elide text
        elided = fm.elidedText(self.subtitle.text, Qt.TextElideMode.ElideRight, int(available_width))
        self.text_item.setPlainText(elided)

    def set_split_mode(self, enabled):
        self.split_mode = enabled
        self.split_index = -1
        if enabled:
            self.setCursor(Qt.CursorShape.CrossCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)
        self.update()

    def refresh(self):
        """Update visual rect from subtitle data"""
        x = self.subtitle.start_time * self.x_scale_factor
        width = (self.subtitle.end_time - self.subtitle.start_time) * self.x_scale_factor
        self.prepareGeometryChange()
        
        # Position in the "Subtitle Track" area
        # Height reduced to 45
        self.setRect(0, 0, width, 45)
        self.setPos(x, -45) # Just above the waveform (which starts at 0 or slightly below)
        
        # We need plain text for width calculation
        self.text_item.setPlainText(self.subtitle.text) 
        self.text_item.setPos(5, 5) # Padding
        
        # We can't easily get view scale here, so it updates on next paint/wheel event

    def hoverMoveEvent(self, event):
        if self.split_mode:
            # Calculate split position
            local_x = event.pos().x()
            self.split_index, self.split_line_x = self.get_char_index_at_x(local_x)
            self.update() # Trigger repaint to show line
        else:
            # Normal Resize Logic
            pos = event.pos().x()
            width = self.rect().width()
            
            if pos < self.margin:
                self.setCursor(Qt.CursorShape.SizeHorCursor)
                self.resizing_edge = 'left'
            elif pos > width - self.margin:
                self.setCursor(Qt.CursorShape.SizeHorCursor)
                self.resizing_edge = 'right'
            else:
                self.setCursor(Qt.CursorShape.ArrowCursor)
                self.resizing_edge = None
        super().hoverMoveEvent(event)

    def get_char_index_at_x(self, x):
        """
        Returns (char_index, visual_x)
        """
        # Get current text scale (inverse of view scale)
        text_scale = self.text_item.transform().m11()
        if text_scale == 0: text_scale = 1.0
        
        # Map mouse X (item coords) to Text coords
        # Adjust for padding (2px) which is also scaled? No, padding is inside TextItem.
        # Let's assume text starts at 2.
        # effective_x = (x - 2) * text_scale
        # But wait, setPos(2, 2) happens BEFORE scale transform?
        # Transform applies to the item's local coords.
        # So visual position 2 becomes 2 * scale.
        # It's safer to map coordinates using QTransform.map()
        
        # Proper way: Map item-local point to text-item-local point
        text_local_point = self.text_item.mapFromParent(QPointF(x, 0))
        text_x = text_local_point.x()
        
        text = self.subtitle.text
        font = self.text_item.font()
        fm = QFontMetrics(font)
        
        best_idx = 0
        best_dist = float('inf')
        best_text_x = 0
        
        for i in range(len(text) + 1):
            w = fm.horizontalAdvance(text[:i])
            dist = abs(w - text_x)
            if dist < best_dist:
                best_dist = dist
                best_idx = i
                best_text_x = w
        
        # Map best_text_x back to Item coords for drawing the red line
        # We need to map (best_text_x, 0) from text_item to parent
        line_pos = self.text_item.mapToParent(QPointF(best_text_x, 0))
        
        return best_idx, line_pos.x()

    def paint(self, painter, option, widget):
        super().paint(painter, option, widget)
        if self.split_mode and self.split_index >= 0:
            pen = QPen(QColor("red"), 2)
            pen.setCosmetic(True) # Fix width regardless of zoom
            painter.setPen(pen)
            painter.drawLine(int(self.split_line_x), 0, int(self.split_line_x), int(self.rect().height()))

    def mousePressEvent(self, event):
        if self.split_mode:
            # We don't handle the actual split logic here to keep item simple.
            # We let the View or Main Window handle it, but we consume the event.
            event.accept()
            # Emit a signal? Items don't have custom signals easily.
            # We will let the View check this item's state.
        elif self.resizing_edge:
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.resizing_edge:
            delta_x = event.pos().x() - event.lastPos().x()
            if self.resizing_edge == 'left':
                self.subtitle.start_time += delta_x / self.x_scale_factor
            else:
                self.subtitle.end_time += delta_x / self.x_scale_factor
            self.refresh()
        else:
            super().mouseMoveEvent(event)
            # Sync back to subtitle object when moving
            self.subtitle.start_time = self.pos().x() / self.x_scale_factor
            duration = self.rect().width() / self.x_scale_factor
            self.subtitle.end_time = self.subtitle.start_time + duration

    def mouseReleaseEvent(self, event):
        self.resizing_edge = None
        self.setCursor(Qt.CursorShape.ArrowCursor)
        super().mouseReleaseEvent(event)

    def itemChange(self, change, value):
        # We handle sync in mouseMove/refresh to be more precise
        return super().itemChange(change, value)