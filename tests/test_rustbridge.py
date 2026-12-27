"""The Rust engine's door: where `streamrip-rs` is, and what a call gives back.

What these tests hold is the contract the rest of the app leans on: the engine
is asked in the places an install may put it, an install that names it is
obeyed, and a call that fails says the one line the engine said instead of
raising something the user cannot act on.
"""

import stat
import subprocess
import sys
lazy from pathlib import Path

import pytest

from streamrip import rustbridge

ENGINE = "streamrip-rs"


def _engine(path: Path, body: str = "") -> Path:
    """A stand-in for the engine: it says what it was asked, then does `body`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"""#!{sys.executable}
import os, sys
print("argv", *sys.argv[1:])
{body}"""
    )
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return path


@pytest.fixture(autouse=True)
def made_up_machine(monkeypatch, tmp_path):
    """No engine in any place this computer has, unless a test puts one there."""
    for name in (rustbridge.OVERRIDE, *rustbridge.ALSO_READ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(rustbridge, "SYSTEM", tmp_path / "system" / ENGINE)
    monkeypatch.setattr(rustbridge, "_home", lambda: tmp_path / "home")
    return tmp_path


# --- where it may be ------------------------------------------------------------


def test_the_package_and_the_fetched_place_are_asked_in_order(made_up_machine):
    assert rustbridge.locations() == [
        made_up_machine / "system" / ENGINE,
        made_up_machine / "home" / ENGINE,
    ]


def test_a_machine_without_the_engine_says_so(made_up_machine):
    """No engine is not an error here: the caller decides what it does without
    one. Asking it to run is where it stops."""
    assert rustbridge.path() is None
    with pytest.raises(rustbridge.RustMissingError, match=rustbridge.OVERRIDE):
        rustbridge.command("token")


def test_the_override_is_the_only_place_asked(made_up_machine, monkeypatch):
    """An install that names the engine means it: no other place is asked."""
    monkeypatch.setenv(rustbridge.OVERRIDE, str(made_up_machine / "mine"))
    assert rustbridge.locations() == [made_up_machine / "mine"]
    assert rustbridge.path() is None
    _engine(made_up_machine / "mine")
    assert rustbridge.path() == made_up_machine / "mine"


def test_the_old_name_is_read_too(made_up_machine, monkeypatch):
    monkeypatch.setenv(rustbridge.ALSO_READ[0], str(made_up_machine / "old"))
    assert rustbridge.locations() == [made_up_machine / "old"]


# --- what a call gives back -------------------------------------------------------


def test_a_call_gives_back_what_the_engine_printed(made_up_machine):
    _engine(made_up_machine / "home" / ENGINE)
    done = rustbridge.run("token", "--json")
    assert rustbridge.stdout_lines(done) == ["argv token --json"]


def test_the_env_a_call_is_given_is_this_process_s_own_plus_that(made_up_machine):
    _engine(
        made_up_machine / "home" / ENGINE,
        'print(os.environ.get("STREAMRIP_SPOTIFY_TOKEN"))',
    )
    done = rustbridge.run("capture", env={"STREAMRIP_SPOTIFY_TOKEN": "DESKTOP-1"})
    assert rustbridge.stdout_lines(done)[-1] == "DESKTOP-1"


def test_a_call_that_fails_gives_the_line_it_said(made_up_machine):
    _engine(
        made_up_machine / "home" / ENGINE,
        "print('open https://www.spotify.com/pair', file=sys.stderr)\n"
        "print('geen token op deze machine', file=sys.stderr)\n"
        "sys.exit(2)\n",
    )
    with pytest.raises(rustbridge.RustError) as refused:
        rustbridge.run("refresh")
    assert refused.value.line == "geen token op deze machine"
    assert "geen token" in str(refused.value)
    assert refused.value.returncode == 2


def test_a_call_that_says_nothing_is_known_by_its_exit_code(made_up_machine):
    _engine(made_up_machine / "home" / ENGINE, "sys.exit(3)\n")
    with pytest.raises(rustbridge.RustError, match="exited with 3"):
        rustbridge.run("key", "0" * 40)


def test_an_engine_that_does_not_answer_is_cut_off(made_up_machine):
    """A call has a deadline: an engine that hangs is the caller's to end."""
    _engine(made_up_machine / "home" / ENGINE, "import time; time.sleep(30)\n")
    with pytest.raises(subprocess.TimeoutExpired):
        rustbridge.run("session", timeout=0.5)


# --- the line it said -------------------------------------------------------------


def test_the_last_line_with_something_in_it_is_the_reason():
    assert rustbridge.last_line("een\n\ntwee\n\n") == "twee"
    assert rustbridge.last_line("") == ""
    assert rustbridge.last_line("  alleen spaties  \n") == "alleen spaties"
