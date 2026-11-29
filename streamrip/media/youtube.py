"""A YouTube link: each of its tracks from the first source that has it
(YouTubeClient.lookup, the [lastfm] ones), else YouTube's own audio."""

import logging
from dataclasses import dataclass

from .media import Media, Pending
from .playlist import find_track, searched_playlist
from .track import PendingSingle
lazy from ..client.youtube import YouTubeClient
lazy from ..config import Config
lazy from ..db import Database

logger = logging.getLogger("streamrip")


@dataclass(slots=True)
class PendingYouTube(Pending):
    kind: str  # "video", "playlist" or "album"
    id: str
    client: YouTubeClient
    config: Config
    db: Database

    @property
    def is_track(self) -> bool:
        return self.kind == "video"

    async def resolve(self) -> Media | None:
        lookup = self.client.lookup
        if self.kind != "video":
            name, tracks = await self.client.listing(self.kind, self.id)
            first, *rest = lookup or [self.client]
            return await searched_playlist(
                name, tracks, first, rest, self.config, self.db, youtube=self.client
            )
        video = await self.client.video(self.id)
        # A talk or a vlog is on no source: it is not looked for.
        if video["music"] and (hit := await find_track(video["track"], lookup)):
            found, result = hit
            logger.debug("%s: from %s", video["track"], found.label)
            return await PendingSingle(result.id, found, self.config, self.db).resolve()
        logger.debug("%s: from YouTube", video["track"])
        return await PendingSingle(self.id, self.client, self.config, self.db).resolve()
