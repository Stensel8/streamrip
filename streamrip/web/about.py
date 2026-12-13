"""What this build is, and whether a newer release is out.

The answer is the same one the command line's update notice uses: the check in
`utils/version.py`, tried once an hour and remembered. A failed check is not an
error for the page -- it says so and offers to try again.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time

from .. import __version__
from ..utils.version import (
    GITHUB_HOST,
    OPENCOMMIT_HOST,
    REPOSITORY,
    is_newer_version,
    is_same_version,
    latest_streamrip_version,
)

logger = logging.getLogger("streamrip")

REPO = f"https://{OPENCOMMIT_HOST}/{REPOSITORY}"
CHECK_EVERY = 3600.0  # seconds


class _Cache:
    """One release check, shared by every request, refreshed once an hour."""

    def __init__(self) -> None:
        self.at = 0.0
        self.found: tuple[str, str | None, bool, str, str | None] | None = None
        self.error = "not checked yet"
        self.lock = threading.Lock()

    def read(self, *, fresh: bool = False):
        with self.lock:
            if fresh or self.found is None or time.monotonic() - self.at > CHECK_EVERY:
                try:
                    self.found = asyncio.run(latest_streamrip_version())
                    self.error = ""
                except Exception as e:  # the page still has to answer
                    self.found = None
                    # The message can name hosts, paths and ports: it goes to
                    # the log, and the page says the check failed (CodeQL).
                    logger.debug("Could not check for updates: %s", e)
                    self.error = "the release check did not answer"
                self.at = time.monotonic()
            return self.found, self.error


_cache = _Cache()


def about(*, fresh: bool = False) -> dict[str, object]:
    """The page's whole answer: this build, the newest release, and the order."""
    found, error = _cache.read(fresh=fresh)
    tag, is_release, host = "", False, GITHUB_HOST
    wheel = None
    if found is not None:
        tag, _notes, is_release, host, wheel = found
    if not tag:
        status = "unknown"
    elif is_same_version(tag):
        status = "current"
    elif is_newer_version(tag):
        status = "behind"
    else:
        status = "ahead"
    return {
        "name": "streamrip",
        "version": __version__,
        "latest": tag,
        "release": f"https://{host}/{REPOSITORY}/releases/tag/v{tag}" if tag else REPO,
        "repo": REPO,
        "wheel": wheel or "",
        "is_release": is_release,
        "status": status,
        "error": error,
    }
