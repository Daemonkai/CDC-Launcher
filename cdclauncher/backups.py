import os
import re
import shutil
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from .net import Cancelled

FOLDER = "save_backups"
# Kitten names its automatic backups like this too
AUTO = re.compile(r"^auto_|^before_restore_", re.I)
PACKED = {".zzip", ".png", ".zip"}


@dataclass
class Backup:
    path: Path
    name: str
    time: float
    size: int
    auto: bool


def backups(user_dir):
    folder = user_dir / FOLDER if user_dir else None
    if not folder or not folder.is_dir():
        return []
    found = []
    for path in folder.glob("*.zip"):
        info = path.stat()
        found.append(Backup(path, path.stem, info.st_mtime, info.st_size,
                            bool(AUTO.match(path.name))))
    return sorted(found, key=lambda b: b.time, reverse=True)


def clean_name(name):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name).strip(" .")
    return name[:100]


def free_path(folder, name):
    path, number = folder / f"{name}.zip", 2
    while path.exists():
        path, number = folder / f"{name} ({number}).zip", number + 1
    return path


def save_files(save):
    """Every file and empty folder as (path, stat or None)."""
    found, todo = [], [save]
    while todo:
        inside = list(os.scandir(todo.pop()))
        for entry in inside:
            if entry.is_dir():
                todo.append(entry.path)
                found.append((Path(entry.path), None))
            else:
                found.append((Path(entry.path), entry.stat()))
    return found


def read_ahead(paths):
    """Read files a few at a time. One by one, the virus scanner makes this
    ten times slower."""
    with ThreadPoolExecutor(8) as pool:
        for i in range(0, len(paths), 64):
            yield from pool.map(Path.read_bytes, paths[i:i + 64])


def make(user_dir, name="", reason="", progress=lambda *a: None,
         cancelled=lambda: False):
    """Zip the save folder. Returns the new file, or None without saves."""
    save = user_dir / "save"
    entries = save_files(save) if save.is_dir() else []
    files = [e for e in entries if e[1]]
    if not files:
        return None
    folder = user_dir / FOLDER
    folder.mkdir(exist_ok=True)
    for left in folder.glob("*.tmp"):
        left.unlink()
    stamp = time.strftime("%Y-%m-%d_%H-%M-%S")
    name = clean_name(name) or (f"auto_{stamp}_{reason}" if reason
                                else f"saves_{stamp}")
    target = free_path(folder, name)
    temp = target.with_suffix(".tmp")
    total, done = sum(info.st_size for _, info in files), 0
    big = [e for e in files if e[1].st_size > 8 * 2**20]
    small = [e for e in files if e[1].st_size <= 8 * 2**20]
    try:
        with zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED,
                             compresslevel=1,
                             strict_timestamps=False) as file:
            for path, info in entries:
                if not info:
                    file.write(path, path.relative_to(user_dir))
            data = read_ahead([path for path, _ in small])
            for path, info in small + big:
                if cancelled():
                    raise Cancelled
                kind = (zipfile.ZIP_STORED if path.suffix in PACKED
                        else zipfile.ZIP_DEFLATED)
                short = path.relative_to(user_dir)
                if info.st_size > 8 * 2**20:
                    file.write(path, short, kind)
                else:
                    head = zipfile.ZipInfo(
                        short.as_posix(),
                        max(time.localtime(info.st_mtime)[:6],
                            (1980, 1, 1, 0, 0, 0)))
                    file.writestr(head, next(data), kind, 1)
                done += info.st_size
                progress("Backing up saves", done, total)
        os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)
    return target


def prune(user_dir, keep, trash):
    for old in [b for b in backups(user_dir) if b.auto][max(keep, 1):]:
        trash(old.path)


def restore(user_dir, backup, trash, progress=lambda *a: None,
            cancelled=lambda: False):
    """Replace the save folder. The current saves are backed up first."""
    work = user_dir / ".launcher"
    new = work / "restore"
    if new.exists():
        shutil.rmtree(new)
    new.mkdir(parents=True)
    try:
        with zipfile.ZipFile(backup) as file:
            entries = [e for e in file.infolist()
                       if e.filename.replace("\\", "/").startswith("save/")]
            if not entries:
                raise ValueError("No saves in this backup.")
            total, done = sum(e.file_size for e in entries), 0
            for entry in entries:
                if cancelled():
                    raise Cancelled
                file.extract(entry, new)
                done += entry.file_size
                progress("Unpacking backup", done, total)
        make(user_dir, name=time.strftime("before_restore_%Y-%m-%d_%H-%M-%S"),
             progress=progress, cancelled=cancelled)
        save, old = user_dir / "save", work / f"old_save_{time.time_ns()}"
        if save.exists():
            save.rename(old)
        try:
            (new / "save").rename(save)
        except OSError:
            if old.exists():
                old.rename(save)
            raise
        if old.exists():
            trash(old)
    finally:
        shutil.rmtree(new, ignore_errors=True)
