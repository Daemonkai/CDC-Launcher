from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt, QUrl
from PySide6.QtGui import (QColor, QDesktopServices, QFont, QLinearGradient,
                           QPainter, QPen)
from PySide6.QtWidgets import (QAbstractButton, QHBoxLayout, QLabel,
                               QMessageBox, QPushButton, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from .theme import word


def open_path(path):
    path = Path(path)
    while not path.exists() and path != path.parent:
        path = path.parent
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def open_url(url):
    if url.startswith("https://"):
        QDesktopServices.openUrl(QUrl(url))


def label(text="", name="", wrap=False):
    made = QLabel(text)
    made.setTextFormat(Qt.TextFormat.PlainText)
    made.setObjectName(name)
    made.setWordWrap(wrap)
    return made


def button(text, clicked, name=""):
    made = QPushButton(text)
    made.setObjectName(name)
    made.clicked.connect(lambda: clicked())
    if name in ("link", "quiet"):
        made.setCursor(Qt.CursorShape.PointingHandCursor)
    return made


def size_text(size):
    for unit in ("bytes", "KB", "MB"):
        if size < 1024:
            return f"{size:.0f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def count(number, one, many=None):
    return f"{number} {one if number == 1 else many or one + 's'}"


def ask(parent, title, text, yes, no="Cancel"):
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.setText(title)
    box.setInformativeText(text)
    accept = box.addButton(yes, QMessageBox.ButtonRole.AcceptRole)
    box.addButton(no, QMessageBox.ButtonRole.RejectRole)
    box.exec()
    return box.clickedButton() is accept


def tell(parent, title, text, warning=False):
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.setText(title)
    box.setInformativeText(text)
    if warning:
        box.setIcon(QMessageBox.Icon.Warning)
    box.exec()


class BigButton(QAbstractButton):
    """The red one."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(250, 76)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.small = ""

    def show_text(self, text, small="", enabled=True):
        self.setText(text)
        self.small = small
        self.setEnabled(enabled)
        self.setAccessibleName(text.capitalize())
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        fill = QLinearGradient(0, 0, 0, self.height())
        top, low = "#d23a30", "#9c1c16"
        if not self.isEnabled():
            top, low = "#4a3a37", "#332826"
        elif self.isDown():
            top, low = "#8f1a14", "#b02a22"
        elif self.underMouse():
            top, low = "#e24a3f", "#ad231c"
        fill.setColorAt(0, QColor(top))
        fill.setColorAt(1, QColor(low))
        p.setBrush(fill)
        edge = "#ffd0c8" if self.hasFocus() else "#e8776d"
        p.setPen(QPen(QColor(edge if self.isEnabled() else "#5a4a46"), 1))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5),
                          6, 6)
        if self.text():
            color = "#fff6ea" if self.isEnabled() else "#a89a88"
            pic = word(self.text(), 46 if self.small else 54, color,
                       self.devicePixelRatioF())
            size = pic.deviceIndependentSize()
            y = 5 if self.small else (self.height() - size.height()) / 2
            p.drawPixmap(round((self.width() - size.width()) / 2), round(y),
                         pic)
        if self.small:
            font = QFont("Segoe UI")
            font.setPixelSize(12)
            p.setFont(font)
            p.setPen(QColor("#ffd9d2" if self.isEnabled() else "#8f8378"))
            p.drawText(self.rect().adjusted(0, 50, 0, 0),
                       Qt.AlignmentFlag.AlignHCenter
                       | Qt.AlignmentFlag.AlignTop, self.small)

    def enterEvent(self, event):
        self.update()

    def leaveEvent(self, event):
        self.update()

    def sizeHint(self):
        return QSize(250, 76)


class Page(QWidget):
    """A page with a headline. Subclasses fill self.body."""

    def __init__(self, window, title):
        super().__init__()
        self.window_ = window
        self.setObjectName("page")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(34, 22, 34, 26)
        self.body.setSpacing(12)
        head = QLabel()
        head.setPixmap(word(title, 44, "#efe6d6",
                            window.devicePixelRatioF()))
        head.setAccessibleName(title.capitalize())
        self.body.addWidget(head)

    def reload(self):
        pass


def row(*widgets, stretch=True):
    made = QHBoxLayout()
    made.setSpacing(10)
    for widget in widgets:
        if isinstance(widget, int):
            made.addSpacing(widget)
        else:
            made.addWidget(widget)
    if stretch:
        made.addStretch()
    return made


class Table(QTreeWidget):
    def __init__(self, *columns):
        super().__init__()
        self.setHeaderLabels(columns)
        self.setRootIsDecorated(False)
        self.setUniformRowHeights(True)
        self.header().setSectionsMovable(False)
        self.header().setStretchLastSection(True)

    def fill(self, rows):
        """rows: (data, column texts...)"""
        chosen = self.chosen()
        self.clear()
        for data, *texts in rows:
            item = QTreeWidgetItem([str(t) for t in texts])
            item.setData(0, Qt.ItemDataRole.UserRole, data)
            for i, text in enumerate(texts):
                item.setToolTip(i, str(text))
            self.addTopLevelItem(item)
            if chosen is not None and data == chosen:
                self.setCurrentItem(item)

    def chosen(self):
        item = self.currentItem()
        if not item or not item.isSelected():
            return None
        return item.data(0, Qt.ItemDataRole.UserRole)
