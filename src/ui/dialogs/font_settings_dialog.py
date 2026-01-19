from PyQt6.QtWidgets import QDialog, QVBoxLayout, QGridLayout, QLabel, QLineEdit, QHBoxLayout, QPushButton

class FontSettingsDialog(QDialog):
    """Dialog to set font sizes for UI, List, and Timeline."""
    def __init__(self, ui_val, list_val, timeline_val, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Font Size Settings")
        layout = QVBoxLayout()
        grid = QGridLayout()
        
        grid.addWidget(QLabel("UI Font Size:"), 0, 0)
        self.ui_input = QLineEdit(str(ui_val))
        grid.addWidget(self.ui_input, 0, 1)
        
        grid.addWidget(QLabel("List View Font Size:"), 1, 0)
        self.list_input = QLineEdit(str(list_val))
        grid.addWidget(self.list_input, 1, 1)
        
        grid.addWidget(QLabel("Timeline Block Font Size:"), 2, 0)
        self.timeline_input = QLineEdit(str(timeline_val))
        grid.addWidget(self.timeline_input, 2, 1)
        
        layout.addLayout(grid)
        btn_layout = QHBoxLayout()
        self.btn_save = QPushButton("Save")
        self.btn_save.clicked.connect(self.accept)
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.clicked.connect(self.reject)
        btn_layout.addStretch()
        btn_layout.addWidget(self.btn_save)
        btn_layout.addWidget(self.btn_cancel)
        layout.addLayout(btn_layout)
        self.setLayout(layout)

    def get_values(self):
        try:
            return int(self.ui_input.text()), int(self.list_input.text()), int(self.timeline_input.text())
        except ValueError:
            return None, None, None
