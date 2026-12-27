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

from streamrip.client import riptool
from streamrip.client.direct import DirectBackend
from streamrip.config import Config
from streamrip.exceptions import NonStreamableError

TRACK = "2A2b3C4d5E6f7G8h9I0jKl"
URI = f"spotify:track:{TRACK}"
# A real, tiny FLAC: what the stand-in tool writes at its out path.
SILENCE = Path(__file__).parent / "silence.flac"


def _config():
    """A config whose desktop role is paired, as `streamrip login spotify` leaves
    it: every call of the tool is handed that token."""
    config = Config.defaults()
    spotify = config.session.spotify
    spotify.desktop_access_token = "DESKTOP-1"
    spotify.desktop_token_expiry = time.time() + 3600
    return config


def _unpaired_config():
    """A config with no desktop login at all."""
    return Config.defaults()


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
        "keys": os.environ.get("STREAMRIP_KEYS_DIR"),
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


def _installed(monkeypatch, tool: Path) -> Path:
    """Point the backend at `tool` the way the container and the Nix package
    do, through the override that names it: the one place it then asks."""
    monkeypatch.setenv(riptool.OVERRIDE, str(tool))
    return tool


@pytest.fixture
def direct(tmp_path, monkeypatch):
    """A config with a desktop login in place, the backend, and the stand-in
    tool installed as the one the backend runs."""
    config = _config()
    spotify = config.session.spotify
    spotify.desktop_access_token = "DESKTOP-1"
    spotify.desktop_token_expiry = str(int(time.time()) + 3600)
    backend = DirectBackend(spotify, FakeToken())
    log = tmp_path / "ran.json"
    _installed(monkeypatch, _tool(tmp_path / "rip", log, RUNS))
    return config, backend, log


# --- whether the backend is on --------------------------------------------------


def test_the_backend_is_on_when_the_tool_is_there(direct, tmp_path, monkeypatch):
    _config, backend, _ = direct
    _installed(monkeypatch, tmp_path / "not-built")
    assert backend.supported is False
    tool = tmp_path / "built"
    tool.write_text("")
    _installed(monkeypatch, tool)
    assert backend.supported is True


def test_a_machine_without_the_tool_is_told_so(direct, tmp_path, monkeypatch):
    """Nowhere to find it, and no build for this platform: the track is refused
    with a reason, not a traceback."""
    _config, backend, _ = direct
    _installed(monkeypatch, tmp_path / "not-built")
    monkeypatch.setattr(riptool, "ASSETS", {})

    with pytest.raises(NonStreamableError, match="not on this machine"):
        backend.capture(URI, 0.25, tmp_path / "t.flac", lambda n: None)


def test_the_backend_needs_no_pairing(direct):
    _config, backend, _ = direct
    assert backend.paired() is True


# --- the hand-over ---------------------------------------------------------------


def test_the_tool_is_handed_the_track_the_duration_and_the_out_path(direct, tmp_path):
    _config, backend, log = direct
    out = tmp_path / "track.flac"
    backend.capture(URI, 0.25, out, lambda n: None)
    said = json.loads(log.read_text())
    assert said["argv"] == [TRACK, "0.25", str(out)]
    # The FLAC is the tool's own work: the backend leaves it as it is.
    assert out.read_bytes() == SILENCE.read_bytes()


def test_the_tool_is_handed_the_login_and_keeps_its_own_key_material(direct, tmp_path):
    """The key material is the tool's own: streamrip names no directory for it."""
    _config, backend, log = direct
    backend.capture(URI, 0.25, tmp_path / "track.flac", lambda n: None)
    said = json.loads(log.read_text())
    assert said["token"] == "DESKTOP-1"
    assert said["keys"] is None


def test_the_tool_says_its_progress_and_the_report_gets_the_deltas(direct, tmp_path):
    _config, backend, _ = direct
    said = []
    backend.capture(URI, 0.25, tmp_path / "track.flac", said.append)
    assert said == [10, 10, 15]


# --- refusals --------------------------------------------------------------------


def test_a_track_the_tool_refuses_is_refused_once(direct, tmp_path, monkeypatch):
    """The tool's own words come back as the refusal, the half-written file
    leaves with them, and the track is not asked again."""
    _config, backend, log = direct
    _installed(
        monkeypatch,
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
        backend.capture(URI, 0.25, out, lambda n: None)
    assert not out.exists()
    assert TRACK in backend.refused
    with pytest.raises(NonStreamableError, match="already refused"):
        backend.capture(URI, 0.25, out, lambda n: None)


def test_a_missing_state_is_told_where_one_comes_from(direct, tmp_path, monkeypatch):
    """The engine's line stays, and the way out of it is added: a bundle can be
    imported, which is quicker and quieter than one play of the track."""
    _config, backend, log = direct
    _installed(
        monkeypatch,
        _tool(
            tmp_path / "rip",
            log,
            "sys.stderr.write('FLAC16: no state for fid abc (nobody played it)\\n')\n"
            "sys.exit(1)\n",
        ),
    )
    with pytest.raises(NonStreamableError) as refused:
        backend.capture(URI, 0.25, tmp_path / "t.flac", lambda n: None)
    assert "no state for fid abc" in str(refused.value)
    assert "keys import" in str(refused.value)


def test_a_tool_that_says_nothing_is_reported_by_its_exit_code(
    direct, tmp_path, monkeypatch
):
    _config, backend, log = direct
    _installed(monkeypatch, _tool(tmp_path / "rip", log, "sys.exit(7)\n"))
    with pytest.raises(NonStreamableError, match="exited with 7"):
        backend.capture(URI, 0.25, tmp_path / "t.flac", lambda n: None)


# --- a run stopped, a run too slow --------------------------------------------------


def test_a_stopped_run_leaves_no_file_and_refuses_nothing(
    direct, tmp_path, monkeypatch
):
    _config, backend, log = direct
    _installed(
        monkeypatch,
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
    backend.capture(URI, 0.25, out, lambda n: None, stop)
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
    _installed(
        monkeypatch,
        _tool(
            tmp_path / "rip",
            log,
            "import os; os.close(2)\n"  # the tool is done talking; it hangs
            "import time; time.sleep(30)\n",
        ),
    )
    with pytest.raises(NonStreamableError, match="not finished in time"):
        backend.capture(URI, 0.25, tmp_path / "t.flac", lambda n: None)
    assert TRACK in backend.refused
