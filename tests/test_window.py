import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtCore import Qt, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from cdclauncher import game, releases  # noqa: E402
from cdclauncher.settings import Settings  # noqa: E402
from cdclauncher.ui import pages, window  # noqa: E402
from cdclauncher.ui import worlds as worlds_ui  # noqa: E402


class WindowTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.app = QApplication.instance() or QApplication([])
        self.ask = mock.patch.object(window, "ask", return_value=True).start()
        self.addCleanup(mock.patch.stopall)
        self.window = window.Window(Settings(self.folder / "settings.json"))
        self.window.ready = True
        errors = mock.patch.object(sys, "excepthook").start()
        self.addCleanup(lambda: self.assertEqual(errors.mock_calls, []))
        self.window.show()
        self.addCleanup(self.window.close)

    def wait_for(self, check):
        end = time.time() + 5
        while not check():
            self.assertLess(time.time(), end, "took too long")
            self.app.processEvents()
            time.sleep(.01)

    def settle(self):
        for _ in range(20):
            self.app.processEvents()
            time.sleep(.01)

    def test_job_may_close_the_window(self):
        self.window.start("Test", lambda *_: 1,
                          lambda _: self.window.close())
        self.wait_for(self.window.isHidden)
        self.settle()
        self.ask.assert_not_called()
        self.assertFalse(self.window.quiet_jobs)

    def test_closing_during_a_job_asks(self):
        self.ask.return_value = False
        self.window.start("Test", lambda _, cancelled: time.sleep(.5))
        self.assertFalse(self.window.close())
        self.ask.assert_called_once()
        self.wait_for(lambda: not self.window.job)
        self.settle()
        self.assertTrue(self.window.close())

    def test_news_of_all_versions(self):
        days = [f"2027-01-{n:02}" for n in range(9, 0, -1)]
        asked = []

        def news(found):
            asked.append(len(found))
            return [(r.version, [], [
                {"pr": n, "date": r.version, "title": f"Change {n}",
                 "text": "text", "kind": "Mods"} for n in range(20)])
                for r in found]
        self.window.releases = [releases.Release(
            day, "", 1, None, "", "", "") for day in days]
        self.window.installed = game.Installed("ours", days[1])
        page = self.window.pages["Play"].news
        bar = page.view.verticalScrollBar()
        with mock.patch.object(releases, "news", side_effect=news):
            self.window.load_news()
            self.wait_for(lambda: page.versions)
            self.assertEqual(page.versions, days[:3])
            bar.setValue(300)
            self.wait_for(lambda: len(page.versions) == 9)
        self.assertEqual(asked, [3, 6])
        self.assertEqual(bar.value(), 300)
        for day in days:
            page.go_to(day)
            self.assertIn(day, page.version.text())
        names = [a.text() for a in page.menu.actions()]
        self.assertEqual(names[:3], [days[0], f"{days[1]} (installed)",
                                     days[2]])
        self.assertIn("New", page.view.toPlainText())
        page.choose("ours")
        self.assertEqual(page.view.toPlainText().count("No changes."), 9)
        self.assertEqual(bar.value(), 0)

    def game_with_mods(self):
        for ident, place, more in (
                ("dda", "data/mods", {"core": True}),
                ("magic", "data/mods", {}), ("old", "data/mods",
                                             {"obsolete": True}),
                ("spells", "data/mods", {"dependencies": ["dda", "magic"]}),
                ("tweaks", "mods", {"conflicts": ["spells"]})):
            path = self.folder / place / ident / "modinfo.json"
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps([{"type": "MOD_INFO", "id": ident,
                                         "name": ident.title(), **more}]))
        for name, text in (("Hook", '["dda", "magic", "gone"]'),
                           ("Bad", "[")):
            world = self.folder / "save" / name
            world.mkdir(parents=True)
            (world / "worldoptions.json").write_text("[]")
            (world / "mods.json").write_text(text)
        (self.folder / "save/Hook/#x.sav").write_text("{}")
        self.window.settings["game_dir"] = str(self.folder)
        self.window.installed = game.Installed("ours", "2027-01-01")

    def test_mods_in_worlds(self):
        self.game_with_mods()
        tell = mock.patch.object(window, "tell").start()
        refused = mock.patch.object(worlds_ui, "tell").start()
        sure = mock.patch.object(worlds_ui, "ask", return_value=True).start()
        self.window.show_page("Mods")
        page = self.window.pages["Mods"]
        self.assertEqual(page.table.topLevelItem(0).text(1), "No world")
        page.table.setCurrentItem(page.table.topLevelItem(0))

        def use(dialog):
            def names():
                return [i.text(0) for i in dialog.items()
                        if i.checkState(0) == Qt.CheckState.Checked]

            def click(name):
                item = next(i for i in dialog.items() if i.text(0) == name)
                item.setCheckState(0, Qt.CheckState.Unchecked if name in
                                   names() else Qt.CheckState.Checked)
            self.assertEqual([i.text(0) for i in dialog.items()],
                             ["Tweaks", "gone", "Magic", "Spells"])
            self.assertEqual(dialog.mod_list.currentItem().text(0), "Tweaks")
            self.assertEqual(names(), ["gone", "Magic"])
            click("gone")
            self.assertTrue(dialog.save.isEnabled())
            click("gone")
            self.assertFalse(dialog.save.isEnabled())
            click("Magic")
            click("Spells")
            self.assertEqual(names(), ["gone", "Magic", "Spells"])
            self.assertIn("Magic", dialog.note.text())
            click("Tweaks")
            refused.assert_called_once()
            self.assertEqual(names(), ["gone", "Magic", "Spells"])
            click("Magic")
            self.assertEqual(names(), ["gone"])
            click("Magic")
            click("Tweaks")
            dialog.world_list.setCurrentItem(
                dialog.world_list.topLevelItem(1))
            self.assertEqual(dialog.items(), [])
            self.assertIn("damaged", dialog.note.text())
            dialog.world_list.setCurrentItem(
                dialog.world_list.topLevelItem(0))
            self.assertEqual(names(), ["Tweaks", "gone", "Magic"])
            dialog.accept()
            return dialog.result()
        with mock.patch.object(pages.WorldsDialog, "exec", use):
            page.edit_worlds()
            self.wait_for(lambda: tell.called and not self.window.job)
        sure.assert_not_called()
        self.assertEqual(tell.call_args[0][2], "Hook: Tweaks turned on.")
        self.assertEqual(page.table.topLevelItem(0).text(1), "Hook")
        self.assertEqual(
            json.loads((self.folder / "save/Hook/mods.json").read_text()),
            ["dda", "magic", "gone", "tweaks"])
        self.assertEqual((self.folder / "save/Bad/mods.json").read_text(),
                         "[")
        self.assertEqual(
            len(list((self.folder / "save_backups").glob("*.zip"))), 1)

    def test_mods_stay_while_the_game_runs(self):
        self.game_with_mods()
        tell = mock.patch.object(window, "tell").start()
        world = worlds_ui.worlds.worlds(self.folder)[0]
        with mock.patch.object(game, "is_running", return_value=True):
            self.window.change_mods([(world, ["dda"])], "")
            self.wait_for(lambda: tell.called and not self.window.job)
        self.assertIn("still running", tell.call_args[0][2])
        self.assertEqual(worlds_ui.worlds.read_list(world.path), world.mods)

    def test_launcher_update(self):
        exe = self.folder / "CDC-Launcher.exe"
        self.window.launcher_found(("9.9", "", 1, "0"))
        with mock.patch.object(window.selfupdate, "replace",
                               return_value=exe):
            QTimer.singleShot(0, self.window.update_launcher)
            QTimer.singleShot(5000, lambda: self.app.exit(1))
            self.assertEqual(self.app.exec(), 0)
        self.assertTrue(self.window.isHidden())
        self.ask.assert_called_once()
        self.assertEqual(self.window.new_launcher, exe)

    def test_failed_update_check_offers_the_page(self):
        opened = mock.patch.object(window, "open_url").start()
        link = self.window.launcher_link
        self.assertTrue(link.isHidden())
        with mock.patch.object(releases, "fetch",
                               return_value=([], "No answer.")):
            self.window.load_releases()
            self.wait_for(lambda: self.window.offline)
        self.settle()
        self.assertEqual(link.text(), "Update check failed")
        self.assertFalse(link.isHidden())
        self.window.launcher_failed("No secure connection.")
        link.click()
        self.assertIn("No secure connection.", self.ask.call_args[0][2])
        opened.assert_called_once_with(window.DOWNLOAD_PAGE)
        self.window.launcher_found(("9.9", "", 1, "0"))
        self.assertEqual(link.text(), "Launcher 9.9 available")

    def test_failed_launcher_update_offers_the_page(self):
        opened = mock.patch.object(window, "open_url").start()
        self.window.launcher_found(("9.9", "", 1, "0"))
        with mock.patch.object(window.selfupdate, "replace",
                               side_effect=OSError("no space")):
            self.window.launcher_link.click()
            self.wait_for(lambda: opened.called and not self.window.job)
        self.assertEqual(self.ask.call_args[0][1:3],
                         ("Updating launcher: failed", "no space"))


if __name__ == "__main__":
    unittest.main()
