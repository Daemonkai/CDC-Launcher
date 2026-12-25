import json
import os
import sqlite3
from pathlib import Path

from .paths import data_dir

DEFAULTS = {
    "game_dir": "",
    "user_dir": "",
    "parameters": "",
    "keep_open": False,
    "discord": True,
    "check_updates": True,
    "backup_before_launch": False,
    "backup_after_game": False,
    "backup_before_update": True,
    "max_auto_backups": 6,
    "keep_previous": True,
    "news_filter": "all",
    "window": None,
}


class Settings:
    def __init__(self, path=None):
        self.path = path or data_dir() / "settings.json"
        self.values = dict(DEFAULTS)
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = {}
        if isinstance(saved, dict):
            self.values.update({k: v for k, v in saved.items()
                                if k in DEFAULTS})

    def __getitem__(self, name):
        return self.values[name]

    def __setitem__(self, name, value):
        if self.values[name] == value:
            return
        self.values[name] = value
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps(self.values, indent=2), encoding="utf-8")
        os.replace(temp, self.path)

    @property
    def game_dir(self):
        return Path(self["game_dir"]) if self["game_dir"] else None

    @property
    def user_dir(self):
        """Where saves, settings and own mods are."""
        return Path(self["user_dir"]) if self["user_dir"] else self.game_dir


def kitten_game_dir():
    """The folder Kitten CDDA Launcher used, if it's installed."""
    db = (Path(os.environ.get("LOCALAPPDATA", ""))
          / "CDDA Game Launcher/configs.db")
    if not db.is_file():
        return None
    try:
        con = sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True)
        try:
            row = con.execute("select value from config_value "
                              "where name = 'game_directory'").fetchone()
        finally:
            con.close()
    except sqlite3.Error:
        return None
    if row and (Path(row[0]) / "cataclysm-tiles.exe").is_file():
        return Path(row[0])
    return None
