import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from cdclauncher import game, releases  # noqa: E402
from cdclauncher.settings import Settings  # noqa: E402
from cdclauncher.ui import window  # noqa: E402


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


if __name__ == "__main__":
    unittest.main()
