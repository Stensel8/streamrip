"""QuickJS-ng, the JavaScript runtime streamrip brings for yt-dlp, which needs
one to read YouTube. It is 2.5 MB, where Deno is 145 MB. yt-dlp still takes
Deno or Node where one is installed: they solve YouTube's puzzle in about a
second a video, QuickJS-ng in about five (measured 2026-11-29).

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
            "v0.18.0@sha256:85ded23b9fabe8c1644fc40a8d2bbdd71157affcbd807359c618cc717ee24d7d",
        ),
        ("linux", "aarch64"): (
            "qjs-linux-aarch64",
            "v0.18.0@sha256:2c005c7171424a598d31c53c8dc4a0ae2e4958eb6fbb37908c885a307c78187c",
        ),
        ("linux", "armv7l"): (
            "qjs-linux-armv7",
            "v0.18.0@sha256:4bbc426083b4a31f35cbb9471ce6138a8d8db8efdfce15b596597ad60ddd79ac",
        ),
        ("darwin", "arm64"): (
            "qjs-darwin-arm64",
            "v0.18.0@sha256:91fe89916d3b0a6c01c4dc8382a99c3c1fd91ecfc214aa81ca051902bcce590d",
        ),
        ("darwin", "x86_64"): (
            "qjs-darwin-x86_64",
            "v0.18.0@sha256:fa2c5dc78095daff566b32fab995ced12927875253b84216b91b834af2ef2b74",
        ),
        ("win32", "AMD64"): (
            "qjs-windows-x86_64.exe",
            "v0.18.0@sha256:ff03398d74ea6e6bd3a8e58058f7003225abcac229d7d57775b7aaae812a49c7",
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
    or the fetch failed (then yt-dlp needs Deno or Node)."""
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
    part = Path(tempfile.mkstemp(dir=path.parent, prefix="__qjs_")[1])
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
