from PyQt6.QtWidgets import QGraphicsView, QGraphicsScene, QFrame
from PyQt6.QtCore import Qt, QRectF, pyqtSignal, QPointF
from PyQt6.QtGui import QPen, QColor, QBrush, QPainter, QPainterPath
from ui.widgets.subtitle_item import SubtitleItem, SplitOverlay
from ui.widgets.time_scrollbar import TimeScrollBar
import time

class TimelineScene(QGraphicsScene):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setBackgroundBrush(QBrush(QColor("#1e1e1e"))) # Deeper gray

class TimelineView(QGraphicsView):
    """
    Enhanced TimelineView with Zoom and Precise Positioning.
    """
    time_seek_request = pyqtSignal(float) # Emits target time in seconds
    playhead_moved = pyqtSignal(float) # Emits while scrubbing for preview updates
    data_changed = pyqtSignal() # Emits when subtitle data is modified (for Undo)
    subtitle_split_request = pyqtSignal(object, int) # Item, CharIndex (Time is determined by playhead)
    edit_request = pyqtSignal() # Request focus on edit field
    subtitle_clicked = pyqtSignal(object) # Emits SubtitleItem on click

    def __init__(self, parent=None):
        super().__init__(parent)
        self.scene = TimelineScene(self)
        self.setScene(self.scene)
        self.setFrameShape(QFrame.Shape.NoFrame) # Remove border
        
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
        self.subtitle_items = {}
        self._scaled_region = None
        self.waveform_data = None
        self.duration_seconds = 0
        self.zoom_level = 1.0  # 1.0 = Default, higher is zoomed in
        self.is_scrubbing = False 
        self.is_split_mode = False
        self.locked_split_item = None
        self.current_time = 0.0
        self.overlap_markers = []  # list of x positions (scene coords) to render in foreground
        self.playhead_x = 0.0
        self.last_playhead_x = 0.0
        self._has_data_change = False  # track if an interaction mutated subtitle geometry
        self.last_seek_time = 0 # Throttle seeking
        
        # Group to hold waveform lines for easier scaling
        self.waveform_group_item = None

    def set_waveform_data(self, sample_rate, data, duration):
        """
        Draw the waveform as multiple segmented Paths for performance.
        Chunking prevents the rasterizer from choking on a single 1M+ point path.
        """
        self.subtitle_items.clear()
        self._scaled_region = None
        self.locked_split_item = None
        self.is_split_mode = self.is_scrubbing = False
        self.scene.clear()
        self.current_time = 0.0
        self.time_scrollbar.set_playhead_progress(0.0)
        self.waveform_data = data
        self.duration_seconds = duration
        self.overlap_markers.clear()
        self.playhead_x = 0.0
        self.last_playhead_x = 0.0
        
        if data is None or not len(data) or duration <= 0:
            self.waveform_data = None
            self.duration_seconds = 0
            self.zoom_level = 1.0
            self.resetTransform()
            self.scene.setSceneRect(0, -100, 1, 200)
            return

        # Draw Waveform
        # Using a darker blue fill for better contrast
        pen = QPen(QColor("#4a90e2"))
        pen.setWidth(1)
        pen.setCosmetic(True) # Ensure lines remain sharp
        
        # Shift waveform down to Y=50 (center)
        wave_center_y = 50 
        
        # Chunking Strategy
        # With spp=100, a 1-hour video has ~360k points.
        # We increase chunk size for fewer items, relying on QPainterPath efficiency.
        # Optimization: Use "Envelope" style (one polygon) instead of separate lines.
        CHUNK_SIZE = 10000
        total_points = len(data)
        
        # Pre-calculate Y coordinates using numpy (vectorized)
        # Scale factor: 32768 (int16 max) -> 40px height
        # y = center + (val / 32768) * 40
        # We use a float32 array for coordinates to avoid python float conversion overhead later? 
        # Actually QPainterPath takes floats.
        
        scale_factor = 40.0 / 32768.0
        y_min = wave_center_y + (data[:, 0] * scale_factor)
        y_max = wave_center_y + (data[:, 1] * scale_factor)
        
        current_x = 0
        
        # We iterate in chunks
        for start_idx in range(0, total_points, CHUNK_SIZE):
            end_idx = min(start_idx + CHUNK_SIZE, total_points)
            
            # Slice the pre-calculated arrays
            chunk_min = y_min[start_idx:end_idx]
            chunk_max = y_max[start_idx:end_idx]
            count = end_idx - start_idx
            
            path = QPainterPath()
            
            # Create Envelope Path:
            # 1. Move to start (top)
            # 2. Line along top edge
            # 3. Line to bottom edge (last point)
            # 4. Line back along bottom edge
            # 5. Close
            
            # X coordinates: current_x to current_x + count
            # We construct this efficiently
            
            start_x = current_x
            
            # Top edge: L -> R
            path.moveTo(start_x, chunk_max[0])
            for i in range(1, count):
                path.lineTo(start_x + i, chunk_max[i])
                
            # Bottom edge: R -> L (reverse)
            # We iterate backwards
            for i in range(count - 1, -1, -1):
                path.lineTo(start_x + i, chunk_min[i])
                
            path.closeSubpath()
            
            self.scene.addPath(path, pen, QBrush(QColor("#4a90e2"))) # Filled
            
            current_x += count
            
        self.scene.setSceneRect(0, -100, current_x, 200) # Scene height 200 (-100 to 100)
        self.zoom_level = 1.0
        self.resetTransform()

    def update_playhead(self, seconds):
        if self.duration_seconds <= 0 or self.waveform_data is None:
            return
            
        total_points = len(self.waveform_data)
        if self.duration_seconds > 0:
            x = (seconds / self.duration_seconds) * total_points
            old_x = self.playhead_x
            self.playhead_x = x
            self._invalidate_playhead(old_x, x)
            self.current_time = seconds
            
            # Update ScrollBar
            progress = seconds / self.duration_seconds
            self.time_scrollbar.set_playhead_progress(progress)
            
            # Auto-scroll to keep playhead in view (when not user scrubbing)
            if not self.is_scrubbing:
                self._auto_scroll_playhead()

    def set_subtitles(self, subtitles):
        """
        Create SubtitleItem objects for each subtitle.
        """
        if self.duration_seconds <= 0 or self.waveform_data is None:
            return
            
        self.clear_subtitles()
        self.clear_overlap_markers()
        
        x_scale = len(self.waveform_data) / self.duration_seconds
        for sub in subtitles:
            item = SubtitleItem(sub, x_scale, on_change=self.mark_changed)
            self.scene.addItem(item)
            self.subtitle_items[sub] = item
            
        self.update_items_scale() # Apply initial anti-scale
        self.recompute_overlaps()
        self.viewport().update()

    def clear_subtitles(self):
        """Removes only SubtitleItem objects from the scene."""
        for item in self.subtitle_items.values():
            self.scene.removeItem(item)
        self.subtitle_items.clear()
        self._scaled_region = None
        self.locked_split_item = None

    def clear_overlap_markers(self):
        self.overlap_markers.clear()
    
    def _mark_overlaps(self, subtitles, x_scale):
        """Detect overlaps and cache x positions for red '!' markers on the ruler area."""
        if not subtitles:
            return
        subs_sorted = sorted(subtitles, key=lambda s: s.start_time)
        for prev, curr in zip(subs_sorted, subs_sorted[1:]):
            if curr.start_time < prev.end_time:
                overlap_x = curr.start_time * x_scale
                self.overlap_markers.append(overlap_x)

    def recompute_overlaps(self):
        if self.duration_seconds <= 0 or self.waveform_data is None:
            return
        items = self._iter_subtitle_items()
        subtitles = [i.subtitle for i in items]
        self.clear_overlap_markers()
        x_scale = len(self.waveform_data) / self.duration_seconds
        self._mark_overlaps(subtitles, x_scale)
        self.viewport().update()

    def _invalidate_playhead(self, old_x, new_x):
        """Request repaint. Full viewport update prevents ghosting artifacts."""
        self.viewport().update()

    def _auto_scroll_playhead(self):
        """Center/scroll timeline so playhead stays visible in viewport."""
        view_rect = self.mapToScene(self.viewport().rect()).boundingRect()
        margin = view_rect.width() * 0.3  # allow some lead/lag before recentring
        if self.playhead_x < (view_rect.left() + margin) or self.playhead_x > (view_rect.right() - margin):
            current_center = self.mapToScene(self.viewport().rect().center())
            target = QPointF(self.playhead_x, current_center.y())
            self.centerOn(target)
    
    def update_items_scale(self):
        # Only visible blocks need inverse text scaling. A later pan will pick up
        # newly visible items in drawBackground before the scene paints them.
        scale = self.transform().m11()
        rect = self.mapToScene(self.viewport().rect()).boundingRect()
        if self._scaled_region == (scale, rect):
            return
        self._scaled_region = (scale, rect)
        for item in self.scene.items(rect, Qt.ItemSelectionMode.IntersectsItemBoundingRect):
            if isinstance(item, SubtitleItem) and item.current_view_scale != scale:
                item.update_text_scale(scale)

    def drawBackground(self, painter, rect):
        super().drawBackground(painter, rect)
        if self.subtitle_items:
            self.update_items_scale()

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

    def set_zoom_level(self, zoom_level):
        if zoom_level <= 0:
            return
        self.resetTransform()
        self.zoom_level = 1.0
        self._apply_zoom(zoom_level)

    def _iter_subtitle_items(self):
        return list(self.subtitle_items.values())

    def mark_changed(self):
        self._has_data_change = True

    def _current_playhead_time(self):
        if self.duration_seconds <= 0 or self.waveform_data is None:
            return None
        return self.current_time

    def select_blocks_after_playhead(self):
        playhead_time = self._current_playhead_time()
        if playhead_time is None:
            return
        self.scene.clearSelection()
        for item in self._iter_subtitle_items():
            sub = item.subtitle
            is_current = sub.start_time <= playhead_time <= sub.end_time
            if is_current:
                continue
            if sub.start_time > playhead_time:
                item.setSelected(True)

    def select_blocks_before_playhead(self):
        playhead_time = self._current_playhead_time()
        if playhead_time is None:
            return
        self.scene.clearSelection()
        for item in self._iter_subtitle_items():
            sub = item.subtitle
            is_current = sub.start_time <= playhead_time <= sub.end_time
            if is_current:
                continue
            if sub.end_time < playhead_time:
                item.setSelected(True)

    def select_all_blocks(self):
        self.scene.clearSelection()
        for item in self._iter_subtitle_items():
            item.setSelected(True)

    def toggle_split_mode(self):
        self.is_split_mode = not self.is_split_mode
        
        if self.is_split_mode:
            # Entering Split Mode: Lock to Playhead
            self.setCursor(Qt.CursorShape.CrossCursor)
            
            # Find item under playhead
            playhead_x = self.playhead_x
            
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
        self._has_data_change = False  # reset change tracker for this interaction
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
                    self.recompute_overlaps()
                else:
                    clicked_block.subtitle.end_time = target_time
                    clicked_block.refresh()
                    if clicked_index < len(all_subs) - 1:
                        next_block = all_subs[clicked_index + 1]
                        next_block.subtitle.start_time = target_time
                        next_block.refresh()
                    self.update_items_scale() # Update text elision
                    self.data_changed.emit()
                    self.recompute_overlaps()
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
                    self.recompute_overlaps()
            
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
                self.subtitle_clicked.emit(interactive_item)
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
            self._handle_scrub(event.pos(), final=True)
            self.is_scrubbing = False
        else:
            if self._has_data_change:
                self.data_changed.emit()
                self.recompute_overlaps()
                self._has_data_change = False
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
        # Draw Bottom Border (Removed per user request)
        # border_pen = QPen(QColor(80, 80, 80), 1)
        # border_pen.setCosmetic(True)
        # painter.setPen(border_pen)
        # painter.drawLine(int(rect.left()), -100 + ruler_height, int(rect.right()), -100 + ruler_height)
        
        # Calculate time range visible
        scene_rect = self.mapToScene(self.viewport().rect()).boundingRect()
        start_x = scene_rect.left()
        end_x = scene_rect.right()
        
        pixels_per_sec = len(self.waveform_data) / self.duration_seconds
        view_scale_x = self.transform().m11()
        if view_scale_x <= 0: view_scale_x = 1.0
        
        visual_pps = pixels_per_sec * view_scale_x
        
        # Interval Logic based on Visual Density
        if visual_pps > 300: step = 0.1
        elif visual_pps > 150: step = 0.5
        elif visual_pps > 80: step = 1.0
        elif visual_pps > 40: step = 5.0
        elif visual_pps > 20: step = 10.0
        elif visual_pps > 5: step = 30.0
        else: step = 60.0
            
        start_time = max(0, start_x / pixels_per_sec)
        end_time = end_x / pixels_per_sec
        curr_time = (start_time // step) * step
        
        pen_major = QPen(QColor(180, 180, 180), 1)
        pen_major.setCosmetic(True)
        pen_text = QPen(QColor(220, 220, 220), 1)
        pen_text.setCosmetic(True)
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

        # Draw overlap markers ('!') in ruler area so they appear above the ruler fill
        if self.overlap_markers:
            painter.save()
            marker_font = painter.font()
            marker_font.setPointSize(12)
            marker_font.setBold(True)
            painter.setFont(marker_font)
            marker_pen = QPen(QColor("red"), 1)
            marker_pen.setCosmetic(True)
            painter.setPen(marker_pen)
            y_pos = -96  # near top of ruler to avoid time labels
            view_scale_x = self.transform().m11()
            if view_scale_x == 0:
                view_scale_x = 1.0
            for x in self.overlap_markers:
                painter.save()
                painter.translate(int(x), y_pos)
                painter.scale(1.0 / view_scale_x, 1.0)
                painter.drawText(0, 0, "!")
                painter.restore()
            painter.restore()

        # Draw playhead as a cosmetic line in foreground to minimize scene updates
        if self.duration_seconds > 0 and self.waveform_data is not None:
            painter.save()
            playhead_pen = QPen(QColor(255, 0, 0, 200), 2)
            playhead_pen.setCosmetic(True)  # keep width constant on zoom
            painter.setPen(playhead_pen)
            x = self.playhead_x
            painter.drawLine(int(x), -100, int(x), 100)
            painter.restore()

    def _handle_scrub(self, pos, final=False):
        scene_pos = self.mapToScene(pos)
        if self.waveform_data is not None and self.duration_seconds > 0:
            pixels_per_sec = len(self.waveform_data) / self.duration_seconds
            t = scene_pos.x() / pixels_per_sec
            t = max(0, min(t, self.duration_seconds))
            
            # Always update UI for responsiveness
            self.update_playhead(t)
            self.playhead_moved.emit(t)
            
            # Throttle the actual video seek (heavy operation)
            now = time.monotonic()
            if final or now - self.last_seek_time > 0.05: # Limit to ~20 seeks/sec
                self.time_seek_request.emit(t)
                self.last_seek_time = now