import functools
import html
import re
from collections import Counter

SOURCES = frozenset({"qobuz", "tidal", "deezer", "soundcloud", "spotify", "youtube"})


def get_album_track_ids(source: str, resp) -> list[str]:
    if source == "qobuz" and "tracks" not in resp:
        # Qobuz's album/get stopped inlining "tracks" (July 2026); the client
        # requests extra=track_ids instead.
        return resp["track_ids"]
    tracklist = resp["tracks"]
    if source == "qobuz":
        tracklist = tracklist["items"]
    return [track["id"] for track in tracklist]


# Where each source puts a track's disc: Qobuz, Tidal, Deezer, Spotify.
_DISC_KEYS = ("media_number", "volumeNumber", "disk_number", "disc_number")


def disc_track_totals(resp: dict) -> frozendict[int, int]:
    """How many tracks each disc of an album has, from the tracks its response
    lists; empty when it lists none, or one without its disc."""
    tracks = resp.get("tracks")
    if isinstance(tracks, dict):  # Qobuz, when it still inlines them
        tracks = tracks.get("items")
    discs = [
        next((t[k] for k in _DISC_KEYS if t.get(k)), None)
        if isinstance(t, dict)
        else None
        for t in tracks or []
    ]
    if not discs or None in discs:
        return frozendict()
    return frozendict(Counter(map(int, discs)))


def deezer_artists(resp: dict) -> list[str]:
    """The credited artists of a Deezer album or track response."""
    contributors = resp.get("contributors") or []
    names = [c["name"] for c in contributors if c.get("type") == "artist"]
    return names or [safe_get(resp, "artist", "name", default="Unknown Artist")]


# The sources' release types as MusicBrainz names them in RELEASETYPE.
_RELEASE_TYPES = frozendict(
    {
        "album": "album",
        "ep": "ep",
        "epmini": "ep",
        "single": "single",
        "compile": "compilation",
        "compilation": "compilation",
    }
)


def release_type(value: str | None) -> str | None:
    """A source's release type as album, ep, single or compilation."""
    return _RELEASE_TYPES.get((value or "").lower())


# A comma-separated word that is part of a name, not a credit role.
_NAME_SUFFIXES = frozenset({"jr", "sr", "ii", "iii", "iv"})


def _qobuz_credits(resp: dict) -> list[tuple[str, set[str]]]:
    """Each credit of a Qobuz track response as (name, lower-cased roles).

    Qobuz's "performer" is a single display string ("A, B"), but "performers"
    lists every credit as "Name, Role[, Role] - Name, Role ...", in no fixed
    order: a clean and an explicit edition can list a feature first or last.
    """
    found = []
    for credit in (resp.get("performers") or "").split(" - "):
        parts = [part.strip() for part in credit.split(",")]
        # Roles are single CamelCase words after the name, which may itself
        # contain commas ("Tyler, The Creator", "Smith, Jr").
        roles: set[str] = set()
        while (
            len(parts) > 1
            and re.fullmatch(r"[A-Za-z]+", parts[-1])
            and parts[-1].lower() not in _NAME_SUFFIXES
        ):
            roles.add(parts.pop().lower())
        if name := ", ".join(parts):
            found.append((name, roles))
    return found


def role(name: str) -> str:
    """A credit's role as one lower-case word, the way Qobuz's read: Tidal's
    "Mixing Engineer" is "mixingengineer"."""
    return re.sub(r"[^a-z]", "", name.lower())


def tidal_credits(resp: dict) -> dict[str, list[str]]:
    """The people credited on a Tidal track, by role."""
    people: dict[str, list[str]] = {}
    for credit in resp.get("credits") or []:
        people.setdefault(role(credit.get("type") or ""), []).extend(
            c["name"] for c in credit.get("contributors") or [] if c.get("name")
        )
    return people


def deezer_credits(resp: dict) -> dict[str, list[str]]:
    """The people credited on a Deezer track (the website's data), by role."""
    people = resp.get("SNG_CONTRIBUTORS") or {}
    return {role(k): v for k, v in people.items() if isinstance(v, list)}


def qobuz_credited(resp: dict, *roles: str) -> list[str]:
    """The names credited with any of `roles` (lower case), once each."""
    return list(dict.fromkeys(n for n, r in _qobuz_credits(resp) if r & set(roles)))


def qobuz_artists(resp: dict) -> list[str]:
    """The credited artists of a Qobuz track response, one name each: the
    main artists, then the featured ones (the order Tidal lists them in).
    """
    main = qobuz_credited(resp, "mainartist")
    featured = qobuz_credited(resp, "featuredartist")
    return list(dict.fromkeys(main + featured))


def match_case(names: list[str], known: list[str | None]) -> list[str]:
    """`names`, each spelt as `known` spells it where they differ only in case:
    Qobuz's credits shout (LINKIN PARK) where its artist is Linkin Park."""
    spelled = {k.casefold(): k for k in known if k}
    return list(dict.fromkeys(spelled.get(n.casefold(), n) for n in names))


_EDITION = re.compile(
    r"[(\[]\s*([^()\[\]]*?\b(?:edition|version|remaster(?:ed)?|deluxe|expanded|anniversary)s?\b"
    r"[^()\[\]]*?)\s*[)\]]\s*$",
    re.IGNORECASE,
)


def edition_of(title: str | None) -> str | None:
    """The edition a title names at its end ("From Zero (Deluxe Edition)" is a
    Deluxe Edition), for the sources that do not list one apart as Qobuz does."""
    found = _EDITION.search(title or "")
    return found[1] if found else None


def gtin13(code) -> str | None:
    """A barcode as the 13 digits of an EAN: the services send the same product
    as 13 digits (Qobuz), 12 (a UPC) or 14 (a GTIN-14, with zeros before it)."""
    digits = re.sub(r"\D", "", str(code or "")).lstrip("0")
    return digits.zfill(13) if digits else None


def plain_text(text: str | None) -> str | None:
    """A description without Tidal's [wimpLink] or HTML markup."""
    text = re.sub(r"<br\s*/?>|</?p>", " ", text or "")  # line breaks
    text = re.sub(r"\[/?wimpLink[^\]]*\]|<[^>]+>", "", text)  # links
    return " ".join(html.unescape(text).split()) or None


def safe_get(dictionary, *keys, default=None):
    """dictionary[k1][k2]..., or default where a level is missing or no dict."""
    return functools.reduce(
        lambda d, key: d.get(key, default) if isinstance(d, dict) else default,
        keys,
        dictionary,
    )


def typed[T](thing, expected_type: type[T]) -> T:
    """thing, checked to be what a service's response promised."""
    if not isinstance(thing, expected_type):
        raise TypeError(f"Expected {expected_type}, got {type(thing).__name__}")
    return thing


# Tidal's audioQuality values mapped to streamrip's quality ids. HI_RES was MQA
# (retired by Tidal); HI_RES_LOSSLESS is 24-bit FLAC.
TIDAL_QUALITY_IDS: frozendict[str, int] = frozendict(
    {
        "LOW": 0,
        "HIGH": 1,
        "LOSSLESS": 2,
        "HI_RES": 3,
        "HI_RES_LOSSLESS": 3,
    }
)


def tidal_quality_id(audio_quality: str | None) -> int:
    """Quality id for a Tidal audioQuality value, tolerating unknown ones."""
    if audio_quality is None:
        return 0
    return TIDAL_QUALITY_IDS.get(audio_quality, 2)


def format_quality(
    container: str,
    bit_depth: int | None,
    sampling_rate: float | None,
) -> str:
    """Quality label, e.g. "[FLAC 24B-96kHz]"."""
    # Qobuz defaults missing values to -1/-1.0, which is truthy.
    if bit_depth and bit_depth > 0 and sampling_rate and sampling_rate > 0:
        return f"[{container} {bit_depth}B-{sampling_rate:g}kHz]"
    return f"[{container}]"


def get_quality_id(
    bit_depth: int | None,
    sampling_rate: float | None,
) -> int:
    """streamrip's quality id (1-4) for a bit depth and a sampling rate in kHz."""
    if bit_depth is None or sampling_rate is None:  # is lossy
        return 1

    if bit_depth == 16:
        return 2

    if bit_depth == 24:
        if sampling_rate <= 96:
            return 3

        return 4

    raise ValueError(f"Invalid {bit_depth = }")
