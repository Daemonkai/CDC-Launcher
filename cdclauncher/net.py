import errno
import functools
import hashlib
import json
import os
import ssl
import time
import urllib.error
import urllib.request
from http.client import HTTPException

from . import __version__

API = os.environ.get("CDC_LAUNCHER_API", "https://api.github.com")
SITE = os.environ.get("CDC_LAUNCHER_SITE", "https://github.com")
CHUNK = 256 * 1024


class Cancelled(Exception):
    pass


class DownloadError(Exception):
    pass


def expired(cert):
    alone = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    alone.load_verify_locations(cadata=cert)
    return any(ssl.cert_time_to_seconds(c["notAfter"]) < time.time()
               for c in alone.get_ca_certs())


@functools.cache
def certificates():
    """The ones from Windows, without the expired ones. Python would use an
    old copy even if the server sends a newer one."""
    good = []
    for store in ("ROOT", "CA"):
        for cert, kind, trust in ssl.enum_certificates(store):
            if kind == "x509_asn" and (
                    trust is True or ssl.Purpose.SERVER_AUTH.oid in trust):
                try:
                    if not expired(cert):
                        good.append(cert)
                except (ssl.SSLError, ValueError):
                    pass
    return ssl.create_default_context(cadata=b"".join(good) or None)


def connect(url, timeout, **headers):
    return urllib.request.urlopen(request(url, **headers), timeout=timeout,
                                  context=certificates())


def request(url, **headers):
    headers["User-Agent"] = f"CDC-Launcher/{__version__}"
    return urllib.request.Request(url, headers=headers)


def explain(error):
    if isinstance(error, urllib.error.HTTPError):
        if error.code in (403, 429):
            return "Too many requests to GitHub. Try again in an hour."
        return f"Server error {error.code}. Try again later."
    reason = getattr(error, "reason", error)
    if isinstance(reason, ssl.SSLCertVerificationError):
        text = reason.verify_message.rstrip(".")
        return f"No secure connection: {text}."
    return "No connection to the server."


def get_json(url, timeout=20):
    if url.startswith("/"):
        url = API + url
    try:
        with connect(url, timeout) as reply:
            return json.load(reply)
    except (OSError, ValueError, HTTPException) as error:
        raise DownloadError(explain(error)) from error


def file_sha256(path):
    with open(path, "rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def download(url, target, size=None, sha256=None, progress=None,
             cancelled=lambda: False):
    """Download to target. Continues a download that was cut off."""
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    done = part.stat().st_size if part.exists() else 0
    if not size or done > size:
        done = 0

    if not size or done < size:
        headers = {"Range": f"bytes={done}-"} if done else {}
        try:
            with connect(url, 30, **headers) as reply:
                if done and reply.status != 206:
                    done = 0
                total = size or int(reply.headers.get("Content-Length") or 0)
                with open(part, "ab" if done else "wb") as file:
                    while chunk := reply.read(CHUNK):
                        if cancelled():
                            raise Cancelled
                        file.write(chunk)
                        done += len(chunk)
                        if progress:
                            progress(done, total)
        except PermissionError:
            raise
        except (OSError, HTTPException) as error:
            if getattr(error, "errno", None) == errno.ENOSPC:
                raise DownloadError("Disk full.") from error
            raise DownloadError(explain(error)) from error
        if size and done != size:
            raise DownloadError("Download interrupted. Try again to "
                                "resume.")

    if sha256 and file_sha256(part) != sha256:
        part.unlink()
        raise DownloadError("Download damaged. Try again.")
    os.replace(part, target)
    return target
