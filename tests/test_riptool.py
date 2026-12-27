"""Where the direct backend's tool is found, and how it gets there.

Three places, and a fetch when none of them has it: what these tests hold is
that an install can say where the tool is, that a fetch is checked against the
release's own sha256, and that a computer with no build for it stays untouched.
"""

import hashlib
import platform
import stat
import sys

import pytest
import responses

from streamrip.client import riptool

BINARY = b"\x7fELF not really, but its sha256 is the point"
SHA256 = hashlib.sha256(BINARY).hexdigest()
REF = "https://example.invalid/download/v1.2.3"
ASSET = "streamrip-test"


@pytest.fixture
def release(monkeypatch, tmp_path):
    """A machine that has the tool nowhere, a release that has it, and
    streamrip's own place under tmp_path."""
    for name in (riptool.OVERRIDE, *riptool.ALSO_READ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(riptool, "_home", lambda: tmp_path / "home")
    monkeypatch.setattr(riptool, "RELEASES", (REF,))
    monkeypatch.setattr(riptool, "SYSTEM", tmp_path / "system" / "streamrip")
    monkeypatch.setattr(riptool, "ASSETS", {(sys.platform, platform.machine()): ASSET})
    return tmp_path / "home" / "streamrip-rs"


# --- where it may be ----------------------------------------------------------


def test_the_tool_is_asked_where_a_package_would_put_it(monkeypatch, tmp_path):
    for name in (riptool.OVERRIDE, *riptool.ALSO_READ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(riptool, "SYSTEM", tmp_path / "system" / "streamrip")
    monkeypatch.setattr(riptool, "_home", lambda: tmp_path / "home")

    # The last one is where it lived under its old name, so an install from
    # before the rename keeps working without fetching anything.
    assert riptool.locations() == [
        tmp_path / "system" / "streamrip",
        tmp_path / "home" / "streamrip-rs",
        tmp_path / "home" / "streamrip",
        tmp_path / "home" / "rip" / "rip",
    ]


def test_the_override_is_the_only_place_asked(monkeypatch, tmp_path):
    """An install that names the tool means it: no path is guessed after."""
    monkeypatch.setenv(riptool.OVERRIDE, str(tmp_path / "mine"))

    assert riptool.locations() == [tmp_path / "mine"]
    assert riptool.path() is None


def test_the_tool_is_found_where_it_already_is(monkeypatch, tmp_path):
    """`install.sh` builds it into streamrip's own place, and nothing else is
    asked: the system path is not even looked at."""
    tool = tmp_path / "streamrip"
    tool.write_text("")
    monkeypatch.setattr(riptool, "SYSTEM", tmp_path / "system" / "streamrip")
    monkeypatch.setattr(riptool, "_home", lambda: tmp_path)

    assert riptool.path() == tool


# --- the fetch ----------------------------------------------------------------


@responses.activate
def test_the_tool_is_fetched_once_and_checked_against_the_release(release):
    responses.add(
        responses.GET, f"{REF}/SHA256SUMS", body=f"{SHA256}  {ASSET}\n", status=200
    )
    responses.add(responses.GET, f"{REF}/{ASSET}", body=BINARY, status=200)

    assert riptool.ensure() == release
    assert release.read_bytes() == BINARY
    assert release.stat().st_mode & stat.S_IXUSR, "a program that cannot be run"
    assert len(responses.calls) == 2

    # The second time it is simply there: nothing is asked of the network.
    assert riptool.ensure() == release
    assert len(responses.calls) == 2


@responses.activate
def test_a_file_that_is_not_its_sha256_is_not_installed(release):
    responses.add(
        responses.GET, f"{REF}/SHA256SUMS", body=f"{'0' * 64}  {ASSET}\n", status=200
    )
    responses.add(responses.GET, f"{REF}/{ASSET}", body=BINARY, status=200)

    assert riptool.ensure() is None
    assert not release.exists()
    assert not list(release.parent.glob("__streamrip_*")), (
        "half a download was left behind"
    )


@responses.activate
def test_a_release_that_does_not_name_the_file_installs_nothing(release):
    responses.add(responses.GET, f"{REF}/SHA256SUMS", body="", status=200)

    assert riptool.ensure() is None
    assert not release.exists()


def test_a_computer_without_a_build_is_left_alone(release, monkeypatch):
    monkeypatch.setattr(riptool, "ASSETS", {})

    assert riptool.ensure() is None
    assert not release.exists()
