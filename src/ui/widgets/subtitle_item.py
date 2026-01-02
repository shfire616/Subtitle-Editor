from PyQt6.QtWidgets import QGraphicsRectItem, QGraphicsTextItem, QGraphicsItem
from PyQt6.QtCore import Qt, QRectF, QPointF
from PyQt6.QtGui import QColor, QPen, QBrush, QCursor, QFontMetrics, QTransform, QFont, QTextLine

class SplitOverlay(QGraphicsRectItem):
    def __init__(self, text, parent=None):
        super().__init__(parent)
        self.text = text
        self.split_index = -1
        self.cursor_x = 0
        
        # Style
        self.setBrush(QBrush(QColor(30, 30, 30, 255))) # Dark opaque background
        self.setPen(QPen(QColor(200, 200, 200), 1))
        self.setZValue(2000) # Always on top
        
        # Text Item
        self.text_item = QGraphicsTextItem(text, self)
        self.text_item.setDefaultTextColor(Qt.GlobalColor.white)
        # Use default font, remove hardcoded Arial
        font = self.text_item.font()
        font.setPointSize(12) 
        self.text_item.setFont(font)
        self.text_item.setPos(5, 5)
        # Important: Disable hover on text item so parent (Overlay) gets events
        self.text_item.setAcceptHoverEvents(False)
        
        # Calculate size based on document layout
        doc = self.text_item.document()
        doc.setDocumentMargin(0) # Remove margin for precise calculation
        doc.setTextWidth(-1) 
        layout_rect = doc.documentLayout().frameBoundingRect(doc.rootFrame())
        
        self.setRect(0, 0, layout_rect.width() + 10, layout_rect.height() + 10)
        
        self.setAcceptHoverEvents(True)
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable) 

    def hoverMoveEvent(self, event):
        local_pos = event.pos()
        # Map to text coordinates (text starts at 5, 5)
        text_pos = QPointF(local_pos.x() - 5, local_pos.y() - 5)
        
        doc = self.text_item.document()
        layout = doc.documentLayout()
        
        # 1. Find the block (line) corresponding to the Y position
        # hitTest is still useful to find the general area/block
        hit_pos = layout.hitTest(text_pos, Qt.HitTestAccuracy.FuzzyHit)
        blk = doc.findBlock(hit_pos)
        
        if blk.isValid():
            text_layout = blk.layout()
            # Find the line within the block
            line_index = text_layout.lineForTextPosition(hit_pos - blk.position()).lineNumber()
            line = text_layout.lineAt(line_index)
            
            if line.isValid():
                # 2. Use xToCursor to find the nearest "Between Characters" position
                # map local text X to the line's coordinate system
                # xToCursor takes x relative to the line's start?
                # No, xToCursor takes x in the same coord system as draw (relative to layout)
                # But we need to check if the text item has margins. 
                # QGraphicsTextItem uses standard layout.
                
                # Get the cursor index relative to the block start
                cursor_in_block = line.xToCursor(text_pos.x(), QTextLine.CursorPosition.CursorBetweenCharacters)
                
                # Update global split index
                self.split_index = blk.position() + cursor_in_block
                
                # 3. Get the precise X coordinate for this cursor position
                # cursorToX gives the visual position relative to line
                cursor_x_in_line, _ = line.cursorToX(cursor_in_block)
                # Add line position (handle indentation/margin if any remaining)
                self.cursor_x = cursor_x_in_line + line.position().x() + 5 # Add padding back
            else:
                self.cursor_x = local_pos.x()
        else:
             self.cursor_x = local_pos.x()

        self.update() # Redraw cursor

    def paint(self, painter, option, widget):
        super().paint(painter, option, widget)
        
        # Draw Red Cursor
        if self.split_index >= 0:
            pen = QPen(QColor("red"), 1)
            pen.setCosmetic(True)
            painter.setPen(pen)
            # Use round to align to pixel grid
            x = round(self.cursor_x)
            painter.drawLine(x, 0, x, int(self.rect().height()))

class SubtitleItem(QGraphicsRectItem):
    def __init__(self, subtitle, x_scale_factor, on_change=None):
        super().__init__()
        self.subtitle = subtitle
        self.x_scale_factor = x_scale_factor
        self.on_change = on_change  # callback to notify timeline when geometry/data changes
        self.block_height = 24
        self.base_y = -self.block_height  # lock Y so blocks don't drift vertically
        
        self.setBrush(QBrush(QColor(0, 255, 0, 80)))
        pen = QPen(QColor(0, 255, 0, 200), 1)
        pen.setCosmetic(True)
        self.setPen(pen)
        self.setFlags(
            QGraphicsItem.GraphicsItemFlag.ItemIsMovable |
            QGraphicsItem.GraphicsItemFlag.ItemIsSelectable |
            QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        self.setAcceptHoverEvents(True)
        
        self.text_item = QGraphicsTextItem(subtitle.text, self)
        self.text_item.setDefaultTextColor(Qt.GlobalColor.white)
        self.text_item.setAcceptedMouseButtons(Qt.MouseButton.NoButton)  # Let parent handle drag/resize
        self.text_item.setAcceptHoverEvents(False)  # Route hover to parent for cursor handling
        self.font_size = 11
        self.refresh_font()
        self.text_item.document().setDocumentMargin(0)
        
        self.resizing_edge = None
        self.resize_grab_width = 4  # smaller grab zone for resize
        self.resize_release_extra = 2  # smaller buffer to exit resize state
        self.text_padding = 1  # minimal padding (all sides)
        self.current_view_scale = 1.0
        
        # Split Mode State
        self.split_mode = False
        self.overlay = None 
        
        self.refresh()

    def set_font_size(self, size):
        self.font_size = size
        self.refresh_font()
        self.update_text_scale(self.current_view_scale)

    def refresh_font(self):
        font = self.text_item.font()
        font.setPointSize(self.font_size)
        font.setBold(True)
        self.text_item.setFont(font)

    def update_text_scale(self, view_scale_x):
        """Counteract view zoom on text and handle elision"""
        if view_scale_x <= 0: return
        self.current_view_scale = view_scale_x
            
        # 1. Anti-scale transform
        self.text_item.setTransform(QTransform().scale(1.0 / view_scale_x, 1.0))
        
        # 2. Dynamic Elision
        available_width = max(0, (self.rect().width() - 2 * self.text_padding) * view_scale_x)
        
        font = self.text_item.font()
        fm = QFontMetrics(font)
        min_char_width = fm.horizontalAdvance("M")
        if available_width < min_char_width:
            display_text = ""  # If nothing fits, hide text (no ellipsis)
        else:
            display_text = fm.elidedText(self.subtitle.text, Qt.TextElideMode.ElideRight, int(available_width))
        self.text_item.setPlainText(display_text)
        # Re-center text vertically based on actual glyph bounds
        text_rect = self.text_item.boundingRect()
        y_offset = max(0, (self.block_height - text_rect.height()) / 2)
        self.text_item.setPos(self.text_padding, y_offset)
        
        # Update Overlay scale if it exists
        if self.overlay:
            self.overlay.setTransform(QTransform().scale(1.0 / view_scale_x, 1.0))

    def set_split_mode(self, enabled):
        self.split_mode = enabled
        if enabled:
            self.setCursor(Qt.CursorShape.CrossCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self.remove_overlay()
        self.update()

    def refresh(self):
        """Update visual rect from subtitle data"""
        x = self.subtitle.start_time * self.x_scale_factor
        width = (self.subtitle.end_time - self.subtitle.start_time) * self.x_scale_factor
        self.prepareGeometryChange()
        
        visual_width = max(1, width - 1)
        self.setRect(0, 0, visual_width, self.block_height)
        self.setPos(x, self.base_y) 
        
        # Dynamic text update based on new width (handles centering)
        self.update_text_scale(self.current_view_scale) 
        if self.overlay:
            self.overlay.setPos(0, self.block_height + 5)

    def hoverEnterEvent(self, event):
        # We don't auto-show in lock mode (handled by view), 
        # but if we weren't locked (future proofing), we might.
        # But for now, TimelineView calls show_overlay explicitly.
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event):
        super().hoverLeaveEvent(event)

    def hoverMoveEvent(self, event):
        if not self.split_mode:
            # Normal Resize Logic with small grab zone and quick release
            pos = event.pos().x()
            width = self.rect().width()
            grab = self.resize_grab_width
            release_margin = grab + self.resize_release_extra  # buffer to exit resize state

            if self.resizing_edge == 'left' and pos > release_margin:
                self.resizing_edge = None
                self.setCursor(Qt.CursorShape.ArrowCursor)
            elif self.resizing_edge == 'right' and pos < width - release_margin:
                self.resizing_edge = None
                self.setCursor(Qt.CursorShape.ArrowCursor)

            if self.resizing_edge is None:
                if pos < grab:
                    self.setCursor(Qt.CursorShape.SizeHorCursor)
                    self.resizing_edge = 'left'
                elif pos > width - grab:
                    self.setCursor(Qt.CursorShape.SizeHorCursor)
                    self.resizing_edge = 'right'
                else:
                    self.setCursor(Qt.CursorShape.ArrowCursor)
        super().hoverMoveEvent(event)

    def show_overlay(self):
        if self.overlay: return
        self.overlay = SplitOverlay(self.subtitle.text, self)
        
        # Position: BELOW the block to avoid Ruler
        self.overlay.setPos(0, self.rect().height() + 5)
        
        # Apply Inverse Scale so it looks constant size
        self.overlay.setTransform(QTransform().scale(1.0 / self.current_view_scale, 1.0))
    
    def remove_overlay(self):
        if self.overlay:
            self.overlay.setParentItem(None)
            self.overlay = None

    def mousePressEvent(self, event):
        if self.resizing_edge:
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
            if self.on_change:
                self.on_change()
        else:
            super().mouseMoveEvent(event)
            self.subtitle.start_time = self.pos().x() / self.x_scale_factor
            duration = self.rect().width() / self.x_scale_factor
            self.subtitle.end_time = self.subtitle.start_time + duration
            if self.on_change:
                self.on_change()

    def mouseReleaseEvent(self, event):
        self.resizing_edge = None
        self.setCursor(Qt.CursorShape.ArrowCursor)
        super().mouseReleaseEvent(event)

    def itemChange(self, change, value):
        # Lock vertical position; only allow horizontal movement
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionChange:
            new_pos = value
            return QPointF(new_pos.x(), self.base_y)
        return super().itemChange(change, value)
