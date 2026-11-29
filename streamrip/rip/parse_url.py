import logging
import re
from abc import ABC, abstractmethod

from ..client import Client, SoundcloudClient, new_session
from ..media import Pending, PendingArtist, pending_item
from ..media.youtube import PendingYouTube
lazy from ..client.youtube import YouTubeClient
lazy from ..config import Config
lazy from ..db import Database

logger = logging.getLogger("streamrip")
URL_REGEX = re.compile(
    r"https?://(?:www|open|play|listen)?\.?(qobuz|tidal|deezer)\.com?(?:(?:/(album|artist|track|playlist|video|label))|(?:\/[-\w]+?))+\/([-\w]+)",
)
# A page under an item: Tidal's share suffix "/u", "/credits", Deezer's "/top_track".
# Their ids are numbers, so a word after one is never the id.
SUBPAGE_REGEX = re.compile(
    r"^(https?://[^/]*(?:tidal|deezer)\.com/.+?/\d+)/[a-z_]+/?(?:[?#].*)?$"
)
# Also the www. and mobile (m.) hosts; resolved as the plain soundcloud.com.
SOUNDCLOUD_URL_REGEX = re.compile(r"https?://(?:www\.|m\.)?soundcloud\.com/([-\w:/]+)")
# open.spotify.com links (with an optional "intl-xx/" and the old "user/name/" in
# them) and spotify:track:... URIs. A Spotify id is 22 letters and digits.
SPOTIFY_URL_REGEX = re.compile(
    r"(?:https?://open\.spotify\.com/(?:intl-[\w-]+/)?(?:embed/)?(?:user/[^/]+/)?"
    r"|spotify:(?:user:[^:]+:)?)(track|album|artist|playlist)[/:]([0-9A-Za-z]{22})(?![0-9A-Za-z])",
)
# A YouTube or YouTube Music video (a watch link, a short one, a Short or a
# live one), a playlist (an album's share link is one), or an album's page.
YOUTUBE_URL_REGEX = re.compile(
    r"https?://(?:(?:www|m|music)\.)?youtube\.com/(?:watch\?(?:\S*?&)?v=(?P<video>[\w-]{11})"
    r"|(?:shorts|live)/(?P<clip>[\w-]{11})|playlist\?(?:\S*?&)?list=(?P<playlist>[\w-]+)"
    r"|browse/(?P<album>MPREb_[\w-]+))|https?://youtu\.be/(?P<short>[\w-]{11})"
)
QOBUZ_INTERPRETER_URL_REGEX = re.compile(
    r"https?://www\.qobuz\.com/\w\w-\w\w/interpreter/[-\w]+/([-\w]+)",
)


class URL(ABC):
    match: re.Match
    source: str
    # What from_str matches, unless a subclass has its own from_str.
    regex: re.Pattern

    def __init__(self, match: re.Match, source: str):
        self.match = match
        self.source = source

    @classmethod
    def from_str(cls, url: str) -> URL | None:
        """The URL `regex` matches at the start of url, or None."""
        match = cls.regex.match(url)
        return None if match is None else cls(match, cls.source)

    @abstractmethod
    async def into_pending(
        self,
        client: Client,
        config: Config,
        db: Database,
    ) -> Pending:
        raise NotImplementedError


class GenericURL(URL):
    @classmethod
    def from_str(cls, url: str) -> URL | None:
        # URL_REGEX takes the last path segment as the item id -- it has to,
        # because Qobuz album urls look like /<locale>/album/<slug>/<id> -- so
        # a page under the item ("/u", "/credits") would be taken for its id.
        url = SUBPAGE_REGEX.sub(r"\1", url)

        generic_url = URL_REGEX.match(url)
        # The source and id always match; the media type only when the url
        # names one.
        if generic_url is None or generic_url[2] is None:
            return None
        return cls(generic_url, generic_url[1])

    async def into_pending(
        self,
        client: Client,
        config: Config,
        db: Database,
    ) -> Pending:
        """Make the pending item this URL names.

        Its source, media type and id come from the match.
        """
        source, media_type, item_id = self.match.groups()
        if client.source != source:
            raise ValueError(f"A {source} URL for the {client.source} client")
        return pending_item(media_type, item_id, client, config, db)


class QobuzInterpreterURL(URL):
    source = "qobuz"
    regex = QOBUZ_INTERPRETER_URL_REGEX
    interpreter_artist_regex = re.compile(r"getSimilarArtist\(\s*'(\w+)'")

    async def into_pending(
        self,
        client: Client,
        config: Config,
        db: Database,
    ) -> Pending:
        """Resolve the interpreter URL's artist id, fetching the page if needed."""
        url = self.match.group(0)
        possible_id = self.match.group(1)
        if possible_id.isdigit():
            logger.debug("Found artist ID %s in interpreter url %s", possible_id, url)
            artist_id = possible_id
        else:
            artist_id = await self.extract_interpreter_url(
                url, verify_ssl=config.session.downloads.verify_ssl
            )
        return PendingArtist(artist_id, client, config, db)

    @staticmethod
    async def extract_interpreter_url(url: str, verify_ssl: bool = True) -> str:
        """The artist id on a Qobuz interpreter page, such as
        https://www.qobuz.com/us-en/interpreter/{artist}/download-streaming-albums
        """
        # Public pages must never inherit the API session's account credentials.
        url = url.replace("http://", "https://", 1)
        # Do not let a redirect downgrade the request to plaintext HTTP.
        async with (
            new_session(verify_ssl=verify_ssl) as session,
            session.get(url, allow_redirects=False) as resp,
        ):
            if 300 <= resp.status < 400:
                raise ValueError(
                    "Qobuz interpreter URL redirected. Use a URL that contains "
                    "an artist id."
                )
            resp.raise_for_status()
            match = QobuzInterpreterURL.interpreter_artist_regex.search(
                await resp.text(),
            )

        if match:
            return match.group(1)

        raise ValueError(
            "Unable to extract artist id from interpreter url. Use a "
            "url that contains an artist id.",
        )


class DeezerDynamicURL(URL):
    source = "deezer"
    standard_link_re = re.compile(
        r"https://www\.deezer\.com/(?:[a-z]{2}(?:-[a-z]{2})?/)?(album|artist|playlist|track)/(\d+)"
    )
    # Share links: the old Firebase ones (deezer.page.link / dzr.page.link)
    # and the current link.deezer.com/s/... ones (upstream #865, #818).
    dynamic_link_re = re.compile(
        r"https?://(?:(?:deezer|dzr)\.page\.link|link\.deezer\.com/s)/[\w-]+"
    )

    regex = dynamic_link_re

    async def into_pending(
        self,
        client: Client,
        config: Config,
        db: Database,
    ) -> Pending:
        """Follow the dynamic link to the item it points at and make that pending."""
        url = self.match.group(0)  # entire dynamic link
        media_type, item_id = await self._extract_info_from_dynamic_link(url, client)
        return pending_item(media_type, item_id, client, config, db)

    @classmethod
    async def _extract_info_from_dynamic_link(
        cls, url: str, client: Client
    ) -> tuple[str, str]:
        """The (media type, item id) a Deezer share link points to."""
        async with client.session.get(url) as resp:
            # Share links redirect to the regular www.deezer.com URL, which is
            # the most reliable place to read the id from; fall back to the
            # page body for the older Firebase links.
            match = cls.standard_link_re.search(str(resp.url))
            if match is None:
                match = cls.standard_link_re.search(await resp.text())

        if match:
            return match.group(1), match.group(2)

        raise ValueError(f"Unable to extract the Deezer item from {url}.")


class DeezerFavoriteURL(URL):
    """A Deezer profile's liked tracks, as a playlist, or liked albums."""

    source = "deezer"
    regex = re.compile(
        r"https://(?:www\.)?deezer\.com/(?:[a-z]{2}(?:-[a-z]{2})?/)?profile/(\d+)/(loved|albums)"
    )

    async def into_pending(
        self,
        client: Client,
        config: Config,
        db: Database,
    ) -> Pending:
        user_id, kind = self.match.groups()
        media_type = "playlist" if kind == "loved" else "label"
        return pending_item(media_type, f"favorites:{user_id}", client, config, db)


class TidalFavoriteURL(URL):
    """The Tidal account's liked tracks, as a playlist, or liked albums."""

    source = "tidal"
    regex = re.compile(
        r"https://(?:listen\.)?tidal\.com/(?:browse/)?my-collection/(tracks|albums)"
    )

    async def into_pending(
        self,
        client: Client,
        config: Config,
        db: Database,
    ) -> Pending:
        kind = self.match.group(1)
        media_type = "playlist" if kind == "tracks" else "label"
        return pending_item(media_type, f"favorites:{kind}", client, config, db)


class QobuzFavoriteURL(TidalFavoriteURL):
    """The Qobuz account's favorite tracks, as a playlist, or albums."""

    source = "qobuz"
    regex = re.compile(
        r"https://play\.qobuz\.com/user/library/favorites/(tracks|albums)"
    )


class TidalMixURL(URL):
    """A Tidal mix (a track's or an artist's radio, My Mix), as a playlist."""

    source = "tidal"
    regex = re.compile(r"https://(?:listen\.)?tidal\.com/(?:browse/)?mix/(\w+)")

    async def into_pending(
        self,
        client: Client,
        config: Config,
        db: Database,
    ) -> Pending:
        return pending_item("playlist", f"mix:{self.match[1]}", client, config, db)


class SoundcloudURL(URL):
    source = "soundcloud"

    def __init__(self, url: str):
        self.url = url

    async def into_pending(
        self,
        client: SoundcloudClient,
        config: Config,
        db: Database,
    ) -> Pending:
        """Resolve the URL on SoundCloud: a track or a playlist, nothing else."""
        resolved = await client.resolve_url(self.url)
        if resolved["kind"] not in {"track", "playlist"}:
            raise NotImplementedError(resolved["kind"])
        return pending_item(resolved["kind"], str(resolved["id"]), client, config, db)

    @classmethod
    def from_str(cls, url: str):
        """The SoundCloud URL in `url`, or None if it isn't one."""
        soundcloud_url = SOUNDCLOUD_URL_REGEX.match(url)
        if soundcloud_url is None:
            return None
        return cls(f"https://soundcloud.com/{soundcloud_url[1]}")


class SpotifyURL(URL):
    """An open.spotify.com link or a spotify: URI of a track, album, artist or playlist."""

    source = "spotify"
    regex = SPOTIFY_URL_REGEX

    async def into_pending(
        self,
        client: Client,
        config: Config,
        db: Database,
    ) -> Pending:
        """Make the pending item this URL names, by the id in it."""
        media_type, item_id = self.match.groups()
        return pending_item(media_type, item_id, client, config, db)


class YouTubeURL(URL):
    """A YouTube link: its tracks are looked for on the sources first, and
    come from YouTube itself where none has them (media/youtube.py)."""

    source = "youtube"
    regex = YOUTUBE_URL_REGEX

    async def into_pending(
        self, client: YouTubeClient, config: Config, db: Database
    ) -> Pending:
        found = self.match.groupdict()
        if video := found["video"] or found["clip"] or found["short"]:
            return PendingYouTube("video", video, client, config, db)
        if found["album"]:
            return PendingYouTube("album", found["album"], client, config, db)
        return PendingYouTube("playlist", found["playlist"], client, config, db)


class ShortURL(URL):
    """A share link that only leads on (spotify.link, on.soundcloud.com): it
    is followed, and what it leads to is read as the link it is."""

    regex = re.compile(
        r"https?://(?:(spotify)\.link|on\.(soundcloud)\.com|(soundcloud)\.app\.goo\.gl)/[\w-]+"
    )
    # Where it can lead: the page it lands on, or a link in that page (Spotify's
    # lands on a page of its own that names the open.spotify.com one).
    _leads_to = re.compile(
        r"https://(?:open\.spotify|(?:www\.|m\.)?soundcloud)\.com/[^\s\"'<>]+"
    )

    @classmethod
    def from_str(cls, url: str) -> URL | None:
        match = cls.regex.match(url)
        return None if match is None else cls(match, next(filter(None, match.groups())))

    async def into_pending(
        self, client: Client, config: Config, db: Database
    ) -> Pending:
        """Follow the link, and make pending what it leads to."""
        async with client.session.get(self.match.group(0)) as resp:
            places = [str(resp.url), await resp.text()]
        for place in places:
            for found in self._leads_to.findall(place):
                url = parse_url(found)
                if (
                    url is not None
                    and not isinstance(url, ShortURL)
                    and url.source == self.source
                ):
                    return await url.into_pending(client, config, db)
        raise ValueError(f"Unable to follow the share link {self.match.group(0)}.")


def parse_url(url: str) -> URL | None:
    """The URL type that matches url, or None if none does."""
    url = url.strip()
    kinds = (
        GenericURL,
        QobuzInterpreterURL,
        SoundcloudURL,
        SpotifyURL,
        DeezerDynamicURL,
        DeezerFavoriteURL,
        TidalFavoriteURL,
        QobuzFavoriteURL,
        TidalMixURL,
        YouTubeURL,
        ShortURL,
    )
    return next(filter(None, (kind.from_str(url) for kind in kinds)), None)
