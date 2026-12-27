"""What Spotify ships, against the build this engine pins.

Spotify publishes its Linux desktop client as a Debian package in two
distributions, `stable` and `testing`. This reads both package indexes and
compares the newest version with the pin in `engine/streamrip-rs/src/net.rs`. A newer
package is reported as a problem, not as something to fix blindly: the client's
key derivation was rewritten between 1.2.95 and 1.3.12, so a bump needs its own
measurement round before the pin moves.

    python checks/run.py client
"""

import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PIN = ROOT / "engine/streamrip-rs/src/net.rs"
INDEX = "https://repository.spotify.com/dists/{}/non-free/binary-amd64/Packages"


def package_version(distribution: str) -> str | None:
    """The `spotify-client` version in one distribution, without epoch or git hash."""
    with urllib.request.urlopen(INDEX.format(distribution), timeout=30) as response:
        index = response.read(2 * 1024 * 1024).decode("utf-8", "replace")
    for block in index.split("\n\n"):
        if block.startswith("Package: spotify-client\n"):
            fields = dict(
                line.split(": ", 1) for line in block.splitlines() if ": " in line
            )
            match = re.match(r"^(?:\d+:)?(\d+(?:\.\d+)+)", fields.get("Version", ""))
            return match.group(1) if match else None
    return None


def numbers(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def client(record) -> None:
    """Report the pin and both published clients; `record` is run.py's reporter."""
    match = re.search(r'CLIENT_VERSION: &str = "([^"]+)"', PIN.read_text())
    if not match:
        record("client pin", "no CLIENT_VERSION in engine/streamrip-rs/src/net.rs")
        return
    pinned = match.group(1)
    newer = []
    for distribution in ("stable", "testing"):
        try:
            published = package_version(distribution)
        except Exception as e:
            record(f"client {distribution}", f"{type(e).__name__}: {e}")
            continue
        if not published:
            record(f"client {distribution}", "spotify-client is not in the index")
        elif numbers(published) > numbers(pinned):
            newer.append(f"{distribution} {published}")
            record(f"client {distribution}", f"newer than the pin: {published}")
        else:
            record(f"client {distribution}")
    record(
        "client pin",
        None
        if not newer
        else "newer client published ("
        + ", ".join(newer)
        + "); measure it before moving the pin",
    )
