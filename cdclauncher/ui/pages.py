import json
import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QGridLayout,
                               QHBoxLayout, QLineEdit, QScrollArea, QSpinBox,
                               QVBoxLayout, QWidget)

from .. import NAME, __version__, backups, worlds
from ..changes import SAVED, group
from ..content import (install_soundpack, mods_in, pack_name, packs_in)
from ..game import is_running
from ..install import can_go_back
from ..net import download
from ..paths import resource
from .widgets import (Page, Table, ask, button, count, label, open_path,
                      open_url, row, size_text, tell)
from .worlds import WorldsDialog


class ModsPage(Page):
    def __init__(self, window):
        super().__init__(window, "Mods")
        self.body.addWidget(label("Custom mods", "section"))
        self.table = Table("Name", "Used in", "ID", "Description")
        for i, width in enumerate((190, 150, 140)):
            self.table.setColumnWidth(i, width)
        self.table.itemSelectionChanged.connect(self.buttons)
        self.body.addWidget(self.table, 3)
        self.remove = button("Remove", self.remove_mod)
        self.show_mod = button("Show files", self.open_mod)
        self.in_worlds = button("Mods in worlds…", self.edit_worlds)
        self.body.addLayout(row(
            self.in_worlds, self.show_mod, self.remove,
            button("Open mods folder", self.open_folder)))
        self.body.addSpacing(8)
        self.head = label("Modified official files", "section")
        self.text = label("", "dim", True)
        self.files = Table("File", "Mod")
        self.files.setColumnWidth(0, 520)
        self.body.addWidget(self.head)
        self.body.addWidget(self.text)
        self.body.addWidget(self.files, 2)
        self.saved = button("Open saved files", self.open_saved)
        self.check = button("Check now", lambda: window.scan(True))
        self.body.addLayout(row(self.saved, self.check))

    def reload(self):
        w = self.window_
        folder, game = w.settings.user_dir, w.settings.game_dir
        mods = mods_in(folder / "mods") if folder else []
        if game and w.official_mods:
            mods += [m for m in mods_in(game / "data/mods")
                     if m.path.name not in w.official_mods]
        self.idents = {m.path: m.ident for m in mods}
        self.worlds = worlds.worlds(folder)
        self.table.fill(
            (m.path, m.name, ", ".join(
                w.name for w in self.worlds
                if m.ident in (w.mods or ())) or "No world",
             m.ident, m.description) for m in mods)
        names = w.changes or []
        self.files.fill((n, n, group([n])[0]) for n in names)
        self.files.setVisible(bool(names))
        if w.scanning:
            text = "Checking…"
        elif w.installed.kind == "none":
            text = "No game installed."
        elif w.changes is None:
            text = "Check not possible for this version."
        elif names:
            text = (f"{count(len(names), 'file')} changed. Updates replace "
                    f"these files. Changes saved at: "
                    f"{w.changes_folder_text()}")
        else:
            text = "No changes found."
        self.text.setText(text)
        self.saved.setEnabled(bool(folder) and (folder / SAVED).is_dir())
        self.check.setEnabled(not w.scanning and w.installed.kind != "none")
        self.buttons()

    def buttons(self):
        chosen = self.table.chosen() is not None
        self.remove.setEnabled(chosen)
        self.show_mod.setEnabled(chosen)
        self.in_worlds.setEnabled(bool(self.worlds)
                                  and self.window_.installed.kind != "none"
                                  and not self.window_.job)

    def edit_worlds(self):
        w, s = self.window_, self.window_.settings
        if is_running(s.game_dir):
            tell(self, "Game still running", "Close the game first.",
                 warning=True)
            return
        dialog = WorldsDialog(w, worlds.worlds(s.user_dir),
                              worlds.installed(s.game_dir, s.user_dir,
                                               w.official_mods),
                              self.idents.get(self.table.chosen()))
        if dialog.exec():
            w.change_mods(dialog.changed(), dialog.summary())

    def open_mod(self):
        open_path(self.table.chosen())

    def open_folder(self):
        if folder := self.window_.settings.user_dir:
            (folder / "mods").mkdir(parents=True, exist_ok=True)
            open_path(folder / "mods")

    def open_saved(self):
        open_path(self.window_.settings.user_dir / SAVED)

    def remove_mod(self):
        path = self.table.chosen()
        if ask(self, "Remove mod?", f"{path.name} will be moved to the "
               "recycle bin. Worlds that use this mod may stop loading.",
               "Remove"):
            self.window_.trash(path)
            self.reload()


class BackupsPage(Page):
    def __init__(self, window):
        super().__init__(window, "Backups")
        self.name = QLineEdit()
        self.name.setPlaceholderText("Name (optional)")
        self.name.setMaxLength(80)
        self.name.setFixedWidth(280)
        self.name.returnPressed.connect(self.create)
        self.make = button("Back up saves", self.create)
        self.body.addLayout(row(self.name, self.make))
        self.table = Table("Name", "Date", "Size")
        self.table.setColumnWidth(0, 420)
        self.table.setColumnWidth(1, 170)
        self.table.itemSelectionChanged.connect(self.buttons)
        self.body.addWidget(self.table, 1)
        self.restore = button("Restore", self.restore_backup)
        self.delete = button("Delete", self.delete_backup)
        self.body.addLayout(row(
            self.restore, self.delete,
            button("Open backup folder", self.open_folder)))

    def reload(self):
        self.table.fill(
            (b.path, b.name,
             time.strftime("%Y-%m-%d %H:%M", time.localtime(b.time)),
             size_text(b.size))
            for b in backups.backups(self.window_.settings.user_dir))
        self.make.setEnabled(self.window_.saves[0] > 0
                             and not self.window_.job)
        self.buttons()

    def buttons(self):
        chosen = self.table.chosen() is not None
        self.restore.setEnabled(chosen and not self.window_.job
                                and not self.window_.game_running)
        self.delete.setEnabled(chosen)

    def create(self):
        folder, name = self.window_.settings.user_dir, self.name.text()
        if not self.make.isEnabled():
            return
        self.name.clear()
        self.window_.start(
            "Backing up saves",
            lambda progress, cancelled: backups.make(
                folder, name, progress=progress, cancelled=cancelled))

    def restore_backup(self):
        path, folder = self.table.chosen(), self.window_.settings.user_dir
        if ask(self, "Restore backup?", f"{path.stem} will replace all "
               "current saves. A backup of the current saves is made first.",
               "Restore"):
            trash = self.window_.trash
            self.window_.start(
                "Restoring backup",
                lambda progress, cancelled: backups.restore(
                    folder, path, trash, progress, cancelled))

    def delete_backup(self):
        path = self.table.chosen()
        if ask(self, "Delete backup?",
               f"{path.stem} will be moved to the recycle bin.", "Delete"):
            self.window_.trash(path)
            self.reload()

    def open_folder(self):
        if folder := self.window_.settings.user_dir:
            open_path(folder / backups.FOLDER)


class SoundpacksPage(Page):
    def __init__(self, window):
        super().__init__(window, "Soundpacks")
        packs = json.loads(resource("soundpacks.json").read_text("utf-8"))
        self.packs = {p["name"]: p for p in packs}
        self.body.addWidget(label("Installed", "section"))
        self.table = Table("Name", "Folder")
        self.table.setColumnWidth(0, 420)
        self.table.itemSelectionChanged.connect(self.buttons)
        self.body.addWidget(self.table, 1)
        self.remove = button("Remove", self.remove_pack)
        self.body.addLayout(row(
            self.remove, button("Open soundpack folder", self.open_folder)))
        self.body.addSpacing(8)
        self.body.addWidget(label("Available", "section"))
        self.online = Table("Name", "Website")
        self.online.setColumnWidth(0, 420)
        self.online.itemSelectionChanged.connect(self.buttons)
        self.body.addWidget(self.online, 1)
        self.online.fill((n, p["viewname"], p["homepage"])
                         for n, p in self.packs.items())
        self.get = button("Install", self.install)
        self.site = button("Open website", self.open_site)
        self.body.addLayout(row(self.get, self.site))
        self.body.addWidget(label(
            "To use a soundpack: in the game, open Settings > Options > "
            "General > Choose soundpack.", "dim", True))

    def reload(self):
        game, user = (self.window_.settings.game_dir,
                      self.window_.settings.user_dir)
        rows = []
        if user:
            rows += [(p, n, f"sound\\{p.name}") for n, p in
                     packs_in(user / "sound", "soundpack.txt").items()]
        if game:
            rows += [(None, n, f"data\\sound\\{p.name}") for n, p in
                     packs_in(game / "data/sound", "soundpack.txt").items()]
        self.table.fill(rows)
        self.buttons()

    def buttons(self):
        ready = self.window_.installed.kind != "none"
        self.remove.setEnabled(self.table.chosen() is not None)
        self.get.setEnabled(ready and self.online.chosen() is not None
                            and not self.window_.job)
        self.site.setEnabled(self.online.chosen() is not None)

    def open_site(self):
        open_url(self.packs[self.online.chosen()]["homepage"])

    def open_folder(self):
        if folder := self.window_.settings.user_dir:
            (folder / "sound").mkdir(parents=True, exist_ok=True)
            open_path(folder / "sound")

    def install(self):
        pack = self.packs[self.online.chosen()]
        folder = self.window_.settings.user_dir
        safe = "".join(c for c in pack["name"] if c.isalnum() or c in " -_.")

        def work(progress, cancelled):
            archive = folder / ".launcher" / f"{safe}.zip"
            download(pack["url"], archive, pack.get("size"),
                     progress=lambda a, b: progress("Downloading", a, b),
                     cancelled=cancelled)
            try:
                return install_soundpack(archive, folder / "sound", progress,
                                         cancelled)
            finally:
                archive.unlink()
        self.window_.start(f"Installing {pack['viewname']}", work)

    def remove_pack(self):
        path = self.table.chosen()
        name = pack_name(path, "soundpack.txt")
        if ask(self, "Remove soundpack?",
               f"{name} will be moved to the recycle bin.", "Remove"):
            self.window_.trash(path)
            self.reload()


class SettingsPage(Page):
    def __init__(self, window):
        super().__init__(window, "Settings")
        area, inside = QScrollArea(), QWidget()
        inside.setObjectName("page")
        area.setWidgetResizable(True)
        area.setWidget(inside)
        self.body.addWidget(area)
        self.box = box = QVBoxLayout(inside)
        box.setContentsMargins(0, 0, 14, 0)
        box.setSpacing(6)
        self.settings = window.settings

        box.addWidget(label("Folders", "section"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        self.game = QLineEdit()
        self.user = QLineEdit()
        self.user.setPlaceholderText("Same as game folder")
        for i, (name, edit, pick) in enumerate((
                ("Game", self.game, window.choose_folder),
                ("Saves and settings", self.user, self.choose_user))):
            edit.setReadOnly(True)
            grid.addWidget(label(name), i, 0)
            grid.addWidget(edit, i, 1)
            grid.addWidget(button("Change…", pick), i, 2)
        self.reset = button("Reset", lambda: self.set_user(""))
        grid.addWidget(self.reset, 1, 3)
        box.addLayout(grid)

        self.section("Version")
        self.back = button("Restore previous version", window.go_back)
        self.again = button("Reinstall", window.reinstall)
        box.addLayout(row(self.back, self.again))
        self.check("keep_previous", "Keep the previous version after updates")

        self.section("Launcher")
        self.parameters = QLineEdit(self.settings["parameters"])
        self.parameters.editingFinished.connect(self.save_parameters)
        line = QHBoxLayout()
        line.addWidget(label("Launch parameters"))
        line.addWidget(self.parameters)
        box.addLayout(line)
        self.check("keep_open", "Keep launcher open while playing")
        self.check("discord", "Show the game on Discord while playing")
        self.check("check_updates", "Check for launcher updates at startup")

        self.section("Automatic backups")
        self.check("backup_before_update", "Before updates")
        self.check("backup_before_launch", "Before starting the game")
        self.check("backup_after_game", "After closing the game")
        amount = QSpinBox()
        amount.setRange(1, 1000)
        amount.setValue(self.settings["max_auto_backups"])
        amount.valueChanged.connect(
            lambda n: self.settings.__setitem__("max_auto_backups", n))
        box.addLayout(row(label("Automatic backups to keep"), amount))

        self.section("About")
        box.addWidget(label(f"{NAME} {__version__}"))
        box.addWidget(label(
            "Based on Kitten CDDA Launcher by Fris0uman and CDDA Game "
            "Launcher by Rémy Roy, MIT license. Background art from "
            "Cataclysm: Dark Days Ahead, CC BY-SA 3.0.", "dim", True))
        box.addLayout(row(button("Open log", window.open_log, "link")))
        box.addStretch()

    def section(self, title):
        self.box.addSpacing(16)
        self.box.addWidget(label(title, "section"))

    def check(self, name, text):
        made = QCheckBox(text)
        made.setChecked(self.settings[name])
        made.toggled.connect(
            lambda on: self.settings.__setitem__(name, bool(on)))
        self.box.addWidget(made, 0, Qt.AlignmentFlag.AlignLeft)

    def save_parameters(self):
        self.settings["parameters"] = self.parameters.text().strip()

    def choose_user(self):
        start = str(self.settings.user_dir or "")
        path = QFileDialog.getExistingDirectory(
            self, "Folder for saves and settings", start)
        if path:
            self.set_user(path)

    def set_user(self, path):
        if self.window_.job:
            return
        self.settings["user_dir"] = path
        self.window_.refresh()

    def reload(self):
        s, w = self.settings, self.window_
        self.game.setText(s["game_dir"])
        self.user.setText(s["user_dir"])
        self.reset.setVisible(bool(s["user_dir"]))
        free = not w.job and not w.game_running
        self.back.setEnabled(free and can_go_back(s.game_dir))
        self.again.setEnabled(free and w.installed.kind == "ours"
                              and bool(w.newest))
