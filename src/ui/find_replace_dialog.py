from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, 
                             QLineEdit, QPushButton, QCheckBox, QMessageBox)
from PyQt6.QtCore import Qt, pyqtSignal

class FindReplaceDialog(QDialog):
    """
    Non-modal dialog for Find and Replace functionality.
    Stays on top of the main window.
    """
    find_next = pyqtSignal(str, bool) # text, case_sensitive
    replace_current = pyqtSignal(str, str, bool) # find_text, replace_text, case_sensitive
    replace_all = pyqtSignal(str, str, bool) # find_text, replace_text, case_sensitive

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Find and Replace")
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)
        self.resize(400, 180)
        
        layout = QVBoxLayout(self)
        
        # Find Field
        find_layout = QHBoxLayout()
        find_layout.addWidget(QLabel("Find:"))
        self.inp_find = QLineEdit()
        find_layout.addWidget(self.inp_find)
        layout.addLayout(find_layout)
        
        # Replace Field
        replace_layout = QHBoxLayout()
        replace_layout.addWidget(QLabel("Replace:"))
        self.inp_replace = QLineEdit()
        replace_layout.addWidget(self.inp_replace)
        layout.addLayout(replace_layout)
        
        # Options
        self.chk_case = QCheckBox("Case Sensitive")
        layout.addWidget(self.chk_case)
        
        # Buttons
        btn_layout = QHBoxLayout()
        
        self.btn_find = QPushButton("Find Next")
        self.btn_find.clicked.connect(self.on_find)
        
        self.btn_replace = QPushButton("Replace")
        self.btn_replace.clicked.connect(self.on_replace)
        
        self.btn_replace_all = QPushButton("Replace All")
        self.btn_replace_all.clicked.connect(self.on_replace_all)
        
        btn_layout.addWidget(self.btn_find)
        btn_layout.addWidget(self.btn_replace)
        btn_layout.addWidget(self.btn_replace_all)
        
        layout.addLayout(btn_layout)
        
        layout.addStretch()

        # Fix Tab Order
        self.setTabOrder(self.inp_find, self.inp_replace)
        self.setTabOrder(self.inp_replace, self.chk_case)
        self.setTabOrder(self.chk_case, self.btn_find)
        self.setTabOrder(self.btn_find, self.btn_replace)
        self.setTabOrder(self.btn_replace, self.btn_replace_all)

    def on_find(self):
        text = self.inp_find.text()
        if not text:
            return
        self.find_next.emit(text, self.chk_case.isChecked())

    def on_replace(self):
        find_text = self.inp_find.text()
        rep_text = self.inp_replace.text()
        if not find_text:
            return
        self.replace_current.emit(find_text, rep_text, self.chk_case.isChecked())

    def on_replace_all(self):
        find_text = self.inp_find.text()
        rep_text = self.inp_replace.text()
        if not find_text:
            return
        self.replace_all.emit(find_text, rep_text, self.chk_case.isChecked())
