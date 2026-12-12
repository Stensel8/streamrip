"""The direct backend: Spotify's own lossless audio, straight from the source.

Where the `soloist` backend plays a track on a sound server and records what
comes out, the `direct` backend takes the track's file from Spotify's own
service and turns it into the track's FLAC with the user's key material.

The work itself is one small tool the installer builds (`tools/rip`, in Go):
streamrip hands it the track, the login and the key material, and it takes
the file and finishes it in one pass, reporting its progress as it goes.
Without the tool -- no Go at the install, or the keys directory not named
(the `direct_keys` of the config, one file per track) -- the backend is off,
and the audio is YouTube Music's.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import time
from pathlib import Path
lazy from collections.abc import Callable

import requests

from streamrip.exceptions import NonStreamableError

# The tool the installer builds, next to the programs it fetches.
RIP_TOOL = Path.home() / ".local" / "share" / "streamrip" / "rip" / "rip"
# The tables the tool reads: this package ships them next to its code.
TABLES_DIR = Path(__file__).parent

# The desktop client's public app id: the one its device-code logins use.
DESKTOP_CLIENT_ID = "65b708073fc0480ea92a077233ca87bd"
DESKTOP_TOKEN_URL = "https://accounts.spotify.com/api/token"


class DirectBackend:
    """The direct audio for this process: the key material the config names,
    and the tool that takes and finishes each track."""

    def __init__(
        self, config, token: Callable[[], str], *, deadline_for=None, save=None
    ):
        # The config's [spotify] section: the keys directory is read from it
        # per track, from disk.
        self.config = config
        # A fresh web-api token, when one is due: what the service's own
        # requests fall back to when the desktop role is not logged in.
        self.token = token
        # Keeps a refreshed desktop login in place (state.toml), when the
        # whole config is at hand; without it the refresh lives this run.
        self._save = save or (lambda **values: None)
        # Track ids this process already refused: asking again is not on.
        self.refused: set[str] = set()
        # One track at a time, like the soloist backend: the lossless
        # endpoints answer one capture's worth at a time.
        self.turn = asyncio.Lock()
        # One track at a time.
        self.deadline_for = deadline_for
        self._deadline: float | None = None

    def supported(self) -> bool:
        """Whether the tool the installer builds is there."""
        return RIP_TOOL.is_file()

    def paired(self) -> bool:
        """Always: there is nothing to pair. Whether the tool and the keys
        directory actually work is per-track knowledge."""
        return True

    def estimate_size(self, duration_s: float) -> int:
        return int(duration_s * 960_000)

    def play_and_capture(self, uri, duration_s, out_path, report, stop=None) -> None:
        """Take `uri` and write its FLAC at out_path."""
        track_id = uri.rsplit(":", 1)[-1]
        if track_id in self.refused:
            raise self._refuse(
                track_id, "the direct backend already refused this track"
            )
        self._deadline = self.deadline_for(duration_s) if self.deadline_for else None
        try:
            self._take(track_id, duration_s, Path(out_path), report, stop)
        except NonStreamableError:
            self.refused.add(track_id)
            Path(out_path).unlink(missing_ok=True)
            raise
        except _CancelledError:
            Path(out_path).unlink(missing_ok=True)
            return

    def _refuse(self, track_id: str, reason: str) -> NonStreamableError:
        return NonStreamableError(f"[direct] {reason}")

    # --- the tool ----------------------------------------------------------------

    def _take(
        self, track_id: str, duration_s: float, out_path: Path, report, stop
    ) -> None:
        """Run the tool on the track: it says its progress on the way, and
        one clear line when it refuses."""
        env = {
            **os.environ,
            "STREAMRIP_SPOTIFY_TOKEN": self._desktop(),
            "STREAMRIP_DIRECT_KEYS": str(self._keys_dir()),
            "STREAMRIP_TABLES_DIR": str(TABLES_DIR),
        }
        process = subprocess.Popen(
            [str(RIP_TOOL), track_id, str(duration_s), str(out_path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            env=env,
            text=True,
            start_new_session=True,
        )
        why, at = "", 0
        try:
            assert process.stderr is not None
            for raw in process.stderr:
                self._check_stop(stop)
                said = raw.strip()
                if said.isdigit():  # the progress: how much is taken so far
                    if report:
                        report(int(said) - at)
                        at = int(said)
                    continue
                if said:
                    why = said
            process.wait(timeout=self._deadline_remaining())
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            raise NonStreamableError(
                "[direct] the track was not finished in time"
            ) from None
        except _CancelledError:
            process.kill()
            process.wait()
            raise
        if process.returncode == 0:
            return
        if why:
            raise NonStreamableError(f"[direct] {why}")
        raise NonStreamableError(
            f"[direct] the rip tool exited with {process.returncode}"
        )

    def _check_stop(self, stop) -> None:
        if stop and stop.is_set():
            raise _CancelledError()

    def _keys_dir(self) -> Path:
        keys = self.config.direct_keys.strip()
        if not keys:
            raise NonStreamableError(
                "[direct] no keys directory is named for the direct backend"
            )
        return Path(keys).expanduser()

    def _deadline_remaining(self) -> float | None:
        if self._deadline is None:
            return None
        return max(0.0, self._deadline - time.monotonic())

    # --- the desktop-role login ---------------------------------------------------

    def _desktop(self) -> str:
        """The token the lossless endpoints accept: the desktop role's own."""
        spotify = self.config
        expiry = float(spotify.desktop_token_expiry or 0)
        if spotify.desktop_access_token and expiry > time.time() + 60:
            return spotify.desktop_access_token
        if not spotify.desktop_refresh_token:
            raise NonStreamableError(
                "[direct] the desktop role is not logged in: streamrip login spotify "
                "pairs it"
            )
        answer = requests.post(
            DESKTOP_TOKEN_URL,
            data={
                "grant_type": "refresh_token",
                "refresh_token": spotify.desktop_refresh_token,
                "client_id": DESKTOP_CLIENT_ID,
            },
            timeout=30,
        )
        if answer.status_code != 200:
            raise NonStreamableError(
                "[direct] the desktop role's login is stale: streamrip login spotify "
                "pairs it again"
            )
        payload = answer.json()
        spotify.desktop_access_token = payload["access_token"]
        if payload.get("refresh_token"):
            spotify.desktop_refresh_token = payload["refresh_token"]
        spotify.desktop_token_expiry = str(
            int(time.time()) + payload.get("expires_in", 3600)
        )
        self._save(
            desktop_access_token=spotify.desktop_access_token,
            desktop_refresh_token=spotify.desktop_refresh_token,
            desktop_token_expiry=spotify.desktop_token_expiry,
        )
        return spotify.desktop_access_token


class _CancelledError(Exception):
    """The run was stopped: no file, and no refusal."""
