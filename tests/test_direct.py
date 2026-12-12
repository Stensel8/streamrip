"""The direct backend: Spotify's own lossless audio, straight from the source.

The backend itself is a thin hand-over: it runs the one tool the installer
builds, passes it the track, the login and the key material, and says what
the tool says on the way. These tests hold that contract, with a stand-in
tool in the tool's place.
"""

import json
import stat
import sys
import threading
import time
from pathlib import Path

import pytest

from streamrip.client import direct as direct_module
from streamrip.client.direct import DirectBackend
from streamrip.config import Config
from streamrip.exceptions import NonStreamableError

TRACK = "2A2b3C4d5E6f7G8h9I0jKl"
URI = f"spotify:track:{TRACK}"
# A real, tiny FLAC: what the stand-in tool writes at its out path.
SILENCE = Path(__file__).parent / "silence.flac"


def _config(direct_keys=""):
    config = Config.defaults()
    config.session.spotify.direct_keys = direct_keys
    return config


class FakeToken:
    def __call__(self):
        return "ACCESS-123"


def _tool(path: Path, log: Path, body: str = "") -> Path:
    """A stand-in for the tool the installer builds: it writes what it was
    asked and what it was given to `log`, then does `body`."""
    path.write_text(
        f"""#!{sys.executable}
import json, os, sys
with open({str(log)!r}, "w") as f:
    json.dump({{
        "argv": sys.argv[1:],
        "token": os.environ.get("STREAMRIP_SPOTIFY_TOKEN"),
        "keys": os.environ.get("STREAMRIP_DIRECT_KEYS"),
        "tables": os.environ.get("STREAMRIP_TABLES_DIR"),
    }}, f)
{body}"""
    )
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return path


# The stand-in's usual job: write the FLAC, say how far along it is, leave.
RUNS = (
    f"open(sys.argv[3], 'wb').write(open({str(SILENCE)!r}, 'rb').read())\n"
    "for n in (10, 20, 35):\n"
    "    print(n, file=sys.stderr)\n"
)


@pytest.fixture
def direct(tmp_path, monkeypatch):
    """A config with keys named and a desktop login in place, the backend,
    and the stand-in tool installed as the one the backend runs."""
    (tmp_path / "keys").mkdir()
    config = _config(direct_keys=str(tmp_path / "keys"))
    spotify = config.session.spotify
    spotify.desktop_access_token = "DESKTOP-1"
    spotify.desktop_token_expiry = str(int(time.time()) + 3600)
    backend = DirectBackend(spotify, FakeToken())
    log = tmp_path / "ran.json"
    monkeypatch.setattr(direct_module, "RIP_TOOL", _tool(tmp_path / "rip", log, RUNS))
    return config, backend, log


# --- whether the backend is on --------------------------------------------------


def test_the_backend_is_on_when_the_tool_is_there(direct, tmp_path, monkeypatch):
    _config, backend, _ = direct
    monkeypatch.setattr(direct_module, "RIP_TOOL", tmp_path / "not-built")
    assert backend.supported() is False
    tool = tmp_path / "built"
    tool.write_text("")
    monkeypatch.setattr(direct_module, "RIP_TOOL", tool)
    assert backend.supported() is True


def test_the_backend_needs_no_pairing(direct):
    _config, backend, _ = direct
    assert backend.paired() is True


# --- the hand-over ---------------------------------------------------------------


def test_the_tool_is_handed_the_track_the_duration_and_the_out_path(direct, tmp_path):
    _config, backend, log = direct
    out = tmp_path / "track.flac"
    backend.play_and_capture(URI, 0.25, out, lambda n: None)
    said = json.loads(log.read_text())
    assert said["argv"] == [TRACK, "0.25", str(out)]
    # The FLAC is the tool's own work: the backend leaves it as it is.
    assert out.read_bytes() == SILENCE.read_bytes()


def test_the_tool_is_handed_the_login_the_keys_and_the_tables(direct, tmp_path):
    config, backend, log = direct
    backend.play_and_capture(URI, 0.25, tmp_path / "track.flac", lambda n: None)
    said = json.loads(log.read_text())
    assert said["token"] == "DESKTOP-1"
    assert Path(said["keys"]) == Path(config.session.spotify.direct_keys)
    assert Path(said["tables"]) == direct_module.TABLES_DIR


def test_the_tool_says_its_progress_and_the_report_gets_the_deltas(direct, tmp_path):
    _config, backend, _ = direct
    said = []
    backend.play_and_capture(URI, 0.25, tmp_path / "track.flac", said.append)
    assert said == [10, 10, 15]


# --- refusals --------------------------------------------------------------------


def test_a_track_the_tool_refuses_is_refused_once(direct, tmp_path, monkeypatch):
    """The tool's own words come back as the refusal, the half-written file
    leaves with them, and the track is not asked again."""
    _config, backend, log = direct
    monkeypatch.setattr(
        direct_module,
        "RIP_TOOL",
        _tool(
            tmp_path / "rip",
            log,
            "open(sys.argv[3], 'wb').write(b'half')\n"
            "sys.stderr.write('not today\\n')\n"
            "sys.exit(3)\n",
        ),
    )
    out = tmp_path / "track.flac"
    with pytest.raises(NonStreamableError, match="not today"):
        backend.play_and_capture(URI, 0.25, out, lambda n: None)
    assert not out.exists()
    assert TRACK in backend.refused
    with pytest.raises(NonStreamableError, match="already refused"):
        backend.play_and_capture(URI, 0.25, out, lambda n: None)


def test_a_tool_that_says_nothing_is_reported_by_its_exit_code(
    direct, tmp_path, monkeypatch
):
    _config, backend, log = direct
    monkeypatch.setattr(
        direct_module, "RIP_TOOL", _tool(tmp_path / "rip", log, "sys.exit(7)\n")
    )
    with pytest.raises(NonStreamableError, match="exited with 7"):
        backend.play_and_capture(URI, 0.25, tmp_path / "t.flac", lambda n: None)


def test_a_track_without_a_keys_directory_is_refused_before_the_tool_runs(
    direct, tmp_path
):
    config, backend, log = direct
    config.session.spotify.direct_keys = "  "
    with pytest.raises(NonStreamableError, match="keys directory"):
        backend.play_and_capture(URI, 0.25, tmp_path / "t.flac", lambda n: None)
    assert not log.exists()


# --- a run stopped, a run too slow --------------------------------------------------


def test_a_stopped_run_leaves_no_file_and_refuses_nothing(
    direct, tmp_path, monkeypatch
):
    _config, backend, log = direct
    monkeypatch.setattr(
        direct_module,
        "RIP_TOOL",
        _tool(
            tmp_path / "rip",
            log,
            "open(sys.argv[3], 'wb').write(b'half')\n"
            "print(1, file=sys.stderr)\n"
            "import time; time.sleep(30)\n",
        ),
    )
    stop = threading.Event()
    stop.set()
    out = tmp_path / "track.flac"
    backend.play_and_capture(URI, 0.25, out, lambda n: None, stop)
    assert not out.exists()
    assert backend.refused == set()


def test_a_track_the_tool_does_not_finish_in_time_is_refused(
    direct, tmp_path, monkeypatch
):
    config, _backend, log = direct
    # The deadline is absolute: a moment, not a duration.
    backend = DirectBackend(
        config.session.spotify,
        FakeToken(),
        deadline_for=lambda duration_s: time.monotonic() + 0.05,
    )
    monkeypatch.setattr(
        direct_module,
        "RIP_TOOL",
        _tool(
            tmp_path / "rip",
            log,
            "import os; os.close(2)\n"  # the tool is done talking; it hangs
            "import time; time.sleep(30)\n",
        ),
    )
    with pytest.raises(NonStreamableError, match="not finished in time"):
        backend.play_and_capture(URI, 0.25, tmp_path / "t.flac", lambda n: None)
    assert TRACK in backend.refused


# --- the desktop-role login --------------------------------------------------------


class _Answer:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


def test_a_fresh_desktop_login_is_used_as_it_is(direct):
    _config, backend, _ = direct
    assert backend._desktop() == "DESKTOP-1"


def test_a_stale_desktop_login_refreshes_and_saves(direct, monkeypatch):
    _config, backend, _ = direct
    saved = []
    backend._save = lambda **values: saved.append(True)
    backend.config.desktop_access_token = "DESKTOP-1"
    backend.config.desktop_token_expiry = "1"
    backend.config.desktop_refresh_token = "REFRESH-1"

    def fake_post(url, data, timeout):
        assert data["grant_type"] == "refresh_token"
        return _Answer(200, {"access_token": "DESKTOP-2", "expires_in": 3600})

    monkeypatch.setattr("streamrip.client.direct.requests.post", fake_post)
    assert backend._desktop() == "DESKTOP-2"
    assert backend.config.desktop_access_token == "DESKTOP-2"
    assert saved == [True]


def test_without_a_desktop_login_the_track_is_refused_with_a_hint(direct):
    _config, backend, _ = direct
    backend.config.desktop_access_token = ""
    backend.config.desktop_refresh_token = ""
    with pytest.raises(NonStreamableError, match="login spotify"):
        backend._desktop()
