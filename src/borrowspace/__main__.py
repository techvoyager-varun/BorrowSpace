"""Launch the installed application, or run its non-interactive packaged smoke test."""

import os
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QLockFile, QStandardPaths
from PySide6.QtGui import QFont, QPalette
from PySide6.QtWidgets import QApplication, QMessageBox

from .journal import Journal
from .window import Window


def main():
    smoke = "--smoke-test" in sys.argv
    if smoke:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = QApplication([sys.argv[0]])
    app.setApplicationName("BorrowSpace")
    app.setStyle("Fusion")
    app.setPalette(QPalette(app.style().standardPalette()))
    if sys.platform == "win32":
        app.setFont(QFont("Segoe UI", 10))
    temp = tempfile.TemporaryDirectory() if smoke else None
    folder = Path(
        temp.name if temp else QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation)
    )
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = QLockFile(str(folder / "app.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        QMessageBox.information(
            None, "BorrowSpace", "Another window is open or the data folder is unavailable."
        )
        return 1
    try:
        w = Window(
            Journal(folder / "sessions.sqlite"),
            animate=not smoke and "BORROWSPACE_NO_MOTION" not in os.environ,
        )
        w.show()
        if smoke:
            app.processEvents()
            if w.windowIcon().isNull() or w.grab().isNull():
                return 2
            w.start_demo()
            app.processEvents()
            w.close()
            return 0
        return app.exec()
    finally:
        lock.unlock()
        if temp:
            temp.cleanup()


if __name__ == "__main__":
    raise SystemExit(main())
