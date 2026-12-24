"""Installs and updates the game.

An update only swaps the program files. Saves, settings, mods, backups and
everything we don't know stay where they are.
"""
import json
import os
import re
import shutil
import zipfile
from pathlib import Path

from .changes import MANIFEST, SAVED, read_manifest
from .content import (copy_missing_folders, copy_missing_fonts,
                      copy_missing_mods, mods_in, packs_in)
from .game import EXE, is_running
from .net import Cancelled
from .paths import launcher_exe

PREVIOUS = "previous_version"
WORK = ".launcher"
PLAN = "moves.txt"
USER = {"save", "config", "mods", "templates", "memorial", "graveyard",
        "achievements", "save_backups", "sound", "font", SAVED, PREVIOUS,
        WORK}
PROGRAM_DIRS = {"data", "doc", "gfx", "lang", "cache"}
PROGRAM_FILES = re.compile(
    r"cataclysm.*\.(exe|pdb)|json_formatter\.exe|zzip\.exe|.*\.dll|"
    r"license.*\.txt|readme.*\.(md|txt)|version\.txt|launcher\.json", re.I)


class InstallError(Exception):
    pass


def is_program(name, new=()):
    if name.lower() in USER:
        return False
    return (name in new or name.lower() in PROGRAM_DIRS
            or bool(PROGRAM_FILES.fullmatch(name)))


def program_entries(folder, new=()):
    exe = launcher_exe()
    return [e for e in folder.iterdir()
            if is_program(e.name, new) and e.resolve() != exe]


def check_folder(folder):
    """Say why we shouldn't install here, or return an empty text."""
    folder = Path(folder)
    if not folder.is_absolute():
        return "Full folder path required."
    bad = [Path.home(), Path.home() / "Desktop", Path.home() / "Documents",
           Path.home() / "Downloads"]
    bad += [Path(os.environ[v]) for v in ("WINDIR", "PROGRAMFILES",
            "PROGRAMFILES(X86)", "APPDATA", "LOCALAPPDATA")
            if v in os.environ]
    if folder.parent == folder or folder in bad:
        return "System folder. Select a separate folder for the game."
    if folder.is_dir() and not (folder / EXE).is_file():
        exe = launcher_exe()
        inside = [e.name for e in folder.iterdir()
                  if e.name not in USER and e.resolve() != exe]
        if inside:
            return "Folder not empty. Select an empty folder."
    return ""


def move_all(folder, moves):
    """Do all moves, or none of them, even if the power goes out."""
    plan = folder / WORK / PLAN
    try:
        with open(plan, "w", encoding="utf-8") as file:
            def note(data):
                file.write(json.dumps(data) + "\n")
                file.flush()
                os.fsync(file.fileno())
            note([[str(a), str(b)] for a, b in moves])
            for i, (source, target) in enumerate(moves):
                note(i)
                os.rename(source, target)
    except OSError as error:
        recover(folder)
        if not error.filename:
            raise
        raise InstallError(
            f"File in use: {Path(error.filename).name}. Close the game and "
            "any window using its folder, then try again. "
            "No files changed.") from error
    plan.unlink()


def recover(folder):
    """Undo moves that were cut off. Returns True if there were any."""
    plan = folder / WORK / PLAN
    if not plan.is_file():
        return False
    # a line without its end was never finished, so its move never started
    lines = plan.read_text("utf-8").split("\n")[:-1]
    moves = json.loads(lines[0]) if lines else []
    for source, target in reversed(moves[:len(lines) - 1]):
        if os.path.exists(target) and not os.path.exists(source):
            os.makedirs(os.path.dirname(source), exist_ok=True)
            os.rename(target, source)
    plan.unlink()
    return True


def throw_away(folder, older, trash):
    """The version before the previous one. Keep it if there's no trash."""
    if trash(older):
        return
    number = 1
    while (folder / f"{PREVIOUS}_{number}").exists():
        number += 1
    older.rename(folder / f"{PREVIOUS}_{number}")


def extract(archive, target, progress, cancelled):
    try:
        with zipfile.ZipFile(archive) as file:
            entries = file.infolist()
            total = sum(e.file_size for e in entries)
            if shutil.disk_usage(target.parent).free < total * 1.1:
                raise InstallError(
                    f"Not enough disk space. {total / 2**30:.1f} GB needed.")
            done = 0
            for entry in entries:
                if cancelled():
                    raise Cancelled
                file.extract(entry, target)
                done += entry.file_size
                progress("Unpacking", done, total)
    except zipfile.BadZipFile as error:
        raise InstallError("Download damaged. Try again.") from error
    if not (target / EXE).is_file() or not (target / "data").is_dir():
        raise InstallError("No game found in this download.")


def write_manifest(archive, new, version):
    """Remember what came with this version. It moves along with it."""
    with zipfile.ZipFile(archive) as file:
        files = {e.filename: f"{e.CRC:08x}" for e in file.infolist()
                 if e.filename.startswith("data/") and not e.is_dir()}
    (new / MANIFEST).write_text(json.dumps({
        "version": version,
        "mods": [m.path.name for m in mods_in(new / "data/mods")],
        "tilesets": list(packs_in(new / "gfx", "tileset.txt")),
        "soundpacks": list(packs_in(new / "data/sound", "soundpack.txt")),
        "fonts": [f.rpartition("/")[2] for f in files
                  if f.startswith("data/font/")],
        "files": files}), encoding="utf-8")


def carry_over(folder, user, official=()):
    """Bring back what the player added inside the old program folders."""
    old = folder / PREVIOUS
    known = read_manifest(old)
    jobs = {
        "mods": lambda skip: copy_missing_mods(
            old, folder, user, skip or official),
        "tilesets": lambda skip: copy_missing_folders(
            old / "gfx", [folder / "gfx"], "tileset.txt", skip),
        "soundpacks": lambda skip: copy_missing_folders(
            old / "data/sound", [user / "sound", folder / "data/sound"],
            "soundpack.txt", skip),
        "fonts": lambda skip: copy_missing_fonts(
            old / "data/font", user / "font", folder / "data/font", skip),
    }
    found = {}
    for kind, job in jobs.items():
        try:
            if names := job(known.get(kind, ())):
                found[kind] = names
        except OSError:
            found.setdefault("failed", []).append(kind)
    return found


def install(archive, folder, version, trash, progress=lambda *a: None,
            cancelled=lambda: False, user=None, official=()):
    """Unpack archive and swap it in. Returns what we carried over.
    official: folders of the old version's own mods, if it can't tell."""
    if is_running(folder):
        raise InstallError("Game still running. Close it first.")
    work, previous = folder / WORK, folder / PREVIOUS
    new, older = work / "new", work / "older"
    try:
        work.mkdir(parents=True, exist_ok=True)
        recover(folder)
        if new.exists():
            shutil.rmtree(new)
        new.mkdir()
    except OSError as error:
        raise InstallError("No write access to this folder. "
                           "Select another folder.") from error
    if older.exists():
        throw_away(folder, older, trash)
    try:
        extract(archive, new, progress, cancelled)
        write_manifest(archive, new, version)
        progress("Replacing files", 0, 0)
        names = {e.name for e in new.iterdir()}
        clash = names & USER
        if clash:
            raise InstallError("Unexpected folders in this download: "
                               f"{', '.join(sorted(clash))}")
        moves = [(new / n, folder / n) for n in sorted(names)]
        old = program_entries(folder, names)
        if old:
            aside = work / "now"
            aside.mkdir(exist_ok=True)
            moves = [(e, aside / e.name) for e in old] + moves
            if previous.exists():
                moves.append((previous, older))
            moves.append((aside, previous))
        move_all(folder, moves)
    finally:
        shutil.rmtree(new, ignore_errors=True)
    if older.exists():
        throw_away(folder, older, trash)
    progress("Restoring custom mods", 0, 0)
    return carry_over(folder, user or folder, official) if old else {}


def can_go_back(folder):
    return bool(folder) and (folder / PREVIOUS / EXE).is_file()


def go_back(folder, user=None):
    """Swap the current version with previous_version."""
    if not can_go_back(folder):
        raise InstallError("No previous version found.")
    if is_running(folder):
        raise InstallError("Game still running. Close it first.")
    old = folder / PREVIOUS
    swap = folder / WORK / "swap"
    if swap.exists() and any(swap.iterdir()):
        raise InstallError(f"Folder not empty: {swap}")
    swap.mkdir(parents=True, exist_ok=True)
    recover(folder)
    back = program_entries(old)
    now = program_entries(folder)
    moves = [(e, swap / e.name) for e in now]
    moves += [(e, folder / e.name) for e in back]
    moves += [(swap / e.name, old / e.name) for e in now]
    move_all(folder, moves)
    swap.rmdir()
    drop_doubles(folder, user or folder)
    if read_manifest(old) or read_manifest(folder):
        carry_over(folder, user or folder)


def drop_doubles(folder, user):
    """The old version may still have a mod in data/mods that we copied to
    mods. The game complains when it finds both."""
    official = {m.ident for m in mods_in(folder / "data/mods")}
    for mod in mods_in(user / "mods"):
        if mod.ident in official:
            target = folder / PREVIOUS / "mods_put_aside" / mod.path.name
            target.parent.mkdir(exist_ok=True)
            if target.exists():
                shutil.rmtree(target)
            shutil.move(mod.path, target)
