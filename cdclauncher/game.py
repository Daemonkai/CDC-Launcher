import os
import re
import shlex
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .paths import clean_start

EXE = "cataclysm-tiles.exe"
WORLD_FILES = {"worldoptions.json", "worldoptions.txt", "master.gsav",
               "master.gsav.zzip"}
OURS = re.compile(rb"cdc-(\d{4}-\d\d-\d\d(?:-\d+)?)(?![\d-]*-g[0-9a-f])")
BLOCK = 4 * 1024 * 1024


@dataclass
class Installed:
    kind: str      # "none", "ours", "original" or "unknown"
    version: str


def version_in_exe(path):
    tail = b""
    with open(path, "rb") as file:
        while block := file.read(BLOCK):
            if found := OURS.search(tail + block):
                return found[1].decode()
            tail = block[-64:]
    return None


def inspect(folder):
    if not folder or not (folder / EXE).is_file():
        return Installed("none", "")
    text = ""
    try:
        text = (folder / "VERSION.txt").read_text(encoding="utf-8",
                                                  errors="replace")
    except OSError:
        pass
    if build := re.search(r"^build number: (\S+)", text, re.M):
        return Installed("original", build[1])
    if version := version_in_exe(folder / EXE):
        return Installed("ours", version)
    return Installed("unknown", "")


def is_running(folder):
    """Windows doesn't let anyone write to an exe while it runs."""
    exe = folder / EXE
    if not exe.is_file():
        return False
    try:
        with open(exe, "r+b"):
            return False
    except PermissionError:
        return True


def count_saves(user_dir):
    worlds = characters = 0
    save = user_dir / "save" if user_dir else None
    if not save or not save.is_dir():
        return 0, 0
    for world in os.scandir(save):
        if not world.is_dir():
            continue
        names = os.listdir(world.path)
        if WORLD_FILES.intersection(names):
            worlds += 1
            characters += len({n.split(".")[0] for n in names
                               if n.startswith("#")
                               and n.endswith((".sav", ".sav.zzip"))})
    return worlds, characters


def launch(folder, user_dir, parameters):
    command = [str(folder / EXE)]
    if user_dir and Path(user_dir) != folder:
        command += ["--userdir", str(user_dir).replace("\\", "/") + "/"]
    command += [p.strip('"') for p in shlex.split(parameters, posix=False)]
    return subprocess.Popen(command, cwd=folder, env=clean_start())
