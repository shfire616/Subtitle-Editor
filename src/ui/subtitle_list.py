import time
from PyQt6.QtWidgets import (QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
                             QStyledItemDelegate, QLineEdit, QApplication)
from PyQt6.QtGui import QCursor, QColor, QBrush
from PyQt6.QtCore import Qt, QEvent, QSignalBlocker, pyqtSignal
from core.subtitle_parser import SubtitleParser

class SmartLineEdit(QLineEdit):
    """
    QLineEdit that handles 'Triple Click' behavior when opened via Double Click.
    Also handles special keys for Splitting (Enter) and Merging (Backspace/Delete).
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.entry_time = time.time()
        
    def mousePressEvent(self, event):
        # Check if this click is part of a rapid sequence starting before we existed
        delta = time.time() - self.entry_time
        dbl_click_interval = QApplication.doubleClickInterval() / 1000.0
        
        # If click happens immediately after open (within double click window),
        # treat it as the "3rd click" -> Select All.
        if delta < dbl_click_interval:
            self.selectAll()
        else:
            super().mousePressEvent(event)


class SubtitleDelegate(QStyledItemDelegate):
    def createEditor(self, parent, option, index):
        editor = SmartLineEdit(parent)
        editor.row = index.row()
        return editor

    def eventFilter(self, editor, event):
        if isinstance(editor, SmartLineEdit) and event.type() == QEvent.Type.KeyPress:
            if event.key() not in (Qt.Key.Key_Enter, Qt.Key.Key_Return,
                                   Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
                return super().eventFilter(editor, event)
            # Qt cursor positions are UTF-16 offsets, Python slices use code points.
            position = editor.cursorPosition()
            text = editor.text()
            index = len(text.encode('utf-16-le')[:position * 2].decode('utf-16-le', 'ignore'))
            table = self.parent()
            key = event.key()
            if key in (Qt.Key.Key_Enter, Qt.Key.Key_Return):
                signal, args = table.split_requested, (editor.row, index)
            elif key == Qt.Key.Key_Backspace and index == 0 and not editor.hasSelectedText():
                signal, args = table.merge_requested, (editor.row,)
            elif key == Qt.Key.Key_Delete and index == len(text) and not editor.hasSelectedText():
                signal, args = table.merge_next_requested, (editor.row,)
            else:
                return super().eventFilter(editor, event)
            # Commit the editor before split/merge destroys its table row.
            self.commitData.emit(editor)
            self.closeEditor.emit(editor)
            signal.emit(*args)
            return True
        return super().eventFilter(editor, event)

    def setEditorData(self, editor, index):
        text = index.data(Qt.ItemDataRole.UserRole)
        if text is None:
            text = index.data(Qt.ItemDataRole.DisplayRole)
        editor.setText(text)
        
        # Smart selection logic
        # 1. Get Mouse Position
        pos = editor.mapFromGlobal(QCursor.pos())
        
        # 2. Find character index under mouse
        cursor_idx = editor.cursorPositionAt(pos)
        
        if cursor_idx != -1:
            cursor_idx = min(cursor_idx, len(text))
            # 3. Find word boundaries
            # Simple approach: scan left and right for whitespace
            start = cursor_idx
            end = cursor_idx
            
            # Scan left
            while start > 0 and not text[start-1].isspace():
                start -= 1
            
            # Scan right
            while end < len(text) and not text[end].isspace():
                end += 1
            
            # Check if selection is primarily ASCII (English-ish)
            word = text[start:end]
            if word and any(c.isascii() and c.isalnum() for c in word):
                 editor.setSelection(start, end - start)
            else:
                 # Fallback: Default behavior (Select All) or just cursor
                 # User complained about "Select All", so maybe just set cursor?
                 # "但就變左全句... select左" -> They dislike auto select all.
                 # So let's just place cursor if not English word.
                 editor.setCursorPosition(cursor_idx)
        else:
            editor.selectAll()

    def updateEditorGeometry(self, editor, option, index):
        editor.setGeometry(option.rect)

class SubtitleListWidget(QTableWidget):
    """
    A sidebar table view displaying subtitle details.
    Columns: #, Start, End, Text, Len
    """
    jump_to_time = pyqtSignal(float)      # Request seek
    selection_changed_from_list = pyqtSignal(int) # Emits subtitle index (0-based)
    text_edited = pyqtSignal(int, str)    # Emits (index, new_text)
    time_edited = pyqtSignal(int, str, float) # Emits (index, "start"|"end", new_seconds)
    
    # New Signals
    split_requested = pyqtSignal(int, int) # (row, cursor_pos)
    merge_requested = pyqtSignal(int)      # (row)
    merge_next_requested = pyqtSignal(int) # (row)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setColumnCount(5)
        self.setHorizontalHeaderLabels(["#", "Start", "End", "Text", "Len"])
        
        # UI Styling
        self.verticalHeader().setVisible(False) # Hide row numbers
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setAlternatingRowColors(True)
        self.setShowGrid(False)
        
        # Column Resizing
        header = self.horizontalHeader()
        
        # Allow user to resize columns (Interactive)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        
        # Set default widths
        self.setColumnWidth(0, 40)  # ID
        self.setColumnWidth(1, 80)  # Start
        self.setColumnWidth(2, 80)  # End
        self.setColumnWidth(3, 300) # Text
        self.setColumnWidth(4, 50)  # Len
        
        # Hide Index column as requested
        self.hideColumn(0)
        
        # Set Custom Delegate for Text Column
        self.setItemDelegateForColumn(3, SubtitleDelegate(self))
        
        self.itemSelectionChanged.connect(self.on_selection_changed)
        self.itemChanged.connect(self.on_item_changed)
        
        # Interaction behavior
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.itemClicked.connect(self.on_item_clicked)
        self.itemDoubleClicked.connect(self.on_item_double_clicked)
        
        self._is_updating = False
        self.max_chars_latin = 40 # Default for English
        self.max_chars_cjk = 20   # Default for Chinese

    def on_item_clicked(self, item):
        """Jump playhead on any click; edit only if text column."""
        row = item.row()
        # Jump playhead
        time_item = self.item(row, 1)
        if time_item:
            seconds = SubtitleParser.time_to_seconds(time_item.text())
            if seconds is not None:
                self.jump_to_time.emit(seconds)
        
        # Enter edit mode only if clicking Text column (3)
        if item.column() == 3:
            self.editItem(item)

    def on_item_double_clicked(self, item):
        """Allow editing times on double click."""
        if item.column() in [1, 2]:
            self.editItem(item)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Return or event.key() == Qt.Key.Key_Enter:
            rows = self.selectionModel().selectedRows()
            if rows:
                row = rows[0].row()
                item = self.item(row, 3)
                if item:
                    self.editItem(item)
            return

        if event.key() == Qt.Key.Key_Space:
            event.ignore()
            return
        super().keyPressEvent(event)

    def set_max_chars_limits(self, latin_limit, cjk_limit):
        self.max_chars_latin = latin_limit
        self.max_chars_cjk = cjk_limit
        # Refresh all rows
        self._is_updating = True # Avoid signals
        for row in range(self.rowCount()):
            item_text = self.item(row, 3)
            item_len = self.item(row, 4)
            if item_text and item_len:
                text = item_text.data(Qt.ItemDataRole.UserRole) or item_text.text()
                self._apply_len_color(item_len, text)
        self._is_updating = False

    def update_len_display(self, row, text):
        """Updates the length column text and color for a specific row."""
        item_len = self.item(row, 4)
        if item_len:
            item_len.setText(str(len(text)))
            self._apply_len_color(item_len, text)

    def _apply_len_color(self, item, text):
        if not text:
            item.setData(Qt.ItemDataRole.ForegroundRole, None)
            return

        # 1. Detect Language Ratio
        # Latin: ASCII characters (0-127), primarily letters, digits, punctuation, spaces
        latin_count = sum(1 for c in text if ord(c) < 128)
        total_len = len(text)
        latin_ratio = latin_count / total_len if total_len > 0 else 0
        
        # 2. Choose Limit (English dominant if > 70%)
        limit = self.max_chars_latin if latin_ratio > 0.7 else self.max_chars_cjk
        
        # 3. Apply Color
        if total_len > limit:
            item.setForeground(QBrush(QColor("red")))
        else:
            # Clear color (restore default)
            item.setData(Qt.ItemDataRole.ForegroundRole, None)

    def sync_row(self, row, sub):
        # Do not emit new itemChanged signals when reflecting model edits back to Qt.
        with QSignalBlocker(self):
            self.item(row, 0).setText(str(sub.index))
            self.item(row, 1).setText(SubtitleParser.seconds_to_time(sub.start_time))
            self.item(row, 2).setText(SubtitleParser.seconds_to_time(sub.end_time))
            item = self.item(row, 3)
            item.setText(sub.text.replace('\n', ' '))
            item.setData(Qt.ItemDataRole.UserRole, sub.text)
            self.update_len_display(row, sub.text)

    def sync_rows(self, subtitles):
        if self.rowCount() != len(subtitles):
            self.populate(subtitles)
            return
        for row, sub in enumerate(subtitles):
            self.sync_row(row, sub)

    def populate(self, subtitles):
        """Refreshes the table with the given list of Subtitle objects."""
        self._is_updating = True
        self.setRowCount(0)
        self.setRowCount(len(subtitles))
        
        for row, sub in enumerate(subtitles):
            # ID
            item_id = QTableWidgetItem(str(sub.index))
            item_id.setFlags(item_id.flags() ^ Qt.ItemFlag.ItemIsEditable) # Read-only
            item_id.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.setItem(row, 0, item_id)
            
            # Start
            item_start = QTableWidgetItem(SubtitleParser.seconds_to_time(sub.start_time))
            self.setItem(row, 1, item_start)
            
            # End
            item_end = QTableWidgetItem(SubtitleParser.seconds_to_time(sub.end_time))
            self.setItem(row, 2, item_end)
            
            # Text
            # Replace newlines with space for single line display
            display_text = sub.text.replace('\n', ' ')
            item_text = QTableWidgetItem(display_text)
            item_text.setData(Qt.ItemDataRole.UserRole, sub.text) # Store raw text
            self.setItem(row, 3, item_text)
            
            # Len
            text_len = len(sub.text)
            item_len = QTableWidgetItem(str(text_len))
            item_len.setFlags(item_len.flags() ^ Qt.ItemFlag.ItemIsEditable)
            item_len.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self._apply_len_color(item_len, sub.text)
            self.setItem(row, 4, item_len)
            
        self._is_updating = False

    def on_selection_changed(self):
        if self._is_updating: return
        
        rows = self.selectionModel().selectedRows()
        if rows:
            row_idx = rows[0].row()
            # Get Start Time to jump
            time_str = self.item(row_idx, 1).text()
            seconds = SubtitleParser.time_to_seconds(time_str)
            
            if seconds is not None:
                self.jump_to_time.emit(seconds)
                self.selection_changed_from_list.emit(row_idx)

    def on_item_changed(self, item):
        if self._is_updating: return
        
        row = item.row()
        col = item.column()
        new_text = item.text()

        if col == 3: # Text
            self.text_edited.emit(row, new_text)
        elif col in (1, 2):
            seconds = SubtitleParser.time_to_seconds(new_text)
            kind = 'start' if col == 1 else 'end'
            self.time_edited.emit(row, kind, seconds if seconds is not None else -1.0)

    def select_row_by_index(self, index):
        """Programmatically select a row without triggering signals loop."""
        if 0 <= index < self.rowCount():
            self._is_updating = True # Prevent seek loop
            self.selectRow(index)
            # Ensure visible
            self.scrollToItem(self.item(index, 0))
            self._is_updating = False

    def set_font_size(self, size):
        font = self.font()
        font.setPointSize(size)
        self.setFont(font)
        # Adjust row height to match font size
        self.verticalHeader().setDefaultSectionSize(size + 15)