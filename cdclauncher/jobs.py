import logging

from PySide6.QtCore import QThread, Signal

from .net import Cancelled

log = logging.getLogger("launcher")


class Job(QThread):
    """Runs work(progress, cancelled) in the background."""
    progress = Signal(str, object, object)
    done = Signal(object)
    failed = Signal(str)
    stopped = Signal()

    def __init__(self, work, parent=None):
        super().__init__(parent)
        self.work = work
        self.stop = False

    def run(self):
        try:
            result = self.work(self.progress.emit, lambda: self.stop)
        except Cancelled:
            self.stopped.emit()
        except Exception as error:
            log.exception("job failed")
            text = str(error) or type(error).__name__
            if isinstance(error, OSError) and error.filename:
                text = f"{error.strerror}: {error.filename}"
            self.failed.emit(text)
        else:
            self.done.emit(result)

    def cancel(self):
        self.stop = True
