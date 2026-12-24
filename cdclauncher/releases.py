import json
import re
from dataclasses import dataclass

from . import GAME_REPO, LAUNCHER_REPO, __version__
from .net import DownloadError, get_json
from .paths import cache_dir

TAG = re.compile(r"^cdc-(\d{4}-\d\d-\d\d(?:-\d+)?)$")
GAME_ZIP = re.compile(r"^cataclysm-directors-cut-[\d-]+-windows-x64\.zip$")


@dataclass
class Release:
    version: str
    url: str
    size: int
    sha256: str | None
    news_url: str | None
    page: str
    notes: str


def sha256_of(asset):
    kind, _, value = (asset.get("digest") or "").partition(":")
    return value if kind == "sha256" else None


def parse(data):
    found = []
    for item in data:
        tag = TAG.match(item.get("tag_name") or "")
        if not tag or item.get("draft"):
            continue
        assets = {a["name"]: a for a in item.get("assets", [])}
        game = next((a for n, a in assets.items() if GAME_ZIP.match(n)), None)
        if not game:
            continue
        news = assets.get("whats-new.json")
        found.append(Release(
            tag[1], game["browser_download_url"], game["size"],
            sha256_of(game), news and news["browser_download_url"],
            item.get("html_url", ""), item.get("body") or ""))
    return sorted(found, key=lambda r: version_key(r.version), reverse=True)


def version_key(version):
    return [int(n) for n in re.findall(r"\d+", version)]


def fetch():
    """All releases, newest first, and an error text if we're offline."""
    saved = cache_dir() / "releases.json"
    try:
        data = get_json(f"/repos/{GAME_REPO}/releases?per_page=30")
        saved.write_text(json.dumps(data), encoding="utf-8")
        return parse(data), ""
    except DownloadError as error:
        try:
            data = json.loads(saved.read_text(encoding="utf-8"))
            return parse(data), str(error)
        except (OSError, ValueError):
            return [], str(error)


def news_of(release):
    if not release.news_url:
        return None
    saved = cache_dir() / f"whats-new-{release.version}.json"
    try:
        return json.loads(saved.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    try:
        data = get_json(release.news_url)
    except DownloadError:
        return None
    saved.write_text(json.dumps(data), encoding="utf-8")
    return data


def news_since(releases, installed):
    """What changed after the installed version. Without one, or when it's up
    to date, the newest release."""
    wanted = [r for r in releases if installed
              and version_key(r.version) > version_key(installed)]
    ours, prs = [], {}
    for release in wanted or releases[:1]:
        data = news_of(release)
        if not data:
            continue
        ours += data.get("ours", [])
        prs.update({p["pr"]: p for p in data.get("prs", [])})
    return ours, sorted(prs.values(), key=lambda p: (p["date"], p["pr"]),
                        reverse=True)


def launcher_update():
    """The newest launcher as (version, url, size, sha256), if it's newer."""
    try:
        data = get_json(f"/repos/{LAUNCHER_REPO}/releases/latest")
    except DownloadError:
        return None
    version = (data.get("tag_name") or "").lstrip("v")
    if not re.fullmatch(r"\d+(\.\d+)+", version):
        return None
    if version_key(version) <= version_key(__version__):
        return None
    for asset in data.get("assets", []):
        if asset["name"].lower().endswith(".exe"):
            return (version, asset["browser_download_url"], asset["size"],
                    sha256_of(asset))
    return None
