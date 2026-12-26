from PyQt6.QtCore import QSignalBlocker
from PyQt6.QtWidgets import QMessageBox
from ui.widgets.subtitle_item import SubtitleItem
from core.subtitle_parser import Subtitle
from utils.text_formatter import auto_format_text

class SubtitleController:
    def __init__(self, main_window):
        self.window = main_window

    def perform_auto_format(self):
        if not self.window.subtitles: return
        changed = False
        count = 0
        for sub in self.window.subtitles:
            fmt = auto_format_text(sub.text)
            if fmt != sub.text:
                sub.text = fmt; count += 1; changed = True
        
        if changed:
            self.window.timeline.set_subtitles(self.window.subtitles)
            self.window.list_view.sync_rows(self.window.subtitles)
            self.window.commit_history()
            QMessageBox.information(self.window, "Auto-Format", f"Formatted {count} subtitles.")
        else:
            QMessageBox.information(self.window, "Auto-Format", "No changes needed.")

    def perform_split(self):
        current = self.window.timeline.current_time
        target = next((s for s in self.window.subtitles if s.start_time <= current <= s.end_time), None)
        if not target or (current - target.start_time < 0.1) or (target.end_time - current < 0.1): return
        
        new_sub = Subtitle(target.index + 1, current, target.end_time, "")
        target.end_time = current
        self.window.subtitles.insert(self.window.subtitles.index(target) + 1, new_sub)
        for i, s in enumerate(self.window.subtitles): s.index = i + 1
        self.window.timeline.set_subtitles(self.window.subtitles)
        self.window.list_view.populate(self.window.subtitles)
        self.window.commit_history()

    def merge_subtitles(self):
        selected = [i for i in self.window.timeline.scene.selectedItems() if isinstance(i, SubtitleItem)]
        if len(selected) < 2: 
            QMessageBox.information(self.window, "Merge", "Select at least 2 subtitles.")
            return
        
        selected.sort(key=lambda i: i.subtitle.start_time)
        first, last = selected[0].subtitle, selected[-1].subtitle
        texts = [i.subtitle.text for i in selected]
        sep = " " if self.window.merge_with_space else ""
        first.text = sep.join(texts)
        first.end_time = last.end_time
        
        to_remove = {i.subtitle for i in selected[1:]}
        self.window.subtitles = [s for s in self.window.subtitles if s not in to_remove]
            
        for i, s in enumerate(self.window.subtitles): s.index = i + 1
        self.window.timeline.set_subtitles(self.window.subtitles)
        self.window.list_view.populate(self.window.subtitles)
        self.window.commit_history()

    def delete_selected(self):
        selected = self.window.timeline.scene.selectedItems()
        if not selected: return
        changed = False
        for item in selected:
            if isinstance(item, SubtitleItem) and item.subtitle in self.window.subtitles:
                self.window.subtitles.remove(item.subtitle); changed = True
        if changed:
            for i, s in enumerate(self.window.subtitles): s.index = i + 1
            self.window.timeline.set_subtitles(self.window.subtitles)
            self.window.list_view.populate(self.window.subtitles)
            self.window.commit_history()

    def add_blank_subtitle(self):
        if self.window.timeline.duration_seconds <= 0: return
        start = max(0.0, self.window.timeline.current_time)
        end = min(self.window.timeline.duration_seconds, start + 2.0)
        self.window.subtitles.append(Subtitle(len(self.window.subtitles)+1, start, end, ""))
        self.window.subtitles.sort(key=lambda s: s.start_time)
        for i, s in enumerate(self.window.subtitles): s.index = i + 1
        self.window.timeline.set_subtitles(self.window.subtitles)
        self.window.list_view.populate(self.window.subtitles)
        self.window.commit_history()

    def on_list_split(self, row, cursor_pos):
        if not (0 <= row < len(self.window.subtitles)): return
        target_sub = self.window.subtitles[row]
        full_text = target_sub.text
        if len(full_text) == 0 or cursor_pos <= 0 or cursor_pos >= len(full_text): return
        
        duration = target_sub.end_time - target_sub.start_time
        split_time = target_sub.start_time + (duration * (cursor_pos / len(full_text)))
        
        new_sub = Subtitle(target_sub.index + 1, split_time, target_sub.end_time, full_text[cursor_pos:])
        target_sub.text = full_text[:cursor_pos]
        target_sub.end_time = split_time
        
        self.window.subtitles.insert(row + 1, new_sub)
        for i, s in enumerate(self.window.subtitles): s.index = i + 1
        self.window.timeline.set_subtitles(self.window.subtitles)
        self.window.list_view.populate(self.window.subtitles)
        self.window.list_view.selectRow(row + 1)
        self.window.list_view.setFocus()
        self.window.commit_history()

    def on_list_merge(self, row):
        self.on_list_merge_next(row - 1)

    def on_list_merge_next(self, row):
        w = self.window
        if not 0 <= row < len(w.subtitles) - 1:
            return
        first, second = w.subtitles[row:row + 2]
        first.text += (' ' if w.merge_with_space else '') + second.text
        first.end_time = max(first.end_time, second.end_time)
        w.subtitles.pop(row + 1)
        for i, sub in enumerate(w.subtitles, 1):
            sub.index = i
        w.timeline.set_subtitles(w.subtitles)
        w.list_view.populate(w.subtitles)
        w.list_view.selectRow(row)
        w.list_view.setFocus()
        w.commit_history()

    def on_list_time_edited(self, index, type_str, new_seconds):
        w = self.window
        if not 0 <= index < len(w.subtitles):
            return
        sub = w.subtitles[index]
        if type_str == 'start' and 0 <= new_seconds < sub.end_time:
            sub.start_time = new_seconds
        elif type_str == 'end' and new_seconds > sub.start_time:
            sub.end_time = new_seconds
        else:
            w.list_view.sync_row(index, sub)
            w._show_toast('Use HH:MM:SS,mmm with start before end')
            return
        w.subtitles.sort(key=lambda s: s.start_time)
        new_index = w.subtitles.index(sub)
        for i in range(min(index, new_index), max(index, new_index) + 1):
            w.subtitles[i].index = i + 1
            w.list_view.sync_row(i, w.subtitles[i])
        if new_index != index:
            w.list_view.select_row_by_index(new_index)
        item = w.timeline.subtitle_items.get(sub)
        if item is not None:
            item.refresh()
            w.timeline.recompute_overlaps()
        w.commit_history()

    def refresh_text(self, index):
        w = self.window
        sub = w.subtitles[index]
        w.list_view.sync_row(index, sub)
        item = w.timeline.subtitle_items.get(sub)
        if item is not None:
            item.refresh()
        if w.selected_sub_item and w.selected_sub_item.subtitle is sub:
            with QSignalBlocker(w.edit_field):
                w.edit_field.setText(sub.text)

    def on_list_text_edited(self, index, new_text):
        if 0 <= index < len(self.window.subtitles):
            sub = self.window.subtitles[index]
            if sub.text != new_text:
                sub.text = new_text
                self.refresh_text(index)
                self.window.commit_history()

    def on_text_edited(self, text):
        w = self.window
        if not w.selected_sub_item:
            return
        sub = w.selected_sub_item.subtitle
        if sub.text == text:
            return
        sub.text = text
        w.selected_sub_item.refresh()
        w.list_view.sync_row(w.subtitles.index(sub), sub)
        w.is_dirty = True
        w.update_window_title()
        w.update_preview_subtitle(w.player.get_current_time())
