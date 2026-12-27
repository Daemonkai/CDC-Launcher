# Director's Cut Launcher

Installs, updates and starts [Cataclysm: Director's Cut](https://github.com/Daemonkai/Cataclysm-DC) on Windows.

- Shows what changed in each version, both in Director's Cut and in the original game.
- Updates keep saves, settings, custom mods, tilesets, soundpacks and fonts.
- The previous version stays in `previous_version` and can be restored.
- Edited official files are found and copied to `modified_files` before an update replaces them.
- Mods can be turned on and off in existing worlds, with a backup first.
- Save backups, by hand or automatic.
- Shows the game on Discord while it runs. Can be switched off.
- Updates itself with one click. If GitHub's API doesn't answer, it asks the website.
- Can switch an existing folder of the original game to Director's Cut.

## Install

Download `CDC-Launcher.exe` from the [releases](https://github.com/Daemonkai/CDC-Launcher/releases) and put it in any folder. There is nothing to set up.

Settings and the log are in `%LOCALAPPDATA%\Directors Cut Launcher`.

## Build

Needs Python 3.13.

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m cdclauncher
.venv\Scripts\python -m unittest
.venv\Scripts\pyinstaller launcher.spec
```

The last command writes `dist\CDC-Launcher.exe`. `tools\make_art.py` draws the icon and the headlines. It needs Pillow, the font Rockwell Condensed and a folder of the game.

## Release

The tag is `v<version>`. Attach `CDC-Launcher.exe`, then `release.json`, which the launcher reads when the API doesn't answer. Releases of the game need the same file.

```
gh api repos/Daemonkai/CDC-Launcher/releases/latest --jq "{tag_name, html_url, body, assets: [.assets[] | {name, browser_download_url, size, digest}]}" > release.json
gh release upload v<version> release.json
```

## Credits

Based on the [Kitten CDDA Launcher](https://github.com/Fris0uman/CDDA-Game-Launcher) by Fris0uman, which continues the [CDDA Game Launcher](https://github.com/remyroy/CDDA-Game-Launcher) by Rémy Roy.

The background picture is a loading screen of [Cataclysm: Dark Days Ahead](https://github.com/CleverRaven/Cataclysm-DDA), CC BY-SA 3.0.

The code has the [MIT license](LICENSE).
