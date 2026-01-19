from PyQt6.QtWidgets import QDialog, QVBoxLayout, QGridLayout, QLabel, QLineEdit, QHBoxLayout, QPushButton

class MaxCharsDialog(QDialog):
    """Dialog to set CJK and Latin character limits."""
    def __init__(self, cjk_val, latin_val, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Character Limits")
        layout = QVBoxLayout()
        grid = QGridLayout()
        
        grid.addWidget(QLabel("CJK (Chinese/Japanese/Korean) Limit:"), 0, 0)
        self.cjk_input = QLineEdit(str(cjk_val))
        grid.addWidget(self.cjk_input, 0, 1)
        
        grid.addWidget(QLabel("Latin (English/Numbers) Limit:"), 1, 0)
        self.latin_input = QLineEdit(str(latin_val))
        grid.addWidget(self.latin_input, 1, 1)
        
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
            return int(self.cjk_input.text()), int(self.latin_input.text())
        except ValueError:
            return None, None
