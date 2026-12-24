import os
import subprocess

from .net import DownloadError, download
from .paths import clean_start, launcher_exe


def clean_up():
    exe = launcher_exe()
    if exe:
        try:
            exe.with_name(exe.name + ".old").unlink(missing_ok=True)
        except OSError:
            pass


def replace(update, progress, cancelled):
    """Download the new launcher and put it in place of this one."""
    version, url, size, sha256 = update
    if not sha256:
        raise DownloadError("No checksum for this download.")
    exe = launcher_exe()
    new, old = (exe.with_name(exe.name + end) for end in (".new", ".old"))
    download(url, new, size, sha256,
             lambda a, b: progress("Downloading", a, b), cancelled)
    old.unlink(missing_ok=True)
    os.rename(exe, old)
    try:
        os.rename(new, exe)
    except OSError:
        os.rename(old, exe)
        raise
    return exe


def restart(exe):
    subprocess.Popen([str(exe)], cwd=exe.parent, env=clean_start())
