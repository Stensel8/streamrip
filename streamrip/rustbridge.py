"""The Rust engine's door: where `streamrip-rs` is, and how a call is made.

The app is Python and stays Python; the work that pays to be native — the
keystream, the block steps, the key chain, the decode — is Rust, in one binary
with subcommands (`capture`, `fetch`, `key`, `session`, `login`, …). This module
is the only place that knows where that binary lives and how it is started, so
no other module builds a command line of its own.

An install says where the engine is with `STREAMRIP_RS`; a package puts it
where `SYSTEM` names; an install that fetches it keeps it beside the other
programs streamrip fetches. No engine at all is not an error here: `path()`
says None, and the caller decides what it does without one (the direct backend
then falls back on the archived Go tool if a machine still has it, or says the
audio is YouTube Music's).
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

# What the binary is called, and what it is called by an install that names it.
BINARY = "streamrip-rs"
OVERRIDE = "STREAMRIP_RS"
ALSO_READ = ("STREAMRIP_RS_BIN",)
# A system-wide install (the container, a package), outside anyone's home.
SYSTEM = Path("/usr/local/lib/streamrip/streamrip-rs")
# Seconds a call of the engine gets, unless the caller says otherwise: a key or
# a session is a request or two, a capture is a track.
TIMEOUT = 120


class RustMissingError(Exception):
    """There is no engine on this machine."""


class RustError(Exception):
    """The engine ran and would not do it; `line` is what it said, one line."""

    def __init__(self, message: str, *, returncode: int | None = None):
        super().__init__(message)
        self.line = message
        self.returncode = returncode


def _home() -> Path:
    """Where streamrip keeps the programs it fetches."""
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path.home() / ".local" / "share"
    return base / "streamrip"


def locations() -> list[Path]:
    """Every place the engine may be, in the order they are asked."""
    for name in (OVERRIDE, *ALSO_READ):
        if override := os.environ.get(name):
            return [Path(override)]
    executable = f"{BINARY}.exe" if sys.platform == "win32" else BINARY
    return [SYSTEM, _home() / executable]


def path() -> Path | None:
    """The engine, where this machine already has it."""
    return next((one for one in locations() if one.is_file()), None)


def command(*args: str, timeout: int | None = None) -> list[str]:
    """The command line for one call: never without the engine."""
    engine = path()
    if engine is None:
        raise RustMissingError(
            f"the Rust engine ({BINARY}) is not on this machine: "
            f"set {OVERRIDE} to where it is"
        )
    return [str(engine), *args]


def run(
    *args: str, timeout: float | None = None, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    """One call, gathered: its output, or RustError with the line it said.

    The engine talks to a person on stderr and to a program on stdout, so the
    last line of stderr is the reason it gives, and is kept as such.
    """
    completed = subprocess.run(
        command(*args),
        capture_output=True,
        text=True,
        timeout=TIMEOUT if timeout is None else timeout,
        env=None if env is None else {**os.environ, **env},
        check=False,
    )
    if completed.returncode != 0:
        raise RustError(
            last_line(completed.stderr) or f"exited with {completed.returncode}",
            returncode=completed.returncode,
        )
    return completed


def last_line(text: str) -> str:
    """The last line of what the engine said that has something in it."""
    lines = [line.strip() for line in (text or "").splitlines()]
    return next((line for line in reversed(lines) if line), "")


def stdout_lines(completed: subprocess.CompletedProcess[str]) -> list[str]:
    """What the engine printed, line by line, without the empty ones."""
    return [line for line in (completed.stdout or "").splitlines() if line.strip()]
