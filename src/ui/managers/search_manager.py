from PyQt6.QtWidgets import QMessageBox
from ui.find_replace_dialog import FindReplaceDialog
import re

class SearchManager:
    def __init__(self, main_window):
        self.window = main_window
        self.find_dialog = None
        self.last_find_index = -1

    def show_find_replace(self):
        if not self.find_dialog:
            self.find_dialog = FindReplaceDialog(self.window)
            self.find_dialog.find_next.connect(self.find_next_subtitle)
            self.find_dialog.replace_current.connect(self.replace_current_subtitle)
            self.find_dialog.replace_all.connect(self.replace_all_subtitles)
        self.find_dialog.show()
        self.find_dialog.activateWindow()

    def find_next_subtitle(self, text, case_sensitive):
        start = self.last_find_index + 1
        count = len(self.window.subtitles)
        for i in range(count):
            idx = (start + i) % count
            sub = self.window.subtitles[idx]
            content = sub.text if case_sensitive else sub.text.lower()
            term = text if case_sensitive else text.lower()
            if term in content:
                self.last_find_index = idx
                self.window.list_view.select_row_by_index(idx)
                self.window.player.seek(sub.start_time)
                return
        QMessageBox.information(self.window, "Find", f"'{text}' not found.")

    def replace_current_subtitle(self, find, replace, case):
        if not self.window.selected_sub_item: 
            self.find_next_subtitle(find, case)
            return
        sub = self.window.selected_sub_item.subtitle
        content = sub.text
        check_content = content if case else content.lower()
        check_find = find if case else find.lower()
        
        if check_find in check_content:
            if not case:
                new_text = re.sub(re.escape(find), replace, content, flags=re.IGNORECASE)
            else:
                new_text = content.replace(find, replace)
            
            if new_text != content:
                sub.text = new_text
                self.window.subtitle_controller.refresh_text(self.window.subtitles.index(sub))
                self.window.commit_history()
                self.find_next_subtitle(find, case)
        else:
            self.find_next_subtitle(find, case)

    def replace_all_subtitles(self, find, replace, case):
        count = 0
        pat = re.compile(re.escape(find), re.IGNORECASE) if not case else None
        changed = False
        for sub in self.window.subtitles:
            if not case: 
                new_text, n = pat.subn(replace, sub.text)
            else: 
                new_text = sub.text.replace(find, replace)
                n = sub.text.count(find)
            
            if sub.text != new_text:
                sub.text = new_text
                count += n
                changed = True
        
        if changed:
            self.window.timeline.set_subtitles(self.window.subtitles)
            self.window.list_view.sync_rows(self.window.subtitles)
            self.window.commit_history()
            QMessageBox.information(self.window, "Replace All", f"Replaced {count} occurrences.")
        else:
            QMessageBox.information(self.window, "Replace All", "No matches found.")