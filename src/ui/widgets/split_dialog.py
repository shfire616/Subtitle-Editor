from PyQt6.QtWidgets import QDialog, QVBoxLayout, QLabel, QLineEdit, QDialogButtonBox
from PyQt6.QtCore import Qt

class SplitDialog(QDialog):
    def __init__(self, text, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Split Subtitle")
        self.resize(400, 150)
        
        self.split_index = -1
        self.text_parts = (text, "")
        
        layout = QVBoxLayout(self)
        
        lbl = QLabel("Place cursor where you want to split the text:")
        layout.addWidget(lbl)
        
        self.line_edit = QLineEdit(text)
        self.line_edit.setFocus()
        layout.addWidget(self.line_edit)
        
        # Helper label to show preview
        self.lbl_preview = QLabel("Preview: [ ... ] | [ ... ]")
        self.lbl_preview.setStyleSheet("color: gray; font-size: 11px;")
        layout.addWidget(self.lbl_preview)
        
        # Buttons
        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)
        
        # Update preview on cursor move
        self.line_edit.cursorPositionChanged.connect(self.update_preview)
        self.update_preview(0, self.line_edit.cursorPosition())

    def update_preview(self, old_pos, new_pos):
        text = self.line_edit.text()
        part1 = text[:new_pos]
        part2 = text[new_pos:]
        self.lbl_preview.setText(f"Preview: [{part1}]  |  [{part2}]")
        self.split_index = new_pos

    def get_split_text(self):
        text = self.line_edit.text()
        # If user edited the text while splitting, we accept that too
        return text[:self.split_index], text[self.split_index:]
