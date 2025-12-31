from PyQt6.QtWidgets import QGraphicsView, QGraphicsScene, QGraphicsLineItem, QFrame
from PyQt6.QtCore import Qt, QRectF, pyqtSignal, QPointF
from PyQt6.QtGui import QPen, QColor, QBrush, QPainter, QTransform, QPainterPath
from ui.widgets.subtitle_item import SubtitleItem, SplitOverlay
from ui.widgets.time_scrollbar import TimeScrollBar

class TimelineScene(QGraphicsScene):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setBackgroundBrush(QBrush(QColor("#1e1e1e"))) # Deeper gray

class TimelineView(QGraphicsView):
    """
    Enhanced TimelineView with Zoom and Precise Positioning.
    """
    time_seek_request = pyqtSignal(float) # Emits target time in seconds
    data_changed = pyqtSignal() # Emits when subtitle data is modified (for Undo)
    subtitle_split_request = pyqtSignal(object, int) # Item, CharIndex (Time is determined by playhead)
    edit_request = pyqtSignal() # Request focus on edit field

    def __init__(self, parent=None):
        super().__init__(parent)
        self.scene = TimelineScene(self)
        self.setScene(self.scene)
        
        # UI Settings
        self.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        
        # Custom ScrollBar
        self.time_scrollbar = TimeScrollBar()
        self.setHorizontalScrollBar(self.time_scrollbar)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        
        # We use a custom transform for zooming X only
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        
        # State
        self.waveform_data = None
        self.duration_seconds = 0
        self.zoom_level = 1.0  # 1.0 = Default, higher is zoomed in
        self.is_scrubbing = False 
        self.is_split_mode = False
        self.locked_split_item = None
        
        # Playhead (Red line)
        pen = QPen(QColor(255, 0, 0, 200), 2)
        pen.setCosmetic(True)
        self.playhead = self.scene.addLine(0, -1000, 0, 1000, pen)
        self.playhead.setZValue(1000)
        
        # Group to hold waveform lines for easier scaling
        self.waveform_group_item = None

    def set_waveform_data(self, sample_rate, data, duration):
        """
        Draw the waveform as a single Path for performance.
        """
        self.scene.clear()
        self.waveform_data = data
        self.duration_seconds = duration
        
        # Re-add playhead
        pen = QPen(QColor("red"), 2)
        pen.setCosmetic(True)
        self.playhead = self.scene.addLine(0, -100, 0, 100, pen)
        self.playhead.setZValue(1000)
        
        # Draw Waveform
        pen = QPen(QColor("#4a90e2"))
        pen.setWidth(1)
        pen.setCosmetic(True) # Ensure lines remain sharp
        
        path = QPainterPath()
        
        # Shift waveform down to Y=50 (center)
        wave_center_y = 50 
        
        x = 0
        for min_val, max_val in data:
            y_top = wave_center_y + (max_val / 32768) * 40
            y_bottom = wave_center_y + (min_val / 32768) * 40
            path.moveTo(x, y_bottom)
            path.lineTo(x, y_top)
            x += 1
            
        self.scene.addPath(path, pen)
            
        self.scene.setSceneRect(0, -100, x, 200) # Scene height 200 (-100 to 100)
        self.zoom_level = 1.0
        self.resetTransform()

    def update_playhead(self, seconds):
        if self.duration_seconds <= 0 or self.waveform_data is None:
            return
            
        total_points = len(self.waveform_data)
        if self.duration_seconds > 0:
            x = (seconds / self.duration_seconds) * total_points
            self.playhead.setLine(x, -100, x, 100)
            
            # Update ScrollBar
            progress = seconds / self.duration_seconds
            self.time_scrollbar.set_playhead_progress(progress)

    def set_subtitles(self, subtitles):
        """
        Create SubtitleItem objects for each subtitle.
        """
        if self.duration_seconds <= 0 or self.waveform_data is None:
            return
            
        self.clear_subtitles()
        
        x_scale = len(self.waveform_data) / self.duration_seconds
        for sub in subtitles:
            item = SubtitleItem(sub, x_scale)
            self.scene.addItem(item)
            
        self.update_items_scale() # Apply initial anti-scale

    def clear_subtitles(self):
        """Removes only SubtitleItem objects from the scene."""
        for item in self.scene.items():
            if isinstance(item, SubtitleItem):
                self.scene.removeItem(item)
    
    def update_items_scale(self):
        view_scale_x = self.transform().m11()
        for item in self.scene.items():
            if isinstance(item, SubtitleItem):
                item.update_text_scale(view_scale_x)

    def _apply_zoom(self, factor):
        if factor <= 0:
            return
        self.scale(factor, 1.0)
        self.zoom_level *= factor
        
        # Force redraw of ruler
        self.viewport().update()
        
        # Update text scale for items
        self.update_items_scale()

    def zoom_in(self):
        self._apply_zoom(1.25)

    def zoom_out(self):
        self._apply_zoom(1 / 1.25)

    def toggle_split_mode(self):
        self.is_split_mode = not self.is_split_mode
        
        if self.is_split_mode:
            # Entering Split Mode: Lock to Playhead
            self.setCursor(Qt.CursorShape.CrossCursor)
            
            # Find item under playhead
            playhead_x = self.playhead.line().x1()
            
            # Find item at playhead position
            found_item = None
            # Search area: vertical slice at playhead X
            items_at_playhead = self.scene.items(QRectF(playhead_x - 1, -100, 2, 200))
            
            for item in items_at_playhead:
                if isinstance(item, SubtitleItem):
                    found_item = item
                    break
            
            if found_item:
                self.locked_split_item = found_item
                self.locked_split_item.set_split_mode(True)
                self.locked_split_item.show_overlay()
            else:
                self.locked_split_item = None
                
        else:
            # Exiting Split Mode
            self.setCursor(Qt.CursorShape.ArrowCursor)
            
            if self.locked_split_item:
                self.locked_split_item.set_split_mode(False)
                self.locked_split_item = None
            
            # Ensure all items are reset
            for item in self.scene.items():
                if isinstance(item, SubtitleItem):
                    item.set_split_mode(False)

    def wheelEvent(self, event):
        """
        Zoom X-axis on Ctrl + Wheel
        """
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            factor = 1.25 if event.angleDelta().y() > 0 else (1 / 1.25)
            self._apply_zoom(factor)
        else:
            super().wheelEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            item = self.itemAt(event.pos())
            # Check for overlay or subtitle item
            if isinstance(item, SplitOverlay) or (item and isinstance(item.parentItem(), SplitOverlay)):
                 # Assuming double click on split overlay also means edit?
                 # Or just SubtitleItem.
                 # Let's support both.
                 self.edit_request.emit()
                 return
            if isinstance(item, SubtitleItem) or (item and isinstance(item.parentItem(), SubtitleItem)):
                self.edit_request.emit()
                return
        super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event):
        # Shift + Left Click -> Rubber Band Selection
        if event.button() == Qt.MouseButton.LeftButton and (event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
            super().mousePressEvent(event)
            return

        # Split Logic (Check for SplitOverlay first)
        if self.is_split_mode and event.button() == Qt.MouseButton.LeftButton:
            item = self.itemAt(event.pos())
            target_item = None
            split_idx = -1
            
            # Handle click on text inside Overlay
            if item is not None and isinstance(item.parentItem(), SplitOverlay):
                item = item.parentItem()
            
            # Handle click on Overlay
            if isinstance(item, SplitOverlay):
                split_idx = item.split_index
                if isinstance(item.parentItem(), SubtitleItem):
                    target_item = item.parentItem()
            
            if target_item and split_idx >= 0:
                self.subtitle_split_request.emit(target_item, split_idx)
                self.toggle_split_mode()
                return

        if event.button() == Qt.MouseButton.RightButton:
            if self.waveform_data is None or self.duration_seconds <= 0:
                return
                
            scene_pos = self.mapToScene(event.pos())
            target_x = scene_pos.x()
            
            pixels_per_sec = len(self.waveform_data) / self.duration_seconds
            target_time = target_x / pixels_per_sec
            
            print(f"Right-Click at: {target_time:.2f}s")
            
            all_subs = [i for i in self.scene.items() if isinstance(i, SubtitleItem)]
            if not all_subs:
                return

            all_subs.sort(key=lambda i: i.subtitle.start_time)
            
            clicked_block = None
            clicked_index = -1
            for index, item in enumerate(all_subs):
                if item.subtitle.start_time <= target_time <= item.subtitle.end_time:
                    clicked_block = item
                    clicked_index = index
                    break
            
            if clicked_block:
                duration = clicked_block.subtitle.end_time - clicked_block.subtitle.start_time
                relative_pos = target_time - clicked_block.subtitle.start_time
                if relative_pos < (duration / 2):
                    clicked_block.subtitle.start_time = target_time
                    clicked_block.refresh()
                    if clicked_index > 0:
                        prev_block = all_subs[clicked_index - 1]
                        prev_block.subtitle.end_time = target_time
                        prev_block.refresh()
                    self.update_items_scale() # Update text elision
                    self.data_changed.emit()
                else:
                    clicked_block.subtitle.end_time = target_time
                    clicked_block.refresh()
                    if clicked_index < len(all_subs) - 1:
                        next_block = all_subs[clicked_index + 1]
                        next_block.subtitle.start_time = target_time
                        next_block.refresh()
                    self.update_items_scale() # Update text elision
                    self.data_changed.emit()
            else:
                left_block = None
                right_block = None
                for item in all_subs:
                    if item.subtitle.end_time <= target_time:
                        left_block = item
                    if item.subtitle.start_time >= target_time:
                        right_block = item
                        break
                
                changes_made = False
                if left_block:
                     left_block.subtitle.end_time = target_time
                     left_block.refresh()
                     changes_made = True
                if right_block:
                    right_block.subtitle.start_time = target_time
                    right_block.refresh()
                    changes_made = True
                
                if changes_made:
                    self.update_items_scale() # Update text elision
                    self.data_changed.emit()
            
            # Force redraw to prevent artifacts
            self.scene.update()
                
        elif event.button() == Qt.MouseButton.LeftButton:
            item = self.itemAt(event.pos())
            
            # Determine if we clicked on a SubtitleItem (or its child text)
            interactive_item = None
            if isinstance(item, SubtitleItem):
                interactive_item = item
            elif item and isinstance(item.parentItem(), SubtitleItem):
                interactive_item = item.parentItem()
            
            if interactive_item:
                # Forward to item for dragging/resizing
                super().mousePressEvent(event)
            else:
                # Scrub timeline
                self.is_scrubbing = True
                self._handle_scrub(event.pos())

    def mouseMoveEvent(self, event):
        if self.is_scrubbing:
            self._handle_scrub(event.pos())
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        # Always reset drag mode on release
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        
        if self.is_scrubbing:
            self.is_scrubbing = False
        else:
            self.data_changed.emit()
        super().mouseReleaseEvent(event)

    def drawForeground(self, painter, rect):
        """
        Draw Ruler at the top
        """
        super().drawForeground(painter, rect)
        
        if self.waveform_data is None or self.duration_seconds <= 0:
            return

        # Ruler Area
        ruler_height = 35
        # Draw Background
        painter.fillRect(int(rect.left()), -100, int(rect.width()), ruler_height, QColor(45, 45, 45))
        # Draw Bottom Border
        painter.setPen(QPen(QColor(80, 80, 80), 1))
        painter.drawLine(int(rect.left()), -100 + ruler_height, int(rect.right()), -100 + ruler_height)
        
        # Calculate time range visible
        scene_rect = self.mapToScene(self.viewport().rect()).boundingRect()
        start_x = scene_rect.left()
        end_x = scene_rect.right()
        
        pixels_per_sec = len(self.waveform_data) / self.duration_seconds
        
        # Interval Logic
        if pixels_per_sec > 100: step = 0.5
        elif pixels_per_sec > 50: step = 1.0
        elif pixels_per_sec > 10: step = 5.0
        else: step = 10.0
            
        start_time = max(0, start_x / pixels_per_sec)
        end_time = end_x / pixels_per_sec
        curr_time = (start_time // step) * step
        
        pen_major = QPen(QColor(180, 180, 180), 1)
        pen_text = QPen(QColor(220, 220, 220), 1)
        font = painter.font()
        font.setPointSize(9)
        font.setBold(True)
        painter.setFont(font)
        
        view_scale_x = self.transform().m11()
        if view_scale_x == 0: view_scale_x = 1.0
        
        while curr_time <= end_time:
            x = curr_time * pixels_per_sec
            ruler_y = -100
            
            # Draw Major Tick
            painter.setPen(pen_major)
            painter.drawLine(int(x), ruler_y + 20, int(x), ruler_y + ruler_height)
            
            # Draw Text (Centered above tick)
            painter.save()
            time_str = f"{int(curr_time // 60):02d}:{int(curr_time % 60):02d}"
            if step < 1.0: # Show milliseconds if very zoomed in
                ms = int((curr_time % 1) * 1000)
                time_str += f".{ms:03d}"
                
            # Anti-scale logic
            painter.translate(int(x) + 3, ruler_y + 15)
            painter.scale(1.0 / view_scale_x, 1.0)
            painter.setPen(pen_text)
            painter.drawText(0, 0, time_str)
            painter.restore()
            
            curr_time += step

    def _handle_scrub(self, pos):
        scene_pos = self.mapToScene(pos)
        if self.waveform_data is not None and self.duration_seconds > 0:
            pixels_per_sec = len(self.waveform_data) / self.duration_seconds
            time = scene_pos.x() / pixels_per_sec
            time = max(0, min(time, self.duration_seconds))
            self.time_seek_request.emit(time)
            self.update_playhead(time)
