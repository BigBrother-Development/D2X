"""Update check and self-update from GitHub releases.

Nothing downloads or installs until the user clicks Update. The rules, in one place:

* The check is one anonymous GET of the latest published release of REPO (no login, token or cookie). Only a
  tag of the exact form vX.Y.Z counts.
* The file must be the release asset D2X.exe, uploaded, with a size and a "sha256:<64 hex>" digest from GitHub.
  A release without those is never installed (the user gets the release page instead).
* It is downloaded from exactly github.com/REPO/releases/download/<tag>/D2X.exe. Redirects are followed only
  to GitHub's file hosts, over https, with no port or credentials. It streams into a .part file with a stall
  timeout and a size cap; the file is kept only if its size and SHA-256 equal what GitHub lists.
* Installing: a running exe cannot be overwritten on Windows but can be renamed. The running D2X.exe becomes
  D2X.exe.old, the new file becomes D2X.exe, a new D2X is started (it waits for this one to exit), and the old
  file is deleted at a later start.
"""
import hashlib
import json
import os
import re
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import storage
from version import VERSION

REPO = "BigBrother-Development/D2X"
ASSET = "D2X.exe"
LATEST_URL = "https://api.github.com/repos/%s/releases/latest" % REPO
DOWNLOAD_PREFIX = "https://github.com/%s/releases/download/" % REPO
PAGE_URL = "https://github.com/%s/releases/latest" % REPO
FILE_HOSTS = ("release-assets.githubusercontent.com", "objects.githubusercontent.com")
MAX_BYTES = 200 * 1024 * 1024
STALL_SECS = 60
CHECK_EVERY = 24 * 3600

_TAG = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
_DIGEST = re.compile(r"^sha256:([0-9a-f]{64})$")

_DETACHED_PROCESS = 0x00000008
_CREATE_NEW_PROCESS_GROUP = 0x00000200


class UpdateError(Exception):
    """The message is short and fit to show the user."""


def parse_tag(tag):
    m = _TAG.match(tag or "")
    return tuple(int(x) for x in m.groups()) if m else None


def current_version():
    return parse_tag("v" + VERSION)


def can_install():
    """Only the packaged exe in a folder we can write to replaces itself; a source checkout opens the page."""
    return storage.FROZEN and os.access(os.path.dirname(os.path.abspath(sys.executable)), os.W_OK)


# ---- network ---------------------------------------------------------------

class _Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        u = urllib.parse.urlsplit(newurl)
        if not (u.scheme == "https" and u.hostname in FILE_HOSTS and u.port is None and not u.username):
            raise UpdateError("The download was redirected somewhere unexpected")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _context():
    """TLS context trusting certifi's CA list. The Windows store as read by the Python 3.10.0 build that the
    exe is made with failed on api.github.com ("certificate has expired": an old cross-signed root)."""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def _open(url, accept):
    req = urllib.request.Request(url, headers={
        "User-Agent": "D2X-update-check", "Accept": accept, "X-GitHub-Api-Version": "2022-11-28"})
    opener = urllib.request.build_opener(_Redirects, urllib.request.HTTPSHandler(context=_context()))
    return opener.open(req, timeout=STALL_SECS)


def check(latest_url=LATEST_URL):
    """The newest release if it is newer than this build, else None. Raises UpdateError when the check fails.

    Returns {"version", "tag", "page", "asset"}; asset is {"size", "sha256"} or None when the release has no
    installable D2X.exe.
    """
    try:
        with _open(latest_url, "application/vnd.github+json") as r:
            rel = json.loads(r.read(2 * 1024 * 1024).decode("utf-8"))
    except UpdateError:
        raise
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise UpdateError("Could not reach GitHub") from e
    if not isinstance(rel, dict) or rel.get("draft") or rel.get("prerelease"):
        return None
    tag = rel.get("tag_name")
    ver = parse_tag(tag)
    if ver is None:
        raise UpdateError("Unexpected reply from GitHub")
    if ver <= current_version():
        return None
    asset = None
    for a in rel.get("assets") or []:
        d = _DIGEST.match(a.get("digest") or "")
        if (a.get("name") == ASSET and a.get("state") == "uploaded" and d
                and isinstance(a.get("size"), int) and 0 < a["size"] <= MAX_BYTES):
            asset = {"size": a["size"], "sha256": d.group(1)}
    return {"version": tag[1:], "tag": tag, "page": PAGE_URL, "asset": asset}


def download(info, dest, progress=None, url=None):
    """Fetch the release's D2X.exe to `dest` (via dest + '.part'), verified. Returns dest."""
    asset = info.get("asset")
    if not asset:
        raise UpdateError("This release has no installer that can be checked")
    url = url or DOWNLOAD_PREFIX + info["tag"] + "/" + ASSET
    part = dest + ".part"
    try:
        sha = hashlib.sha256()
        got = 0
        with _open(url, "application/octet-stream") as r, open(part, "wb") as f:
            while True:
                chunk = r.read(256 * 1024)
                if not chunk:
                    break
                got += len(chunk)
                if got > asset["size"]:
                    raise UpdateError("The download was larger than expected")
                sha.update(chunk)
                f.write(chunk)
                if progress:
                    progress(int(got * 100 / asset["size"]))
        if got != asset["size"]:
            raise UpdateError("The download did not finish")
        if sha.hexdigest() != asset["sha256"]:
            raise UpdateError("The downloaded file did not match the release, so it was not used")
        os.replace(part, dest)
        return dest
    except UpdateError:
        _remove(part)
        raise
    except (urllib.error.URLError, OSError) as e:
        _remove(part)
        raise UpdateError("The download did not finish") from e


# ---- installing ------------------------------------------------------------

def _remove(path):
    try:
        os.remove(path)
        return True
    except FileNotFoundError:
        return True
    except OSError:
        return False


def new_file_path():
    return os.path.abspath(sys.executable) + ".new"


def install(new_path, exe=None, restart=True):
    """Swap the verified `new_path` in for the running exe and start it. True if the new D2X was started."""
    exe = exe or os.path.abspath(sys.executable)
    old = exe + ".old"
    if not _remove(old):
        raise UpdateError("Could not replace D2X.exe")
    try:
        os.replace(exe, old)
    except OSError as e:
        raise UpdateError("Could not replace D2X.exe") from e
    try:
        os.replace(new_path, exe)
    except OSError as e:
        try:
            os.replace(old, exe)  # put the working copy back
        except OSError:
            pass
        raise UpdateError("Could not replace D2X.exe") from e
    storage.log("update installed: %s is now the new version, previous kept as %s" % (exe, old))
    if not restart:
        return True
    try:
        # A one-file exe started from inside another instance would reuse that instance's unpacked folder,
        # which is deleted when it exits. This makes the new one unpack its own.
        env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
        subprocess.Popen([exe, "--updated"], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, close_fds=True,
                         creationflags=_DETACHED_PROCESS | _CREATE_NEW_PROCESS_GROUP)
        return True
    except OSError as e:
        storage.log("update: could not start the new version: %r" % e)
        return False


def cleanup_later():
    """Delete leftovers of an earlier update. The old file stays locked for a moment after the old D2X exits,
    so this keeps trying in the background for about a minute."""
    if not storage.FROZEN:
        return

    def work():
        exe = os.path.abspath(sys.executable)
        _remove(exe + ".new")
        _remove(exe + ".new.part")
        for _ in range(20):
            if _remove(exe + ".old"):
                return
            time.sleep(3)
    threading.Thread(target=work, name="update-cleanup", daemon=True).start()
