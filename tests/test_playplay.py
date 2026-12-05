"""The playplay backend: Spotify's own lossless audio, from a decoder of your
own. The decoder is a command named in the config (its `playplay_cmd`), run
once per track, with the login in the environment, that writes the track's
FLAC to standard output."""

import asyncio
import stat
import sys
import threading
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from streamrip.client.downloadable import LosslessDownloadable
from streamrip.client.playplay import PlayplayBackend
from streamrip.client.spotify import SpotifyClient
from streamrip.config import Config
from streamrip.exceptions import NonStreamableError

TRACK = "track123"
URI = f"spotify:track:{TRACK}"
# A real, tiny FLAC (the repo's test silence): the decoder writes this.
SILENCE = Path(__file__).parent / "silence.flac"


def _config(backend="playplay", playplay_cmd="decoder"):
    config = Config.defaults()
    config.session.spotify.backend = backend
    config.session.spotify.playplay_cmd = playplay_cmd
    return config


class FakeToken:
    def __call__(self):
        return "ACCESS-123"


def _decoder_script(path: Path, text: str = ""):
    """A decoder that writes a fake FLAC to standard output and, on request,
    records what it was run with (the token, its own arguments)."""
    path.write_text(text)
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return path


@pytest.fixture
def playplay(tmp_path):
    """A config with a decoder named, the backend for it, and the decoder's
    words about what it was given."""
    log = tmp_path / "ran.txt"
    script = tmp_path / "decoder.py"
    _decoder_script(
        script,
        f"""
import os, sys
with open({str(log)!r}, "a") as f:
    f.write(repr(os.environ.get("STREAMRIP_SPOTIFY_TOKEN")) + chr(10))
    f.write(repr(sys.argv[1:]) + chr(10))
sys.stdout.buffer.write(open({str(SILENCE)!r}, "rb").read())
""",
    )
    config = _config(playplay_cmd=f"{sys.executable} {script}")
    yield config, PlayplayBackend(config.session.spotify, FakeToken()), log
    log.unlink(missing_ok=True)


def test_a_decoder_named_in_the_config_is_supported(playplay):
    config, backend, _ = playplay
    assert config.session.spotify.playplay_cmd
    assert backend.supported
    assert backend.paired()  # there is nothing to pair


def test_without_a_decoder_the_backend_is_not_supported():
    assert not PlayplayBackend(
        _config(playplay_cmd="  ").session.spotify, FakeToken()
    ).supported


def test_the_decoder_gets_the_track_and_the_login(tmp_path, playplay):
    _config, backend, log = playplay

    backend.play_and_capture(URI, 0.25, tmp_path / "track.flac", lambda n: None)

    token, args = log.read_text().splitlines()
    assert (token, args) == ("'ACCESS-123'", f"[{TRACK!r}]")
    assert (tmp_path / "track.flac").is_file()


def test_the_decoder_cannot_run_is_a_refusal(tmp_path, playplay):
    config, backend, _ = playplay
    config.session.spotify.playplay_cmd = "no-such-decoder-123"

    with pytest.raises(NonStreamableError, match="no-such-decoder-123"):
        backend.play_and_capture(URI, 0.25, tmp_path / "t.flac", lambda n: None)

    assert backend.refused == {TRACK}
    with pytest.raises(NonStreamableError, match="already refused"):
        backend.play_and_capture(URI, 0.25, tmp_path / "t.flac", lambda n: None)


def test_a_decoder_that_exits_nonzero_refuses_the_track(tmp_path, playplay):
    config, backend, _ = playplay
    script = tmp_path / "fail.py"
    _decoder_script(script, "import sys\nsys.exit(3)\n")
    config.session.spotify.playplay_cmd = f"{sys.executable} {script}"

    with pytest.raises(NonStreamableError, match="exited 3"):
        backend.play_and_capture(URI, 0.25, tmp_path / "t.flac", lambda n: None)

    assert backend.refused == {TRACK}
    assert not (tmp_path / "t.flac").exists()


def test_a_decoder_that_says_nothing_is_a_refusal(tmp_path, playplay):
    config, backend, _ = playplay
    script = tmp_path / "empty.py"
    _decoder_script(script, "pass\n")
    config.session.spotify.playplay_cmd = f"{sys.executable} {script}"

    with pytest.raises(NonStreamableError, match="no audio"):
        backend.play_and_capture(URI, 0.25, tmp_path / "t.flac", lambda n: None)

    assert not (tmp_path / "t.flac").exists()


def test_the_decoder_runs_pasted_onto_the_command(tmp_path, playplay):
    # The config's command may already carry its own arguments.
    config, backend, _ = playplay
    script = tmp_path / "args.py"
    _decoder_script(
        script,
        f"import sys\n"
        f"if '--flag' not in sys.argv: sys.exit(9)\n"
        f"sys.stdout.buffer.write(open({str(SILENCE)!r}, 'rb').read())\n",
    )
    config.session.spotify.playplay_cmd = f"{sys.executable} {script} --flag"

    backend.play_and_capture(URI, 0.25, tmp_path / "t.flac", lambda n: None)


def test_a_run_past_the_track_length_is_refused(tmp_path, playplay):
    config, backend, _ = playplay
    script = tmp_path / "slow.py"
    _decoder_script(script, "import time\ntime.sleep(5)\n")
    config.session.spotify.playplay_cmd = f"{sys.executable} {script}"
    backend._deadline_for = lambda duration_s: 3.0  # short, for the test

    with pytest.raises(NonStreamableError, match="past the track"):
        backend.play_and_capture(URI, 0.0, tmp_path / "t.flac", lambda n: None)

    assert backend.refused == {TRACK}


def test_a_cancelled_run_leaves_no_file_and_refuses_nothing(tmp_path, playplay):
    config, backend, _ = playplay
    script = tmp_path / "slow.py"
    _decoder_script(script, "import time\ntime.sleep(20)\n")
    config.session.spotify.playplay_cmd = f"{sys.executable} {script}"

    stop = threading.Event()
    threading.Timer(0.5, stop.set).start()

    with pytest.raises(asyncio.CancelledError):
        backend.play_and_capture(URI, 10.0, tmp_path / "t.flac", lambda n: None, stop)

    assert not (tmp_path / "t.flac").exists()
    assert not backend.refused  # given up on, not refused


async def test_the_client_offers_the_playplay_decoder_where_it_is_named(playplay):
    config, _, _ = playplay
    client = SpotifyClient(config)
    client._ensure_session()
    client._tracks[TRACK] = {"id": TRACK, "duration_ms": 250}
    client.matcher = MagicMock(find=AsyncMock())

    downloadable = await client.get_downloadable(TRACK, 0)

    assert isinstance(downloadable, LosslessDownloadable)
    assert downloadable.backend is client.playplay_backend
    client.matcher.find.assert_not_awaited()


def test_the_playplay_token_is_the_login_token(playplay, monkeypatch):
    config, _backend, _ = playplay
    client = SpotifyClient(config)
    monkeypatch.setattr(
        "streamrip.client.spotify.login_token",
        lambda c: MagicMock(access_token="FRESH"),
    )
    assert client._playplay_token() == "FRESH"
