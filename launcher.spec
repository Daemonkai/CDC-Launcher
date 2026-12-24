# pyinstaller launcher.spec
import re
from pathlib import Path

from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo,
    VarStruct, VSVersionInfo)

VERSION = re.search(r'__version__ = "(.+)"',
                    Path("cdclauncher/__init__.py").read_text())[1]
NUMBERS = tuple(int(n) for n in VERSION.split(".")) + (0,)

info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=NUMBERS, prodvers=NUMBERS),
    kids=[StringFileInfo([StringTable("040904B0", [
        StringStruct("FileDescription", "Director's Cut Launcher"),
        StringStruct("ProductName", "Director's Cut Launcher"),
        StringStruct("FileVersion", VERSION),
        StringStruct("ProductVersion", VERSION)])]),
        VarFileInfo([VarStruct("Translation", [1033, 1200])])])

a = Analysis(
    ["cdclauncher/__main__.py"],
    pathex=["."],
    datas=[("cdclauncher/resources", "cdclauncher/resources"),
           ("LICENSE", ".")],
    excludes=["tkinter", "unittest", "pydoc", "PIL", "numpy",
              "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtPdf",
              "PySide6.QtSvg", "PySide6.QtOpenGL"])

UNUSED = ("opengl32sw", "qt6pdf", "qt6qml", "qt6quick", "qt6svg",
          "qt6virtualkeyboard", "qt6opengl", "translations",
          "qdirect2d", "qminimal", "qoffscreen", "qtga", "qtiff", "qwbmp",
          "qwebp", "qicns", "qpdf", "qtuiotouch", "qsvg", "networkinformation")
a.binaries = [b for b in a.binaries
              if not any(u in b[0].lower() for u in UNUSED)]
a.datas = [d for d in a.datas if "translations" not in d[0].lower()]

pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas,
          name="CDC-Launcher", icon="cdclauncher/resources/launcher.ico",
          version=info, console=False, upx=False)
