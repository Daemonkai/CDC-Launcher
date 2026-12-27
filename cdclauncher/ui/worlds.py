import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QGridLayout, QHBoxLayout,
                               QTreeWidgetItem)

from .. import worlds
from .widgets import Table, ask, button, label, tell

ROLE = Qt.ItemDataRole.UserRole
ON, OFF = Qt.CheckState.Checked, Qt.CheckState.Unchecked


class WorldsDialog(QDialog):
    """Pick a world, then switch its mods on and off."""

    def __init__(self, window, found, mods, mod=None):
        super().__init__(window)
        self.setWindowTitle("Mods in worlds")
        self.resize(900, 600)
        self.worlds, self.mods = {w.name: w for w in found}, mods
        self.lists = {w.name: w.mods for w in found}
        box = QGridLayout(self)
        box.setContentsMargins(24, 20, 24, 20)
        box.setHorizontalSpacing(16)
        box.setVerticalSpacing(10)
        self.world_list = Table("World", "Last played")
        self.world_list.setFixedWidth(250)
        self.world_list.setColumnWidth(0, 145)
        self.mod_list = Table("Mod", "Type", "Description")
        self.mod_list.setColumnWidth(0, 250)
        self.mod_list.setColumnWidth(1, 80)
        self.note = label("", "dim", True)
        self.save = button("Save", self.accept)
        self.save.setEnabled(False)
        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        buttons.addWidget(self.note, 1)
        buttons.addWidget(self.save)
        buttons.addWidget(button("Cancel", self.reject))
        box.addWidget(self.world_list, 0, 0)
        box.addWidget(self.mod_list, 0, 1)
        box.addLayout(buttons, 1, 0, 1, 2)
        box.setColumnStretch(1, 1)

        self.world_list.fill(
            (w.name, w.name, time.strftime(
                "%Y-%m-%d", time.localtime(w.played)) if w.played else "")
            for w in found)
        self.world_list.setCurrentItem(self.world_list.topLevelItem(0))
        self.world_list.currentItemChanged.connect(lambda *_: self.show_mods())
        self.mod_list.itemChanged.connect(self.switch)
        self.show_mods()
        for item in self.items():
            if item.data(0, ROLE) == mod:
                self.mod_list.setCurrentItem(item)

    @property
    def world(self):
        return self.worlds[self.world_list.currentItem().data(0, ROLE)]

    def items(self):
        return [self.mod_list.topLevelItem(i)
                for i in range(self.mod_list.topLevelItemCount())]

    def rows(self):
        """Own mods, then missing ones, then the official ones."""
        active, known = self.world.mods, self.mods
        listed = [m for m in known.values() if not m.core
                  and (m.ident in active or not m.obsolete)]
        listed.sort(key=lambda m: m.name.lower())
        yield from ((m.ident, m.name, "Custom", m.description)
                    for m in listed if m.own)
        yield from ((i, i, "Missing", "Not installed")
                    for i in active if i not in known)
        yield from ((m.ident, m.name, "Official", m.description)
                    for m in listed if not m.own)

    def show_mods(self):
        self.mod_list.blockSignals(True)
        self.mod_list.clear()
        if self.world.mods is None:
            self.note.setText("Mod list of this world is damaged: "
                              f"{self.world.path / worlds.FILE}")
        else:
            self.note.setText("A backup of all saves is made before the "
                              "change.")
            for ident, *texts in self.rows():
                item = QTreeWidgetItem(texts)
                item.setData(0, ROLE, ident)
                item.setToolTip(0, ident)
                item.setToolTip(2, texts[2])
                self.mod_list.addTopLevelItem(item)
        self.mod_list.blockSignals(False)
        self.show_state()

    def show_state(self):
        active = self.lists[self.world.name] or ()
        self.mod_list.blockSignals(True)
        for item in self.items():
            item.setCheckState(0, ON if item.data(0, ROLE) in active
                               else OFF)
        self.mod_list.blockSignals(False)
        self.save.setEnabled(bool(self.changed()))

    def switch(self, item, column):
        if column:
            return
        ident, world = item.data(0, ROLE), self.world
        before = self.lists[world.name]
        on = item.checkState(0) == ON
        if on == (ident in before):
            return
        try:
            change = worlds.turn_on if on else worlds.turn_off
            after = change(ident, before, self.mods)
        except worlds.ModError as error:
            self.show_state()
            tell(self, "Mod not turned on", str(error), warning=True)
            return
        # keep the order when everything is back as it was
        self.lists[world.name] = (world.mods if set(after) == set(world.mods)
                                  else after)
        more = [worlds.title(m, self.mods)
                for m in set(before) ^ set(after) if m != ident]
        self.note.setText(f"Also turned {'on' if on else 'off'}: "
                          f"{', '.join(sorted(more))}" if more else "")
        self.show_state()

    def changed(self):
        """[(world, new list)]"""
        return [(w, self.lists[w.name]) for w in self.worlds.values()
                if self.lists[w.name] != w.mods]

    def summary(self, which=("on", "off")):
        lines = []
        for world, new in self.changed():
            for word, one, other in (("on", new, world.mods),
                                     ("off", world.mods, new)):
                names = [worlds.title(m, self.mods) for m in one
                         if m not in other]
                if names and word in which:
                    lines.append(f"{world.name}: {', '.join(names)} "
                                 f"turned {word}.")
        return "\n".join(lines)

    def accept(self):
        gone = self.summary(["off"])
        if gone and not ask(
                self, "Turn off mods?", f"{gone}\n\nItems, creatures and "
                "traits from these mods may disappear. The world may stop "
                "loading.", "Turn off"):
            return
        super().accept()
