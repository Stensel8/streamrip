"""The direct backend: Spotify's own lossless audio, straight from the source.

Where the `soloist` backend plays a track on a sound server and records what
comes out, the `direct` backend takes the track's file from Spotify's own
service and turns it into the track's FLAC with the user's key material.

The work itself is the Rust engine in `engine/streamrip-rs`, which this project
builds for every platform and attaches to each release as
`streamrip-rs-<os>-<arch>`: streamrip hands it the track and a path, and it
takes the file and finishes it in one pass, reporting its progress as it goes.
The tables it works from, and the key material it has worked out, are its own,
so it needs nothing beside it. Without that engine the backend is off, and the
audio is YouTube Music's.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import time
from pathlib import Path
lazy from collections.abc import Callable

from streamrip.exceptions import NonStreamableError

from . import riptool
lazy from .. import rustbridge
lazy from ..rip.spotify_login import desktop_token
lazy from .downloadable import flac_estimate


def tool_ready() -> bool:
    """Whether a tool is on this machine, in any place it may be: built by the
    installer, put there by a package, fetched once by `riptool`, or the Rust
    engine (`streamrip-rs`), which does the same job with `capture` in front."""
    return riptool.path() is not None or rustbridge.path() is not None


def tool_command() -> list[str] | None:
    """How the direct tool is started: the argv, before track and path.

    The engine takes the track, the duration and the out path behind `capture`.
    The Go tool that used to do this job is archived (it lived in `client/rip`), so
    a binary still lying around from an older install is only a last resort; the
    same three arguments mean the same thing to both.
    """
    engine = rustbridge.path()
    if engine is not None:
        return [str(engine), "capture"]
    if (tool := riptool.path()) is not None:
        return [str(tool)]
    return None


class DirectBackend:
    """The direct audio for this process: the key material the config names,
    and the tool that takes and finishes each track."""

    def __init__(
        self, config, token: Callable[[], str], *, deadline_for=None, save=None
    ):
        # The config's [spotify] section: the desktop login is read from it.
        self.config = config
        # A fresh web-api token, when one is due: what the service's own
        # requests fall back to when the desktop role is not logged in.
        self.token = token
        # Keeps a refreshed desktop login in place (state.toml), when the
        # whole config is at hand; without it the refresh lives this run.
        self._save = save or (lambda **values: None)
        # The desktop role's token, worked out once per process: every call of
        # the tool gets it, and a refresh is written back only once.
        self._login: str | None = None
        # Track ids this process already refused: asking again is not on.
        self.refused: set[str] = set()
        # One track at a time, like the soloist backend: the lossless
        # endpoints answer one capture's worth at a time.
        self.turn = asyncio.Lock()
        # One track at a time.
        self.deadline_for = deadline_for
        self._deadline: float | None = None

    @property
    def supported(self) -> bool:
        """Whether the tool this platform's release carries is here."""
        return tool_ready()

    def paired(self) -> bool:
        """Always: there is nothing to pair. Whether the tool actually works
        is per-track knowledge."""
        return True

    def estimate_size(self, duration_s: float) -> int:
        return flac_estimate(duration_s)

    def capture(self, uri, duration_s, out_path, report, stop=None) -> None:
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

    def login(self) -> str:
        """The desktop role's token: one login, handed to every call of the tool.

        The engine asks for it as `$STREAMRIP_TOKEN`; the archived Go tool asked
        for `$STREAMRIP_SPOTIFY_TOKEN`. Both are set, so neither entrance needs a
        store of its own that could drift away from the one the person set up.
        """
        if self._login is None:
            self._login = desktop_token(self.config, self._save)
        return self._login

    # --- the tool ----------------------------------------------------------------

    def _take(
        self, track_id: str, duration_s: float, out_path: Path, report, stop
    ) -> None:
        """Run the engine on the track: it reports as it goes and says one clear
        line when it refuses.

        The engine finds the key material itself — from its own store, or by
        sweeping the running client while it plays the track — so there is
        nothing to prepare and nothing to retry here.
        """
        returncode, why = self._run_tool(track_id, duration_s, out_path, report, stop)
        if returncode == 0:
            return
        if why:
            raise NonStreamableError(self._one_line(why))
        raise NonStreamableError(f"[direct] the tool exited with {returncode}")

    @staticmethod
    def _one_line(reason: str) -> str:
        """The engine's refusal, and where a state comes from when that is what
        is missing: the store can be filled from a bundle, which is quicker and
        quieter than letting the client play the track once."""
        if "no state for fid" not in reason:
            return f"[direct] {reason}"
        return (
            f"[direct] {reason} — a state belongs to one file id: this track's "
            "16-bit and 24-bit files each need their own. `streamrip keys "
            "import` a bundle, or let the client play the track once"
        )

    def _run_tool(
        self, track_id: str, duration_s: float, out_path: Path, report, stop
    ) -> tuple[int, str]:
        """One run of the tool: its exit code and the last line it said."""
        argv = tool_command()
        if argv is None:
            # Only a fetched tool can appear later; the engine is installed.
            fetched = riptool.ensure()
            if fetched is None:
                raise self._refuse(track_id, "the tool is not on this machine")
            argv = [str(fetched)]
        # One login serves both entrances: the engine asks for `$STREAMRIP_TOKEN`
        # and the archived Go tool for `$STREAMRIP_SPOTIFY_TOKEN`. Handing it to
        # the engine instead of letting it read a store of its own is what keeps
        # one login per person instead of two that drift apart.
        token = self.login()
        env = {**os.environ, "STREAMRIP_TOKEN": token, "STREAMRIP_SPOTIFY_TOKEN": token}
        process = subprocess.Popen(
            [*argv, track_id, str(duration_s), str(out_path)],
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
        return process.returncode, why

    def _check_stop(self, stop) -> None:
        if stop and stop.is_set():
            raise _CancelledError()

    def _deadline_remaining(self) -> float | None:
        if self._deadline is None:
            return None
        return max(0.0, self._deadline - time.monotonic())


class _CancelledError(Exception):
    """The run was stopped: no file, and no refusal."""
