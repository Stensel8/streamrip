"""The direct backend's tool: the Rust engine that takes a track and finishes it
as FLAC (~5 MB), built for every platform and attached to each release as
`streamrip-rs-<os>-<arch>`.

`path()` asks whether this machine has it, and costs nothing; `ensure()` finds
it or fetches it once, at download time rather than at import. What is fetched
is this project's own release for this platform, checked against the
`SHA256SUMS` published beside it, and kept where `rustbridge` looks for it.
"""

from __future__ import annotations

import hashlib
import logging
import os
import platform
import sys
import tempfile
import threading
from pathlib import Path

lazy import requests

from .. import USER_AGENT, __version__

logger = logging.getLogger("streamrip")

# This project's releases, on both hosts the update check asks: GitHub first,
# and the opencommit.eu mirror for when GitHub does not answer.
RELEASES = (
    f"https://github.com/Stensel8/streamrip/releases/download/v{__version__}",
    f"https://opencommit.eu/Stensel8/streamrip/releases/download/v{__version__}",
)
# An install that says where the tool is means it: no other place is asked.
OVERRIDE = "STREAMRIP_TOOL"
# What it was called before everything here was named streamrip: still read, so
# an install that set only that keeps working.
ALSO_READ = ("STREAMRIP_RIP_TOOL",)
# A system-wide install (the container, a package), outside anyone's home.
SYSTEM = Path("/usr/local/lib/streamrip/streamrip-rs")

# This computer's release file, by sys.platform and platform.machine(), as
# QuickJS-ng's are named there.
ASSETS = frozendict(
    {
        ("linux", "x86_64"): "streamrip-rs-linux-amd64",
        ("linux", "aarch64"): "streamrip-rs-linux-arm64",
        ("darwin", "arm64"): "streamrip-rs-darwin-arm64",
        ("darwin", "x86_64"): "streamrip-rs-darwin-amd64",
        ("win32", "AMD64"): "streamrip-rs-windows-amd64.exe",
    }
)

_fetching = threading.Lock()


def _home() -> Path:
    """Where streamrip keeps the programs it fetches (Soloist's and
    QuickJS-ng's too)."""
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path.home() / ".local" / "share"
    return base / "streamrip"


def locations() -> list[Path]:
    """Every place the tool may be, in the order they are asked."""
    for name in (OVERRIDE, *ALSO_READ):
        if override := os.environ.get(name):
            return [Path(override)]
    # The last two are the Go tool this replaced: an install from before then
    # keeps working, and `direct.tool_command()` hands it the argv it expects.
    return [
        SYSTEM,
        _home() / "streamrip-rs",
        _home() / "streamrip",
        _home() / "rip" / "rip",
    ]


def path() -> Path | None:
    """The tool, where this machine already has it."""
    return next((one for one in locations() if one.is_file()), None)


def ensure(verify_ssl: bool = True) -> Path | None:
    """The tool, fetched into streamrip's own place the first time. None where
    there is no build for this computer, or the fetch failed."""
    if found := path():
        return found
    if (name := ASSETS.get((sys.platform, platform.machine()))) is None:
        return None
    target = _home() / "streamrip-rs"
    with _fetching:
        if not target.is_file():
            for base in RELEASES:
                try:
                    sha256 = _sums(base, name, verify_ssl)
                    _fetch(f"{base}/{name}", sha256, target, verify_ssl)
                    break
                except Exception as e:
                    logger.debug("Could not fetch the tool from %s: %s", base, e)
            else:
                logger.warning(
                    "Could not fetch the tool of the direct Spotify backend: "
                    "its releases did not answer, or had no file for %s %s",
                    sys.platform,
                    platform.machine(),
                )
                return None
    return target


def _sums(base: str, name: str, verify_ssl: bool) -> str:
    """The sha256 `name` has in the release's `SHA256SUMS`."""
    resp = requests.get(
        f"{base}/SHA256SUMS",
        headers={"User-Agent": USER_AGENT},
        timeout=30,
        verify=verify_ssl,
    )
    resp.raise_for_status()
    for line in resp.text.splitlines():
        sha256, _, listed = line.partition(" ")
        if listed.strip().lstrip("*") == name:
            return sha256.strip()
    raise ValueError(f"the release's SHA256SUMS does not name {name}")


def _fetch(url: str, sha256: str, path: Path, verify_ssl: bool):
    """`url` at `path`, all of it or nothing, when it is the file its sha256
    says it is."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=path.parent, prefix="__streamrip_")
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
