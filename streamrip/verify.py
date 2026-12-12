"""`streamrip verify`: try every login against its service.

`streamrip accounts` says what is saved; this asks the services, and says what
to do about what does not work.
"""

import asyncio
from dataclasses import dataclass

from .accounts import LOGIN_IDS, Accounts
from .client import spotify
from .client.spotify import SpotifyAuthError
from .exceptions import (
    AccountBlockedError,
    AuthenticationError,
    MissingCredentialsError,
)
from .sync.errors import ApiError, NotLoggedInError, QuotaExceededError
lazy from .client import DeezerClient, QobuzClient, SoundcloudClient, TidalClient
lazy from .client.direct import tool_ready
lazy from .client.soloist import SoloistBackend
lazy from .config import Config
lazy from .sync.http import ApiClient
lazy from .sync.providers.spotify import API, PREMIUM_REQUIRED
lazy from .sync.services import Services

TIMEOUT = 20  # seconds a service gets to answer

OK, NOT_LOGGED_IN, NEEDS_APP, FAILED = "ok", "not logged in", "needs an app", "failed"
GUEST = "guest"  # works without a login (SoundCloud)


# The files each source gives at each of its `quality` levels.
FILES = {
    "qobuz": {
        1: "MP3 320",
        2: "FLAC 16-bit/44.1 kHz",
        3: "FLAC up to 24-bit/96 kHz",
        4: "FLAC up to 24-bit/192 kHz",
    },
    "tidal": {
        0: "AAC",
        1: "AAC 320",
        2: "FLAC 16-bit/44.1 kHz",
        3: "FLAC up to 24-bit/192 kHz",
    },
    "deezer": {0: "MP3 128", 1: "MP3 320", 2: "FLAC 16-bit/44.1 kHz"},
    # Go+ streams in high quality; free and Go do not.
    "soundcloud": {0: "AAC 160 or MP3 128", 1: "AAC 160 or MP3 128", 2: "AAC 256"},
}


def describe(source: str, plan: str, best: int | None) -> tuple[str, str]:
    """(Free or Paid, the files it gives) of an account, from what its source
    said of its plan: the plan's words, and the best `quality` it allows."""
    files = FILES.get(source, {}).get(best, "") if best is not None else ""
    kind = plan.partition(",")[0].strip().lower()
    if source == "qobuz":
        return ("Paid" if best is not None else "Purchases only"), files
    if source == "tidal":
        return ("" if best is None else "Free" if kind == "free" else "Paid"), files
    if source in {"deezer", "soundcloud"}:
        return ("" if best is None else "Free" if best == 0 else "Paid"), files
    return "", ""


def _spotify_hint(config: Config) -> str:
    """What to know of Spotify's own audio, though the login works: a backend
    that asks for key material, and a tool, streamrip does not come built
    with everywhere."""
    c = config.session.spotify
    if c.backend == "direct" and not tool_ready():
        return (
            "the direct backend is on, but its tool is not built: install.sh "
            "builds it when it finds Go; without it the audio is YouTube "
            "Music's"
        )
    if c.backend == "soloist" and c.soloist_api_key and not SoloistBackend(c).paired():
        return "the Soloist pairing is gone: streamrip login spotify pairs it again"
    if c.backend == "direct" and not c.direct_keys:
        return (
            "the direct backend is on, but no keys directory is named for "
            "it (direct_keys is empty): without it a track cannot be finished. "
            "Point it at yours, as docs/spotify.md says"
        )
    return ""


def _spotify_files(config: Config) -> str:
    """What a Spotify link gives: Spotify's own lossless when a lossless
    backend is set up."""
    c = config.session.spotify
    lossless = (c.backend == "direct" and tool_ready() and c.direct_keys) or (
        c.backend == "soloist" and c.soloist_api_key and SoloistBackend(c).paired()
    )
    if lossless:
        return "FLAC up to 24-bit/44.1 kHz"  # what streamrip makes of it
    return "AAC or MP3 (from YouTube Music)"


@dataclass(frozen=True, slots=True)
class Result:
    id: str
    state: str  # OK, NOT_LOGGED_IN, NEEDS_APP or FAILED
    detail: str  # what the account is, or why it is not working
    fix: str = ""  # what to do about it
    hint: str = ""  # something to know, though it works
    plan: str = ""  # Free, Paid, Purchases only or Guest, when it is known
    formats: str = ""  # the files it gives: "FLAC up to 24-bit/192 kHz", "MP3 320"

    @property
    def fixable(self) -> bool:
        return self.state in {NOT_LOGGED_IN, FAILED} and self.fix.startswith(
            "streamrip login"
        )


async def _download_login(config: Config, source: str) -> tuple[str, str, str, str]:
    """Log in as a download does, and ask what the account may do: its plan, a
    hint, and what it is (Free or Paid) and gives."""
    client = {
        "qobuz": QobuzClient,
        "tidal": TidalClient,
        "deezer": DeezerClient,
        "soundcloud": SoundcloudClient,
    }[source](config)
    try:
        await client.login()
        if reason := getattr(client, "guest_reason", ""):
            raise AuthenticationError(reason)  # a saved login that is not in use
        plan, best = await client.account_plan()
        if source == "qobuz" and best is not None:
            await client.check_blocked()
    finally:
        await client.close()
    # What was asked, not what a client lowered it to for the run.
    quality = getattr(
        client, "requested_quality", getattr(config.session, source).quality
    )
    hint = ""
    if best is not None and quality > best:
        hint = (
            f"[{source}] quality = {quality} asks for more than {plan} gives: "
            f"set it to {best}"
        )
    return plan, hint, *describe(source, plan, best)


async def _library_login(config: Config, name: str) -> tuple[str, str, str, str]:
    provider = await asyncio.to_thread(Services(config).provider, name)
    return await asyncio.to_thread(provider.account), "", "", ""


async def _spotify_check(config: Config) -> tuple[str, str, str, str]:
    """Spotify: is the login accepted, and what does it say about you?

    One call to /me, without retries: this is a check, not a sync, and the
    budget is for an answer, not for waiting out a rate limit.
    """

    def check() -> tuple[str, str, str, str]:
        api = ApiClient(
            API,
            lambda _stale: spotify.login_token(config).access_token,
            max_retries=0,
        )
        me = api.request("GET", "/me")
        product = str(me.get("product", "")).title()
        name = me.get("display_name") or me.get("id")
        kind = "" if not product else "Free" if product == "Free" else "Paid"
        return (
            ", ".join(filter(None, (product, name))),
            _spotify_hint(config),
            kind,
            _spotify_files(config),
        )

    return await asyncio.to_thread(check)


async def _check(config: Config, login_id: str) -> tuple[str, str, str, str]:
    if login_id == "spotify":
        return await _spotify_check(config)
    if login_id == "tidal-library":
        return await _library_login(config, "tidal")
    return await _download_login(config, login_id)


async def _verify_one(config: Config, accounts: Accounts, login_id: str) -> Result:
    status = accounts.status(login_id)
    if status.app_missing:
        return Result(
            login_id,
            NEEDS_APP,
            "make an app of your own first",
            f"streamrip login {login_id}",
        )
    if not status.logged_in:
        if status.login.guest:
            return Result(
                login_id,
                GUEST,
                "works without a login; one gives better quality and higher limits",
                f"streamrip login {login_id}",
                plan="Guest",
                formats=FILES[login_id][0],
            )
        return Result(login_id, NOT_LOGGED_IN, "", f"streamrip login {login_id}")
    try:
        detail, hint, plan, formats = await asyncio.wait_for(
            _check(config, login_id), TIMEOUT
        )
    except AccountBlockedError as e:
        return Result(login_id, FAILED, str(e))
    except (AuthenticationError, MissingCredentialsError, NotLoggedInError) as e:
        # The error already says "Run: streamrip login x"; the fix is shown apart.
        why = str(e).split(" Run: ")[0]
        return Result(login_id, FAILED, why, f"streamrip login {login_id}")
    except ApiError as e:
        # The service answered: the login was accepted, and this is what it says.
        if e.status == 429 and not isinstance(e, QuotaExceededError):
            # Rate limiting is on the account, not on the login: it lifts on its own.
            return Result(
                login_id,
                OK,
                "the login is fine",
                hint="the service is rate-limiting this account right now; it lifts on its own, so try again in a few minutes",
            )
        if isinstance(e, QuotaExceededError):
            return Result(
                login_id, FAILED, "the account's API quota is used up; try again later"
            )
        if e.status == 403 and "premium" in e.message.lower():
            return Result(
                login_id, FAILED, PREMIUM_REQUIRED, f"streamrip login {login_id}"
            )
        if e.status in {401, 403}:
            return Result(
                login_id,
                FAILED,
                e.message or "the service refused the login",
                f"streamrip login {login_id}",
            )
        return Result(login_id, FAILED, e.message or str(e))
    except SpotifyAuthError as e:
        return Result(login_id, FAILED, str(e), "streamrip login spotify")
    except TimeoutError:
        return Result(login_id, FAILED, f"no answer in {TIMEOUT} s")
    except Exception as e:  # not a login problem: a network or service one
        return Result(login_id, FAILED, str(e) or type(e).__name__)
    return Result(login_id, OK, detail, hint=hint, plan=plan, formats=formats)


async def verify(config: Config, ids: tuple[str, ...] = LOGIN_IDS) -> list[Result]:
    """Check the logins in `ids` at the same time."""
    accounts = Accounts(config)
    try:
        return await asyncio.gather(*(_verify_one(config, accounts, i) for i in ids))
    finally:
        config.save_file()  # a login that was renewed on the way is kept
