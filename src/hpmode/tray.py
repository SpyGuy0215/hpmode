import subprocess

from PySide6.QtCore import QObject, Qt, QThread, QTimer, Signal, Slot
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from hpmode.backend import BackendProtocol
from hpmode.flyout import Flyout
from hpmode.mode import UNKNOWN, Mode, describe

MYHP_APP_ID: str | None = None 
_UNSET = object()


def make_icon(mode: Mode) -> QIcon:
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(mode.color))
    p.setBrush(QColor(mode.color))
    p.drawEllipse(0, 0, 64, 64)
    p.end()
    return QIcon(pixmap)

class Poller(QObject):
    result = Signal(object)
    
    def __init__(self, backend: BackendProtocol, interval_ms: int) -> None:
        super().__init__()
        self._backend = backend
        self._interval_ms = interval_ms
        self._opened = False
        
    @Slot()
    def begin(self) -> None:
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll)
        self._timer.start(self._interval_ms)
        self._poll()  # initial poll
    
    @Slot()
    def _poll(self) -> None:
        try:
            if not self._opened:
                self._backend.open()
                self._opened = True
            value = self._backend.read_mode()
        except Exception as e:  # noqa: BLE001 - backend/COM errors vary by device and driver
            print(f"Error reading mode: {e}")
            self.result.emit((None, str(e)))
            return
        self.result.emit((value, None))

    @Slot()
    def close(self) -> None:
        if hasattr(self, "_timer"):
            self._timer.stop()
        self._backend.close()
        self._opened = False


class TrayController(QObject):
    def __init__(self, backend: BackendProtocol, interval_ms: int = 5000 ) -> None:
        super().__init__()
        if not QSystemTrayIcon.isSystemTrayAvailable():
            raise RuntimeError("System tray is not available on this device.")
        self.backend = backend
        self.interval_ms = interval_ms
        self._current: object = _UNSET
        self._flyout = Flyout(self.open_myhp if MYHP_APP_ID else None)
        
        # Tray icon and right click menu
        self._tray = QSystemTrayIcon()
        self._menu = QMenu()
        self._status_action = self._menu.addAction("Reading...")
        self._status_action.setEnabled(False)
        self._menu.addSeparator()
        open_action = self._menu.addAction("Open HP App")
        open_action.setEnabled(MYHP_APP_ID is not None)
        open_action.triggered.connect(lambda: self.open_myhp())
        self._menu.addAction("Exit").triggered.connect(lambda: QApplication.quit())
        self._tray.setContextMenu(self._menu)
        self._tray.setToolTip("HP Mode")
        self._tray.activated.connect(self._on_activated)
        
        self._on_result((None, None))
        self._tray.show()
        
        # Polling thread
        self._thread = QThread()
        self._poller = Poller(self.backend, self.interval_ms)
        self._poller.moveToThread(self._thread)
        self._thread.started.connect(self._poller.begin)
        self._poller.result.connect(self._on_result) # main thread delivery
        self._thread.finished.connect(self._poller.close)
        
        self._thread.start()
    
    @Slot(object)
    def _on_result(self, result: tuple[int | None, str | None]) -> None:
        value, error = result
        state = (value, error)
        if state == self._current:
            # No need to redraw
            return
        self._current = state
        mode = describe(value) if isinstance(value, int) else describe(None)
        mode_name = (
            f"{mode.name} ({value})"
            if mode is UNKNOWN and isinstance(value, int)
            else mode.name
        )
        print(f"Current mode: {mode_name}")
        self._status_action.setText(
            f"{mode_name}: {error}" if error else f"Current mode: {mode_name}"
        )
        self._tray.setIcon(make_icon(mode))
        self._tray.setToolTip(
            f"HP Mode: {mode_name}" if not error else f"HP Mode: unavailable ({error})"
        )
        self._flyout.set_mode(mode)
    
    def _on_activated(self, reason:QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:  # this is a left click
            self._flyout.toggle()
    
    def open_myhp(self) -> None:
        if MYHP_APP_ID is None:
            return
        try:
            subprocess.Popen(["start", "shell:AppsFolder\\" + MYHP_APP_ID], shell=True)
        except Exception as e:
            print(f"Failed to open HP App: {e}")
    
    def shutdown(self) -> None:
        self._thread.quit()
        self._thread.wait(3000)
        self._tray.hide()
    
        