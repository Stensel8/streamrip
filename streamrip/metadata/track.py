import logging
import re
from dataclasses import dataclass
from functools import partial

from ..filepath_utils import restricted
from .util import (
    SOURCES,
    deezer_artists,
    deezer_credits,
    match_case,
    qobuz_artists,
    qobuz_credited,
    safe_get,
    tidal_credits,
)
lazy from .album import AlbumMetadata

logger = logging.getLogger("streamrip")

# The studio credits tagged, by tag, and the roles that are each (see util.role).
CREDITS = frozendict(
    {
        "producer": ("producer",),
        "engineer": ("engineer", "recordingengineer"),
        "mixer": ("mixer", "mixingengineer"),
    }
)


def _credited(people: dict[str, list[str]], *roles: str) -> list[str]:
    """The people credited with any of `roles`, once each."""
    return list(dict.fromkeys(name for r in roles for name in people.get(r, [])))


def _studio(credited) -> frozendict[str, list[str]]:
    """The CREDITS of a track whose credited(*roles) names the people."""
    return frozendict(
        (tag, names) for tag, roles in CREDITS.items() if (names := credited(*roles))
    )


# What a title says beside the song's name: its brackets, and what follows " - ".
_ASIDE = re.compile(r"[(\[]([^)\]]*)[)\]]|\s-\s(.+)$")


def _key(note: str | None, scale: str | None) -> str | None:
    """Tidal's key and scale as one key the way TKEY spells it, "m" for minor.
    Tidal writes sharps and flats out as words.
    """
    if not note:
        return None
    note = note.replace("Sharp", "#").replace("Flat", "b")
    return f"{note}m" if (scale or "").upper() == "MINOR" else note


@dataclass(slots=True)
class TrackInfo:
    """A track's id and whether it's the explicit edition."""

    id: str
    explicit: bool = False


@dataclass(slots=True)
class TrackMetadata:
    """A track's metadata, built from one streaming source's API response."""

    info: TrackInfo

    title: str
    album: AlbumMetadata
    artist: str
    tracknumber: int
    discnumber: int
    composer: str | None
    isrc: str | None = None
    lyrics: str | None = ""
    # Individual artist names, where the source lists them. `artist` above
    # stays a single display string (joined with ", ") for filenames and
    # templates; the tagger writes this list as a real multi-valued ARTIST
    # tag instead of baking the join into one string, which players then
    # show as one artist named "A, B".
    artists: list[str] | None = None
    # Like `artists`: `composer` above is them joined.
    composers: list[str] | None = None
    lyricists: list[str] | None = None
    bpm: int | None = None
    # ReplayGain of the track: gain in dB, peak as a fraction of full scale.
    replaygain_gain: float | None = None
    replaygain_peak: float | None = None
    # The musical key as DJ software writes it: "Bb", "F#m".
    key: str | None = None
    # Who produced, engineered and mixed it, by CREDITS' tags.
    credits: frozendict[str, list[str]] = frozendict()

    @classmethod
    def from_qobuz(cls, album: AlbumMetadata, resp: dict) -> TrackMetadata | None:
        """Build track metadata from a Qobuz API track response."""
        if not resp.get("streamable"):
            return None
        title = resp["title"].strip()
        version, work = resp.get("version"), resp.get("work")
        # Not just a word of the name: "Demo" is in "Demons", "Live" in "Live Wire".
        aside = " ".join("".join(groups) for groups in _ASIDE.findall(title))
        if version and version.casefold() not in aside.casefold():
            title = f"{title} ({version})"
        if work and work not in title:
            title = f"{work}: {title}"
        artists = match_case(
            qobuz_artists(resp),
            [safe_get(resp, "performer", "name"), *(album.albumartists or [])],
        )
        composers = qobuz_credited(resp, "composer", "composerlyricist") or [
            name for name in [safe_get(resp, "composer", "name")] if name
        ]
        gain = resp.get("audio_info") or {}
        return cls(
            TrackInfo(str(resp["id"]), bool(resp.get("parental_warning"))),
            title,
            album,
            # "performer" is missing on some tracks (upstream #668); fall back
            # to the album artist rather than failing the whole track.
            ", ".join(artists)
            or safe_get(resp, "performer", "name")
            or safe_get(resp, "album", "artist", "name")
            or album.albumartist,
            resp.get("track_number", 1),
            resp.get("media_number", 1),
            ", ".join(composers) or None,
            isrc=resp.get("isrc"),
            artists=artists or None,
            composers=composers or None,
            lyricists=qobuz_credited(resp, "lyricist", "composerlyricist") or None,
            replaygain_gain=gain.get("replaygain_track_gain"),
            replaygain_peak=gain.get("replaygain_track_peak"),
            credits=_studio(partial(qobuz_credited, resp)),
        )

    @classmethod
    def from_deezer(cls, album: AlbumMetadata, resp: dict) -> TrackMetadata:
        """Build track metadata from a Deezer API track response."""
        artists = deezer_artists(resp)
        credited = partial(_credited, deezer_credits(resp))
        composers = credited("composer")
        return cls(
            TrackInfo(str(resp["id"]), bool(resp.get("explicit_lyrics"))),
            resp["title"],
            album,
            ", ".join(artists),
            resp["track_position"],
            resp["disk_number"],
            ", ".join(composers) or None,
            isrc=resp.get("isrc"),
            artists=artists,
            composers=composers or None,
            lyricists=credited("author", "lyricist") or None,
            bpm=round(resp["bpm"]) if resp.get("bpm") else None,
            credits=_studio(credited),
        )

    @classmethod
    def from_soundcloud(cls, album: AlbumMetadata, resp: dict) -> TrackMetadata:
        """Build track metadata from a SoundCloud API track response."""
        publisher = resp.get("publisher_metadata") or {}
        return cls(
            TrackInfo(str(resp["id"]), bool(publisher.get("explicit"))),
            resp["title"].strip(),
            album,
            resp["user"]["username"],
            1,
            1,
            None,
            isrc=publisher.get("isrc"),
        )

    @classmethod
    def from_spotify(cls, album: AlbumMetadata, resp: dict) -> TrackMetadata:
        """Build track metadata from a Spotify API track response."""
        artists = [a["name"] for a in resp.get("artists") or [] if a.get("name")]
        isrc = (resp.get("external_ids") or {}).get("isrc")
        return cls(
            TrackInfo(str(resp["id"]), bool(resp.get("explicit"))),
            (resp.get("name") or "Unknown").strip(),
            album,
            ", ".join(artists) or album.albumartist,
            resp.get("track_number", 1),
            resp.get("disc_number", 1),
            None,
            isrc=isrc.upper() if isrc else None,
            artists=artists or None,
        )

    @classmethod
    def from_youtube(cls, album: AlbumMetadata, resp: dict) -> TrackMetadata:
        """A YouTube video as a track (YouTubeClient.get_metadata)."""
        artists = resp["artists"]
        return cls(
            TrackInfo(resp["id"]),
            resp["title"],
            album,
            ", ".join(artists) or album.albumartist,
            1,
            1,
            None,
            artists=artists or None,
        )

    @classmethod
    def from_tidal(cls, album: AlbumMetadata, resp: dict) -> TrackMetadata:
        """Build track metadata from a Tidal API track response."""
        title = resp["title"].strip()
        if version := resp.get("version"):
            title = f"{title} ({version})"
        artists = [a["name"] for a in resp.get("artists") or []] or [
            resp["artist"]["name"]
        ]
        credited = partial(_credited, tidal_credits(resp))
        composers = credited("composer")
        return cls(
            TrackInfo(str(resp["id"]), bool(resp.get("explicit"))),
            title,
            album,
            ", ".join(artists),
            resp.get("trackNumber", 1),
            resp.get("volumeNumber", 1),
            ", ".join(composers) or None,
            isrc=resp.get("isrc"),
            artists=artists,
            composers=composers or None,
            lyricists=credited("lyricist") or None,
            credits=_studio(credited),
            bpm=resp.get("bpm") or None,
            replaygain_gain=resp.get("replayGain"),
            replaygain_peak=resp.get("peak"),
            key=_key(resp.get("key"), resp.get("keyScale")),
        )

    @classmethod
    def from_resp(cls, album: AlbumMetadata, source, resp) -> TrackMetadata | None:
        """Dispatch to the from_* builder matching source."""
        if source not in SOURCES:
            raise ValueError(f"Invalid source {source}")
        return getattr(cls, f"from_{source}")(album, resp)

    def format_track_path(self, format_string: str, restrict: bool = False) -> str:
        # Available keys: "id", "tracknumber", "discnumber", "artist", "album",
        # "albumartist", "composer", "title", "explicit", "albumcomposer"
        none_text = "Unknown"

        def name(value: str, fallback: str = none_text) -> str:
            return restricted(value, fallback) if restrict else value

        info = {
            "id": self.info.id,
            "title": name(self.title, self.info.id),  # the id: one file per track
            "tracknumber": self.tracknumber,
            "discnumber": self.discnumber,
            "artist": name(self.artist),
            "album": name(self.album.album),
            # Alias requested upstream (PR #826).
            "albumtitle": name(self.album.album),
            "albumartist": name(self.album.albumartist),
            "albumcomposer": self.album.albumcomposer or none_text,
            "composer": self.composer or none_text,
            "explicit": " (Explicit) " if self.info.explicit else "",
        }
        return format_string.format(**info)
