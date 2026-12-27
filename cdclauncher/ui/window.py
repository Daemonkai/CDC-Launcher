import logging
from pathlib import Path

from PySide6.QtCore import QFile, Qt, QTimer
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFileDialog,
                               QFrame, QHBoxLayout, QLabel, QPushButton,
                               QStackedWidget, QVBoxLayout, QWidget)

from .. import (DISCORD_APP, GAME_REPO, LAUNCHER_REPO, NAME, backups, changes,
                game, install, releases, selfupdate, worlds)
from ..jobs import Job
from ..net import download
from ..paths import data_dir, default_game_dir, launcher_exe, resource
from ..presence import Presence
from ..settings import kitten_game_dir
from .pages import BackupsPage, ModsPage, SettingsPage, SoundpacksPage
from .play import PlayPage
from .theme import word
from .widgets import ask, button, count, open_path, open_url, tell

log = logging.getLogger("launcher")
DOWNLOAD_PAGE = f"https://github.com/{LAUNCHER_REPO}/releases/latest"


class Window(QWidget):
    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.installed = game.Installed("none", "")
        self.releases, self.offline, self.loading = [], "", True
        self.news = []
        self.saves = 0, 0
        self.changes, self.scanning = [], False
        self.changed_version = ""
        self.official_mods = set()
        self.job, self.job_title, self.job_text = None, "", ""
        self.job_can_stop = True
        self.quiet_jobs = set()
        self.ready = False
        self.process, self.game_running = None, False
        self.presence = None
        self.launcher_news, self.launcher_problem = None, ""
        self.new_launcher = None
        self.closing = False
        self.kitten = kitten_game_dir()

        self.setWindowTitle(NAME)
        self.setWindowIcon(QIcon(str(resource("launcher.ico"))))
        self.setMinimumSize(1000, 640)
        self.resize(1060, 700)
        if size := settings["window"]:
            self.resize(*size)

        box = QHBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        box.addWidget(self.make_sidebar())
        self.stack = QStackedWidget()
        box.addWidget(self.stack, 1)
        self.pages = {
            "Play": PlayPage(self), "Mods": ModsPage(self),
            "Backups": BackupsPage(self),
            "Soundpacks": SoundpacksPage(self),
            "Settings": SettingsPage(self)}
        for page in self.pages.values():
            self.stack.addWidget(page)
        self.show_page("Play")

        self.watch = QTimer(self)
        self.watch.setInterval(2000)
        self.watch.timeout.connect(self.watch_game)

    def make_sidebar(self):
        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(226)
        box = QVBoxLayout(side)
        box.setContentsMargins(0, 20, 1, 22)
        box.setSpacing(4)
        ratio = self.devicePixelRatioF()
        head = QHBoxLayout()
        head.setContentsMargins(20, 0, 8, 0)
        head.setSpacing(10)
        icon = QLabel()
        picture = QPixmap(str(resource("icon.png"))).scaled(
            round(48 * ratio), round(48 * ratio),
            mode=Qt.TransformationMode.FastTransformation)
        picture.setDevicePixelRatio(ratio)
        icon.setPixmap(picture)
        head.addWidget(icon)
        names = QVBoxLayout()
        names.setSpacing(0)
        for text, height, color in (("Cataclysm", 21, "#a89a88"),
                                    ("Director's Cut", 25, "#efe6d6")):
            name = QLabel()
            name.setPixmap(word(text, height, color, ratio))
            names.addWidget(name)
        head.addLayout(names)
        head.addStretch()
        box.addLayout(head)
        box.addSpacing(26)
        self.nav = QButtonGroup(self)
        self.nav_buttons = {}
        for name in ("Play", "Mods", "Backups", "Soundpacks", "Settings"):
            made = QPushButton(name)
            made.setObjectName("nav")
            made.setCheckable(True)
            made.clicked.connect(lambda _, n=name: self.show_page(n))
            self.nav.addButton(made)
            self.nav_buttons[name] = made
            box.addWidget(made)
        box.addStretch()
        links = QVBoxLayout()
        links.setContentsMargins(26, 0, 8, 0)
        links.setSpacing(8)
        self.launcher_link = button("", self.launcher_clicked, "link")
        self.launcher_link.hide()
        links.addWidget(self.launcher_link)
        links.addWidget(button("Open game folder", self.open_game_folder,
                               "quiet"))
        links.addWidget(button("Report a bug", lambda: open_url(
            f"https://github.com/{GAME_REPO}/issues"), "quiet"))
        box.addLayout(links)
        return side

    # state

    @property
    def newest(self):
        return self.releases[0] if self.releases else None

    @property
    def changed_mods(self):
        return changes.group(self.changes or [])

    def update_available(self):
        return bool(self.newest and self.installed.kind == "ours"
                    and releases.version_key(self.newest.version)
                    > releases.version_key(self.installed.version))

    def changes_folder_text(self):
        return f"{changes.SAVED}\\{self.changed_version}"

    def target_folder(self):
        return self.settings.game_dir or default_game_dir()

    def show_page(self, name):
        self.nav_buttons[name].setChecked(True)
        self.stack.setCurrentWidget(self.pages[name])
        self.pages[name].reload()

    def reload(self):
        self.stack.currentWidget().reload()

    # background work

    def quiet(self, work, done, failed=None):
        """Something small that needs no progress bar."""
        if self.closing:
            return
        job = Job(work, self)
        self.quiet_jobs.add(job)
        job.done.connect(done)
        job.failed.connect(failed or (lambda text: log.warning(text)))
        job.finished.connect(lambda: self.quiet_jobs.discard(job))
        job.start(Job.Priority.LowPriority)

    def begin(self):
        self.refresh(first=True)
        self.load_releases()
        selfupdate.clean_up()
        if self.settings["check_updates"] and launcher_exe():
            self.quiet(lambda *_: releases.launcher_update(),
                       self.launcher_found, self.launcher_failed)

    def refresh(self, first=False):
        """Look at the game folder again."""
        if self.job:
            return
        folder, user = self.settings.game_dir, self.settings.user_dir

        def work(*_):
            if first and folder and folder.is_dir():
                if install.recover(folder):
                    log.warning("undid an update that was cut off")
            return (game.inspect(folder), game.count_saves(user),
                    bool(folder) and game.is_running(folder))

        def done(result):
            before, self.ready = self.installed, True
            self.installed, self.saves, self.game_running = result
            if self.game_running:
                self.watch.start()
            if before != self.installed:
                self.scan()
            self.reload()
        self.quiet(work, done)

    def load_releases(self):
        def done(result):
            self.releases, self.offline = result
            self.loading = bool(self.releases)
            self.show_launcher_link()
            self.load_news()
            self.reload()
        self.quiet(lambda *_: releases.fetch(), done,
                   lambda text: done(([], text)))

    def load_news(self):
        """First the newest versions, then all the older ones."""
        newest, older = self.releases[:3], self.releases[3:]

        def show(news):
            self.news += news
            self.loading = False
            self.reload()

        def first(news):
            show(news)
            if older:
                self.quiet(lambda *_: releases.news(older), show)
        self.news = []
        if newest:
            self.quiet(lambda *_: releases.news(newest), first,
                       lambda text: show([]))

    def scan(self, shown=False):
        """Look for edited official files and save copies of them."""
        folder, user = self.settings.game_dir, self.settings.user_dir
        version = self.installed.version
        self.changes = []
        if self.installed.kind not in ("ours", "original"):
            self.changes = None
            return
        if self.scanning:
            return

        def work(progress, cancelled):
            names = changes.find(folder, progress, cancelled)
            if names:
                changes.save(folder, user, names, version)
            files = changes.official_files(folder) or ()
            return names, changes.official_mods(files)

        def done(result):
            names, self.official_mods = result
            self.scanning = False
            self.changes, self.changed_version = names, version
            self.reload()
        self.scanning = True
        self.quiet(work, done, lambda text: done((None, set())))
        if shown:
            self.reload()

    def start(self, title, work, done=None, can_stop=True, page=""):
        """The one big job that shows its progress on the first page.
        page: where to go by hand if it fails"""
        if self.job or not self.ready:
            return
        self.job_title, self.job_text = title, ""
        self.job_can_stop = can_stop
        play = self.pages["Play"]
        self.job = job = Job(work, self)

        def finish():
            self.job = None
            self.refresh()
            self.reload()

        def ended(result):
            # done may close the window, so the job has to be over by then
            job.wait()
            done(result)

        def failed(text):
            if page:
                self.offer_page(f"{title}: failed", text, page)
            else:
                tell(self, f"{title}: failed", text, warning=True)
        job.progress.connect(play.show_progress)
        job.finished.connect(finish)
        job.failed.connect(failed)
        if done:
            job.done.connect(ended)
        self.show_page("Play")
        play.show_progress("Starting", 0, 0)
        job.start()

    # actions

    def big_button(self):
        if self.job:
            self.job.cancel()
            self.pages["Play"].big.show_text("Cancel", enabled=False)
        elif self.installed.kind == "none":
            self.install_newest(self.target_folder())
        elif self.installed.kind == "ours" and not self.update_available():
            self.play()
        else:
            if self.installed.kind != "ours" and not ask(
                    self, "Switch to Director's Cut?",
                    "The original game in this folder will be replaced. "
                    "Saves, settings and custom mods stay. Saves may not "
                    "load in the original game afterwards.\n\nA backup of "
                    "all saves is made first. The replaced version is kept "
                    f"in {install.PREVIOUS}.", "Switch"):
                return
            self.install_newest(self.settings.game_dir)

    def second_action(self):
        if self.installed.kind == "none":
            self.choose_folder()
        else:
            self.play()

    def trash(self, path):
        return QFile.moveToTrash(str(path))

    def install_newest(self, folder):
        folder, release = Path(folder), self.newest
        if problem := install.check_folder(folder):
            tell(self, "Folder not usable", problem, warning=True)
            return
        if game.is_running(folder):
            tell(self, "Game still running", "Close the game first.",
                 warning=True)
            return
        first = self.installed.kind == "none"
        user = self.settings.user_dir if self.settings["user_dir"] \
            else folder
        old, s = self.installed, self.settings
        backup = not first and (s["backup_before_update"]
                                or old.kind != "ours")

        def work(progress, cancelled):
            archive = folder / install.WORK / release.url.rpartition("/")[2]
            try:
                download(release.url, archive, release.size, release.sha256,
                         lambda a, b: progress("Downloading", a, b),
                         cancelled)
            except PermissionError as error:
                raise install.InstallError(
                    "No write access to this folder. "
                    "Select another folder.") from error
            edited = None
            if old.kind in ("ours", "original"):
                edited = changes.find(folder, progress, cancelled)
                if edited:
                    changes.save(folder, user, edited, old.version)
            official = changes.official_mods(
                changes.official_files(folder) or ())
            if backup:
                backups.make(user, reason="before_update",
                             progress=progress, cancelled=cancelled)
                backups.prune(user, s["max_auto_backups"], self.trash)
            found = install.install(archive, folder, release.version,
                                    self.trash, progress, cancelled, user,
                                    official)
            archive.unlink()
            if not s["keep_previous"] and (folder / install.PREVIOUS
                                           ).exists():
                self.trash(folder / install.PREVIOUS)
            return found, edited

        def done(result):
            s["game_dir"] = str(folder)
            self.show_result(release.version, old, *result)
        self.start("Installing" if first else "Updating", work, done)

    def show_result(self, version, old, found, edited):
        lines = []
        for kind, one in (("mods", "custom mod"), ("tilesets", "tileset"),
                          ("soundpacks", "soundpack"), ("fonts", "font")):
            # tilesets come along with every update, no need to say so
            names = found.get(kind)
            if names and (kind == "mods" or old.kind != "ours"):
                lines.append(f"{count(len(names), one)} restored: "
                             f"{', '.join(names)}")
        if failed := found.get("failed"):
            lines.append(f"Not restored: {', '.join(failed)}. The files are "
                         f"in {install.PREVIOUS}.")
        if edited:
            lines.append(f"{count(len(edited), 'modified official file')} "
                         f"replaced. Changes saved at: "
                         f"{changes.SAVED}\\{old.version}")
        log.info("installed %s over %s: %s", version, old, found)
        if lines:
            tell(self, f"Version {version} installed", "\n\n".join(lines))

    def reinstall(self):
        if ask(self, "Reinstall?", f"Version {self.newest.version} will be "
               "downloaded and installed again. Saves, settings and custom "
               "mods stay.", "Reinstall"):
            self.install_newest(self.settings.game_dir)

    def go_back(self):
        folder, user = self.settings.game_dir, self.settings.user_dir
        previous = game.inspect(folder / install.PREVIOUS).version
        if not ask(self, "Restore previous version?",
                   f"Version {previous or 'unknown'} will replace the "
                   "current version. A backup of all saves is made first. "
                   "Saves from a newer version may not load in an older "
                   "one.", "Restore"):
            return

        def work(progress, cancelled):
            backups.make(user, reason="before_going_back", progress=progress,
                         cancelled=cancelled)
            progress("Replacing files", 0, 0)
            install.go_back(folder, user)
        self.start("Restoring previous version", work)

    def change_mods(self, changed, text):
        folder, user = self.settings.game_dir, self.settings.user_dir
        keep = self.settings["max_auto_backups"]

        def work(progress, cancelled):
            backups.make(user, reason="before_mod_change", progress=progress,
                         cancelled=cancelled)
            backups.prune(user, keep, self.trash)
            if game.is_running(folder):
                raise install.InstallError("Game still running. Close it "
                                           "first. No mods changed.")
            for world, mods in changed:
                worlds.save(world, mods)

        def done(_):
            log.info("changed mods: %s", text)
            self.show_page("Mods")
            tell(self, "Mods changed", text)
        self.start("Changing mods", work, done)

    def choose_folder(self):
        if self.job:
            return
        path = QFileDialog.getExistingDirectory(
            self, "Game folder", str(self.target_folder().parent))
        if path:
            self.use_folder(Path(path))

    def use_kitten_folder(self):
        self.use_folder(self.kitten)

    def use_folder(self, folder):
        if problem := install.check_folder(folder):
            inside = folder / default_game_dir().name
            if install.check_folder(inside):
                tell(self, "Folder not usable", problem, warning=True)
                return
            folder = inside
        self.settings["game_dir"] = str(folder)
        self.refresh()

    def play(self):
        s = self.settings
        folder, user = s.game_dir, s.user_dir

        def launch(_=None):
            try:
                self.process = game.launch(folder, user, s["parameters"])
            except (OSError, ValueError) as error:
                tell(self, "Game could not be started", str(error),
                     warning=True)
                return
            if self.discord_wanted():
                self.presence = Presence(DISCORD_APP, self.process.pid)
                self.presence.start()
            stay = s["keep_open"] or s["backup_after_game"]
            if not stay and not self.presence:
                self.close()
                return
            self.game_running = True
            self.watch.start()
            self.reload()
            if stay:
                self.showMinimized()
            else:
                self.hide()

        def backup(progress, cancelled):
            backups.make(user, reason="before_launch", progress=progress,
                         cancelled=cancelled)
            backups.prune(user, s["max_auto_backups"], self.trash)
        if s["backup_before_launch"]:
            self.start("Backing up saves", backup, launch)
        else:
            launch()

    def discord_wanted(self):
        # Discord shows the original game by itself when it sees the old exe
        exe = game.find_exe(self.settings.game_dir)
        return bool(DISCORD_APP and self.settings["discord"] and exe
                    and exe.name == game.EXE and self.installed.kind == "ours")

    def watch_game(self):
        if self.process:
            running = self.process.poll() is None
        else:
            running = game.is_running(self.settings.game_dir)
        if running:
            return
        self.watch.stop()
        ours, self.process = self.process, None
        self.game_running = False
        if self.presence:
            self.presence.stop()
            self.presence = None
        if self.isHidden():
            self.close()
            QApplication.quit()
            return
        self.refresh()
        user, s = self.settings.user_dir, self.settings
        if ours and s["backup_after_game"]:
            def backup(progress, cancelled):
                backups.make(user, reason="after_game", progress=progress,
                             cancelled=cancelled)
                backups.prune(user, s["max_auto_backups"], self.trash)
            self.start("Backing up saves", backup)
        if ours:
            self.showNormal()

    def open_game_folder(self):
        open_path(self.target_folder())

    def open_log(self):
        open_path(data_dir() / "launcher.log")

    def offer_page(self, title, text, page):
        if ask(self, title, text, "Open download page", "Close"):
            open_url(page)

    def launcher_found(self, update):
        self.launcher_news = update
        self.show_launcher_link()

    def launcher_failed(self, text):
        log.warning("launcher update check: %s", text)
        self.launcher_problem = text
        self.show_launcher_link()

    def show_launcher_link(self):
        text = ""
        if self.launcher_news:
            text = f"Launcher {self.launcher_news[0]} available"
        elif self.launcher_problem or self.offline:
            text = "Update check failed"
        self.launcher_link.setText(text)
        self.launcher_link.setVisible(bool(text))

    def launcher_clicked(self):
        if self.launcher_news:
            self.update_launcher()
            return
        self.offer_page(
            "Update check failed",
            f"{self.launcher_problem or self.offline}\n\nThe newest launcher "
            "is on the download page.", DOWNLOAD_PAGE)

    def update_launcher(self):
        if self.job or not ask(
                self, "Update launcher?",
                f"Launcher {self.launcher_news[0]} will be downloaded. "
                "The launcher restarts afterwards.", "Update"):
            return

        def done(exe):
            self.new_launcher = exe
            QApplication.quit()
        news = self.launcher_news
        self.start("Updating launcher", lambda p, c: selfupdate.replace(
            news, p, c), done, page=DOWNLOAD_PAGE)

    def closeEvent(self, event):
        busy = self.job and self.job.isRunning()
        if busy and not ask(self, "Cancel and close?",
                            f"{self.job_title} is not finished.", "Close"):
            event.ignore()
            return
        self.closing = True
        if not self.isMaximized() and not self.isMinimized():
            self.settings["window"] = [self.width(), self.height()]
        for job in [self.job, *self.quiet_jobs]:
            if job:
                job.blockSignals(True)
                job.cancel()
        for job in [self.job, *self.quiet_jobs]:
            if job:
                job.wait(15000)
        event.accept()
