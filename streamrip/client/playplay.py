"""The playplay backend: Spotify's own lossless audio, from a decoder of your own.

Where the `soloist` backend plays a track on a sound server and records what
comes out, the `playplay` backend hands the track to a decoder you provide (its
`playplay_cmd` in the config) and takes the FLAC the decoder writes. streamrip
keeps to its side of the line: it names the track and gives the decoder a valid
login; the decoder does the rest. Nothing about how it gets the audio is
streamrip's, and it stays that way.

The decoder is run once per track, as

    <playplay_cmd>  <track id>

with the login in the environment variable `STREAMRIP_SPOTIFY_TOKEN`, and it
writes the track's FLAC, whole, to standard output (its own words, if any, to
standard error). It exits 0 when it has. It is not told to renew the login: a
refresh token is single-use, and the pair it rotates into is what is kept, so
that stays streamrip's to do.
"""

import asyncio
import contextlib
import logging
import os
import queue
import shlex
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
lazy from collections.abc import Callable

from ..exceptions import NonStreamableError

logger = logging.getLogger("streamrip")

# The decoder's contract, in one name: it is given the login here, and nothing
# more about the account. Kept out of what is printed, wherever it may appear.
TOKEN_ENV = "STREAMRIP_SPOTIFY_TOKEN"
# A decoder run's whole allowance: the track's own length, plus its decode.
MARGIN = 60.0


class PlayplayBackend:
    """The playplay audio for this process: the decoder the config points to,
    run once per track, and the FLAC it writes.

    Everything here blocks; callers run it in a worker thread.
    """

    def __init__(self, config, token: Callable[[], str], *, deadline_for=None):
        # The config's [spotify] section: the decoder command is read from it
        # each run, so a save in the settings is picked up without a rebuild.
        self.config = config
        # A fresh access token, when one is due: the decoder takes it, and does
        # not refresh it (a rotated refresh token is dead once it is spent).
        self.token = token
        # Track ids the decoder already refused: this process does not ask
        # again, and the client routes those tracks to its other backend.
        self.refused: set[str] = set()
        # A run's allowance, from the track's length: the track's own time, a
        # floor for short ones, plus the decode.
        self._deadline_for = deadline_for or (
            lambda duration_s: max(duration_s, 30.0) + MARGIN
        )
        # One track at a time, so the decoder's output files do not cross.
        self._play_lock = threading.Lock()
        # The same line, for the downloads on the event loop: a track waiting
        # here has no progress row and takes none of the download slots.
        self.turn = asyncio.Lock()

    @property
    def supported(self) -> bool:
        """Whether a decoder is named in the config at all."""
        return bool(self.config.playplay_cmd.strip())

    def paired(self) -> bool:
        """Always: there is nothing to pair. Whether the decoder works is known
        when a track asks for it, and said then."""
        return True

    def estimate_size(self, duration_s: float) -> int:
        """A rough size in bytes of the FLAC that `duration_s` becomes: it only
        sizes the progress bar, the way the soloist one does (44.1 kHz, stereo,
        24-bit, a little under the raw size as music compresses near that)."""
        return int(duration_s * 44100 * 2 * 3 * 0.6)

    def play_and_capture(
        self,
        uri: str,
        duration_s: float,
        out_path: Path,
        report: Callable[[int], None],
        stop: threading.Event | None = None,
    ) -> None:
        """Ask the decoder for `uri` and take its FLAC at out_path.

        Blocking, worker thread; one track at a time, the others wait. A
        failure is a NonStreamableError (the other backend is the fallback),
        and the track is refused for the rest of the process. `stop`, once set
        (a cancelled download), ends the run or the wait with a CancelledError,
        and refuses nothing.
        """
        if not self.supported:
            raise NonStreamableError(
                "the playplay backend is on, but no decoder is named for it "
                "(its playplay_cmd is empty)"
            )
        track_id = uri.rsplit(":", 1)[-1]
        if track_id in self.refused:
            raise NonStreamableError("the playplay decoder already refused this track")
        stop = stop or threading.Event()
        with self._play_lock:
            # Given up on while it waited for its turn.
            if stop.is_set():
                raise asyncio.CancelledError
            self._run_decoder(track_id, duration_s, out_path, report, stop)

    def _refuse(self, track_id: str, reason: str) -> NonStreamableError:
        """A track the decoder will not do: recorded, and not asked again."""
        self.refused.add(track_id)
        return NonStreamableError(reason)

    def _run_decoder(
        self, track_id: str, duration_s: float, out_path: Path, report, stop
    ) -> None:
        """One decoder run: start it, take its FLAC, check it, put it in place.

        The FLAC is kept in its own file while the decoder writes it, so a
        failure or a Ctrl-C leaves no half track at the download's place; the
        cleanup at the end removes it whatever the way out.
        """
        env = {**os.environ, TOKEN_ENV: self.token()}
        args = [*shlex.split(self.config.playplay_cmd), track_id]
        capture = (
            Path(tempfile.gettempdir()) / f"__streamrip_playplay_{time.time_ns()}.flac"
        )
        proc = None
        try:
            try:
                with capture.open("wb") as out:
                    proc = subprocess.Popen(
                        args, stdout=out, stderr=subprocess.PIPE, env=env
                    )
                    words = self._watch(
                        proc, track_id, duration_s, stop, capture, report
                    )
            except OSError as e:
                # The decoder is not there at all (not found, not executable).
                raise self._refuse(
                    track_id, f"the playplay decoder could not be started: {e}"
                ) from e
            if stop.is_set():
                raise asyncio.CancelledError
            if proc.returncode != 0:
                raise self._refuse(
                    track_id,
                    f"the playplay decoder exited {proc.returncode}: {self._said(words)}",
                )
            if not capture.is_file() or capture.stat().st_size == 0:
                raise self._refuse(track_id, "the playplay decoder produced no audio")
            self._check(capture, duration_s)
            capture.replace(out_path)
        finally:
            if proc is not None and proc.poll() is None:
                proc.kill()
            capture.unlink(missing_ok=True)

    def _watch(self, proc, track_id, duration_s, stop, capture, report) -> list[str]:
        """The decoder's standard error, until it ends or `stop` is set.

        While it runs, the FLAC is written to `capture` and its growth is
        reported to the progress bar. A run long past the track's own length
        is ended, its words a refusal.
        """
        pending = queue.Queue()

        def read():
            for line in proc.stderr:
                pending.put(line)

        threading.Thread(target=read, daemon=True).start()
        lines: list[str] = []
        reported = 0
        deadline = time.monotonic() + self._deadline_for(duration_s)
        while proc.poll() is None:
            with contextlib.suppress(queue.Empty):
                lines.append(pending.get(timeout=0.2).decode("utf-8", "replace"))
            now = time.monotonic()
            if stop.is_set():
                proc.kill()
                raise asyncio.CancelledError
            if now >= deadline:
                proc.kill()
                raise self._refuse(
                    track_id, "the playplay decoder ran past the track's length"
                )
            # The decoder writes the FLAC as it goes: report what is new.
            if capture.is_file():
                size = capture.stat().st_size
                if size > reported:
                    report(size - reported)
                    reported = size
        while not pending.empty():
            lines.append(pending.get_nowait().decode("utf-8", "replace"))
        return lines

    @staticmethod
    def _said(lines: list[str]) -> str:
        """What the decoder said, at the end, for an error message."""
        said = " ".join(line.strip() for line in lines[-5:] if line.strip())
        return said[:300] or "(it said nothing)"

    @staticmethod
    def _check(capture: Path, duration_s: float) -> None:
        """The FLAC is a track: it can be read, and it is about the track's
        length. It is not silent: that is the download's own check."""
        ffprobe = shutil.which("ffprobe")
        if ffprobe is None:
            raise NonStreamableError(
                "ffprobe is missing, and the track cannot be checked"
            )
        probe = [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
        ]
        probed = subprocess.run(
            [*probe, str(capture)],
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
        )
        try:
            got = float(probed.stdout.strip())
        except ValueError:
            got = -1.0
        if got <= 0 or abs(got - duration_s) > 2.0:
            raise NonStreamableError(
                f"the file is {got:.1f}s, the track is {duration_s:.1f}s: "
                "it is not the track"
            )
