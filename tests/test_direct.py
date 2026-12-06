"""The direct backend: Spotify's own lossless audio, straight from the source.
The pipeline and the keystream are streamrip's own (a command of the user's
can stand in for the keystream), and the per-file key material lives in the
user's keys directory."""

import json
import os
import shutil
import stat
import sys
import threading
import time
from pathlib import Path

import pytest

from streamrip.client import direct as direct_module
from streamrip.client.direct import (
    F_TABLE,
    FLAC,
    FLAC_24,
    DirectBackend,
    _field,
    _parse,
    gen_dseq,
)
from streamrip.client.keystream import keystream
from streamrip.config import Config
from streamrip.exceptions import NonStreamableError

TRACK = "2A2b3C4d5E6f7G8h9I0jKl"
URI = f"spotify:track:{TRACK}"
FILE_ID = bytes(range(20))
# A real, tiny FLAC (the repo's test silence): what the pipeline must produce.
SILENCE = Path(__file__).parent / "silence.flac"
# The happy paths probe the FLAC with ffprobe, like the download itself does.
needs_ffprobe = pytest.mark.skipif(
    shutil.which("ffprobe") is None, reason="needs ffmpeg"
)


def _config(backend="direct", direct_cmd="keystream", direct_keys=""):
    config = Config.defaults()
    config.session.spotify.backend = backend
    config.session.spotify.direct_cmd = direct_cmd
    config.session.spotify.direct_keys = direct_keys
    return config


class FakeToken:
    def __call__(self):
        return "ACCESS-123"


def _keys_with_state(tmp_path, state=None):
    keys = tmp_path / "keys"
    keys.mkdir(exist_ok=True)
    entry = {"state": (state or b"\x00" * 744).hex()}
    (keys / f"{FILE_ID.hex()}.json").write_text(json.dumps(entry))
    return keys


@pytest.fixture
def direct(tmp_path):
    """A config with keys and a keystream command named, and the backend."""
    keys = _keys_with_state(tmp_path)
    config = _config(direct_keys=str(keys))
    backend = DirectBackend(config.session.spotify, FakeToken())
    return config, backend, keys


# --- the configuration ---------------------------------------------------------


def test_a_keystream_command_named_in_the_config_is_supported(direct):
    _config, backend, _ = direct
    assert backend.supported()


def test_without_a_keystream_command_the_backend_stays_supported(tmp_path):
    """The keystream is the backend's own: a command only stands in for it."""
    config = _config(direct_cmd="", direct_keys=str(_keys_with_state(tmp_path)))
    assert DirectBackend(config.session.spotify, FakeToken()).supported()


# --- the protobuf wire format -----------------------------------------------------


def test_a_varint_round_trips_through_its_bytes():
    for n in (0, 1, 127, 128, 300, 2**32 + 5):
        assert _parse(_field(1, n))[1][0] == n


def test_a_nested_message_parses_field_by_field():
    inner = _field(1, b"spotify:track:x") + _field(2, 5)
    outer = _field(2, inner)
    entity = _parse(outer)[2][0]
    assert _parse(entity)[1][0] == b"spotify:track:x"
    assert _parse(entity)[2][0] == 5


# --- the track's lossless file ------------------------------------------------------


def _audio_files_answer(fmt, file_id):
    audio = _field(1, file_id) + _field(2, fmt)
    one = _field(1, audio)
    value = _field(1, one)
    any_message = _field(2, value)
    data = _field(3, any_message)
    entity = _field(2, 5) + _field(3, data)
    return _field(2, entity)


def _wired(backend, fmt, file_id=FILE_ID):
    answers = [_audio_files_answer(fmt, file_id)]
    seen = []

    def fake_post(url, body):
        seen.append(url)
        return answers[0]

    backend._post = fake_post
    return seen


def test_the_lossless_file_is_the_highest_quality_one(direct):
    _, backend, _ = direct
    _wired(backend, FLAC)
    assert backend._audio_files(TRACK) == (FLAC, FILE_ID)
    _wired(backend, FLAC_24)
    assert backend._audio_files(TRACK) == (FLAC_24, FILE_ID)


def test_a_track_without_a_lossless_file_is_refused(direct):
    _, backend, _ = direct
    _wired(backend, 8)  # a lossy format
    with pytest.raises(NonStreamableError, match="no lossless file"):
        backend.play_and_capture(URI, 0.25, Path("/tmp/never.flac"), lambda n: None)


# --- the wrap d-chain --------------------------------------------------------------


def test_the_d_chain_is_the_orbit_of_the_state_under_its_row():
    state = bytearray(744)
    state[0x2E4] = 5
    state[0x0D] = 9
    row = F_TABLE[5]
    orbit, d = [], 9
    for _ in range(256):
        d = row[d]
        orbit.append(d)
    assert gen_dseq(bytes(state)) == bytes(orbit) * 4


def test_every_table_row_is_a_single_256_cycle():
    assert len(F_TABLE) == 128
    row = F_TABLE[0]
    d, seen = 0, set()
    for _ in range(256):
        seen.add(d)
        d = row[d]
    assert len(seen) == 256
    assert sorted(row) == list(range(256))


# --- the user's key material ----------------------------------------------------------


def test_the_state_of_the_file_is_read_from_the_keys_directory(direct, tmp_path):
    _, backend, _keys = direct
    state = bytearray(744)
    state[0] = 42
    _keys_with_state(tmp_path, state)
    assert backend._key_state(FILE_ID) == bytes(state)


def test_a_file_without_key_material_is_refused(tmp_path):
    config = _config(direct_keys=str(tmp_path / "keys"))
    (tmp_path / "keys").mkdir()
    backend = DirectBackend(config.session.spotify, FakeToken())
    with pytest.raises(NonStreamableError, match="no key material"):
        backend._key_state(b"\xff" * 20)


def test_an_entry_without_a_state_is_refused(direct, tmp_path):
    _, backend, keys = direct
    (keys / f"{FILE_ID.hex()}.json").write_text(json.dumps({"key24": "00" * 24}))
    with pytest.raises(NonStreamableError, match="carries no state"):
        backend._key_state(FILE_ID)


# --- the keystream command --------------------------------------------------------------


def _keystream_script(path: Path, text: str = "") -> Path:
    path.write_text(text)
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return path


def test_the_keystream_command_gets_the_state_the_chain_and_the_blocks(
    tmp_path, direct
):
    config, backend, _keys = direct
    log = tmp_path / "ran.txt"
    script = _keystream_script(
        tmp_path / "keystream",
        f"""#!/usr/bin/env python3
import sys
with open({str(log)!r}, "w") as f:
    f.write(" ".join(sys.argv[1:4]))
sys.stdout.buffer.write(bytes([0xAB]) * 32)
""",
    )
    config.session.spotify.direct_cmd = f"{sys.executable} {script}"
    ks = backend._keystream(b"\x01" * 744, b"\x02" * 16, 4)
    assert ks == b"\xab" * 32
    state_hex, dseq_hex, blocks = log.read_text().split()
    assert state_hex == "01" * 744
    assert dseq_hex == "02" * 16
    assert blocks == "4"


def test_a_keystream_command_that_refuses_refuses_the_track(tmp_path, direct):
    config, backend, _ = direct
    script = _keystream_script(
        tmp_path / "keystream",
        "#!/usr/bin/env python3\nimport sys\nsys.stderr.write('not today')\nsys.exit(3)\n",
    )
    config.session.spotify.direct_cmd = f"{sys.executable} {script}"
    with pytest.raises(NonStreamableError, match="not today"):
        backend._keystream(b"\x01" * 744, b"\x02" * 16, 4)


def test_a_keystream_command_that_says_nothing_is_a_refusal(tmp_path, direct):
    config, backend, _ = direct
    script = _keystream_script(tmp_path / "keystream", "#!/usr/bin/env python3\n")
    config.session.spotify.direct_cmd = f"{sys.executable} {script}"
    with pytest.raises(NonStreamableError, match="no output"):
        backend._keystream(b"\x01" * 744, b"\x02" * 16, 4)


# --- the backend's own keystream ----------------------------------------------------------


def test_the_builtin_keystream_takes_over_when_nothing_is_named(
    tmp_path, direct, monkeypatch
):
    """No command, no helper: the backend's own keystream, on its own bytes."""
    config, backend, _ = direct
    config.session.spotify.direct_cmd = ""
    monkeypatch.setattr(direct_module, "HELPER", tmp_path / "not-built")
    assert backend._keystream(b"\x00" * 744, b"\x41" * 8, 4).hex() == (
        "8e169d765bad95f0d15d484bd2980573"
        "0f6df2fda9eb3f237267534a77e12e2a"
        "0f6df2fda9eb3f237267534a77e12e2a"
        "0f6df2fda9eb3f237267534a77e12e2a"
    )


def test_the_built_helper_takes_the_keystream_when_it_is_there(
    tmp_path, direct, monkeypatch
):
    """A helper the installer built: it runs with the state, the chain, the
    blocks and the tables' whereabout, and its output is the keystream."""
    config, backend, _ = direct
    config.session.spotify.direct_cmd = ""
    log = tmp_path / "ran.txt"
    script = _keystream_script(
        tmp_path / "keystream",
        f"""#!/usr/bin/env python3
import os, sys
with open({str(log)!r}, "w") as f:
    f.write(" ".join(sys.argv[1:4]) + " " + os.environ.get("STREAMRIP_KEYSTREAM_TABLES", "none"))
sys.stdout.buffer.write(bytes([0xCD]) * 32)
""",
    )
    monkeypatch.setattr(direct_module, "HELPER", script)
    monkeypatch.setattr(direct_module, "TABLES_FILE", tmp_path / "tables.bin")
    assert backend._keystream(b"\x01" * 744, b"\x02" * 16, 4) == b"\xcd" * 32
    state_hex, dseq_hex, blocks, tables = log.read_text().split()
    assert state_hex == "01" * 744
    assert dseq_hex == "02" * 16
    assert blocks == "4"
    assert tables == str(tmp_path / "tables.bin")


@pytest.mark.skipif(
    not os.environ.get("STREAMRIP_TEST_REAL_HOME")
    or not (
        Path(os.environ["STREAMRIP_TEST_REAL_HOME"])
        / ".local"
        / "share"
        / "streamrip"
        / "keystream"
        / "keystream"
    ).is_file(),
    reason="the keystream helper is not built",
)
def test_the_built_helper_writes_the_builtin_keystream(direct, monkeypatch):
    """The helper and the backend's own keystream write the same bytes."""
    config, backend, _ = direct
    config.session.spotify.direct_cmd = ""
    helper = (
        Path(os.environ["STREAMRIP_TEST_REAL_HOME"])
        / ".local"
        / "share"
        / "streamrip"
        / "keystream"
        / "keystream"
    )
    monkeypatch.setattr(direct_module, "HELPER", helper)
    wanted = keystream(b"\x00" * 744, b"\x41" * 8, 64)
    assert backend._keystream(b"\x00" * 744, b"\x41" * 8, 64) == wanted


# --- the whole pipeline ------------------------------------------------------------------


def _mocked_pipeline(backend, ks: bytes, chunks: list[bytes]):
    backend._audio_files = lambda track_id: (FLAC, FILE_ID)
    backend._cdn_url = lambda fmt, file_id: "http://cdn.example/file"
    backend._file_size = lambda url: sum(len(c) for c in chunks)
    backend._keystream = lambda state, dseq, blocks: ks
    backend._fetch = lambda url, size, report, stop: iter(chunks)


@needs_ffprobe
def test_the_track_is_taken_and_finished_in_one_pass(tmp_path, direct):
    _, backend, _ = direct
    flac = SILENCE.read_bytes()
    ks = bytes(range(256)) * (len(flac) // 256 + 1)
    cipher = bytes(a ^ b for a, b in zip(flac, ks, strict=False))
    half = len(cipher) // 2
    _mocked_pipeline(backend, ks, [cipher[:half], cipher[half:]])
    out = tmp_path / "track.flac"
    backend.play_and_capture(URI, 0.25, out, lambda n: None)
    assert out.read_bytes() == flac


@needs_ffprobe
def test_the_first_bytes_decide_whether_the_keys_are_right(tmp_path, direct):
    _, backend, _ = direct
    ks = b"\x00" * 16
    cipher = b"\x00" * 1024  # not fLaC once written
    _mocked_pipeline(backend, ks, [cipher])
    out = tmp_path / "track.flac"
    with pytest.raises(NonStreamableError, match="not fLaC"):
        backend.play_and_capture(URI, 0.25, out, lambda n: None)
    assert not out.exists()


@needs_ffprobe
def test_a_cancelled_run_leaves_no_file_and_refuses_nothing(tmp_path, direct):
    _, backend, _ = direct
    stop = threading.Event()
    stop.set()
    backend._audio_files = lambda track_id: (FLAC, FILE_ID)
    backend._cdn_url = lambda fmt, file_id: "http://cdn.example/file"
    backend._file_size = lambda url: 4096
    backend._keystream = lambda state, dseq, blocks: b"\x00" * 16

    def fetch(url, size, report, stop):
        yield b"\x00" * 1024

    backend._fetch = fetch
    out = tmp_path / "track.flac"
    backend.play_and_capture(URI, 0.25, out, lambda n: None, stop)
    assert not out.exists()


@needs_ffprobe
def test_a_track_of_the_wrong_length_is_refused(tmp_path, direct):
    _, backend, _ = direct
    flac = SILENCE.read_bytes()
    ks = bytes(range(256)) * (len(flac) // 256 + 1)
    cipher = bytes(a ^ b for a, b in zip(flac, ks, strict=False))
    _mocked_pipeline(backend, ks, [cipher])
    out = tmp_path / "track.flac"
    with pytest.raises(NonStreamableError, match="not about"):
        backend.play_and_capture(URI, 300.0, out, lambda n: None)


# --- the desktop-role login ------------------------------------------------------------------


class _Answer:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


def test_a_fresh_desktop_login_is_used_as_it_is(direct):
    _, backend, _ = direct
    backend.config.desktop_access_token = "DESKTOP-1"
    backend.config.desktop_token_expiry = str(int(time.time()) + 3600)
    assert backend._desktop() == "DESKTOP-1"


def test_a_stale_desktop_login_refreshes_and_saves(direct, monkeypatch):
    _, backend, _ = direct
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
    _, backend, _ = direct
    backend.config.desktop_access_token = ""
    backend.config.desktop_refresh_token = ""
    with pytest.raises(NonStreamableError, match="login spotify"):
        backend._desktop()
