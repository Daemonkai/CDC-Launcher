import json
import re
import shutil
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from .net import Cancelled


@dataclass
class Mod:
    ident: str
    name: str
    description: str
    path: Path
    needs: list = field(default_factory=list)
    conflicts: list = field(default_factory=list)
    core: bool = False
    obsolete: bool = False
    own: bool = True


def read_mod(folder):
    try:
        text = (folder / "modinfo.json").read_text(encoding="utf-8-sig")
        data = json.loads(text)
    except (OSError, ValueError):
        return None
    for item in data if isinstance(data, list) else [data]:
        if isinstance(item, dict) and item.get("type") == "MOD_INFO":
            ident = item.get("id") or item.get("ident")
            if ident:
                name, about = item.get("name"), item.get("description")
                return Mod(ident, plain(name) or ident, plain(about), folder,
                           names(item.get("dependencies")),
                           names(item.get("conflicts")),
                           bool(item.get("core")), bool(item.get("obsolete")))
    return None


def names(value):
    return [value] if isinstance(value, str) else list(value or ())


def plain(text):
    if isinstance(text, dict):
        text = text.get("str") or text.get("str_sp")
    if not isinstance(text, str):
        return ""
    return re.sub(r"</?color[^>]*>", "", text)


def folders(path):
    if not path.is_dir():
        return []
    return sorted((p for p in path.iterdir() if p.is_dir()),
                  key=lambda p: p.name.lower())


def mods_in(path):
    return [m for m in map(read_mod, folders(path)) if m]


def copy_folder(source, target):
    """Like copytree, but never leaves half a copy behind."""
    temp = target.with_name(f".{target.name}.new")
    if temp.exists():
        shutil.rmtree(temp)
    shutil.copytree(source, temp)
    temp.rename(target)


def world_mods(user):
    """IDs of the mods that the worlds in this folder use."""
    used = set()
    for file in user.glob("save/*/mods.json"):
        try:
            used.update(json.loads(file.read_text(encoding="utf-8-sig")))
        except (OSError, ValueError, TypeError):
            pass
    return used


def copy_missing_mods(old, folder, user, official=()):
    """Copy mods that the new version doesn't have to the mods folder.
    Official ones that are gone now only stay when a world needs them."""
    have = {m.ident for m in mods_in(folder / "data/mods")}
    have |= {m.ident for m in mods_in(user / "mods")}
    used = world_mods(user)
    copied = []
    for mod in mods_in(old / "data/mods"):
        target = user / "mods" / mod.path.name
        if mod.ident in have or target.exists():
            continue
        if mod.path.name in official and mod.ident not in used:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        copy_folder(mod.path, target)
        have.add(mod.ident)
        copied.append(mod.name)
    return copied


def pack_name(folder, marker):
    """The NAME line in tileset.txt or soundpack.txt."""
    try:
        text = (folder / marker).read_text(encoding="utf-8",
                                           errors="replace")
    except OSError:
        return None
    found = re.search(r"^\s*NAME\s*:?\s*([^#\r\n]+)", text, re.M)
    return found[1].strip() if found else folder.name


def packs_in(path, marker):
    return {name: f for f in folders(path)
            if (name := pack_name(f, marker))}


def copy_missing_folders(old, places, marker, skip=()):
    have = {n for place in places for n in packs_in(place, marker)}
    have |= set(skip)
    copied = []
    for name, folder in packs_in(old, marker).items():
        target = places[0] / folder.name
        if name not in have and not target.exists():
            copy_folder(folder, target)
            copied.append(name)
    return copied


def copy_missing_fonts(old, target, new, skip=()):
    copied = []
    if not old.is_dir():
        return copied
    for font in old.iterdir():
        if (font.is_file() and font.name not in skip
                and not (new / font.name).exists()
                and not (target / font.name).exists()):
            target.mkdir(exist_ok=True)
            shutil.copy2(font, target / font.name)
            copied.append(font.name)
    return copied


def install_soundpack(archive, target, progress=lambda *a: None,
                      cancelled=lambda: False):
    """Unpack every soundpack in the zip. Returns their names."""
    names = []
    with zipfile.ZipFile(archive) as file:
        entries = [e for e in file.infolist() if not e.is_dir()]
        roots = [e.filename.rpartition("/")[0] for e in entries
                 if e.filename.rpartition("/")[2] == "soundpack.txt"]
        if not roots:
            raise ValueError("No soundpack found in this download.")
        for root in roots:
            prefix = root + "/" if root else ""
            folder = target / (root.rpartition("/")[2] or archive.stem)
            temp = target / f".{folder.name}.new"
            if temp.exists():
                shutil.rmtree(temp)
            inside = [e for e in entries if e.filename.startswith(prefix)]
            total = sum(e.file_size for e in inside)
            done = 0
            try:
                for entry in inside:
                    if cancelled():
                        raise Cancelled
                    path = (temp / entry.filename[len(prefix):]).resolve()
                    if not path.is_relative_to(temp.resolve()):
                        raise ValueError("Unsafe file paths in this zip.")
                    path.parent.mkdir(parents=True, exist_ok=True)
                    with file.open(entry) as src, open(path, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                    done += entry.file_size
                    progress("Unpacking", done, total)
                if folder.exists():
                    shutil.rmtree(folder)
                temp.rename(folder)
            finally:
                shutil.rmtree(temp, ignore_errors=True)
            names.append(pack_name(folder, "soundpack.txt"))
    return names
