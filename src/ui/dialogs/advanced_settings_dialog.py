from PyQt6.QtWidgets import QDialog, QVBoxLayout, QGridLayout, QLabel, QLineEdit, QHBoxLayout, QPushButton

class AdvancedSettingsDialog(QDialog):
    """Dialog to set advanced playback and audio extraction settings."""
    def __init__(self, pre_roll_ms, pre_roll_timeout_ms, sample_rate, flac_compression, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Advanced Settings")
        layout = QVBoxLayout()
        grid = QGridLayout()

        grid.addWidget(QLabel("Pre-roll (ms):"), 0, 0)
        self.pre_roll_input = QLineEdit(str(pre_roll_ms))
        grid.addWidget(self.pre_roll_input, 0, 1)

        grid.addWidget(QLabel("Pre-roll Timeout (ms):"), 1, 0)
        self.pre_roll_timeout_input = QLineEdit(str(pre_roll_timeout_ms))
        grid.addWidget(self.pre_roll_timeout_input, 1, 1)

        grid.addWidget(QLabel("Audio-Only Sample Rate (Hz):"), 2, 0)
        self.sample_rate_input = QLineEdit(str(sample_rate))
        grid.addWidget(self.sample_rate_input, 2, 1)

        grid.addWidget(QLabel("FLAC Compression Level (0-12):"), 3, 0)
        self.flac_compression_input = QLineEdit(str(flac_compression))
        grid.addWidget(self.flac_compression_input, 3, 1)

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
            return (
                int(self.pre_roll_input.text()),
                int(self.pre_roll_timeout_input.text()),
                int(self.sample_rate_input.text()),
                int(self.flac_compression_input.text()),
            )
        except ValueError:
            return None, None, None, None
