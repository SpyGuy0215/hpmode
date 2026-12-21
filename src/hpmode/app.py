import os, sys, tempfile
from PySide6.QtCore import QLockFile
from PySide6.QtWidgets import QApplication
from hpmode.backend import Backend
from hpmode.tray import TrayController

def main() -> int:
    print("Hello from hpmode!")
    
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    
    lock = QLockFile(os.path.join(tempfile.gettempdir(), "hpmode.lock"))
    if not lock.tryLock(0):
        print("Another instance of hpmode is already running.")
        return 0
    
    backend = Backend()
    tray = TrayController(backend)
    
    return app.exec()