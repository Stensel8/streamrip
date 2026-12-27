"""One version for the app and the engine it ships."""

import tomllib
from pathlib import Path

import streamrip

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "engine" / "streamrip-rs"


def test_the_engine_carries_the_apps_version():
    cargo = tomllib.loads((ENGINE / "Cargo.toml").read_text(encoding="utf-8"))

    assert cargo["package"]["version"] == streamrip.__version__


def test_the_engine_lock_agrees_with_its_manifest():
    lock = tomllib.loads((ENGINE / "Cargo.lock").read_text(encoding="utf-8"))
    ours = [p["version"] for p in lock["package"] if p["name"] == "streamrip-rs"]

    assert ours == [streamrip.__version__]
