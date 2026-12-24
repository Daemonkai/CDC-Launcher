"""Finds official data files that were edited, and saves copies of them."""
import hashlib
import json
import os
import re
import shutil
import zlib
from concurrent.futures import ThreadPoolExecutor

from . import GAME_REPO, UPSTREAM_REPO
from .game import inspect
from .net import Cancelled, DownloadError, get_json
from .paths import cache_dir

MANIFEST = "launcher.json"
SAVED = "modified_files"
SKIP = ("data/sound/", "data/font/", "data/cache/", "data/credits/")


def crc(data):
    return f"{zlib.crc32(data):08x}"


def blob(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def matches(data, wanted):
    if len(wanted) == 8:
        return crc(data) == wanted
    return wanted in (blob(data), blob(data.replace(b"\r\n", b"\n")))


def read_manifest(folder):
    try:
        return json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def official_files(folder):
    """Path and checksum of each official data file of this version."""
    if files := read_manifest(folder).get("files"):
        return files
    installed = inspect(folder)
    if installed.kind == "ours":
        repo, ref = GAME_REPO, f"cdc-{installed.version}"
    elif installed.kind == "original":
        text = (folder / "VERSION.txt").read_text("utf-8", "replace")
        found = re.search(r"^commit sha: ([0-9a-f]{40})\b", text, re.M)
        if not found:
            return None
        repo, ref = UPSTREAM_REPO, found[1]
    else:
        return None
    saved = cache_dir() / f"files-{ref}.json"
    try:
        return json.loads(saved.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    try:
        tree = get_json(f"/repos/{repo}/git/trees/{ref}:data?recursive=1", 60)
    except DownloadError:
        return None
    if tree.get("truncated"):
        return None
    files = {f"data/{e['path']}": e["sha"] for e in tree["tree"]
             if e["type"] == "blob"}
    saved.write_text(json.dumps(files), encoding="utf-8")
    return files


def official_mods(files):
    """Folder names of the mods that come with the game."""
    return {f.split("/")[2] for f in files
            if f.startswith("data/mods/") and f.count("/") > 2}


def candidates(folder, files):
    """Every data file on disk that is official, or sits next to one."""
    mods = official_mods(files)
    for root, dirs, names in os.walk(folder / "data"):
        base = os.path.relpath(root, folder).replace("\\", "/") + "/"
        dirs[:] = [d for d in dirs if not (base + d + "/").startswith(SKIP)
                   and not (base == "data/mods/" and d not in mods)]
        if base in ("data/", "data/mods/"):
            names = [n for n in names if base + n in files]
        for name in names:
            yield base + name


def find(folder, progress=lambda *a: None, cancelled=lambda: False):
    """Edited or added files, or None if this version can't be checked."""
    files = official_files(folder)
    if not files:
        return None
    key = hashlib.sha1(str(folder).lower().encode()).hexdigest()[:12]
    memo = cache_dir() / f"scan-{key}.json"
    try:
        known = json.loads(memo.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        known = {}
    names = list(candidates(folder, files))
    seen = {}

    def edited(name):
        if cancelled():
            raise Cancelled
        wanted = files.get(name)
        if wanted is None:
            return name
        path = folder / name
        info = path.stat()
        stamp = [info.st_size, info.st_mtime_ns, wanted]
        if known.get(name) != stamp:
            if not matches(path.read_bytes(), wanted):
                return name
        seen[name] = stamp
        return None

    found = []
    with ThreadPoolExecutor(6) as pool:
        for i, name in enumerate(pool.map(edited, names)):
            if name:
                found.append(name)
            if i % 200 == 0:
                progress("Checking for modified files", i, len(names))
    memo.write_text(json.dumps(seen), encoding="utf-8")
    if len(names) > 1000 and len(found) > len(names) / 2:
        return None
    return sorted(found)


def save(folder, user_dir, names, version):
    """Copy edited files to modified_files. Returns that folder."""
    target = user_dir / SAVED / (version or "unknown")
    for name in names:
        source, copy = folder / name, target / name
        if copy.is_file() and copy.read_bytes() == source.read_bytes():
            continue
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, copy)
    return target


def group(names):
    """Names of the changed mods, and "Base game" for everything else."""
    found = []
    for name in names:
        parts = name.split("/")
        found.append(parts[2] if parts[1] == "mods" else "Base game")
    return sorted(set(found), key=str.lower)
