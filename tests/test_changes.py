import os
from unittest import mock

from cdclauncher import changes

from .test_install import Base, modinfo, write


class ChangesTest(Base):
    def setUp(self):
        super().setUp()
        env = mock.patch.dict(os.environ, LOCALAPPDATA=str(self.temp))
        env.start()
        self.addCleanup(env.stop)

    def test_finds_edits(self):
        self.install("2026-12-23")
        g = self.game
        self.assertEqual(changes.find(g), [])
        write(g / "data/mods/Magiclysm/spells.json", "2026-12-24")
        write(g / "data/mods/Magiclysm/extra.json", "[]")
        write(g / "data/mods/Own/modinfo.json", modinfo("own"))
        write(g / "data/mods/notes.txt", "x")
        write(g / "data/core/a.json", "edited")
        write(g / "data/sound/Basic/new.ogg", "x")
        found = ["data/core/a.json", "data/mods/Magiclysm/extra.json",
                 "data/mods/Magiclysm/spells.json"]
        self.assertEqual(changes.find(g), found)
        self.assertEqual(changes.find(g), found)
        self.assertEqual(changes.group(found), ["Base game", "Magiclysm"])
        saved = changes.save(g, g, found, "2026-12-23")
        self.assertEqual(saved, g / "modified_files/2026-12-23")
        self.install("2026-12-30")
        self.assertEqual(changes.find(g), [])
        self.assertEqual((saved / "data/core/a.json").read_text(), "edited")

    def test_original_game(self):
        self.old_original()
        write(self.game / "VERSION.txt", "build number: 2025-05-26-1731\n"
              "commit sha: 61ffda4f3e0310f65c8e3bb6dadbf82608612a89\n")
        tree = {"truncated": False, "tree": [
            {"type": "blob", "path": p, "sha": changes.blob(text.encode())}
            for p, text in (("core/old.json", "old"),
                            ("mods/Magiclysm/spells.json", "original"),
                            ("mods/Magiclysm/modinfo.json",
                             modinfo("magiclysm")))]}
        with mock.patch.object(changes, "get_json", return_value=tree) as net:
            for _ in range(2):
                self.assertEqual(changes.find(self.game),
                                 ["data/mods/Magiclysm/spells.json"])
            self.assertEqual(net.call_count, 1)

    def test_offline(self):
        self.old_original()
        with mock.patch.object(changes, "get_json",
                               side_effect=changes.DownloadError):
            self.assertIsNone(changes.find(self.game))

    def test_line_endings(self):
        self.assertTrue(changes.matches(b"a\r\nb\r\n",
                                        changes.blob(b"a\nb\n")))
        self.assertFalse(changes.matches(b"a\r\nc\r\n",
                                         changes.blob(b"a\nb\n")))
