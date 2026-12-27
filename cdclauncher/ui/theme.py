import random

from PySide6.QtCore import QPointF, QSize, Qt
from PySide6.QtGui import (QColor, QImage, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPixmap, QPolygonF,
                           QRadialGradient)

from ..paths import resource

BLACK, PANEL, LINE = "#0a0909", "#121010", "#2a2422"
TEXT, DIM = "#efe6d6", "#a89a88"
RED, GREEN, AMBER = "#c0271f", "#8fb573", "#e0a94a"
INK, INK_DIM, INK_RED = "#2b1a10", "#5a4030", "#8a1a14"

STYLE = """
* { font-family: "Segoe UI"; font-size: 14px; color: #efe6d6; }
QToolTip { background: #241c1a; color: #efe6d6; border: 1px solid #4a3f3a; }
QDialog, QMessageBox, #page { background: #0f0d0d; }
#sidebar { background: #121010; border-right: 1px solid #2a2422; }
#dim { color: #a89a88; }
#section { font-size: 16px; font-weight: 600; }
#nav { text-align: left; padding: 0 22px; border: none; font-size: 16px;
  color: #a89a88; background: transparent; border-left: 4px solid transparent;
  min-height: 42px; }
#nav:hover { background: #1b1615; color: #efe6d6; }
#nav:checked { background: #241c1a; color: #efe6d6; font-weight: 600;
  border-left: 4px solid #c0271f; }
#link { border: none; background: transparent; color: #e0a94a; padding: 0;
  text-align: left; }
#link:hover { color: #ffd07a; text-decoration: underline; }
#quiet { border: none; background: transparent; color: #a89a88; padding: 0;
  text-align: left; font-size: 13px; }
#quiet:hover { color: #efe6d6; text-decoration: underline; }
#notice { background: #2a200f; border: 1px solid #7a5a1e; border-radius: 6px;
  text-align: left; }
#notice:hover { border-color: #c08a2a; }
QPushButton { background: #2a2321; border: 1px solid #453a36;
  border-radius: 5px; padding: 7px 16px; }
QPushButton:hover { background: #362d2a; border-color: #6a5a53; }
QPushButton:pressed { background: #1f1a18; }
QPushButton:disabled { color: #6a6058; background: #1a1716;
  border-color: #2a2422; }
QPushButton:focus, QLineEdit:focus, QSpinBox:focus, QTreeWidget:focus {
  border-color: #a8453c; }
QLineEdit, QSpinBox { background: #191615; border: 1px solid #3a312e;
  border-radius: 5px; padding: 6px 8px; selection-background-color: #8a1a14; }
QTreeWidget { background: #151212; border: 1px solid #2a2422;
  border-radius: 6px; outline: 0; }
QTreeWidget::item { padding: 7px 6px; border: none; }
QTreeWidget::item:hover { background: #1e1918; }
QTreeWidget::item:selected { background: #3a201d; color: #efe6d6; }
QHeaderView::section { background: #1b1716; color: #a89a88; border: none;
  border-bottom: 1px solid #2a2422; padding: 7px 8px; }
QCheckBox { spacing: 9px; padding: 3px 0; }
QCheckBox::indicator, QTreeWidget::indicator { width: 17px; height: 17px;
  border-radius: 4px; border: 1px solid #5a4c46; background: #191615; }
QCheckBox::indicator:hover, QTreeWidget::indicator:hover {
  border-color: #a8453c; }
QCheckBox::indicator:checked, QTreeWidget::indicator:checked {
  background: #c0271f; border-color: #e8776d;
  image: url(RESOURCES/check.png); }
QSpinBox::up-button, QSpinBox::down-button { border: none; width: 20px;
  background: transparent; }
QSpinBox::up-button:hover, QSpinBox::down-button:hover { background: #362d2a; }
QSpinBox::up-arrow { image: url(RESOURCES/up.png); width: 14px; height: 14px; }
QSpinBox::down-arrow { image: url(RESOURCES/down.png); width: 14px;
  height: 14px; }
QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { background: transparent; width: 11px; margin: 0; }
QScrollBar::handle:vertical { background: #4a3f3a; border-radius: 4px;
  min-height: 34px; margin: 0 2px; }
QScrollBar::handle:vertical:hover { background: #6a5a53; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QScrollBar:horizontal { height: 0; }
QProgressBar { background: #1d1817; border: 1px solid #3a312e;
  border-radius: 5px; height: 10px; text-align: center; }
QProgressBar::chunk { background: #c0271f; border-radius: 4px; }
""".replace("RESOURCES", resource("").as_posix())

NEWS_STYLE = """
QTextBrowser { background: transparent; border: none; color: #2b1a10;
  font-family: Georgia; selection-background-color: #8a1a14;
  selection-color: #f3e2c4; }
QScrollBar:vertical { background: rgba(60, 35, 20, 40); width: 8px;
  border-radius: 3px; }
QScrollBar::handle:vertical { background: rgba(60, 35, 20, 170);
  border-radius: 3px; margin: 0; }
QScrollBar::handle:vertical:hover { background: rgba(60, 35, 20, 220); }
"""

TAB_STYLE = """
QPushButton { background: transparent; border: none; padding: 0 0 1px 0;
  font-family: Georgia; font-size: 14px; color: #2b1a10; }
QPushButton:hover { color: #8a1a14; background: transparent; }
QPushButton:checked { color: #8a1a14; font-weight: 700; }
"""

VERSION_STYLE = """
QPushButton { background: transparent; border: none; padding: 0 0 1px 0;
  font-family: Georgia; font-size: 13px; color: #5a4030; }
QPushButton:enabled:hover { color: #8a1a14; background: transparent; }
QPushButton::menu-indicator { image: none; width: 0; }
QMenu { background: #d3b288; border: 1px solid #5a4030; padding: 4px 0; }
QMenu::item { font-family: Georgia; font-size: 13px; color: #2b1a10;
  padding: 6px 18px; background: transparent; }
QMenu::item:selected { background: #8a1a14; color: #f3e2c4; }
"""


def word(text, height, color, ratio=1.0):
    """One of the headline words from the resources, in any size and color."""
    name = "".join(c for c in text.lower() if c.isalnum())
    image = QImage(str(resource(f"words/{name}.png")))
    image = image.scaledToHeight(round(height * ratio),
                                 Qt.TransformationMode.SmoothTransformation)
    image = image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    painter = QPainter(image)
    painter.setCompositionMode(
        QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(image.rect(), QColor(color))
    painter.end()
    pixmap = QPixmap.fromImage(image)
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


def paper(size: QSize, ratio=1.0):
    """A torn old newspaper page."""
    w, h = size.width(), size.height()
    image = QImage(round(w * ratio), round(h * ratio),
                   QImage.Format.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(ratio)
    image.fill(0)
    rnd = random.Random(4)

    def edge(count):
        value, found = 0, []
        for _ in range(count):
            value = max(-6, min(6, value + rnd.uniform(-2.2, 2.2)))
            found.append(value)
        return found
    n, m = 60, 9
    points = [QPointF(m + i * (w - 2 * m) / (n - 1), m + v)
              for i, v in enumerate(edge(n))]
    points += [QPointF(w - m + v, m + i * (h - 2 * m) / (n - 1))
               for i, v in enumerate(edge(n))]
    points += [QPointF(w - m - i * (w - 2 * m) / (n - 1), h - m + v)
               for i, v in enumerate(edge(n))]
    points += [QPointF(m + v, h - m - i * (h - 2 * m) / (n - 1))
               for i, v in enumerate(edge(n))]
    path = QPainterPath()
    path.addPolygon(QPolygonF(points))
    path.closeSubpath()

    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    base = QLinearGradient(0, 0, w, h)
    for stop, color in ((0, "#c9a67c"), (.55, "#bd966b"), (1, "#a07a52")):
        base.setColorAt(stop, QColor(color))
    p.fillPath(path, base)
    p.setClipPath(path)
    for _ in range(26):
        x, y, r = rnd.uniform(0, w), rnd.uniform(0, h), rnd.uniform(30, 120)
        stain = QRadialGradient(x, y, r)
        color = QColor("#6f4a2c" if rnd.random() < .6 else "#e2c79c")
        color.setAlpha(34)
        stain.setColorAt(0, color)
        color.setAlpha(0)
        stain.setColorAt(1, color)
        p.fillRect(0, 0, w, h, stain)
    for _ in range(9000):
        color = QColor("#4a2f1a" if rnd.random() < .6 else "#f0dcb8")
        color.setAlpha(rnd.randint(8, 30))
        p.setPen(color)
        p.drawPoint(QPointF(rnd.uniform(0, w), rnd.uniform(0, h)))
    p.setClipping(False)
    p.setPen(QPen(QColor(70, 40, 20, 150), 2))
    p.drawPath(path)
    p.end()
    return QPixmap.fromImage(image)
