from html import escape

from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (QColor, QFont, QFontMetrics, QLinearGradient,
                           QPainter, QPen, QPixmap)
from PySide6.QtWidgets import (QButtonGroup, QHBoxLayout, QMenu, QProgressBar,
                               QPushButton, QTextBrowser, QVBoxLayout,
                               QWidget)

from .. import UPSTREAM_REPO
from ..paths import resource
from ..releases import version_key
from .theme import (AMBER, BLACK, DIM, GREEN, INK, INK_DIM, INK_RED,
                    NEWS_STYLE, TAB_STYLE, VERSION_STYLE, paper, word)
from .widgets import BigButton, button, count, label, open_url, size_text

MONTHS = ("January February March April May June July August September "
          "October November December").split()
FILTERS = (("all", "Everything"), ("ours", "Director's Cut"),
           ("original", "Original game"))


def nice_date(day):
    year, month, number = day.split("-")
    return f"{int(number)} {MONTHS[int(month) - 1]} {year}"


def tag(text, color):
    return (f'<span style="background-color:{color};color:#f3e2c4;'
            f'font-family:Segoe UI;font-size:10px;font-weight:700">'
            f'&nbsp;{escape(text.upper())}&nbsp;</span>&nbsp; ')


def entry(title, number, mark, text, cut=False):
    if cut:
        title = f'<s style="color:#6b5038">{title}</s>'
    link = (f'<a href="https://github.com/{UPSTREAM_REPO}/pull/{number}" '
            f'style="color:{INK_RED};text-decoration:none">#{number}</a>')
    return (
        '<table width="100%" cellspacing="0" cellpadding="0"><tr>'
        f'<td style="font-size:15px;font-weight:700">{title}</td>'
        f'<td width="62" align="right" style="font-size:13px">{link}</td>'
        '</tr></table>'
        f'<p style="margin-top:2px;margin-bottom:0px;font-size:13px;'
        f'color:#3a2517">'
        f'{mark}{text}</p><p style="font-size:5px">&nbsp;</p>')


def heading(version, mark, first):
    line = f"border-bottom:1px solid {INK}"
    if not first:
        line += f";border-top:2px solid {INK}"
    return (
        '<table width="100%" cellspacing="0" cellpadding="3"><tr>'
        f'<td style="{line};font-size:17px;font-weight:700">'
        f'<a name="{version}"></a>Version {version}</td>'
        f'<td align="right" valign="middle" style="{line};font-size:13px;'
        f'color:{INK_DIM}">{mark}</td></tr></table>'
        '<p style="font-size:4px;margin-top:0px;margin-bottom:0px">&nbsp;</p>')


def news_html(ours, prs, show):
    days = {}
    if show != "original":
        for change in ours:
            word_ = "Revert" if change["verdict"] == "revert" else "Rework"
            days.setdefault(change["date"], []).append(entry(
                f"{word_} “{escape(change['about'])}”", change["prs"][0],
                tag("Director's Cut", INK_RED), escape(change["title"])))
    if show != "ours":
        for pr in prs:
            cut = "cut" in pr
            mark, text = "", escape(pr["text"])
            if cut:
                state = ("Reverted" if pr["cut"] == "revert" else "Reworked")
                mark = tag("Cut", INK_RED)
                text = f"{state} in Director's Cut. {text}"
            elif pr["kind"] != "Other":
                mark = tag(pr["kind"], "#7a5a3c")
            days.setdefault(pr["date"], []).append(entry(
                escape(pr["title"]), pr["pr"], mark, text, cut))
    parts = []
    for day in sorted(days, reverse=True):
        parts.append(f'<p style="margin-top:3px;margin-bottom:4px;'
                     f'font-size:13px;'
                     f'font-weight:700;color:#6b4a30">{nice_date(day)}</p>')
        parts += days[day]
    return "".join(parts)


class News(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window_ = window
        self.page = QPixmap()
        self.redraw = QTimer(self)
        self.redraw.setSingleShot(True)
        self.redraw.setInterval(120)
        self.redraw.timeout.connect(self.draw_page)

        box = QVBoxLayout(self)
        box.setContentsMargins(34, 62, 26, 24)
        box.setSpacing(0)
        tabs = QHBoxLayout()
        tabs.setContentsMargins(0, 8, 8, 8)
        tabs.setSpacing(24)
        self.group = QButtonGroup(self)
        font = QFont("Georgia")
        font.setPixelSize(14)
        font.setBold(True)
        bold = QFontMetrics(font)
        for name, text in FILTERS:
            tab = QPushButton(text)
            tab.setCheckable(True)
            tab.setFixedWidth(bold.horizontalAdvance(text) + 6)
            tab.setStyleSheet(TAB_STYLE)
            tab.setCursor(Qt.CursorShape.PointingHandCursor)
            tab.setChecked(name == window.settings["news_filter"])
            tab.clicked.connect(lambda _, n=name: self.choose(n))
            policy = tab.sizePolicy()
            policy.setRetainSizeWhenHidden(True)
            tab.setSizePolicy(policy)
            self.group.addButton(tab)
            tabs.addWidget(tab)
        tabs.addStretch()
        self.version = QPushButton()
        self.version.setStyleSheet(VERSION_STYLE)
        self.version.setCursor(Qt.CursorShape.PointingHandCursor)
        self.menu = QMenu(self.version)
        self.version.setMenu(self.menu)
        tabs.addWidget(self.version)
        box.addLayout(tabs)
        box.addSpacing(9)
        self.view = QTextBrowser()
        self.view.setStyleSheet(NEWS_STYLE)
        self.view.setOpenLinks(False)
        self.view.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.view.document().setDocumentMargin(0)
        self.view.anchorClicked.connect(lambda u: open_url(u.toString()))
        self.view.viewport().setAutoFillBackground(False)
        self.view.verticalScrollBar().valueChanged.connect(self.show_version)
        self.html, self.versions, self.tops = "", [], {}
        self.view.document().documentLayout().documentSizeChanged.connect(
            lambda _: self.tops.clear())
        box.addWidget(self.view)

    def choose(self, name):
        self.window_.settings["news_filter"] = name
        self.reload()

    def reload(self):
        w = self.window_
        for tab in self.group.buttons():
            tab.setVisible(bool(w.news or w.loading))
        if w.news:
            self.show_news()
            return
        self.html, self.versions = "", []
        self.show_version()
        if w.loading:
            self.view.setPlainText("Loading…")
        elif w.newest:
            self.view.setMarkdown(w.newest.notes)
        else:
            self.view.setPlainText(w.offline or "No releases found.")

    def show_news(self):
        w, parts = self.window_, []
        here = w.installed.version if w.installed.kind == "ours" else ""
        for version, ours, prs in w.news:
            mark = ""
            if version == here:
                mark = "Installed"
            elif here and version_key(version) > version_key(here):
                mark = "New"
            parts.append(heading(version, mark, not parts))
            parts.append(news_html(ours, prs, w.settings["news_filter"])
                         or "<p>No changes.</p>")
        html = "".join(parts)
        if html == self.html:
            return
        # older versions come in later, below what's being read
        bar = self.view.verticalScrollBar()
        before = bar.value() if html.startswith(self.html) else 0
        self.html, self.versions = html, []
        self.view.setHtml(html)
        self.tops.clear()
        self.versions = [n[0] for n in w.news]
        bar.setValue(before)
        self.menu.clear()
        for version in self.versions:
            text = version + (" (installed)" if version == here else "")
            self.menu.addAction(text, lambda v=version: self.go_to(v))
        self.show_version()

    def places(self):
        """How far down each version starts."""
        layout = self.view.document().documentLayout()
        block = self.view.document().begin()
        while block.isValid() and len(self.tops) < len(self.versions):
            text = block.begin().fragment()
            for name in text.charFormat().anchorNames():
                self.tops[name] = layout.blockBoundingRect(block).y()
            block = block.next()
        return self.tops

    def go_to(self, version):
        self.view.verticalScrollBar().setValue(
            round(self.places()[version]) - 3)

    def show_version(self):
        """The version that's being read, in the corner."""
        text = ""
        if self.versions:
            down = self.view.verticalScrollBar().value() + 40
            text = [v for v, y in self.places().items() if y <= down][-1]
        self.version.setText(f"Version {text}  ▾" if text else "")
        self.version.setEnabled(bool(text))

    def resizeEvent(self, event):
        self.redraw.start()

    def draw_page(self):
        self.page = paper(self.size(), self.devicePixelRatioF())
        self.update()

    def paintEvent(self, event):
        if self.page.isNull():
            self.draw_page()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawPixmap(self.rect(), self.page)
        head = word("What's new", 46, INK, self.devicePixelRatioF())
        size = head.deviceIndependentSize()
        p.drawPixmap(round((self.width() - size.width()) / 2), 17, head)
        left, right = 34, self.width() - 34
        for y, width in ((64, 2), (96, 1), (99, 1)):
            p.setPen(QPen(QColor(INK), width))
            p.drawLine(left, y, right, y)


class PlayPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window_ = window
        self.art = QPixmap(str(resource("background.jpg")))
        self.news = News(window)
        self.news.setMaximumWidth(700)

        box = QVBoxLayout(self)
        box.setContentsMargins(26, 14, 26, 26)
        box.setSpacing(16)
        middle = QHBoxLayout()
        middle.addStretch(1)
        middle.addWidget(self.news, 12)
        middle.addStretch(1)
        box.addLayout(middle, 1)

        bottom = QHBoxLayout()
        bottom.setSpacing(24)
        self.big = BigButton()
        self.big.clicked.connect(window.big_button)
        bottom.addWidget(self.big)
        info = QVBoxLayout()
        info.setSpacing(3)
        self.title = label()
        self.title.setStyleSheet("font-size: 17px; font-weight: 600;")
        self.state = label()
        self.extra = label(name="dim")
        self.link = button("", window.second_action, "link")
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(12)
        self.old = button("", window.use_kitten_folder, "link")
        for widget in (self.title, self.state, self.bar, self.extra,
                       self.link, self.old):
            info.addWidget(widget)
        info.addStretch()
        bottom.addLayout(info, 1)
        self.notice = QPushButton()
        self.notice.setObjectName("notice")
        self.notice.setFixedSize(250, 70)
        self.notice.clicked.connect(lambda: window.show_page("Mods"))
        inside = QVBoxLayout(self.notice)
        inside.setContentsMargins(14, 8, 12, 8)
        inside.setSpacing(1)
        self.notice_title = label()
        self.notice_title.setStyleSheet(
            "color: #f0cf8d; font-size: 13px; font-weight: 600;")
        self.notice_text = label()
        self.notice_text.setStyleSheet("color: #cdb27c; font-size: 12px;")
        for widget in (self.notice_title, self.notice_text):
            widget.setAttribute(
                Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            inside.addWidget(widget)
        bottom.addWidget(self.notice, 0, Qt.AlignmentFlag.AlignTop)
        box.addLayout(bottom)
        self.setMinimumHeight(480)

    def show_info(self, title="", state="", color=DIM, extra="", link="",
                  old="", bar=False):
        for widget, text in ((self.title, title), (self.state, state),
                             (self.extra, extra), (self.link, link),
                             (self.old, old)):
            widget.setText(text)
            widget.setVisible(bool(text))
        self.state.setStyleSheet(f"color: {color};")
        self.bar.setVisible(bar)

    def reload(self):
        self.news.reload()
        self.reload_bar()

    def reload_bar(self):
        w = self.window_
        here, newest = w.installed, w.newest
        size = f"{newest.size / 2**20:.0f} MB" if newest else ""
        status = "No connection" if w.offline else ""
        saves = ", ".join((count(w.saves[0], "world"),
                           count(w.saves[1], "character")))
        if not w.saves[0]:
            saves = ""

        changed = w.changed_mods
        self.notice.setVisible(bool(changed) and not w.job)
        if changed:
            mods = [m for m in changed if m != "Base game"]
            self.notice_title.setText(
                count(len(mods), "official mod") + " changed"
                if mods else "Base game files changed")
            self.notice_text.setText(
                f"Changes saved at:\n{w.changes_folder_text()}")

        if w.job:
            self.big.show_text("Cancel", enabled=w.job_can_stop)
            self.show_info(w.job_title, bar=True, extra=w.job_text)
        elif not w.ready:
            self.big.show_text("", enabled=False)
            self.show_info("Loading…")
        elif w.game_running:
            self.big.show_text("Running", enabled=False)
            self.show_info(f"Version {here.version}" if here.version
                           else "Game running", saves)
        elif here.kind == "none":
            self.big.show_text("Install", size, bool(newest))
            self.show_info(
                f"Version {newest.version}" if newest else "Not installed",
                status, AMBER, f"Folder: {w.target_folder()}",
                "Change folder…",
                f"Use existing game: {w.kitten}" if w.kitten else "")
        elif here.kind == "ours" and not w.update_available():
            self.big.show_text("Play")
            self.show_info(f"Version {here.version}",
                           status or "Up to date" if newest else status,
                           AMBER if w.offline else GREEN, saves)
        elif here.kind == "ours":
            self.big.show_text("Update", size)
            self.show_info(f"Version {newest.version} available",
                           f"Installed: {here.version}", DIM, "",
                           "Play without updating")
        else:
            name = (f"Original game {here.version} installed"
                    if here.kind == "original" else
                    "Unknown version installed")
            self.big.show_text("Switch", size, bool(newest))
            self.show_info(
                name, f"Director's Cut {newest.version} available"
                if newest else status, DIM, "", "Play installed version")

    def show_progress(self, text, done, total):
        self.bar.setRange(0, 1000 if total else 0)
        if total:
            self.bar.setValue(int(done * 1000 / total))
        self.extra.setVisible(True)
        self.extra.setText(
            f"{text}: {size_text(done)} of {size_text(total)}"
            if total and total > 10**5 else text)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor(BLACK))
        news = self.news.geometry()
        # keep the two photos on both sides of the page
        width = max(news.width() * 1.9, 900)
        size = QSize(round(width), round(width * .75))
        x = news.center().x() - size.width() / 2
        y = news.center().y() - size.height() * .47
        p.setOpacity(.92)
        p.drawPixmap(QRectF(x, y, size.width(), size.height()), self.art,
                     QRectF(self.art.rect()))
        p.setOpacity(1)
        # their own newspaper would stick out behind ours
        p.fillRect(QRectF(news.x() + 14, 0, news.width() - 28,
                          self.height()), QColor(BLACK))
        fade = QLinearGradient(0, self.height() - 200, 0, self.height() - 90)
        fade.setColorAt(0, QColor(10, 9, 9, 0))
        fade.setColorAt(1, QColor(10, 9, 9, 255))
        p.fillRect(0, self.height() - 200, self.width(), 200, fade)
