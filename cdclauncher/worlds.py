"""The mod lists of the worlds. The game itself has no menu to change them."""
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

from .content import read_mod
from .game import WORLD_FILES

FILE = "mods.json"
CORE = "dda"


class ModError(Exception):
    pass


@dataclass
class World:
    path: Path
    mods: list | None      # None if the file is damaged
    played: float

    @property
    def name(self):
        return self.path.name


def read_list(folder):
    try:
        text = (folder / FILE).read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return [CORE]
    except (OSError, ValueError):
        return None
    try:
        # the game doesn't mind a comma after the last one
        mods = json.loads(re.sub(r",\s*]\s*$", "]", text))
    except ValueError:
        return None
    if not isinstance(mods, list) or not all(isinstance(m, str)
                                             for m in mods):
        return None
    return list(dict.fromkeys(mods))


def worlds(user):
    """All worlds, the one played last comes first."""
    save = user / "save" if user else None
    if not save or not save.is_dir():
        return []
    found = []
    for folder in save.iterdir():
        if not folder.is_dir():
            continue
        files = {e.name: e for e in os.scandir(folder)}
        if not WORLD_FILES.intersection(files):
            continue
        times = [e.stat().st_mtime for n, e in files.items()
                 if n.startswith("#") and n.endswith((".sav", ".sav.zzip"))]
        found.append(World(folder, read_list(folder),
                           max(times, default=0)))
    return sorted(found, key=lambda w: (-w.played, w.name.lower()))


def installed(game, user, official=()):
    """Every mod the game would find, by ID. official: folder names of the
    game's mods, if known. Players can put their own into data/mods too."""
    found = {}
    for place, own in ((user / "mods" if user else None, True),
                       (game / "data/mods" if game else None, False)):
        if not place or not place.is_dir():
            continue
        for file in sorted(place.rglob("modinfo.json")):
            mod = read_mod(file.parent)
            if mod and mod.ident not in found:
                mod.own = own or bool(official and mod.path.name
                                      not in official)
                found[mod.ident] = mod
    return found


def title(ident, mods):
    return mods[ident].name if ident in mods else ident


def turn_on(ident, active, mods):
    """The new list with this mod and everything it needs."""
    new = list(active)

    def add(name, asked_by=()):
        if name in new:
            return
        if name not in mods:
            if not asked_by:
                new.append(name)
                return
            raise ModError(f"{title(asked_by[-1], mods)} needs a mod that is "
                           f"not installed: {name}")
        if name in asked_by:
            raise ModError(f"{title(name, mods)} needs itself.")
        mod = mods[name]
        for other in new:
            if other in mod.conflicts or (
                    other in mods and name in mods[other].conflicts):
                raise ModError(f"{mod.name} does not work together with "
                               f"{title(other, mods)}.")
        for need in mod.needs:
            add(need, (*asked_by, name))
        new.append(name)
    add(ident)
    return new


def turn_off(ident, active, mods):
    """The new list without this mod and everything that needs it."""
    gone, before = {ident}, 0
    while before != len(gone):
        before = len(gone)
        gone |= {m for m in active
                 if m in mods and gone.intersection(mods[m].needs)}
    return [m for m in active if m not in gone]


def save(world, mods):
    file = world.path / FILE
    temp = file.with_suffix(".tmp")
    temp.write_text(json.dumps(mods, indent=2, ensure_ascii=False),
                    encoding="utf-8", newline="\n")
    os.replace(temp, file)
