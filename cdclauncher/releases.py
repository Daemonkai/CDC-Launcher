import json
import re
from dataclasses import dataclass

from . import GAME_REPO, LAUNCHER_REPO, __version__
from .net import SITE, DownloadError, get_json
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


def ask(repo, path, read):
    """Asks GitHub's API. If that fails, the newest release also has the
    answer attached as a file, and that comes from another server."""
    problem = None
    for url in (f"/repos/{repo}/{path}",
                f"{SITE}/{repo}/releases/latest/download/release.json"):
        try:
            return read(get_json(url))
        except DownloadError as error:
            problem = problem or error
        except (AttributeError, LookupError, TypeError, ValueError):
            problem = problem or DownloadError(
                "Unknown answer from the server.")
    raise problem


def fetch():
    """All releases, newest first, and an error text if we're offline."""
    saved = cache_dir() / "releases.json"
    try:
        old = json.loads(saved.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        old = []

    def read(data):
        if isinstance(data, dict):
            data = [data] + [r for r in old
                             if r["tag_name"] != data["tag_name"]]
        if not (found := parse(data)):
            raise DownloadError("No releases found.")
        saved.write_text(json.dumps(data), encoding="utf-8")
        return found
    try:
        return ask(GAME_REPO, "releases?per_page=30", read), ""
    except DownloadError as error:
        return parse(old), str(error)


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


def news(releases):
    """What changed in each version: (version, our changes, upstream PRs)"""
    found = []
    for release in releases:
        if data := news_of(release):
            found.append((release.version, data.get("ours", []),
                          data.get("prs", [])))
    return found


def launcher_update():
    """The newest launcher as (version, url, size, sha256), if it's newer."""
    def read(data):
        version = data["tag_name"].lstrip("v")
        exe = [a for a in data["assets"]
               if a["name"].lower().endswith(".exe")][0]
        if not re.fullmatch(r"\d+(\.\d+)+", version) or not sha256_of(exe):
            raise ValueError(version)
        return (version, exe["browser_download_url"], exe["size"],
                sha256_of(exe))
    found = ask(LAUNCHER_REPO, "releases/latest", read)
    newer = version_key(found[0]) > version_key(__version__)
    return found if newer else None
