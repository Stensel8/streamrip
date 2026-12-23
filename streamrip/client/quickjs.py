"""QuickJS-ng, the JavaScript runtime streamrip brings for yt-dlp, which needs
one to read YouTube (2.5 MB).

Fetched once from QuickJS-ng's own release, beside Soloist, and checked
against its sha256. Patchbot keeps the pins current, as it does the
Containerfile's.
"""

import hashlib
import logging
import os
import platform
import shutil
import sys
import tempfile
import threading
from pathlib import Path

lazy import requests

from .. import USER_AGENT

logger = logging.getLogger("streamrip")

RELEASES = "https://github.com/quickjs-ng/quickjs/releases/download/"
# This computer's release file, by sys.platform and platform.machine(), with
# its version and sha256.
FILES = frozendict(
    {
        ("linux", "x86_64"): (
            "qjs-linux-x86_64",
            "v0.19.0@sha256:a3ccc5e977de30b9441a9100fa07479f2e307330d9df6cd62dec0ea7e14393cb",
        ),
        ("linux", "aarch64"): (
            "qjs-linux-aarch64",
            "v0.19.0@sha256:c2169b136a273bd2663285eced4f6a192ed2d1786bc29e3e24b723dbd4ddbf12",
        ),
        ("linux", "armv7l"): (
            "qjs-linux-armv7",
            "v0.19.0@sha256:92ca8bf59fdead7818d549fbe239b79270bd243c60ca662a089cb2e4a32165a0",
        ),
        ("darwin", "arm64"): (
            "qjs-darwin-arm64",
            "v0.19.0@sha256:7d5cb645b74e3c3f69b5b3b1c0467851d8d6e597c6edff12f60492a5af09e662",
        ),
        ("darwin", "x86_64"): (
            "qjs-darwin-x86_64",
            "v0.19.0@sha256:e1238931b00aa6957cd47d87708d01004c316be42e35bc973e54b519f75ea0a1",
        ),
        ("win32", "AMD64"): (
            "qjs-windows-x86_64.exe",
            "v0.19.0@sha256:b1315b129faab4fd7fa466946289f33446917476e86cbb5ad523124318e6628c",
        ),
    }
)

_fetching = threading.Lock()


def _home() -> Path:
    """Where streamrip keeps the programs it fetches (Soloist's, too)."""
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path.home() / ".local" / "share"
    return base / "streamrip" / "quickjs"


def quickjs(verify_ssl: bool = True) -> str | None:
    """A qjs for yt-dlp: one on PATH (the container's), else streamrip's own,
    fetched the first time. None where there is no build for this computer,
    or the fetch failed."""
    if found := shutil.which("qjs"):
        return found
    if (release := FILES.get((sys.platform, platform.machine()))) is None:
        return None
    name, pin = release
    version, _, sha256 = pin.partition("@sha256:")
    path = _home() / f"qjs-{version}{Path(name).suffix}"
    with _fetching:
        if not path.is_file():
            try:
                _fetch(f"{RELEASES}{version}/{name}", sha256, path, verify_ssl)
            except Exception as e:
                logger.warning("Could not fetch QuickJS-ng for yt-dlp: %s", e)
                return None
    return str(path)


def _fetch(url: str, sha256: str, path: Path, verify_ssl: bool):
    """`url` at `path`, all of it or nothing, if it is the file the pin says;
    an earlier version goes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=path.parent, prefix="__qjs_")
    os.close(handle)  # Windows moves no file that is still open
    part = Path(name)
    try:
        digest = hashlib.sha256()
        with (
            requests.get(
                url,
                headers={"User-Agent": USER_AGENT},
                stream=True,
                timeout=30,
                verify=verify_ssl,
            ) as resp,
            part.open("wb") as f,
        ):
            resp.raise_for_status()
            for chunk in resp.iter_content(2**16):
                digest.update(chunk)
                f.write(chunk)
        if digest.hexdigest() != sha256:
            raise ValueError(f"{url} is not the file its sha256 says it is")
        part.chmod(0o755)
        part.replace(path)
    finally:
        part.unlink(missing_ok=True)
    for old in path.parent.glob("qjs-*"):
        if old != path:
            old.unlink(missing_ok=True)
