from PyQt6.QtWidgets import QSplitter, QSplitterHandle

class NoDragSplitterHandle(QSplitterHandle):
    """Splitter handle that ignores drag events (locks layout proportions)."""
    def __init__(self, orientation, parent):
        super().__init__(orientation, parent)

    def mousePressEvent(self, event):
        event.ignore()

    def mouseMoveEvent(self, event):
        event.ignore()

    def mouseReleaseEvent(self, event):
        event.ignore()

class NoDragSplitter(QSplitter):
    """Splitter that cannot be dragged by the user."""
    def __init__(self, orientation, parent=None):
        super().__init__(orientation, parent)
        self.setHandleWidth(0)
        self.setStyleSheet("QSplitter::handle { background: none; border: none; }")

    def createHandle(self):
        return NoDragSplitterHandle(self.orientation(), self)
