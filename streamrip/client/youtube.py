"""YouTube and YouTube Music links: what a video or a list is, so its tracks
can be looked for on the sources first, and YouTube's own audio for what none
of them has (media/youtube.py).

There is nothing to log in to. The tags come from YouTube Music, the audio
from yt-dlp, kept or re-encoded as [spotify]'s YouTube Music settings say.
"""

import asyncio
import re

lazy from ytmusicapi import YTMusic

from ..exceptions import NonStreamableError
from .audio_match import MatchTrack
from .client import Client
from .downloadable import YtDlpDownloadable
from .ytmusic import SEARCH_CONCURRENCY, _artist_names, _video_candidate

WATCH_URL = "https://www.youtube.com/watch?v={}"
# What YouTube Music calls a song (an audio track) and an official music video.
SONG, MUSIC_VIDEO = "MUSIC_VIDEO_TYPE_ATV", "MUSIC_VIDEO_TYPE_OMV"


def _track(item: dict) -> MatchTrack:
    """A YouTube Music track (a video's, a playlist's or an album's) as a
    track to look for."""
    if item.get("videoType") == SONG:
        seconds = item.get("duration_seconds")
        track = MatchTrack(
            item["title"],
            _artist_names(item),
            duration_ms=seconds * 1000 if seconds else None,
            video_id=item["videoId"],
            is_song=True,
        )
    else:
        # A video's length has an intro or credits in it, its title the artist.
        track = _video_candidate(item, item["videoId"], None)
    album = item.get("album") or ""  # an album's tracks name it, a list's link it
    track.album = album if isinstance(album, str) else album.get("name") or ""
    return track


def _cover(thumbnails: list[dict]) -> str | None:
    """The largest picture; YouTube Music's square ones come larger still."""
    if not thumbnails:
        return None
    url = max(thumbnails, key=lambda t: t.get("width") or 0)["url"]
    return re.sub(r"=w\d+-h\d+", "=w1200-h1200", url)


class YouTubeClient(Client):
    source = "youtube"
    label = "YouTube"
    max_quality = 0
    search_types = ()  # it comes by its links only

    def __init__(self, config):
        super().__init__(config)
        self.logged_in = True
        # Where a link's tracks are looked for first, in turn (Main says).
        self.lookup: list[Client] = []
        self._ytmusic = None
        self._slots = asyncio.Semaphore(SEARCH_CONCURRENCY)
        self._videos: dict[str, dict] = {}

    async def login(self):
        self.logged_in = True

    async def search(self, media_type: str, query: str, limit: int) -> list[dict]:
        self.check_search_type(media_type)
        return []

    async def _ask(self, method: str, *args, **kwargs):
        """A YouTube Music request, in a worker thread: it blocks."""

        def ask():
            if self._ytmusic is None:
                self._ytmusic = YTMusic()
            return getattr(self._ytmusic, method)(*args, **kwargs)

        async with self._slots:
            return await asyncio.to_thread(ask)

    async def video(self, video_id: str) -> dict:
        """What YouTube Music says of a video, asked once: the track it is,
        whether it is music (a song, a music video, or filed under Music),
        its date and its picture."""
        if video_id not in self._videos:
            watch, song = await asyncio.gather(
                self._ask("get_watch_playlist", videoId=video_id, limit=1),
                self._ask("get_song", video_id),
            )
            details = song.get("videoDetails") or {}
            items = watch.get("tracks") or []
            if not details or not items:
                raise NonStreamableError(f"YouTube has no video {video_id}.")
            item = next((t for t in items if t.get("videoId") == video_id), items[0])
            facts = (song.get("microformat") or {}).get("microformatDataRenderer") or {}
            music = (
                item.get("videoType") in {SONG, MUSIC_VIDEO}
                or facts.get("category") == "Music"
            )
            self._videos[video_id] = {
                # Other videos keep their title as it is: "Intune - the
                # basics" names no artist and song.
                "track": _track(item)
                if music
                else MatchTrack(
                    details.get("title") or video_id,
                    [details["author"]] if details.get("author") else [],
                    video_id=video_id,
                ),
                "music": music,
                "date": (facts.get("publishDate") or "")[:10] or None,
                "cover": _cover(item.get("thumbnail") or []),
            }
        return self._videos[video_id]

    async def listing(self, kind: str, list_id: str) -> tuple[str, list[MatchTrack]]:
        """A playlist's or an album's name, and its tracks to look for."""
        if kind == "album":
            found = await self._ask("get_album", list_id)
            name = f"{', '.join(_artist_names(found))} - {found['title']}"
        else:
            found = await self._ask("get_playlist", list_id, limit=None)
            name = found.get("title") or list_id
        items = [
            t
            for t in found.get("tracks") or []
            if t.get("videoId") and t.get("isAvailable", True)
        ]
        return name, [_track(item) for item in items]

    async def get_metadata(self, item_id: str, media_type: str) -> dict:
        """A video as a track, for its tags (metadata.track.from_youtube)."""
        self._ensure_session()  # for its picture
        video = await self.video(item_id)
        track = video["track"]
        return {
            "id": item_id,
            "title": track.title,
            "artists": track.artists,
            "album": track.album,
            "date": video["date"],
            "cover": video["cover"],
            "container": "AAC" if self._format() == "m4a" else "MP3",
        }

    async def get_downloadable(self, item_id: str, quality: int) -> YtDlpDownloadable:
        self._ensure_session()
        return YtDlpDownloadable(
            self.session,
            WATCH_URL.format(item_id),
            self._format(),
            self.config.audio_bitrate,
            self.source,
            self.global_config.session.downloads.verify_ssl,
        )

    def _format(self) -> str:
        return self.config.audio_format.lower().lstrip(".")
