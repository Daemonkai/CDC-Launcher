import json
import os
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from cdclauncher import backups, content, game, install


def write(path, text=""):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def modinfo(ident):
    return json.dumps([{"type": "MOD_INFO", "id": ident, "name": ident}])


def snapshot(folder, skip=(".launcher",)):
    return {str(p.relative_to(folder)): p.read_bytes()
            for p in folder.rglob("*")
            if p.is_file() and p.relative_to(folder).parts[0] not in skip}


class Base(unittest.TestCase):
    def setUp(self):
        self.temp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.temp, True)
        self.game = self.temp / "game"
        self.trashed = []

    def trash(self, path):
        self.trashed.append(path.name)
        shutil.rmtree(path) if path.is_dir() else path.unlink()
        return True

    def zip(self, version, exe=game.EXE, **extra):
        files = {exe: f"xx cdc-{version} xx",
                 "VERSION.txt": f"commit: {version}",
                 "zzip.exe": version,
                 "data/core/a.json": version,
                 "data/mods/Magiclysm/modinfo.json": modinfo("magiclysm"),
                 "data/mods/Magiclysm/spells.json": version,
                 "data/sound/Basic/soundpack.txt": "NAME: Basic",
                 "data/font/Terminus.ttf": "t",
                 "gfx/Ultica/tileset.txt": "NAME: ultica",
                 "lang/x.mo": version} | extra
        path = self.temp / f"{version}.zip"
        with zipfile.ZipFile(path, "w") as file:
            for name, text in files.items():
                file.writestr(name, text)
        return path

    def install(self, version):
        return install.install(self.zip(version), self.game, version,
                               self.trash)

    def old_original(self):
        """An original CDDA install with the player's own things in it."""
        g = self.game
        write(g / "cataclysm-tiles.exe", "original")
        write(g / "cataclysm-tiles.pdb", "pdb")
        write(g / "VERSION.txt", "build type: x\nbuild number: 2025-05-26-1731"
                                 "\ncommit sha: 61ffda4f\n")
        write(g / "data/core/old.json", "old")
        write(g / "data/mods/Magiclysm/modinfo.json", modinfo("magiclysm"))
        write(g / "data/mods/Magiclysm/spells.json", "edited")
        write(g / "data/mods/Arcana/modinfo.json", modinfo("Arcana"))
        write(g / "data/mods/Arcana/a/b.json", "arcana")
        write(g / "data/sound/Mine/soundpack.txt", "NAME: Mine")
        write(g / "data/font/custom.ttf", "font")
        write(g / "gfx/MyTiles/tileset.txt", "#x\nNAME: mytiles")
        write(g / "mods/Own/modinfo.json", modinfo("own"))
        write(g / "cache/x", "stale")
        write(g / "config/options.json", "options")
        write(g / "save/World/worldoptions.json", "{}")
        write(g / "save/World/#QQ==.sav.zzip", "char")
        write(g / "my notes.txt", "notes")


class InstallTest(Base):
    def test_fresh(self):
        self.assertEqual(game.inspect(self.game).kind, "none")
        self.assertEqual(self.install("2026-12-23"), {})
        self.assertEqual(game.inspect(self.game),
                         game.Installed("ours", "2026-12-23"))
        self.assertFalse(install.can_go_back(self.game))

    def test_switch_from_original(self):
        self.old_original()
        self.assertEqual(game.inspect(self.game),
                         game.Installed("original", "2025-05-26-1731"))
        self.assertEqual(game.count_saves(self.game), (1, 1))
        mine = {k: v for k, v in snapshot(self.game).items()
                if k.split(os.sep)[0] in ("save", "config", "mods",
                                          "my notes.txt")}
        found = self.install("2026-12-23")
        self.assertEqual(found, {"mods": ["Arcana"], "tilesets": ["mytiles"],
                                 "soundpacks": ["Mine"],
                                 "fonts": ["custom.ttf"]})
        after = snapshot(self.game)
        for name, data in mine.items():
            self.assertEqual(after[name], data)
        g = self.game
        self.assertEqual((g / "mods/Arcana/a/b.json").read_text(), "arcana")
        self.assertEqual((g / "data/mods/Magiclysm/spells.json").read_text(),
                         "2026-12-23")
        self.assertFalse((g / "data/core/old.json").exists())
        self.assertFalse((g / "cache").exists())
        self.assertFalse((g / "cataclysm-tiles.pdb").exists())
        self.assertEqual((g / "previous_version/data/mods/Magiclysm"
                          / "spells.json").read_text(), "edited")

    def test_back_and_forth(self):
        self.old_original()
        before = snapshot(self.game)
        self.install("2026-12-23")
        install.go_back(self.game)
        after = snapshot(self.game, (".launcher", "previous_version"))
        extra = {"sound", "font"}
        self.assertEqual({k: v for k, v in after.items()
                          if k.split(os.sep)[0] not in extra}, before)
        self.assertEqual(game.inspect(self.game).kind, "original")
        idents = [m.ident for d in ("mods", "data/mods")
                  for m in content.mods_in(self.game / d)]
        self.assertEqual(len(idents), len(set(idents)), idents)
        install.go_back(self.game)
        self.assertEqual(game.inspect(self.game).version, "2026-12-23")
        self.assertTrue((self.game / "mods/Arcana/a/b.json").exists())

    def test_new_exe_name(self):
        install.install(self.zip("2026-12-23", game.OLD_EXE), self.game,
                        "2026-12-23", self.trash)
        self.assertEqual(game.find_exe(self.game).name, game.OLD_EXE)
        self.assertFalse(install.check_folder(self.game))
        self.install("2026-12-30")
        self.assertEqual([p.name for p in self.game.glob("cataclysm*.exe")],
                         [game.EXE])
        self.assertEqual(game.inspect(self.game),
                         game.Installed("ours", "2026-12-30"))
        install.go_back(self.game)
        self.assertEqual([p.name for p in self.game.glob("cataclysm*.exe")],
                         [game.OLD_EXE])
        self.assertEqual(game.inspect(self.game),
                         game.Installed("ours", "2026-12-23"))
        for name in (game.EXE, game.OLD_EXE):
            write(self.game / name, "x")
            with mock.patch("builtins.open", self.locked(name)):
                self.assertTrue(game.is_running(self.game))
        self.assertFalse(game.is_running(self.game))

    def locked(self, name):
        real = open

        def fake(path, *args, **more):
            if Path(path).name == name:
                raise PermissionError(13, "in use", str(path))
            return real(path, *args, **more)
        return fake

    def test_second_update_keeps_everything(self):
        self.old_original()
        self.install("2026-12-23")
        self.install("2026-12-30")
        self.assertEqual(self.trashed, ["older"])
        self.assertEqual(game.inspect(self.game).version, "2026-12-30")
        self.assertEqual(game.inspect(self.game / "previous_version").version,
                         "2026-12-23")
        for name in ("mods/Arcana/a/b.json", "mods/Own/modinfo.json",
                     "gfx/MyTiles/tileset.txt", "sound/Mine/soundpack.txt",
                     "font/custom.ttf", "save/World/#QQ==.sav.zzip"):
            self.assertTrue((self.game / name).exists(), name)

    def test_removed_official_mods(self):
        self.old_original()
        for name in ("Gone", "Needed"):
            write(self.game / f"data/mods/{name}/modinfo.json",
                  modinfo(name.lower()))
        write(self.game / "save/World/mods.json", '["dda", "needed"]')
        install.install(self.zip("2026-12-23"), self.game, "2026-12-23",
                        self.trash, official={"Magiclysm", "Gone", "Needed"})
        self.assertEqual({p.name for p in (self.game / "mods").iterdir()}
                         & {"Gone", "Needed", "Arcana"}, {"Needed", "Arcana"})

    def test_separate_save_folder(self):
        self.old_original()
        user = self.temp / "user"
        write(user / "save/World/mods.json", "[]")
        before = {p.name for p in (self.game / "mods").glob("*")}
        install.install(self.zip("2026-12-23"), self.game, "2026-12-23",
                        self.trash, user=user)
        self.assertTrue((user / "mods/Arcana/a/b.json").is_file())
        self.assertTrue((user / "sound/Mine/soundpack.txt").is_file())
        self.assertTrue((user / "font/custom.ttf").is_file())
        self.assertEqual({p.name for p in (self.game / "mods").glob("*")},
                         before)

    def test_no_trash(self):
        self.old_original()
        self.install("2026-12-23")
        install.install(self.zip("2026-12-30"), self.game, "2026-12-30",
                        lambda p: False)
        self.assertEqual(game.inspect(self.game / "previous_version_1").kind,
                         "original")

    def test_bad_downloads_change_nothing(self):
        self.old_original()
        before = snapshot(self.game)
        broken = self.temp / "broken.zip"
        broken.write_bytes(self.zip("2026-12-23").read_bytes()[:300])
        no_game = self.temp / "no_game.zip"
        with zipfile.ZipFile(no_game, "w") as file:
            file.writestr("readme.txt", "hi")
        greedy = self.zip("2026-12-24", **{"save/World/x": "bad"})
        for archive in (broken, no_game, greedy):
            with self.assertRaises(install.InstallError):
                install.install(archive, self.game, "x", self.trash)
            self.assertEqual(snapshot(self.game), before)
        with self.assertRaises(install.Cancelled):
            install.install(self.zip("2026-12-23"), self.game, "x", self.trash,
                            cancelled=lambda: True)
        self.assertEqual(snapshot(self.game), before)

    def test_every_failed_move_is_undone(self):
        self.old_original()
        self.install("2026-12-23")
        before = snapshot(self.game)
        new = self.zip("2026-12-30")
        rename, fail_at = os.rename, 0
        while True:
            fail_at += 1
            calls = 0

            def broken(a, b):
                nonlocal calls
                calls += 1
                if calls == fail_at:
                    raise PermissionError(13, "in use", str(a))
                rename(a, b)
            with mock.patch("os.rename", broken):
                try:
                    found = install.install(new, self.game, "x",
                                            self.trash)
                    self.assertEqual(game.inspect(self.game).version,
                                     "2026-12-30")
                    if "failed" not in found and calls < fail_at:
                        break
                    return
                except install.InstallError:
                    pass
            self.assertEqual(snapshot(self.game), before, fail_at)
        self.assertGreater(fail_at, 15)

    def test_power_cut(self):
        self.old_original()
        before = snapshot(self.game)
        new = self.zip("2026-12-23")
        rename, calls = os.rename, 0

        def cut(a, b):
            nonlocal calls
            calls += 1
            if calls == 8:
                raise KeyboardInterrupt
            rename(a, b)
        with mock.patch("os.rename", cut), self.assertRaises(
                KeyboardInterrupt):
            install.install(new, self.game, "x", self.trash)
        self.assertNotEqual(snapshot(self.game), before)
        self.assertTrue(install.recover(self.game))
        self.assertEqual(snapshot(self.game), before)
        self.assertFalse(install.recover(self.game))

    def test_power_cut_at_every_move(self):
        """Stop install and go_back before and after each single move."""
        class PowerCut(BaseException):
            pass

        rename = os.rename

        def cut_at(number, after):
            seen = 0

            def fake(source, target):
                nonlocal seen
                if not (self.game / ".launcher/moves.txt").exists():
                    return rename(source, target)
                seen += 1
                if seen == number and not after:
                    raise PowerCut
                rename(source, target)
                if seen == number:
                    raise PowerCut
            return mock.patch.object(install.os, "rename", fake)

        self.old_original()
        self.install("2026-12-23")
        write(self.game / "previous_version/data/extra.json", "old only")
        before = snapshot(self.game)
        archive = self.zip("2026-12-30")
        for action in (lambda: install.go_back(self.game),
                       lambda: install.install(archive, self.game,
                                               "2026-12-30", self.trash)):
            for after in (False, True):
                cuts = 0
                while True:
                    try:
                        with cut_at(cuts + 1, after):
                            action()
                    except PowerCut:
                        cuts += 1
                        self.assertTrue(install.recover(self.game))
                        self.assertEqual(snapshot(self.game), before)
                    else:
                        break
                self.assertGreater(cuts, 8)
                install.go_back(self.game)
                self.assertEqual(
                    game.inspect(self.game).version, "2026-12-23")
                before = snapshot(self.game)

    def test_running_game(self):
        self.old_original()
        self.install("2026-12-23")
        with mock.patch.object(install, "is_running", return_value=True):
            for job in (lambda: self.install("2026-12-23"),
                        lambda: install.go_back(self.game)):
                with self.assertRaises(install.InstallError):
                    job()

    def test_folder_check(self):
        self.assertTrue(install.check_folder(Path.home()))
        self.assertTrue(install.check_folder(Path("C:/")))
        self.assertFalse(install.check_folder(self.temp / "new"))
        write(self.temp / "photos/a.png")
        self.assertTrue(install.check_folder(self.temp / "photos"))
        self.old_original()
        self.assertFalse(install.check_folder(self.game))

    def test_dev_build_is_unknown(self):
        write(self.game / game.EXE, "xx cdc-2026-12-23-6-g600b6c9073 xx")
        self.assertEqual(game.inspect(self.game).kind, "unknown")


class BackupTest(Base):
    def test_backup_and_restore(self):
        self.old_original()
        made = backups.make(self.game, reason="before_update")
        self.assertTrue(made.name.startswith("auto_"))
        named = backups.make(self.game, name='my: "best" run?')
        self.assertEqual(named.name, "my best run.zip")
        write(self.game / "save/World/#QQ==.sav.zzip", "dead")
        write(self.game / "save/Other/worldoptions.json", "{}")
        backups.restore(self.game, named, self.trash)
        self.assertEqual((self.game / "save/World/#QQ==.sav.zzip")
                         .read_text(), "char")
        self.assertFalse((self.game / "save/Other").exists())
        safety = [b for b in backups.backups(self.game)
                  if b.name.startswith("before_restore")]
        self.assertEqual(len(safety), 1)
        backups.restore(self.game, safety[0].path, self.trash)
        self.assertEqual((self.game / "save/World/#QQ==.sav.zzip")
                         .read_text(), "dead")

    def test_nothing_to_back_up(self):
        self.game.mkdir()
        self.assertIsNone(backups.make(self.game))

    def test_bad_backup_keeps_saves(self):
        self.old_original()
        before = snapshot(self.game)
        bad = self.temp / "x.zip"
        with zipfile.ZipFile(bad, "w") as file:
            file.writestr("other/x", "x")
        with self.assertRaises(ValueError):
            backups.restore(self.game, bad, self.trash)
        self.assertEqual(snapshot(self.game), before)

    def test_prune_keeps_named(self):
        folder = self.game / backups.FOLDER
        for i in range(9):
            write(folder / f"auto_{i}.zip")
            os.utime(folder / f"auto_{i}.zip", (i, i))
        write(folder / "mine.zip")
        os.utime(folder / "mine.zip", (0, 0))
        backups.prune(self.game, 6, self.trash)
        self.assertEqual(sorted(self.trashed),
                         ["auto_0.zip", "auto_1.zip", "auto_2.zip"])


class SoundpackTest(Base):
    def test_install(self):
        path = self.temp / "pack.zip"
        with zipfile.ZipFile(path, "w") as file:
            file.writestr("Pack-main/CoolPack/soundpack.txt", "NAME: Cool")
            file.writestr("Pack-main/CoolPack/a.ogg", "a")
            file.writestr("Pack-main/readme.md", "a")
        target = self.game / "sound"
        self.assertEqual(content.install_soundpack(path, target), ["Cool"])
        self.assertEqual([p.name for p in target.iterdir()], ["CoolPack"])

    def test_evil_zip(self):
        path = self.temp / "pack.zip"
        with zipfile.ZipFile(path, "w") as file:
            file.writestr("P/soundpack.txt", "NAME: P")
            file.writestr("P/../../../evil.txt", "x")
        with self.assertRaises(ValueError):
            content.install_soundpack(path, self.game / "sound")
        self.assertFalse(list(self.temp.rglob("evil.txt")))


if __name__ == "__main__":
    unittest.main()
