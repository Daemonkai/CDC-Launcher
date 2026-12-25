import logging
import sys
import traceback
from logging.handlers import RotatingFileHandler

from PySide6.QtCore import Qt, QTimer
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMessageBox

from . import LAUNCHER_REPO, NAME, __version__, selfupdate
from .paths import data_dir
from .settings import Settings
from .ui.theme import STYLE
from .ui.widgets import open_url
from .ui.window import Window

PIPE = "directors-cut-launcher"
log = logging.getLogger("launcher")


def start_log():
    handler = RotatingFileHandler(data_dir() / "launcher.log",
                                  maxBytes=500_000, backupCount=2,
                                  encoding="utf-8")
    handler.setFormatter(logging.Formatter(
        "%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.info("launcher %s started", __version__)


def show_crash(kind, error, trace):
    text = "".join(traceback.format_exception(kind, error, trace))
    log.critical(text)
    box = QMessageBox()
    box.setWindowTitle(NAME)
    box.setIcon(QMessageBox.Icon.Critical)
    box.setText("Unexpected error")
    box.setInformativeText(f"{kind.__name__}: {error}")
    box.setDetailedText(text)
    report = box.addButton("Report", QMessageBox.ButtonRole.ActionRole)
    box.addButton(QMessageBox.StandardButton.Close)
    box.exec()
    if box.clickedButton() is report:
        QApplication.clipboard().setText(text)
        open_url(f"https://github.com/{LAUNCHER_REPO}/issues/new")


def already_open():
    """Bring the other window to the front, if there is one."""
    socket = QLocalSocket()
    socket.connectToServer(PIPE)
    if not socket.waitForConnected(300):
        return False
    socket.write(b"show")
    socket.waitForBytesWritten(300)
    return True


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(NAME)
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark)
    app.setStyleSheet(STYLE)
    if already_open():
        return 0
    start_log()
    sys.excepthook = show_crash

    window = Window(Settings())
    server = QLocalServer()
    QLocalServer.removeServer(PIPE)
    server.listen(PIPE)

    def to_front():
        server.nextPendingConnection()
        window.showNormal()
        window.raise_()
        window.activateWindow()
    server.newConnection.connect(to_front)
    window.show()
    QTimer.singleShot(0, window.begin)
    code = app.exec()
    if window.new_launcher:
        # only now, or it would find this one and close again
        server.close()
        selfupdate.restart(window.new_launcher)
    return code
