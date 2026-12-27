"""Moving liked songs and playlists between Spotify, Tidal and CSV."""

from __future__ import annotations

import base64
import csv
import hashlib
import shutil
import time
from itertools import starmap
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlsplit

import mutagen
import pytest
import requests
import responses
from click.testing import CliRunner
from playlist_support import (
    ISRC_A,
    ISRC_B,
    FakeProvider,
    FakeServices,
    config_at,
    sent_form,
    sent_json,
    sent_query,
    track,
)

from streamrip.client.audio_match import best_match, score
from streamrip.client.spotify import pkce_pair
from streamrip.config import Config
from streamrip.exceptions import FFmpegNotFoundError
from streamrip.rip import accounts_cli, playlist_cli
from streamrip.rip.cli import rip
from streamrip.sync.auth import (
    ClientCredentials,
    ConfigTokenStore,
    OAuthClient,
    StoredToken,
    Token,
)
from streamrip.sync.csvio import COLUMNS, read_tracks, write_tracks
from streamrip.sync.engine import (
    import_albums,
    import_tracks,
    resolve_tracks,
    select_tracks,
)
from streamrip.sync.errors import (
    ApiError,
    CsvError,
    LoginError,
    NetworkError,
    NotLoggedInError,
    ProviderError,
    QuotaExceededError,
)
from streamrip.sync.http import ApiClient
from streamrip.sync.m3u import Library, read_file, write_m3u8
from streamrip.sync.models import PlaylistInfo, Track
from streamrip.sync.providers.base import search_queries
from streamrip.sync.providers.spotify import API, SpotifyProvider, parse_track
from streamrip.sync.providers.tidal import (
    TidalOAuth,
    TidalProvider,
    parse_duration,
    parse_tracks,
)
from streamrip.sync.services import Services

# --- test_playlist_auth.py -------------------------------------------------

TOKEN_URL = "https://auth.test/token"


class DemoOAuth(OAuthClient):
    name = "spotify"
    label = "Demo"
    authorize_endpoint = "https://auth.test/authorize"
    token_endpoint = TOKEN_URL
    scopes = ("read", "write")


def demo(secret: str = "") -> DemoOAuth:
    return DemoOAuth("cid", "http://127.0.0.1:8888/cb", secret)


def store_at(tmp_path) -> ConfigTokenStore:
    return ConfigTokenStore(config_at(tmp_path))


def test_the_pkce_challenge_is_the_sha256_of_the_verifier():
    verifier, challenge = pkce_pair()
    digest = hashlib.sha256(verifier.encode()).digest()
    assert challenge == base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def test_the_authorize_url_carries_pkce_state_and_scopes():
    query = parse_qs(urlsplit(demo().authorize_url("STATE", "CHAL")).query)
    assert query["state"] == ["STATE"]
    assert query["code_challenge"] == ["CHAL"]
    assert query["scope"] == ["read write"]
    assert query["redirect_uri"] == ["http://127.0.0.1:8888/cb"]


def test_a_login_is_written_to_the_config_at_once(tmp_path):
    store = store_at(tmp_path)
    assert store.load("spotify") is None
    store.save("spotify", Token("A", "R", 1234.0, "user-library-read"))
    store.save("tidal", Token("TA", "TR", 99.0))
    again = Config(tmp_path / "config.toml")  # what another streamrip reads
    assert again.file.spotify.access_token == "A"
    # Tidal's official API has a login of its own, next to the download login.
    assert (again.file.tidal.api_access_token, again.file.tidal.access_token) == (
        "TA",
        "",
    )
    assert ConfigTokenStore(again).load("tidal") == Token("TA", "TR", 99.0)


def test_the_download_login_of_spotify_is_the_playlist_login(tmp_path):
    config = config_at(
        tmp_path,
        spotify={"access_token": "A", "refresh_token": "R", "token_expiry": "50"},
    )
    assert ConfigTokenStore(config).load("spotify") == Token("A", "R", 50.0)


@responses.activate
def test_exchange_sends_the_verifier_and_parses_the_token():
    responses.post(
        TOKEN_URL,
        json={"access_token": "A", "refresh_token": "R", "expires_in": 100},
    )
    token = demo().exchange("CODE", "VERIFIER")
    form = sent_form(responses.calls[0])
    assert form["code"] == ["CODE"]
    assert form["code_verifier"] == ["VERIFIER"]
    assert "client_secret" not in form
    assert (token.access_token, token.refresh_token) == ("A", "R")
    assert not token.expired()


@responses.activate
def test_refresh_keeps_the_old_refresh_token_when_none_is_returned():
    responses.post(TOKEN_URL, json={"access_token": "NEW", "expires_in": 100})
    fresh = demo("S").refresh(Token("OLD", "R", 0))
    assert (fresh.access_token, fresh.refresh_token) == ("NEW", "R")


@responses.activate
def test_client_credentials_use_basic_auth_and_are_cached():
    responses.post(TOKEN_URL, json={"access_token": "APP", "expires_in": 1000})
    provider = ClientCredentials(demo("S"))
    assert provider() == provider() == "APP"
    assert len(responses.calls) == 1
    basic = base64.b64encode(b"cid:S").decode()
    assert responses.calls[0].request.headers["Authorization"] == f"Basic {basic}"


@responses.activate
def test_token_endpoint_errors_become_login_errors():
    responses.post(
        TOKEN_URL,
        status=400,
        json={"error": "invalid_grant", "error_description": "Code expired"},
    )
    with pytest.raises(LoginError, match="Code expired"):
        demo().exchange("CODE", "V")


@responses.activate
@pytest.mark.parametrize(
    "answer",
    [{"body": "<html>Down for maintenance</html>"}, {"json": {"token_type": "Bearer"}}],
)
def test_a_token_answer_that_makes_no_sense_is_a_login_error(answer):
    responses.post(TOKEN_URL, **answer)
    with pytest.raises(LoginError, match="usable token"):
        demo().exchange("CODE", "V")


@responses.activate
def test_an_expired_token_is_refreshed_and_saved(tmp_path):
    store = store_at(tmp_path)
    provider = StoredToken(demo(), store)
    with pytest.raises(NotLoggedInError):
        provider()
    store.save("spotify", Token("old", "R", time.time() - 10))
    responses.post(TOKEN_URL, json={"access_token": "new", "expires_in": 100})
    assert provider() == "new"
    assert store.load("spotify").access_token == "new"
    assert provider() == "new"
    assert len(responses.calls) == 1


@responses.activate
def test_a_token_another_program_already_refreshed_is_not_refreshed_again(tmp_path):
    # Refresh tokens can be single-use: spending the same one twice kills the login.
    config_at(tmp_path)
    ours, theirs = Config(tmp_path / "config.toml"), Config(tmp_path / "config.toml")
    ConfigTokenStore(ours).save("spotify", Token("old", "R1", 0))
    ConfigTokenStore(theirs).reload("spotify")
    ConfigTokenStore(theirs).save("spotify", Token("fresh", "R2", time.time() + 3600))

    assert StoredToken(demo(), ConfigTokenStore(ours))() == "fresh"
    assert len(responses.calls) == 0


@responses.activate
def test_a_failed_refresh_asks_for_a_new_login(tmp_path):
    store = store_at(tmp_path)
    store.save("spotify", Token("old", "R", 0))
    responses.post(TOKEN_URL, status=400, json={"error": "invalid_grant"})
    with pytest.raises(NotLoggedInError, match="streamrip login spotify"):
        StoredToken(demo(), store)()


@responses.activate
def test_a_login_server_in_trouble_is_not_an_expired_session(tmp_path):
    # "Log in again" would be the wrong advice for a 503.
    store = store_at(tmp_path)
    store.save("spotify", Token("old", "R", 0))
    responses.post(TOKEN_URL, status=503)
    with pytest.raises(NetworkError, match="HTTP 503"):
        StoredToken(demo(), store)()
    assert store.load("spotify") == Token("old", "R", 0)


# --- test_playlist_cli.py --------------------------------------------------

CATALOG = [
    track("Song A", "Artist A", ids={"tidal": "1"}, isrc=ISRC_A),
    track("Song B", "Artist B", ids={"tidal": "2"}),
]


@pytest.fixture
def cli(tmp_path, monkeypatch, capsys):
    """Run `streamrip *args` on a config in tmp_path, with `services` in place of
    the real ones: (exit code, stdout, stderr)."""

    def invoke(*args, services=None):
        if services is not None:
            services.config.session.metadata.musicbrainz = False
            monkeypatch.setattr(playlist_cli, "_services", lambda _ctx: services)
            monkeypatch.setattr(accounts_cli, "Services", lambda _config: services)
        config = tmp_path / "config.toml"
        if not config.exists():
            config_at(tmp_path)
        result = CliRunner().invoke(rip, ["--config-path", str(config), *args])
        captured = capsys.readouterr()
        stderr = result.stderr + captured.err
        return result.exit_code, result.stdout + captured.out, stderr

    return invoke


def liked_songs(tmp_path, *liked):
    return FakeServices(tmp_path, spotify=FakeProvider("spotify", liked=liked))


def test_export_liked_songs_to_csv(tmp_path, cli):
    liked = track(
        "Song A", "Artist A", ids={"spotify": "spotify:track:1"}, isrc=ISRC_A, album="A"
    )
    out = tmp_path / "liked.csv"
    code, stdout, _ = cli(
        *("playlist", "export", "spotify", "--liked", "-o", str(out)),
        services=liked_songs(tmp_path, liked),
    )
    assert code == 0
    assert read_tracks(out) == [liked]
    assert "1 tracks" in stdout


def test_export_all_keeps_playlists_whose_file_names_would_collide(tmp_path, cli):
    spotify = FakeProvider("spotify", liked=[track("Liked one")])
    for name, title in [
        ("Chill", "First"),
        ("Chill", "Second"),  # Spotify lets two playlists share a name
        ("Road/trip", "Third"),
        ("Road:trip", "Fourth"),  # a file name drops what told these apart
        ("Empty", None),
    ]:
        spotify.existing_playlist(name, *([track(title)] if title else []))

    folder = tmp_path / "all"
    code, _, stderr = cli(
        *("playlist", "export", "spotify", "--all", "-q", "-o", str(folder)),
        services=FakeServices(tmp_path, spotify=spotify),
    )
    assert code == 0
    written = {p.name: [t.title for t in read_tracks(p)] for p in folder.iterdir()}
    assert written == {
        "Liked Songs.csv": ["Liked one"],
        "Chill.csv": ["First"],
        "Chill (2).csv": ["Second"],
        "Road_trip.csv": ["Third"],
        "Road_trip (2).csv": ["Fourth"],
    }
    assert "skipping 'Empty': it is empty" in stderr


def test_a_missing_or_empty_playlist_is_an_error_not_a_traceback(tmp_path, cli):
    tidal = FakeProvider("tidal")
    tidal.existing_playlist("Empty")
    services = FakeServices(tmp_path, tidal=tidal)
    out = tmp_path / "x.csv"
    for name, error in [("missing", "No playlist"), ("Empty", "is empty")]:
        args = ("playlist", "export", "tidal", "--playlist", name, "-o", str(out))
        code, _, stderr = cli(*args, services=services)
        assert code == 1
        assert error in stderr
    assert not out.exists()


def test_import_a_file_without_a_header_row(tmp_path, cli):
    csv_file = tmp_path / "in.csv"
    csv_file.write_text("Artist A,Song A\nNobody,Nothing\n", encoding="utf-8")
    tidal = FakeProvider("tidal", CATALOG)
    unmatched = tmp_path / "unmatched.csv"
    code, stdout, _ = cli(
        *("playlist", "import", "tidal", str(csv_file), "--playlist", "Mix", "-q"),
        *("--unmatched", str(unmatched)),
        services=FakeServices(tmp_path, tidal=tidal),
    )
    assert code == 0
    assert [tidal.native_id(t) for t in tidal.playlists_by_id["pl1"][1]] == ["1"]
    assert "Mix: 1 matched, 1 not found; added 1" in stdout
    assert [t.title for t in read_tracks(unmatched)] == ["Nothing"]


def test_import_dry_run_and_an_empty_file(tmp_path, cli):
    csv_file = tmp_path / "in.csv"
    write_tracks(csv_file, [Track("Song A", ["Artist A"], isrc=ISRC_A)])
    tidal = FakeProvider("tidal", CATALOG)
    services = FakeServices(tmp_path, tidal=tidal)
    code, stdout, _ = cli(
        *("playlist", "import", "tidal", str(csv_file), "--dry-run", "-q"),
        services=services,
    )
    assert code == 0
    assert tidal.playlists_by_id == {}
    assert "would add 1" in stdout

    empty = tmp_path / "empty.csv"
    empty.write_text("", encoding="utf-8")
    code, _, stderr = cli("playlist", "import", "tidal", str(empty), services=services)
    assert code == 1
    assert "No tracks found" in stderr


def test_import_albums_like_csv2tidal(tmp_path, cli):
    csv_file = tmp_path / "albums.csv"
    csv_file.write_text("Daft Punk,Discovery\n", encoding="utf-8")  # artist,album
    tidal = FakeProvider("tidal")
    tidal.albums = [track("Discovery", "Daft Punk", ids={"tidal": "5"})]
    code, stdout, _ = cli(
        *("playlist", "import", "tidal", str(csv_file), "--albums", "-q"),
        services=FakeServices(tmp_path, tidal=tidal),
    )
    assert code == 0
    assert [a.ids for a in tidal.favorite_albums] == [{"tidal": "5"}]
    assert "Favourite albums: 1 matched, 0 not found; added 1" in stdout


def test_a_transfer_creates_a_playlist_and_reports_every_track(tmp_path, cli):
    liked = [
        Track("Song A", ["Artist A"], isrc=ISRC_A),
        Track("Song B (Live)", ["Artist B"], duration_ms=200_000),
    ]
    tidal = FakeProvider("tidal", CATALOG)
    services = FakeServices(
        tmp_path, spotify=FakeProvider("spotify", liked=liked), tidal=tidal
    )
    report = tmp_path / "audit.csv"
    code, stdout, _ = cli(
        *(
            "playlist",
            "transfer",
            "spotify",
            "tidal",
            "--liked",
            "--report",
            str(report),
        ),
        services=services,
    )
    assert code == 0
    assert [name for name, _ in tidal.playlists_by_id.values()] == [
        "Liked Songs (from Spotify)"
    ]
    assert "Artist B - Song B (Live): only another version; closest:" in stdout
    rows = {r["wanted title"]: r for r in csv.DictReader(report.open(encoding="utf-8"))}
    matched, missed = rows["Song A"], rows["Song B (Live)"]
    assert (matched["result"], matched["how"]) == ("matched", "isrc")
    assert missed["result"] == "not found"
    assert missed["found title"] == "Song B"  # the closest it came


def test_a_transfer_to_the_same_service_is_refused(tmp_path, cli):
    services = liked_songs(tmp_path, track("Song A"))
    code, _, stderr = cli(
        *("playlist", "transfer", "spotify", "spotify", "--liked"), services=services
    )
    assert code == 2
    assert "the same service" in stderr


def test_a_transfer_keeps_playlists_that_share_a_name_apart(tmp_path, cli):
    spotify = FakeProvider("spotify")
    spotify.existing_playlist("Chill", track("Song A", "Artist A", isrc=ISRC_A))
    spotify.existing_playlist("chill", track("Song B", "Artist B"))
    tidal = FakeProvider("tidal", CATALOG)
    code, _, _ = cli(
        *("playlist", "transfer", "spotify", "tidal", "--all", "-q"),
        services=FakeServices(tmp_path, spotify=spotify, tidal=tidal),
    )
    assert code == 0
    assert {
        name: [t.title for t in ts] for name, ts in tidal.playlists_by_id.values()
    } == {
        "Chill": ["Song A"],
        "chill (2)": ["Song B"],
    }


def test_liked_songs_go_to_the_favourites(tmp_path, cli):
    tidal = FakeProvider("tidal", CATALOG)
    spotify = FakeProvider(
        "spotify", liked=[Track("Song A", ["Artist A"], isrc=ISRC_A)]
    )
    services = FakeServices(tmp_path, spotify=spotify, tidal=tidal)
    code, stdout, _ = cli(
        *("playlist", "transfer", "spotify", "tidal", "--sync-favorites", "-q"),
        services=services,
    )
    assert code == 0
    assert tidal.playlists_by_id == {}
    assert [tidal.native_id(t) for t in tidal.liked] == ["1"]
    assert "Liked Songs: 1 matched" in stdout

    csv_file = tmp_path / "in.csv"
    write_tracks(csv_file, [Track("Song B", ["Artist B"])])
    code, _, _ = cli(
        *("playlist", "import", "tidal", str(csv_file), "--to-favorites", "-q"),
        services=services,
    )
    assert code == 0
    assert [tidal.native_id(t) for t in tidal.liked] == ["1", "2"]


def test_without_an_app_it_says_how_to_make_one(cli):
    code, _, stderr = cli("playlist", "list", "tidal")
    assert code == 1
    assert "developer.tidal.com" in stderr
    assert "streamrip login tidal-library" in stderr


def test_accounts_and_logout(tmp_path, cli):
    code, stdout, _ = cli("accounts")
    assert code == 0
    assert "needs an app first" in stdout
    assert "not logged in" in stdout

    tidal = {"api_client_id": "c", "api_client_secret": "s"}
    tidal |= {"api_access_token": "a", "api_refresh_token": "r"}
    config_at(tmp_path, tidal=tidal)
    assert "tidal-library  logged in" in cli("accounts")[1]
    code, stdout, _ = cli("logout", "tidal-library")
    assert code == 0
    assert "Logged out of Tidal library" in stdout
    saved = Config(tmp_path / "config.toml").file.tidal
    assert (saved.api_access_token, saved.api_client_id) == ("", "c")  # the app stays


def test_the_tidal_api_login_asks_for_the_app_and_keeps_the_login(
    tmp_path, cli, monkeypatch
):
    services = FakeServices(tmp_path)
    services.config.session.tidal.api_client_id = ""
    answers = iter(["my-client-id", "my-secret"])
    monkeypatch.setattr(accounts_cli.Prompt, "ask", lambda *_a, **_k: next(answers))
    monkeypatch.setattr(accounts_cli, "launch", lambda _url: None)
    monkeypatch.setattr(accounts_cli, "browser_code", AsyncMock(return_value="CODE"))
    monkeypatch.setattr(FakeServices, "oauth", Services.oauth)  # a Tidal login
    token = Token("ACCESS", "REFRESH", 4_000_000_000)
    monkeypatch.setattr(TidalOAuth, "exchange", lambda self, code, verifier: token)

    code, stdout, _ = cli("login", "tidal-library", services=services)
    assert code == 0
    assert "Logged in to Tidal library" in stdout
    saved = Config(tmp_path / "config.toml").file.tidal
    assert (saved.api_client_id, saved.api_client_secret) == (
        "my-client-id",
        "my-secret",
    )
    assert (saved.api_access_token, saved.api_refresh_token) == ("ACCESS", "REFRESH")


def fake_session(main=None, error=None):
    """A stand-in for the downloads' session: gives `main`, or raises `error`."""

    class Session:
        def __init__(self, _ctx):
            pass

        async def __aenter__(self):
            if error:
                raise error
            return main

        async def __aexit__(self, *_):
            pass

    return Session


def test_download_hands_each_list_to_the_downloads(tmp_path, cli, monkeypatch):
    spotify = FakeProvider("spotify", liked=[track("Song A", "Artist A")])
    spotify.existing_playlist("Road trip", track("Song B", "Artist B"))
    asked = []

    class Main:
        async def resolve_csv(self, name, tracks, source, fallback):
            asked.append((name, [t.title for t in tracks], source, fallback))

        async def rip(self):
            asked.append("rip")
            return True

    monkeypatch.setattr(playlist_cli, "main_session", fake_session(Main()))
    code, _, _ = cli(
        *("playlist", "download", "spotify", "--all", "-q", "--source", "qobuz"),
        *("-fs", "deezer"),
        services=FakeServices(tmp_path, spotify=spotify),
    )
    assert code == 0
    assert asked == [
        ("Liked Songs", ["Song A"], "qobuz", "deezer"),
        ("Road trip", ["Song B"], "qobuz", "deezer"),
        "rip",
    ]


def test_a_download_without_ffmpeg_is_a_message_not_a_traceback(
    tmp_path, cli, monkeypatch
):
    error = FFmpegNotFoundError("No ffmpeg installation found")
    monkeypatch.setattr(playlist_cli, "main_session", fake_session(error=error))
    code, stdout, stderr = cli(
        *("playlist", "download", "spotify", "--liked", "-q", "--source", "qobuz"),
        services=liked_songs(tmp_path, track("Song A")),
    )
    assert code == 1
    assert "No ffmpeg installation found" in stdout + stderr
    assert "Traceback" not in stdout + stderr


# --- test_playlist_csv.py --------------------------------------------------


def write(tmp_path, text: str, encoding: str = "utf-8"):
    path = tmp_path / "in.csv"
    path.write_text(text, encoding=encoding)
    return path


def test_round_trip(tmp_path):
    tracks = [
        Track(
            "Get Lucky",
            ["Daft Punk", "Pharrell Williams"],
            "Random Access Memories",
            248000,
            isrc=ISRC_A,
            ids={"spotify": "spotify:track:abc"},
        ),
        Track('Comma, "quotes" and ünïcode', ["Tyler, The Creator"]),
    ]
    path = tmp_path / "out" / "tracks.csv"  # the folder is created
    assert write_tracks(path, tracks) == 2
    assert path.read_text(encoding="utf-8").splitlines()[0] == ",".join(COLUMNS)
    assert read_tracks(path) == tracks


def test_a_file_without_a_header_row_is_artist_then_title(tmp_path):
    tracks = read_tracks(write(tmp_path, "Daft Punk,Get Lucky\nBjörk,Jóga\n"))
    assert [(t.artists, t.title) for t in tracks] == [
        (["Daft Punk"], "Get Lucky"),
        (["Björk"], "Jóga"),
    ]


def test_a_list_of_albums_takes_the_album_as_title(tmp_path):
    (t,) = read_tracks(write(tmp_path, "Artist,Album\nDaft Punk,Discovery\n"))
    assert (t.artists, t.title) == (["Daft Punk"], "Discovery")


def test_rows_with_the_wrong_column_count_are_skipped_not_fatal(tmp_path):
    text = "Only one column\nA,B,extra column\n\n"
    assert [t.title for t in read_tracks(write(tmp_path, text))] == ["B"]


def test_column_names_of_other_exporters_are_understood(tmp_path):
    text = (
        "Track URI,Track Name,Album Name,Artist Name(s),Duration (ms)\n"
        "spotify:track:xyz,Song,Album,A;B,201000\n"
    )
    (t,) = read_tracks(write(tmp_path, text, "utf-8-sig"))  # Excel adds a BOM
    assert (t.title, t.artists, t.album, t.duration_ms, t.ids) == (
        "Song",
        ["A", "B"],
        "Album",
        201000,
        {"spotify": "spotify:track:xyz"},
    )


def test_junk_values_are_ignored(tmp_path):
    text = "title,artists,duration_ms,isrc,spotify_uri\nX,Y,not-a-number,ISRC1,https://example.com\n"
    (t,) = read_tracks(write(tmp_path, text))
    assert (t.duration_ms, t.isrc, t.ids) == (None, None, {})


def test_a_file_the_csv_reader_gives_up_on_is_a_csv_error(tmp_path):
    # A quote that is never closed makes the rest one field, and past 128 KiB the reader refuses.
    text = 'title,artists\n"Unclosed,Artist\n' + "Song,Artist\n" * 12_000
    with pytest.raises(CsvError, match=r"in\.csv cannot be read as CSV"):
        read_tracks(write(tmp_path, text))


# --- test_playlist_http.py -------------------------------------------------

URL = "https://api.test/thing"


def make_client(sleeps: list[float] | None = None, **kwargs) -> ApiClient:
    """The token is "t1", or "t2" after a refresh; it never really sleeps."""
    sleep = sleeps.append if sleeps is not None else (lambda _: None)
    return ApiClient(
        "https://api.test", lambda force: "t2" if force else "t1", sleep=sleep, **kwargs
    )


@responses.activate
def test_sends_the_bearer_token_and_returns_json():
    responses.get(URL, json={"ok": True})
    assert make_client().request("GET", "/thing") == {"ok": True}
    assert responses.calls[0].request.headers["Authorization"] == "Bearer t1"


@responses.activate
def test_refreshes_the_token_once_on_401():
    responses.get(URL, status=401)
    responses.get(URL, json={"ok": True})
    assert make_client().request("GET", "/thing") == {"ok": True}
    assert responses.calls[1].request.headers["Authorization"] == "Bearer t2"


@responses.activate
def test_a_second_401_is_an_error_not_a_loop():
    responses.get(URL, status=401, json={"error": {"status": 401, "message": "x"}})
    with pytest.raises(ApiError) as exc:
        make_client().request("GET", "/thing")
    assert exc.value.status == 401
    assert len(responses.calls) == 2


@responses.activate
@pytest.mark.parametrize(
    ("asked", "waited"),
    [("3", 3.0), ("600", 60.0), ("Wed, 21 Oct 2026 07:28:00 GMT", 1.0)],
    ids=["seconds", "capped", "a date"],
)
def test_429_waits_for_retry_after_and_retries(asked, waited):
    responses.get(URL, status=429, headers={"Retry-After": asked})
    responses.get(URL, json={"ok": True})
    sleeps: list[float] = []
    assert make_client(sleeps).request("GET", "/thing") == {"ok": True}
    assert sleeps == [waited]


@responses.activate
def test_quota_exceeded_fails_at_once_without_waiting():
    quota = {"error": {"status": 429, "reason": "QUOTA_EXCEEDED"}}
    responses.get(URL, status=429, json=quota)
    sleeps: list[float] = []
    with pytest.raises(QuotaExceededError):
        make_client(sleeps).request("GET", "/thing")
    assert sleeps == []
    assert len(responses.calls) == 1


@responses.activate
def test_gives_up_after_max_retries():
    responses.get(URL, status=429)
    with pytest.raises(ApiError) as exc:
        make_client(max_retries=2).request("GET", "/thing")
    assert exc.value.status == 429
    assert len(responses.calls) == 3


@responses.activate
def test_server_errors_are_retried_with_backoff():
    responses.get(URL, status=503)
    responses.get(URL, status=503)
    responses.get(URL, json={"ok": True})
    sleeps: list[float] = []
    assert make_client(sleeps).request("GET", "/thing") == {"ok": True}
    assert sleeps == [1.0, 2.0]


@responses.activate
@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({"error": {"status": 403, "message": "Forbidden by Spotify"}}, "Forbidden"),
        ({"errors": [{"title": "Forbidden", "detail": "Missing scope"}]}, "Missing"),
        ({"error": "invalid_grant", "error_description": "Bad code"}, "Bad code"),
    ],
    ids=["spotify", "tidal", "oauth"],
)
def test_error_messages_from_all_three_api_styles(body, expected):
    responses.get(URL, status=403, json=body)
    with pytest.raises(ApiError, match=expected) as exc:
        make_client().request("GET", "/thing")
    assert exc.value.status == 403


@responses.activate
def test_a_network_failure_is_a_network_error():
    responses.get(URL, body=requests.ConnectionError("no route to host"))
    with pytest.raises(NetworkError, match=r"api\.test"):
        make_client().request("GET", "/thing")


@responses.activate
@pytest.mark.parametrize(
    "link",
    [
        "https://elsewhere.test/page2",
        "http://api.test/page2",  # our host, but unencrypted
        "https://api.test@evil.example/page2",
    ],
)
def test_the_token_is_never_sent_to_another_address(link):
    with pytest.raises(NetworkError, match="another address"):
        make_client().request("GET", link)
    assert len(responses.calls) == 0


# --- test_playlist_m3u.py --------------------------------------------------

HERE = Path(__file__).parent


def tagged(folder: Path, name: str, source: str, **tags) -> Path:
    """A copy of a silent test file, with these (easy) tags."""
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(HERE / source, path)
    audio = mutagen.File(path, easy=True)
    for key, value in tags.items():
        audio[key] = value
    audio.save()
    return path


@pytest.fixture
def library(tmp_path) -> Path:
    music = tmp_path / "Music"
    flac, m4a = "silence.flac", "silence.m4a"
    song_a = {"title": "Song A", "artist": "Artist A", "isrc": ISRC_A}
    # One recording on two releases; the file names say nothing, the ISRC finds it.
    tagged(music, "Various/Hits/07. Song A.flac", flac, **song_a, date="2020")
    tagged(
        music, "Artist A/Album/01. sng a (Explicit).flac", flac, **song_a, date="2001"
    )
    # No ISRC: found by title and artist.
    tagged(music, "Artist B/02. Song B.m4a", m4a, title="Song B", artist="Artist B")
    (music / "cover.jpg").write_bytes(b"not audio")
    return music


def test_tags_are_read_from_flac_and_m4a(tmp_path):
    flac = tagged(tmp_path, "a.flac", "silence.flac", title="T", isrc="us-aaa-00-00001")
    m4a = tagged(tmp_path, "b.m4a", "silence.m4a", title="U", isrc=ISRC_B)
    assert read_file(flac).isrc == ISRC_A  # in its canonical form
    assert (read_file(m4a).title, read_file(m4a).isrc) == ("U", ISRC_B)


def test_a_playlist_points_at_the_files_of_the_library(tmp_path, library):
    music = Library.scan(library)
    assert music.size == 3  # the cover is not music
    wanted = [
        track("Song A", "Artist A", isrc=ISRC_A),
        track("Song B", "Artist B", duration_ms=None),  # the test files are silent
        track("Not here", "Nobody"),
    ]
    playlist = tmp_path / "Music" / "Playlists" / "Mix.m3u8"
    written, missing = write_m3u8(playlist, wanted, music)
    assert (written, [t.title for t in missing]) == (2, ["Not here"])
    lines = playlist.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "#EXTM3U"
    assert lines[1].endswith(",Artist A - Song A")
    # Relative to the playlist, so the library can be mounted elsewhere.
    assert lines[2] == "../Artist A/Album/01. sng a (Explicit).flac"
    assert lines[4] == "../Artist B/02. Song B.m4a"

    write_m3u8(playlist, wanted[:1], music, absolute=True)
    assert playlist.read_text(encoding="utf-8").splitlines()[2] == str(
        library / "Artist A/Album/01. sng a (Explicit).flac"
    )


def test_a_file_is_found_however_its_tag_joins_the_artists(tmp_path):
    # Picard writes "A feat. B" where the service lists A and B.
    artist = "Calvin Harris feat. Rihanna"
    tagged(tmp_path, "a.flac", "silence.flac", title="Song", artist=artist)
    wanted = Track("Song", ["Calvin Harris", "Rihanna"])
    assert Library.scan(tmp_path).find(wanted) is not None


def test_a_linked_file_keeps_its_path_in_the_library(tmp_path):
    # A player may see only the library, not the disk a link in it leads to.
    real = tagged(tmp_path / "disk", "a.flac", "silence.flac", title="A", isrc=ISRC_A)
    tagged(
        tmp_path / "nas" / "Artist", "b.flac", "silence.flac", title="B", isrc=ISRC_B
    )
    music = tmp_path / "Music"
    music.mkdir()
    (music / "a.flac").symlink_to(real)
    (music / "Artist").symlink_to(tmp_path / "nas" / "Artist")  # a linked folder
    # The playlists through a link to the library, the library by its real path.
    (tmp_path / "home").mkdir()
    (tmp_path / "home" / "Music").symlink_to(music)
    playlist = tmp_path / "home" / "Music" / "Playlists" / "x.m3u8"
    wanted = [track("A", isrc=ISRC_A), track("B", isrc=ISRC_B)]
    write_m3u8(playlist, wanted, Library.scan(music))
    assert playlist.read_text(encoding="utf-8").splitlines()[2::2] == [
        "../a.flac",
        "../Artist/b.flac",
    ]


def test_without_a_library_the_playlist_only_describes_the_tracks(tmp_path):
    path = tmp_path / "x.m3u8"
    wanted = [track("Song A", "Artist A", album="Album", duration_ms=200_000)]
    assert write_m3u8(path, wanted) == (1, [])
    assert (
        path.read_text(encoding="utf-8")
        == "#EXTM3U\n#EXTINF:200,Artist A - Song A\n#EXTALB:Album\n"
    )


def test_export_writes_m3u8_playlists_and_what_the_library_lacks(
    tmp_path, library, monkeypatch
):
    spotify = FakeProvider(
        "spotify",
        liked=[track("Song A", "Artist A", isrc=ISRC_A), track("Gone", "Nobody")],
    )
    spotify.existing_playlist(
        "Road trip", track("Song B", "Artist B", duration_ms=None)
    )
    monkeypatch.setattr(
        playlist_cli, "_services", lambda _ctx: FakeServices(tmp_path, spotify=spotify)
    )
    monkeypatch.setenv("STREAMRIP_NO_UPDATE_CHECK", "1")
    config_at(tmp_path)
    out, unmatched = tmp_path / "lists", tmp_path / "unmatched.csv"
    args = ["--config-path", str(tmp_path / "config.toml")]
    args += ["playlist", "export", "spotify", "--all", "-q", "--format", "m3u8"]
    args += ["--library", str(library), "-o", str(out), "--unmatched", str(unmatched)]

    result = CliRunner().invoke(rip, args)

    assert result.exit_code == 0, result.output
    assert sorted(p.name for p in out.iterdir()) == [
        "Liked Songs.m3u8",
        "Road trip.m3u8",
    ]
    assert "../Music/Artist B/02. Song B.m4a" in (out / "Road trip.m3u8").read_text(
        encoding="utf-8"
    )
    assert [t.title for t in read_tracks(unmatched)] == ["Gone"]


# --- test_playlist_matching.py ---------------------------------------------


def t(title: str, *artists: str, duration_ms: int | None = 200_000, album: str = ""):
    return Track(title, list(artists or ["Artist"]), album, duration_ms)


# How one service writes a track, and how another writes the same recording.
@pytest.mark.parametrize(
    ("wanted", "found"),
    [
        (
            t("Travesuras", "Nicky Jam x J Balvin"),
            t("Travesuras", "Nicky Jam", "J Balvin", duration_ms=206_000),
        ),
        (
            t("Thrift Shop", "Macklemore & Ryan Lewis"),
            t("Thrift Shop (feat. Wanz)", "Macklemore", "Ryan Lewis"),
        ),
        (
            t("Don\u2019t Stop Me Now", "Queen"),
            t("Don't Stop Me Now (Remastered 2011)", "Queen"),
        ),
        (t("Alone, Pt. II", "Alan Walker"), t("Alone, Part II", "Alan Walker")),
        (
            t("Hotel California \u2013 2013 Remaster", "Eagles"),
            t("Hotel California (2013 Remaster)", "Eagles"),
        ),
        (t("TiK ToK", "Kesha"), t("TiK ToK", "Ke$ha")),
        (t("Song", "The Beatles"), t("Song", "Beatles")),
        (
            t("Stay (with Justin Bieber)", "The Kid LAROI"),
            t("Stay", "The Kid LAROI", "Justin Bieber"),
        ),
        (
            t("Refugee", "Tom Petty and the Heartbreakers"),
            t("Refugee", "Tom Petty"),
        ),
        (t("Live Forever", "Oasis"), t("Live Forever - Remastered", "Oasis")),
        # ID3v2.3 joins a file's artists with "/".
        (
            t("Can't Hold Us", "Macklemore/Ryan Lewis"),
            t("Can't Hold Us", "Macklemore", "Ryan Lewis"),
        ),
        # A long track differs a little more between services.
        (t("Echoes", duration_ms=1_412_000), t("Echoes", duration_ms=1_380_000)),
        # A YouTube Music song can be up to 20 s off, a short one too.
        (t("Song", duration_ms=140_000), t("Song", duration_ms=157_000)),
    ],
)
def test_the_same_recording_written_differently_matches(wanted, found):
    assert score(wanted, found) >= 0.9


@pytest.mark.parametrize(
    ("wanted", "found"),
    [
        (t("Love Story (Taylor\u2019s Version)"), t("Love Story")),
        (t("Snowfall"), t("Snowfall (Sped Up)")),
        (t("Lose Yourself"), t("Lose Yourself (Instrumental)")),
        (t("Song"), t("Song - Live at Wembley")),
        (t("Live Wire"), t("Live Wire (Live)")),
        (t("(Untitled)"), t("[Intro]")),  # both used to shrink to ""
        *[
            (t("Song"), t(f"Song ({version})"))
            for version in (
                *("Ao Vivo", "En Vivo", "Remixed", "Sped-Up", "Speed Up", "Nightcore"),
                *("Stripped", "Club Mix", "Reprise", "8D Audio", "Live_Remastered"),
            )
        ],
        (t("Strobe", duration_ms=634_000), t("Strobe", duration_ms=213_000)),  # an edit
    ],
)
def test_another_recording_does_not_match(wanted, found):
    assert score(wanted, found) < 0.8


@pytest.mark.parametrize(
    ("wanted", "found"),
    [
        (t("Song", "Artist"), t("Song", "Somebody Else")),
        (t("Jane", "Radio Blazers"), t("Jane", "Roy Blair")),  # alike, not the band
    ],
)
def test_a_different_artist_never_matches(wanted, found):
    assert score(wanted, found) == 0.0


def test_length_counts_only_when_known():
    assert score(t("Song", duration_ms=400_000), t("Song")) < score(
        t("Song"), t("Song")
    )
    assert score(t("Song", duration_ms=None), t("Song")) >= 0.95


@pytest.mark.parametrize(
    ("wanted", "found", "same"),
    [
        ("Nightcall - Part 1", "Nightcall - Part 2", False),
        ("Symphony No. 5", "Symphony No. 7", False),
        ("Alone, Pt. I", "Alone, Pt. II", False),
        ("Alone, Pt. II", "Alone, Part 2", True),
        ("Nightcall, Pt. One", "Nightcall (Part 1)", True),
        ("Symphony No. 5: I. Allegro", "Symphony No. 5: II. Andante", False),
        ("Summer of '69", "Summer Of 69 - Remastered 2008", True),
        ("I. Robot", "I Robot", True),
    ],
)
def test_titles_with_other_numbers_are_other_songs(wanted, found, same):
    assert (score(t(wanted), t(found)) >= 0.8) is same


def test_what_only_the_brackets_share_makes_no_match():
    # Karaoke tracks of two songs: one artist, about one length, the same brackets.
    wanted = "In The End (Karaoke Instrumental Track)[In the style of Linkin Park]"
    other = "Born to Be Wild (Karaoke Instrumental Track) [In the Style of Steppenwolf]"
    band = "ProSound Karaoke Band"
    assert score(t(wanted, band), t(other, band, duration_ms=208_000)) < 0.8


def test_without_artists_the_title_and_length_decide():
    # A CSV with titles only used to be refused, as the missing artist counted as a mismatch.
    csv_row = Track("Get Lucky", [], duration_ms=None)
    assert score(csv_row, t("Get Lucky", "Daft Punk")) >= 0.9
    assert score(csv_row, t("Something Else", "Daft Punk")) < 0.8
    # A result without artist data is no match for a track that has one: a video
    # whose channel says nothing would let another artist's "Get Lucky" in.
    assert score(t("Get Lucky", "Daft Punk"), Track("Get Lucky", [])) == 0


def test_best_match_picks_the_highest_score_and_respects_the_threshold():
    match = best_match(t("Song"), [t("Something Else"), t("Song (Live)"), t("Song")])
    assert match is not None
    assert match[0].title == "Song"
    assert best_match(t("Song"), [t("Something Else")]) is None


def test_ties_go_to_the_closest_version_and_then_to_the_same_album():
    wanted = t("Summertime Sadness (Cedric Gervais Remix)", "Lana Del Rey")
    kaskade = t("Summertime Sadness (Kaskade Remix)", "Lana Del Rey")
    cedric = t(wanted.title, "Lana Del Rey")
    assert best_match(wanted, [kaskade, cedric]) == (cedric, 1.0)

    wanted = t("Wonderwall", "Oasis", album="(What's The Story) Morning Glory?")
    hits = t("Wonderwall", "Oasis", album="Time Flies")
    original = t("Wonderwall", "Oasis", album=wanted.album)
    assert best_match(wanted, [hits, original]) == (original, 1.0)


def test_the_same_isrc_is_the_recording_unless_it_is_another_version():
    wanted = t("Plastic Love", "Mariya Takeuchi")
    wanted.isrc = "JPB600760301"
    other = t("Plastic Love", "Mariya Takeuchi")
    other.isrc = "JPB601800301"  # a remaster under its own ISRC
    japanese = t("プラスティック・ラヴ", "竹内まりや")
    japanese.isrc = "JPB600760301"
    assert best_match(wanted, [other, japanese]) == (japanese, 1.0)
    japanese.duration_ms = 400_000  # an extended mix listed under it
    assert score(wanted, japanese) == 0


# --- test_playlist_spotify.py ----------------------------------------------


@pytest.fixture
def spotify() -> SpotifyProvider:
    return SpotifyProvider(ApiClient(API, lambda force: "tok", sleep=lambda _: None))


def sp_track(
    name: str = "Song", uri: str = "spotify:track:1", isrc: str = ISRC_A, **extra: Any
) -> dict[str, Any]:
    """A track object as the Spotify API sends it."""
    return {
        "type": "track",
        "name": name,
        "uri": uri,
        "duration_ms": 200000,
        "artists": [{"name": "Artist"}],
        "album": {"name": "Album"},
        "external_ids": {"isrc": isrc},
        **extra,
    }


def spotify_id(n: int) -> Track:
    return Track(f"T{n}", ids={"spotify": f"spotify:track:{n}"})


def test_parse_track_maps_the_fields():
    assert parse_track(sp_track()) == Track(
        "Song",
        ["Artist"],
        "Album",
        200000,
        isrc=ISRC_A,
        ids={"spotify": "spotify:track:1"},
    )


def test_podcast_episodes_and_local_files_cannot_be_added_to_a_playlist():
    assert parse_track({"type": "episode", "name": "A podcast"}) is None
    local = parse_track(sp_track(is_local=True))
    assert local is not None
    assert local.ids == {}


@responses.activate
def test_liked_tracks_follow_the_pagination(spotify):
    responses.get(
        f"{API}/me/tracks",
        json={
            "items": [{"track": sp_track("One")}],
            "next": f"{API}/me/tracks?offset=1&limit=50",
        },
    )
    responses.get(
        f"{API}/me/tracks?offset=1&limit=50",
        json={"items": [{"track": sp_track("Two")}, {"track": None}], "next": None},
    )
    assert [t.title for t in spotify.liked_tracks()] == ["One", "Two"]


@responses.activate
def test_playlists_flag_the_ones_whose_contents_you_cannot_read(spotify):
    def playlist(id, name, owner, total, key="items", **extra):
        return {
            "id": id,
            "name": name,
            "owner": {"id": owner},
            key: {"total": total},
            **extra,
        }

    responses.get(f"{API}/me", json={"id": "me"})
    items = [
        playlist("a", "Mine", "me", 5),
        playlist("b", "Shared", "x", 3, key="tracks", collaborative=True),
        playlist("c", "Followed", "x", 9),
    ]
    responses.get(f"{API}/me/playlists", json={"items": items})
    found = {p.name: (p.track_count, p.readable) for p in spotify.playlists()}
    assert found == {"Mine": (5, True), "Shared": (3, True), "Followed": (9, False)}


@responses.activate
def test_playlist_tracks_read_both_the_new_and_the_old_field_name(spotify):
    items = [{"item": sp_track("New style")}, {"track": sp_track("Old style")}]
    responses.get(f"{API}/playlists/p1/items", json={"items": items})
    assert [t.title for t in spotify.playlist_tracks("p1")] == [
        "New style",
        "Old style",
    ]


@responses.activate
@pytest.mark.parametrize(
    ("message", "explained"),
    [
        ("Forbidden", "own or collaborate"),
        ("Active premium subscription required for the owner of the app", "Premium"),
    ],
)
def test_a_refused_playlist_read_is_explained(spotify, message, explained):
    error = {"error": {"status": 403, "message": message}}
    responses.get(f"{API}/playlists/p1/items", status=403, json=error)
    with pytest.raises(ProviderError, match=explained):
        list(spotify.playlist_tracks("p1"))


@responses.activate
def test_isrc_lookup_is_one_search_per_code_and_leaves_out_what_is_not_found(spotify):
    responses.get(f"{API}/search", json={"tracks": {"items": [sp_track()]}})
    responses.get(f"{API}/search", json={"tracks": {"items": []}})
    found = spotify.lookup_isrcs([ISRC_A, ISRC_B])
    assert list(found) == [ISRC_A]
    assert [sent_query(call)["q"] for call in responses.calls] == [
        [f"isrc:{ISRC_A}"],
        [f"isrc:{ISRC_B}"],
    ]


@responses.activate
def test_find_prefers_the_isrc_and_falls_back_to_a_text_search(spotify):
    responses.get(
        f"{API}/search",
        json={"tracks": {"items": [sp_track("Other Song", "spotify:track:9")]}},
    )
    by_isrc = spotify.find(Track("Song", ["Artist"], isrc=ISRC_A))
    assert by_isrc is not None
    assert by_isrc.method == "isrc"

    responses.replace(
        responses.GET,
        f"{API}/search",
        json={"tracks": {"items": [sp_track("Song", "spotify:track:5")]}},
    )
    by_text = spotify.find(Track("Song", ["Artist"], duration_ms=200000))
    assert by_text is not None
    assert by_text.method == "search"
    assert by_text.track.ids == {"spotify": "spotify:track:5"}


@responses.activate
def test_create_playlist_is_private(spotify):
    responses.post(f"{API}/me/playlists", json={"id": "new"})
    assert spotify.create_playlist("Mix", "About") == "new"
    assert sent_json(responses.calls[0]) == {
        "name": "Mix",
        "description": "About",
        "public": False,
    }


@responses.activate
def test_add_to_playlist_sends_the_uris_and_skips_tracks_without_an_id(spotify):
    responses.post(f"{API}/playlists/p1/items", json={"snapshot_id": "s"})
    spotify.add_to_playlist("p1", [spotify_id(0), spotify_id(1), Track("No id")])
    assert sent_json(responses.calls[0]) == {
        "uris": ["spotify:track:0", "spotify:track:1"]
    }


@responses.activate
def test_add_favorite_tracks_saves_the_uris(spotify):
    responses.put(f"{API}/me/library")
    spotify.add_favorite_tracks([spotify_id(1), spotify_id(2), Track("No id")])
    assert sent_query(responses.calls[0])["uris"] == ["spotify:track:1,spotify:track:2"]


@responses.activate
def test_a_login_without_the_permission_to_change_liked_songs_is_told_to_log_in_again(
    spotify,
):
    refusal = {"error": {"status": 403, "message": "Insufficient client scope"}}
    responses.put(f"{API}/me/library", status=403, json=refusal)
    with pytest.raises(ProviderError, match="Log in again"):
        spotify.add_favorite_tracks([spotify_id(1)])


@responses.activate
def test_albums_are_searched_and_saved_like_tracks(spotify):
    album = {
        "type": "album",
        "name": "Discovery",
        "uri": "spotify:album:5",
        "artists": [{"name": "Daft Punk"}],
    }
    responses.get(f"{API}/search", json={"albums": {"items": [album]}})
    (found,) = spotify.search_albums("Discovery Daft Punk")
    assert (found.title, found.artists, found.ids) == (
        "Discovery",
        ["Daft Punk"],
        {"spotify": "spotify:album:5"},
    )

    responses.put(f"{API}/me/library")
    spotify.add_favorite_albums([found])
    assert sent_query(responses.calls[1])["uris"] == ["spotify:album:5"]


# --- test_playlist_sync.py -------------------------------------------------

SYNC_CATALOG = [
    track("Song A", "Artist A", ids={"fake": "1"}, isrc=ISRC_A),
    track("Song B", "Artist B", ids={"fake": "2"}, duration_ms=180_000),
]


def source_tracks() -> list[Track]:
    return [
        Track("Song A", ["Artist A"], isrc=ISRC_A),  # found by ISRC
        Track("Song B (feat. X)", ["Artist B"], duration_ms=181_000),  # by a search
        Track("Nonexistent", ["Nobody"]),  # not found
        Track("Song A", ["Artist A"], isrc=ISRC_A),  # repeated
    ]


def test_import_creates_the_playlist_and_reports_everything():
    service = FakeProvider(catalog=SYNC_CATALOG)
    result = import_tracks(service, source_tracks(), "Mix")
    assert [m.method for m in result.matched] == ["isrc", "search"]
    assert [str(miss.track) for miss in result.misses] == ["Nobody - Nonexistent"]
    assert (result.duplicates, result.added, result.already_there) == (1, 2, 0)
    (_, playlist), *_ = service.playlists_by_id.values()
    assert [service.native_id(t) for t in playlist] == ["1", "2"]


def test_running_it_again_adds_and_looks_up_nothing():
    service = FakeProvider(catalog=SYNC_CATALOG)
    findable = source_tracks()[:2]
    import_tracks(service, findable, "Mix")
    asked = (list(service.searches), list(service.isrc_lookups))

    again = import_tracks(service, findable, "mix")  # the name match ignores case
    assert (again.added, again.already_there) == (0, 2)
    assert [m.method for m in again.matched] == ["playlist", "playlist"]
    assert (service.searches, service.isrc_lookups) == asked
    assert (service.add_calls, len(service.playlists_by_id)) == (1, 1)


@pytest.mark.parametrize(
    "wanted",
    [
        Track("Whatever", ["Someone"], ids={"fake": "1"}),  # its id on the target
        Track("Whatever", ["Someone"], isrc=ISRC_A),  # its ISRC
        Track("Song A (feat. X) - Remastered", ["Artist A"], duration_ms=200_000),
    ],
    ids=["id", "isrc", "title and artist"],
)
def test_a_track_in_the_playlist_is_recognised(wanted):
    service = FakeProvider()  # an empty catalogue: a lookup would find nothing
    (match,), misses = resolve_tracks(service, [wanted], present=[SYNC_CATALOG[0]])
    assert misses == []
    assert (match.method, match.track) == ("playlist", SYNC_CATALOG[0])


def test_tracks_can_go_to_the_favourites_skipping_what_is_already_there():
    service = FakeProvider(catalog=SYNC_CATALOG, liked=[SYNC_CATALOG[0]])
    result = import_tracks(service, source_tracks(), None)
    assert (result.added, result.already_there) == (1, 1)
    assert service.playlists_by_id == {}
    assert [service.native_id(t) for t in service.liked] == ["1", "2"]


def test_albums_go_to_the_favourites():
    service = FakeProvider()
    service.albums = [
        track("Discovery", "Daft Punk", ids={"fake": "a1"}),
        track("Homework", "Daft Punk", ids={"fake": "a2"}),
    ]
    rows = [
        Track("Discovery", ["Daft Punk"]),  # artist,album: the album is the title
        Track("One More Time", ["Daft Punk"], album="Discovery"),  # a track list
        Track("Alive 2007", ["Daft Punk"]),  # not there
    ]
    result = import_albums(service, rows)
    assert [a.title for a in service.favorite_albums] == ["Discovery"]
    assert (result.added, result.duplicates) == (1, 1)
    assert [m.reason for m in result.misses] == ["not on Fake"]


def test_a_dry_run_changes_nothing():
    service = FakeProvider(catalog=SYNC_CATALOG)
    result = import_tracks(service, source_tracks(), "Mix", dry_run=True)
    assert (result.added, result.dry_run) == (2, True)
    assert service.playlists_by_id == {}


def test_a_playlist_that_is_not_yours_is_refused():
    service = FakeProvider(catalog=SYNC_CATALOG, readable=False)
    service.create_playlist("Mix")
    with pytest.raises(ProviderError, match="not yours"):
        import_tracks(service, source_tracks(), "Mix")


def test_your_own_playlist_goes_before_one_you_follow_by_that_name():
    class Following(FakeProvider):
        def playlists(self):
            return [
                PlaylistInfo("theirs", "Mix", 1, readable=False),
                *super().playlists(),
            ]

    service = Following(catalog=SYNC_CATALOG)
    own = service.existing_playlist("Mix")
    assert import_tracks(service, source_tracks(), "mix").playlist_id == own


def test_imports_into_several_playlists_list_them_once():
    class Counting(FakeProvider):
        listed = 0

        def playlists(self):
            self.listed += 1
            return super().playlists()

    service = Counting(catalog=SYNC_CATALOG)
    known = service.playlists()
    import_tracks(service, source_tracks(), "Mix", playlists=known)
    again = import_tracks(service, source_tracks(), "Mix", playlists=known)
    assert (service.listed, again.added, len(service.playlists_by_id)) == (1, 0, 1)


def test_one_track_that_cannot_be_looked_up_does_not_stop_the_run():
    class Flaky(FakeProvider):
        def search(self, query):
            if "Broken" in query:
                raise ApiError(400, "bad query")
            return super().search(query)

    wanted = [
        Track("Broken", ["X"]),
        Track("Song B", ["Artist B"], duration_ms=180_000),
    ]
    matches, misses = resolve_tracks(Flaky(catalog=SYNC_CATALOG), wanted)
    assert len(matches) == 1
    assert [miss.track.title for miss in misses] == ["Broken"]


@pytest.mark.parametrize(
    "error", [QuotaExceededError(429, "quota"), ApiError(500, "boom")]
)
def test_quota_and_server_errors_stop_the_run(error):
    class Broken(FakeProvider):
        def search(self, query):
            raise error

    with pytest.raises(ApiError):
        resolve_tracks(Broken(catalog=SYNC_CATALOG), [Track("Song B", ["Artist B"])])


@pytest.mark.parametrize(
    ("wanted", "reason", "closest"),
    [
        (Track("Nothing Like It", ["Nobody"]), "not on Fake", None),
        # Same artist, another song: that candidate says nothing, so it is not shown.
        (
            Track("Hallo, Lieve Mensen", ["Artist B"], duration_ms=180_000),
            "only other songs on Fake",
            None,
        ),
        (
            Track("Song B (Live)", ["Artist B"], duration_ms=180_000),
            "only another version",
            "Song B",
        ),
        # The same song, but twelve seconds longer: not sure enough.
        (
            Track("Song B", ["Artist B"], duration_ms=192_000),
            "score too low for a match (0.90, needs 0.95)",
            "Song B",
        ),
        # A minute longer: an edit of another length, and shown as such.
        (
            Track("Song B", ["Artist B"], duration_ms=240_000),
            "only another version",
            "Song B",
        ),
    ],
)
def test_each_track_not_found_says_why(wanted, reason, closest):
    class Everything(FakeProvider):
        def search(self, query):  # every track in the catalogue, for every search
            return self.catalog

    _, (miss,) = resolve_tracks(
        Everything(catalog=SYNC_CATALOG), [wanted], min_score=0.95
    )
    assert miss.reason == reason
    assert (miss.closest.track.title if miss.closest else None) == closest


def test_the_searches_go_from_specific_to_loose_without_repeats():
    assert search_queries(Track("Jóga - Remastered", ["Björk"])) == [
        "Jóga - Remastered Björk",
        "Jóga Björk",
        "joga bjork",
        "Jóga",
    ]


class Scripted(FakeProvider):
    """Answers each search from a script, and remembers what was asked."""

    def __init__(self, answers: dict[str, list[Track] | Exception]):
        super().__init__()
        self.answers = answers
        self.asked: list[str] = []

    def search(self, query):
        self.asked.append(query)
        answer = self.answers.get(query, [])
        if isinstance(answer, Exception):
            raise answer
        return answer


def test_a_search_the_service_refuses_does_not_stop_the_other_searches():
    wanted = Track("Song (feat. X)", ["Artist"], duration_ms=200_000)
    right = track("Song", ids={"fake": "1"})
    service = Scripted(
        {"Song (feat. X) Artist": ApiError(400, "bad query"), "Song Artist": [right]}
    )
    match = service.find(wanted)
    assert match is not None
    assert match.track is right


def test_the_best_hit_of_all_searches_wins_and_a_convincing_one_ends_the_search():
    wanted = Track("Song - Remastered", ["Artist"], duration_ms=200_000)
    live, studio = (
        track("Song (Live)", ids={"fake": "1"}),
        track("Song", ids={"fake": "2"}),
    )
    service = Scripted({"Song - Remastered Artist": [live], "Song Artist": [studio]})
    match = service.find(wanted)
    assert match is not None
    assert (match.track, match.score) == (studio, 1.0)
    assert service.asked == [
        "Song - Remastered Artist",
        "Song Artist",
    ]  # no looser ones


def test_a_track_the_searches_miss_is_found_on_its_album():
    wanted = Track(
        "One More Time (Radio Edit)",
        ["Daft Punk"],
        album="Discovery",
        duration_ms=320_000,
    )
    on_album = track(
        "One More Time (Radio Edit)",
        "Daft Punk",
        ids={"fake": "t1"},
        duration_ms=320_000,
    )
    service = Scripted({})  # no search finds it
    service.albums = [track("Discovery", "Daft Punk", ids={"fake": "a1"})]
    service.album_contents = {
        "a1": [track("Aerodynamic", "Daft Punk", ids={"fake": "t2"}), on_album]
    }
    match = service.find(wanted)
    assert match is not None
    assert match.track is on_album


def sync_library() -> FakeProvider:
    service = FakeProvider(liked=[track("Liked", ids={"fake": "9"})])
    service.existing_playlist("Road trip", track("In list", ids={"fake": "8"}))
    return service


def test_one_playlist_is_chosen_by_name_or_id():
    assert select_tracks(sync_library(), playlist="road TRIP")[0][0] == "Road trip"
    assert select_tracks(sync_library(), playlist="pl1")[0][0] == "Road trip"


def test_everything_skips_what_is_unreadable_or_empty_with_a_note():
    service, notes = sync_library(), []
    service.existing_playlist("Empty")
    chosen = select_tracks(service, on_skip=notes.append)
    assert [name for name, _ in chosen] == ["Liked Songs", "Road trip"]
    assert notes == ["skipping 'Empty': it is empty"]

    service.readable = False
    notes.clear()
    assert [n for n, _ in select_tracks(service, on_skip=notes.append)] == [
        "Liked Songs"
    ]
    assert "Road trip" in notes[0]


def test_a_missing_or_unreadable_playlist_is_an_error():
    service = sync_library()
    with pytest.raises(ProviderError, match="No playlist"):
        select_tracks(service, playlist="nope")
    service.readable = False
    with pytest.raises(ProviderError, match="not yours"):
        select_tracks(service, playlist="Road trip")


def test_asking_for_an_empty_one_is_an_error():
    service = FakeProvider()
    service.existing_playlist("Empty")
    with pytest.raises(ProviderError, match='"Empty" is empty'):
        select_tracks(service, playlist="Empty")
    with pytest.raises(ProviderError, match='"Liked Songs" is empty'):
        select_tracks(service, liked=True)


# --- test_playlist_tidal.py ------------------------------------------------


@pytest.fixture
def tidal() -> TidalProvider:
    return TidalProvider(
        ApiClient(API, lambda force: "tok", sleep=lambda _: None), country="NL"
    )


def tidal_track(
    track_id: str,
    title: str = "Get Lucky",
    version: str | None = None,
    isrc: str = ISRC_A,
) -> dict[str, Any]:
    """A track resource as the TIDAL API sends it: artist and album are references into ``included``."""
    attributes = {"title": title, "isrc": isrc, "duration": "PT4M8S"}
    if version:
        attributes["version"] = version
    return {
        "id": track_id,
        "type": "tracks",
        "attributes": attributes,
        "relationships": {
            "artists": {"data": [{"id": "9", "type": "artists"}]},
            "albums": {"data": [{"id": "5", "type": "albums"}]},
        },
    }


def refs(*ids: str, kind: str = "tracks") -> dict[str, Any]:
    return {"data": [{"id": i, "type": kind} for i in ids]}


INCLUDED = [
    {"id": "9", "type": "artists", "attributes": {"name": "Daft Punk"}},
    {"id": "5", "type": "albums", "attributes": {"title": "Random Access Memories"}},
]
COLLECTION = f"{API}/userCollectionTracks/me/relationships/items"


@pytest.mark.parametrize(
    ("value", "milliseconds"),
    [("PT4M8S", 248000), ("PT1H2M3.5S", 3723500), ("nonsense", None), (None, None)],
)
def test_parse_duration(value, milliseconds):
    assert parse_duration(value) == milliseconds


def test_parse_tracks_resolves_artist_album_and_version():
    (parsed,) = parse_tracks(
        {"data": [tidal_track("111", version="Radio Edit")], "included": INCLUDED}
    )
    assert parsed == Track(
        "Get Lucky (Radio Edit)",
        ["Daft Punk"],
        "Random Access Memories",
        248000,
        isrc=ISRC_A,
        ids={"tidal": "111"},
    )


def test_parse_tracks_ignores_videos():
    video = {"id": "1", "type": "videos", "attributes": {"title": "Clip"}}
    assert parse_tracks({"data": [video]}) == []


@responses.activate
def test_liked_tracks_keep_their_order_and_follow_the_cursor(tidal):
    next_page = "/userCollectionTracks/me/relationships/items?page%5Bcursor%5D=CUR"
    responses.get(COLLECTION, json={**refs("2", "1"), "links": {"next": next_page}})
    responses.get(COLLECTION, json=refs("3"))
    responses.get(
        f"{API}/tracks",
        json={
            "data": list(
                starmap(tidal_track, [("1", "One"), ("2", "Two"), ("3", "Three")])
            ),
            "included": INCLUDED,
        },
    )
    assert [t.title for t in tidal.liked_tracks()] == ["Two", "One", "Three"]
    cursors = [sent_query(call).get("page[cursor]") for call in responses.calls]
    assert ["CUR"] in cursors


@responses.activate
def test_playlists_are_the_ones_you_own(tidal):
    playlist = {
        "id": "uuid-1",
        "type": "playlists",
        "attributes": {"name": "Road trip", "numberOfItems": 12},
    }
    responses.get(f"{API}/playlists", json={"data": [playlist]})
    (found,) = tidal.playlists()
    assert (found.id, found.name, found.track_count) == ("uuid-1", "Road trip", 12)
    assert sent_query(responses.calls[0])["filter[owners.id]"] == ["me"]


@responses.activate
def test_isrcs_are_looked_up_twenty_at_a_time_and_grouped_by_code(tidal):
    codes = [f"USAAA{n:07d}" for n in range(45)]
    found_tracks = [
        tidal_track("111", isrc=codes[0]),
        tidal_track("222", isrc=codes[1]),
    ]
    responses.get(f"{API}/tracks", json={"data": found_tracks, "included": INCLUDED})
    found = tidal.lookup_isrcs(codes)
    batches = [len(sent_query(call)["filter[isrc]"]) for call in responses.calls]
    assert batches == [20, 20, 5]
    assert sorted(found) == [codes[0], codes[1]]
    assert found[codes[0]][0].ids == {"tidal": "111"}


@responses.activate
def test_an_isrc_lookup_reads_every_page(tidal):
    # One ISRC is often on a single, an album and a compilation: more than one page.
    responses.get(
        f"{API}/tracks",
        json={
            "data": [tidal_track("111", isrc=ISRC_A)],
            "included": INCLUDED,
            "links": {"next": "/tracks?page%5Bcursor%5D=P2"},
        },
    )
    responses.get(
        f"{API}/tracks",
        json={"data": [tidal_track("222", isrc=ISRC_B)], "included": INCLUDED},
    )
    assert sorted(tidal.lookup_isrcs([ISRC_A, ISRC_B])) == [ISRC_A, ISRC_B]
    assert sent_query(responses.calls[1])["page[cursor]"] == ["P2"]


@responses.activate
def test_find_finds_a_track_by_isrc(tidal):
    responses.get(
        f"{API}/tracks",
        json={"data": [tidal_track("111", isrc=ISRC_B)], "included": INCLUDED},
    )
    match = tidal.find(Track("Whatever", ["Someone"], isrc=ISRC_B))
    assert match is not None
    assert (match.method, match.track.ids) == ("isrc", {"tidal": "111"})


@responses.activate
def test_search_keeps_tidals_relevance_order(tidal):
    result = {
        "id": "s",
        "type": "searchResults",
        "relationships": {"tracks": refs("2", "1")},
    }
    responses.get(f"{API}/searchResults", json={"data": [result]})
    responses.get(
        f"{API}/tracks",
        json={
            "data": [tidal_track("1", "One"), tidal_track("2", "Two")],
            "included": INCLUDED,
        },
    )
    assert [t.title for t in tidal.search("daft punk")] == ["Two", "One"]
    assert sent_query(responses.calls[0])["filter[query]"] == ["daft punk"]


@responses.activate
def test_create_playlist_posts_a_json_api_body(tidal):
    responses.post(
        f"{API}/playlists",
        json={"data": {"id": "uuid-9", "type": "playlists"}},
        status=201,
    )
    assert tidal.create_playlist("Mix", "About") == "uuid-9"
    assert sent_json(responses.calls[0]) == {
        "data": {
            "type": "playlists",
            "attributes": {"name": "Mix", "description": "About"},
        }
    }
    assert responses.calls[0].request.headers["Content-Type"] == (
        "application/vnd.api+json"
    )


@responses.activate
def test_add_to_playlist_skips_duplicates_server_side(tidal):
    responses.post(f"{API}/playlists/uuid-9/relationships/items", status=201)
    tracks = [Track("T0", ids={"tidal": "0"}), Track("T1", ids={"tidal": "1"})]
    tidal.add_to_playlist("uuid-9", [*tracks, Track("No id")])
    assert sent_json(responses.calls[0]) == {
        **refs("0", "1"),
        "meta": {"onDuplicates": "SKIP"},
    }


@responses.activate
def test_add_favorite_tracks_posts_to_the_collection(tidal):
    responses.post(COLLECTION, status=201)
    tidal.add_favorite_tracks([Track("T", ids={"tidal": "7"}), Track("No id")])
    assert sent_json(responses.calls[0]) == refs("7")


@responses.activate
def test_albums_are_searched_and_added_like_tracks(tidal):
    result = {"id": "s", "type": "searchResults"}
    result["relationships"] = {"albums": refs("5", kind="albums")}
    responses.get(f"{API}/searchResults", json={"data": [result]})
    album = {
        "id": "5",
        "type": "albums",
        "attributes": {"title": "Discovery"},
        "relationships": {"artists": refs("9", kind="artists")},
    }
    responses.get(f"{API}/albums", json={"data": [album], "included": INCLUDED})
    (found,) = tidal.search_albums("Discovery Daft Punk")
    assert (found.title, found.artists, found.ids) == (
        "Discovery",
        ["Daft Punk"],
        {"tidal": "5"},
    )

    responses.post(f"{API}/userCollectionAlbums/me/relationships/items", status=201)
    tidal.add_favorite_albums([found])
    assert sent_json(responses.calls[2]) == refs("5", kind="albums")
