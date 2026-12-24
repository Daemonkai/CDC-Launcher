import ctypes
import os
import sys
from pathlib import Path


def resource(name):
    return Path(__file__).resolve().parent / "resources" / name


def data_dir():
    base = os.environ.get("LOCALAPPDATA") or Path.home()
    path = Path(base) / "Directors Cut Launcher"
    path.mkdir(parents=True, exist_ok=True)
    return path


def cache_dir():
    path = data_dir() / "cache"
    path.mkdir(exist_ok=True)
    return path


def launcher_exe():
    """The launcher's own exe, or None when it runs from source."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve()
    return None


def clean_start():
    """Environment for programs started from here. Without this they'd look
    for DLLs in the temporary folder of the one-file exe."""
    if launcher_exe():
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("_PYI", "_MEI"))}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


def default_game_dir():
    exe = launcher_exe()
    base = exe.parent if exe else Path.home() / "Documents"
    return base / "Cataclysm Directors Cut"
