from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from hpmode.mode import Mode

class Flyout(QWidget):
    def __init__(self, on_open_myhp=None) -> None:
        super().__init__(None, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self._label = QLabel("-")
        layout = QVBoxLayout(self)
        layout.addWidget(self._label)
        self.setMinimumWidth(200)
    
    def set_mode(self, mode: Mode) -> None:
        self._label.setText(mode.name)
    
    def toggle(self) -> None:
        if self.isVisible():
            self.hide()
            return
        self.adjustSize()
        area = QGuiApplication.primaryScreen().availableGeometry()
        self.move(area.right() - self.width() - 10, area.bottom() - self.height() - 10)
        self.show()
        