import http.server
import os
import threading
from unittest import mock

from cdclauncher import net, releases

from .test_install import Base

DATA = bytes(range(256)) * 4000


class Handler(http.server.BaseHTTPRequestHandler):
    cut = False

    def do_GET(self):
        start = 0
        if "Range" in self.headers:
            start = int(self.headers["Range"][6:-1])
        self.send_response(206 if start else 200)
        self.send_header("Content-Length", str(len(DATA) - start))
        self.end_headers()
        end = len(DATA) // 2 if Handler.cut else len(DATA)
        self.wfile.write(DATA[start:end])

    def log_message(self, *args):
        pass


def release(version, news=True, **more):
    name = f"cataclysm-directors-cut-{version}-windows-x64.zip"
    assets = [{"name": name, "size": 5, "browser_download_url": "zip",
               "digest": "sha256:ab"}]
    if news:
        assets.append({"name": "whats-new.json", "size": 5,
                       "browser_download_url": f"news-{version}"})
    return {"tag_name": f"cdc-{version}", "assets": assets, "body": "x",
            "html_url": "page"} | more


class ReleaseTest(Base):
    def setUp(self):
        super().setUp()
        env = mock.patch.dict(os.environ, LOCALAPPDATA=str(self.temp))
        env.start()
        self.addCleanup(env.stop)

    def test_parse(self):
        found = releases.parse([
            release("2026-12-23"), release("2027-01-02", news=False),
            release("2026-12-30"), release("2027-02-01", draft=True),
            {"tag_name": "cdc-2027-03-01", "assets": []}, {"tag_name": "x"}])
        self.assertEqual([r.version for r in found],
                         ["2027-01-02", "2026-12-30", "2026-12-23"])
        self.assertEqual(found[1].sha256, "ab")
        self.assertIsNone(found[0].news_url)

    def test_news_of_every_version(self):
        found = releases.parse([
            release("2026-12-23"), release("2026-12-28", news=False),
            release("2026-12-30"), release("2027-01-06")])

        def reply(url):
            if url == "news-2026-12-30":
                raise net.DownloadError("offline")
            return {"ours": [url], "prs": []}
        with mock.patch.object(releases, "get_json", side_effect=reply):
            self.assertEqual(releases.news(found), [
                ("2027-01-06", ["news-2027-01-06"], []),
                ("2026-12-23", ["news-2026-12-23"], [])])

    def test_offline_uses_saved_list(self):
        with mock.patch.object(releases, "get_json",
                               return_value=[release("2026-12-23")]):
            self.assertEqual(len(releases.fetch()[0]), 1)
        with mock.patch.object(releases, "get_json",
                               side_effect=net.DownloadError("offline")):
            found, error = releases.fetch()
        self.assertEqual((len(found), error), (1, "offline"))

    def answers(self, api, site):
        """What the API and the website reply. Texts are errors."""
        def reply(url):
            data = site if url.startswith("https://github.com/") else api
            if isinstance(data, str):
                raise net.DownloadError(data)
            return data
        return mock.patch.object(releases, "get_json", side_effect=reply)

    def test_website_when_the_api_fails(self):
        with self.answers("broken", "missing"):
            self.assertEqual(releases.fetch(), ([], "broken"))
        with self.answers("broken", release("2026-12-23")):
            found, error = releases.fetch()
        self.assertEqual((len(found), error), (1, ""))
        for strange in ("broken", {"message": "no"}, [], [1], None, 5):
            with self.answers(strange, release("2026-12-30")):
                found, error = releases.fetch()
            self.assertEqual(([r.version for r in found], error),
                             (["2026-12-30", "2026-12-23"], ""))
        with self.answers([], "missing"):
            found, error = releases.fetch()
        self.assertEqual((len(found), error), (2, "No releases found."))

    def test_launcher_update(self):
        def launcher(version, **more):
            return {"tag_name": f"v{version}", "assets": [
                {"name": "release.json"},
                {"name": "CDC-Launcher.exe", "size": 5, "digest": "sha256:ab",
                 "browser_download_url": "exe"} | more]}
        new, update = launcher("99.0"), ("99.0", "exe", 5, "ab")
        for api, site in ((new, "missing"), ("broken", new), ({}, new),
                          (launcher("99.0", digest=None), new),
                          ({"tag_name": "v99.0", "assets": []}, new)):
            with self.answers(api, site):
                self.assertEqual(releases.launcher_update(), update)
        with self.answers(launcher("1.0.0"), new):
            self.assertIsNone(releases.launcher_update())
        for api, text in (("broken", "broken"), ({}, "Unknown answer")):
            with self.answers(api, "missing"), \
                    self.assertRaisesRegex(net.DownloadError, text):
                releases.launcher_update()


class DownloadTest(Base):
    def setUp(self):
        super().setUp()
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0),
                                                      Handler)
        threading.Thread(target=self.server.serve_forever,
                         daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_port}/game.zip"
        self.target = self.temp / "game.zip"
        sha = self.temp / "sha"
        sha.write_bytes(DATA)
        self.sha = net.file_sha256(sha)

    def test_resume(self):
        Handler.cut = True
        with self.assertRaises(net.DownloadError):
            net.download(self.url, self.target, len(DATA), self.sha)
        Handler.cut = False
        self.assertFalse(self.target.exists())
        seen = []
        net.download(self.url, self.target, len(DATA), self.sha,
                     lambda done, total: seen.append(done))
        self.assertGreater(seen[0], len(DATA) // 2)
        self.assertEqual(self.target.read_bytes(), DATA)

    def test_wrong_checksum(self):
        with self.assertRaises(net.DownloadError):
            net.download(self.url, self.target, len(DATA), "0" * 64)
        self.assertEqual(list(self.temp.glob("game.zip*")), [])

    def test_cancel(self):
        with self.assertRaises(net.Cancelled):
            net.download(self.url, self.target, len(DATA), self.sha,
                         cancelled=lambda: True)
        self.assertFalse(self.target.exists())

    def test_json(self):
        with self.assertRaises(net.DownloadError):
            net.get_json("http://127.0.0.1:9/", 2)
