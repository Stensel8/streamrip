"""Where this build comes from, and which release is newer.

One answer for the command line (which prints a notice when a release is out)
and the web interface (whose About page shows the same). The check itself is
patient: GitHub first, the opencommit.eu mirror when GitHub does not answer,
then the version in pyproject.toml on the default branch -- and never fatal.
"""

from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING
lazy import asyncio

lazy import aiohttp

from .. import __version__
lazy from ..client import new_session

if TYPE_CHECKING:
    from aiohttp import ClientSession

logger = logging.getLogger("streamrip")

# Where this build of streamrip comes from, for update checks and advice.
REPOSITORY = "Stensel8/streamrip"
DEFAULT_BRANCH = "dev"
GITHUB_HOST = "github.com"
OPENCOMMIT_HOST = "opencommit.eu"

# Seconds the update check may take in all, whatever the network does.
UPDATE_CHECK_TIMEOUT = 10


def version_tuple(version: str) -> tuple[int, ...]:
    """`2.8.4` -> (2, 8, 4): enough to order two releases."""
    return tuple(int(n) for n in re.findall(r"\d+", version.partition("+")[0])[:3])


# A version as it may go into the command the notice asks the user to run. A tag
# is whatever a release was called, and "9.9;curl x|sh" is a legal one.
PLAIN_VERSION = re.compile(r"[vV]?\d[0-9A-Za-z.\-]*")


def is_newer_version(latest: str | None, current: str = __version__) -> bool:
    if not latest or not PLAIN_VERSION.fullmatch(latest):
        return False
    return version_tuple(latest) > version_tuple(current)


def is_same_version(one: str | None, other: str = __version__) -> bool:
    """Whether two versions are the same release, by the same reading."""
    return bool(one) and version_tuple(one or "") == version_tuple(other)


# host, its releases API, and its raw-file URL for a path on DEFAULT_BRANCH.
_UPDATE_SOURCES = (
    (
        GITHUB_HOST,
        f"https://api.github.com/repos/{REPOSITORY}/releases/latest",
        lambda path: f"https://raw.githubusercontent.com/{REPOSITORY}/HEAD/{path}",
    ),
    (
        OPENCOMMIT_HOST,
        f"https://opencommit.eu/api/v1/repos/{REPOSITORY}/releases/latest",
        lambda path: (
            f"https://opencommit.eu/{REPOSITORY}/raw/branch/{DEFAULT_BRANCH}/{path}"
        ),
    ),
)


async def _latest_release(
    s: ClientSession, url: str
) -> tuple[str, str | None, str | None] | None:
    """(tag, notes, wheel asset url) from a releases/latest endpoint.

    GitHub's and a Forgejo/Gitea mirror's (opencommit.eu) are shaped the
    same way. None where the endpoint didn't answer or has no releases.
    """
    async with s.get(url, headers={"Accept": "application/vnd.github+json"}) as resp:
        if resp.status != 200:
            return None
        release = await resp.json(content_type=None)
    tag = str(release.get("tag_name") or "").lstrip("vV")
    if not tag:
        return None
    wheel_url = next(
        (
            a.get("browser_download_url")
            for a in release.get("assets", [])
            if str(a.get("name", "")).endswith(".whl")
        ),
        None,
    )
    return tag, release.get("body"), wheel_url


async def _default_branch_version(s: ClientSession, url: str) -> str | None:
    """The version in pyproject.toml on the default branch, or None."""
    async with s.get(url) as resp:
        if resp.status != 200:
            return None
        text = await resp.text()
    match = re.search(r'^version\s*=\s*"([^"]+)"', text, re.MULTILINE)
    return match.group(1) if match else None


async def latest_streamrip_version(
    verify_ssl: bool = True,
) -> tuple[str, str | None, bool, str, str | None]:
    """Get the latest version of this fork, its notes, and where to get it.

    Tries GitHub first, then the opencommit.eu mirror -- kept for exactly
    the case GitHub itself is unreachable, which has happened to other
    projects before. Whichever one answers is also where the upgrade
    command installs from: suggesting a GitHub command when GitHub didn't
    even answer would just fail again. Within a host, a release's wheel
    beats the version in pyproject.toml on the default branch, used when the
    repository has no releases yet. Network problems are never fatal: the
    check is simply skipped (upstream PR #995). Returns (version, release
    notes, is a release, host, wheel url).
    """
    try:
        # One limit over every request: on a network that drops packets each
        # would wait out its own timeout, before the command even starts.
        timeout = aiohttp.ClientTimeout(total=UPDATE_CHECK_TIMEOUT / 2)
        async with (
            asyncio.timeout(UPDATE_CHECK_TIMEOUT),
            new_session(verify_ssl=verify_ssl, timeout=timeout) as s,
        ):
            for host, releases_url, _raw_url in _UPDATE_SOURCES:
                try:
                    found = await _latest_release(s, releases_url)
                except Exception as e:
                    logger.debug("Could not reach %s: %s", host, e)
                    continue
                if found:
                    tag, notes, wheel_url = found
                    return tag, notes, True, host, wheel_url

            for host, _releases_url, raw_url in _UPDATE_SOURCES:
                try:
                    version = await _default_branch_version(
                        s, raw_url("pyproject.toml")
                    )
                except Exception as e:
                    logger.debug("Could not reach %s: %s", host, e)
                    continue
                if version:
                    return version, None, False, host, None
    except Exception as e:
        logger.debug("Could not check for updates: %s", e)
    return __version__, None, False, GITHUB_HOST, None
