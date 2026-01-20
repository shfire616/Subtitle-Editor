from PyQt6.QtWidgets import (QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView, 
                             QStyledItemDelegate, QLineEdit, QApplication)
from PyQt6.QtGui import QCursor, QColor, QBrush
from PyQt6.QtCore import Qt, pyqtSignal, QEvent
from core.subtitle_parser import SubtitleParser
import time

class SmartLineEdit(QLineEdit):
    """
    QLineEdit that handles 'Triple Click' behavior when opened via Double Click.
    Also handles special keys for Splitting (Enter) and Merging (Backspace/Delete).
    """
    split_needed = pyqtSignal(int)  # Emits cursor position
    merge_needed = pyqtSignal()     # Emits request to merge with previous
    merge_next_needed = pyqtSignal() # Emits request to merge with next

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

    def keyPressEvent(self, event):
        # Split on Enter
        if event.key() == Qt.Key.Key_Return or event.key() == Qt.Key.Key_Enter:
            self.split_needed.emit(self.cursorPosition())
            return

        # Merge with previous on Backspace at start
        if event.key() == Qt.Key.Key_Backspace:
            if self.cursorPosition() == 0 and not self.hasSelectedText():
                self.merge_needed.emit()
                return

        # Merge with next on Delete at end
        if event.key() == Qt.Key.Key_Delete:
            if self.cursorPosition() == len(self.text()) and not self.hasSelectedText():
                self.merge_next_needed.emit()
                return

        super().keyPressEvent(event)

class SubtitleDelegate(QStyledItemDelegate):
    def createEditor(self, parent, option, index):
        editor = SmartLineEdit(parent)
        
        # Connect custom signals to parent view
        # We assume self.parent() is the SubtitleListWidget
        if isinstance(self.parent(), SubtitleListWidget):
            editor.split_needed.connect(
                lambda pos: self.parent().handle_split_request(index.row(), pos)
            )
            editor.merge_needed.connect(
                lambda: self.parent().handle_merge_request(index.row())
            )
            editor.merge_next_needed.connect(
                lambda: self.parent().handle_merge_next_request(index.row())
            )
            
        return editor

    def setEditorData(self, editor, index):
        text = index.model().data(index, Qt.ItemDataRole.DisplayRole)
        editor.setText(text)
        
        # Smart selection logic
        # 1. Get Mouse Position
        pos = editor.mapFromGlobal(QCursor.pos())
        
        # 2. Find character index under mouse
        cursor_idx = editor.cursorPositionAt(pos)
        
        if cursor_idx != -1:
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
            # item_start.setFlags(item_start.flags() ^ Qt.ItemFlag.ItemIsEditable) # Now Editable
            self.setItem(row, 1, item_start)
            
            # End
            item_end = QTableWidgetItem(SubtitleParser.seconds_to_time(sub.end_time))
            # item_end.setFlags(item_end.flags() ^ Qt.ItemFlag.ItemIsEditable) # Now Editable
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
        elif col == 1: # Start
            seconds = SubtitleParser.time_to_seconds(new_text)
            if seconds is not None:
                self.time_edited.emit(row, "start", seconds)
        elif col == 2: # End
            seconds = SubtitleParser.time_to_seconds(new_text)
            if seconds is not None:
                self.time_edited.emit(row, "end", seconds)

    def select_row_by_index(self, index):
        """Programmatically select a row without triggering signals loop."""
        if 0 <= index < self.rowCount():
            self._is_updating = True # Prevent seek loop
            self.selectRow(index)
            # Ensure visible
            self.scrollToItem(self.item(index, 0))
            self._is_updating = False

    def handle_split_request(self, row, cursor_pos):
        self.split_requested.emit(row, cursor_pos)

    def handle_merge_request(self, row):
        self.merge_requested.emit(row)

    def handle_merge_next_request(self, row):
        self.merge_next_requested.emit(row)

    def set_font_size(self, size):
        font = self.font()
        font.setPointSize(size)
        self.setFont(font)
        # Adjust row height to match font size
        self.verticalHeader().setDefaultSectionSize(size + 15)
