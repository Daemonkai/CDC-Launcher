import json
import shutil
import tempfile
import unittest
from pathlib import Path

from cdclauncher import worlds


def write(path, text=""):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def modinfo(ident, needs=("dda",), **more):
    return json.dumps([{"type": "MOD_INFO", "id": ident,
                        "name": ident.title(), "dependencies": list(needs),
                        **more}])


class WorldsTest(unittest.TestCase):
    def setUp(self):
        self.game = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.game, True)
        for text in (modinfo("dda", (), core=True), modinfo("food"),
                     modinfo("magic", ["dda", "food"]),
                     modinfo("sorcerer", ["dda", "magic"],
                             conflicts=["xedra"]),
                     modinfo("xedra", ["food"]),
                     modinfo("broken", ["gone"]),
                     modinfo("round", ["trip"]), modinfo("trip", ["round"])):
            name = json.loads(text)[0]["id"]
            write(self.game / "data/mods" / name / "modinfo.json", text)
        write(self.game / "mods/tweaks/modinfo.json", modinfo("tweaks"))
        write(self.game / "mods/pack/inside/modinfo.json", modinfo("inside"))
        self.mods = worlds.installed(self.game, self.game)

    def world(self, name, text):
        write(self.game / "save" / name / "worldoptions.json")
        write(self.game / "save" / name / "mods.json", text)
        return next(w for w in worlds.worlds(self.game) if w.name == name)

    def test_finds_mods(self):
        self.assertEqual({m.ident for m in self.mods.values() if m.own},
                         {"tweaks", "inside"})
        self.assertTrue(self.mods["dda"].core)
        self.assertEqual(self.mods["magic"].needs, ["dda", "food"])
        mods = worlds.installed(self.game, self.game, {"dda", "food"})
        self.assertTrue(mods["magic"].own)
        self.assertFalse(mods["food"].own)

    def test_reads_worlds(self):
        self.assertEqual(worlds.worlds(self.game), [])
        self.assertEqual(self.world("A", '["dda",\n"food",\n]').mods,
                         ["dda", "food"])
        self.assertEqual(self.world("A", '\ufeff["dda", "dda"]').mods,
                         ["dda"])
        for text in ("", '["dda" "food"]', "{}", "[1]"):
            self.assertIsNone(self.world("B", text).mods)
        write(self.game / "save/C/master.gsav")
        write(self.game / "save/not a world/mods.json", '["dda"]')
        write(self.game / "save/C/#abc.sav")
        self.assertEqual([(w.name, w.mods) for w in worlds.worlds(self.game)],
                         [("C", ["dda"]), ("A", ["dda"]), ("B", None)])

    def test_turn_on(self):
        on = worlds.turn_on
        self.assertEqual(on("tweaks", ["dda", "old"], self.mods),
                         ["dda", "old", "tweaks"])
        self.assertEqual(on("sorcerer", ["dda"], self.mods),
                         ["dda", "food", "magic", "sorcerer"])
        self.assertEqual(on("old", ["dda"], self.mods), ["dda", "old"])
        for ident, active, text in (
                ("broken", ["dda"], "Broken needs a mod that is not "
                                    "installed: gone"),
                ("round", ["dda"], "needs itself"),
                ("xedra", ["dda", "sorcerer"], "together with Sorcerer"),
                ("sorcerer", ["dda", "xedra"], "together with Xedra")):
            with self.assertRaisesRegex(worlds.ModError, text):
                on(ident, active, self.mods)

    def test_turn_off(self):
        active = ["dda", "food", "magic", "tweaks", "old", "sorcerer"]
        self.assertEqual(worlds.turn_off("food", active, self.mods),
                         ["dda", "tweaks", "old"])
        self.assertEqual(worlds.turn_off("old", active, self.mods),
                         [m for m in active if m != "old"])
        self.assertEqual(active[4], "old")

    def test_save_looks_like_the_game(self):
        world = self.world("A", '["dda"]')
        worlds.save(world, ["dda", "tweaks"])
        self.assertEqual((world.path / "mods.json").read_bytes(),
                         b'[\n  "dda",\n  "tweaks"\n]')
        self.assertEqual(sorted(p.name for p in world.path.iterdir()),
                         ["mods.json", "worldoptions.json"])


if __name__ == "__main__":
    unittest.main()
