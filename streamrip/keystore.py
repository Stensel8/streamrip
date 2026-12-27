"""The key store: the states that let a track come down with nothing playing.

The direct backend needs one thing per audio file that no server hands out: the
744-byte state the keystream is cut from. It is the same state on every play of
the same file — seventy plays of one file gave seventy different records and one
state — so it is worth keeping, and worth carrying to another machine.

The engine owns the folder (`<data>/streamrip/keys/<file id>.json`) and reads it
before it asks the client for anything, so a state on disk is a download with
nothing running behind it. This module is the app's door to that folder and
nothing more: it says what is there, writes a state in, and moves states between
machines as one small JSON file. Nothing here decrypts, and nothing here needs a
client.

An entry holds either the state or the 24-byte record the client built for the
file (`key24`), which the engine expands itself; a state wins when both are
present. A state is the better thing to share: it is the same value for
everybody, it does not depend on which play produced it, and it is what a bundle
carries.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

# The folder the engine reads, under the data directory streamrip keeps.
STORE = "keys"
# A bundle says what it is, so an unrelated JSON is refused instead of written
# into the store. The version travels with it for the day the shape changes.
BUNDLE = "streamrip-keys"
BUNDLE_VERSION = 1
# A state is 744 bytes and carries two marker bytes at 0x0e. A blob of another
# length, or one without the marker, is a paste error rather than a state.
STATE_LEN = 744
MARKER_AT = 0x0E
MARKER = b"\x2f\xe7"
# A file id is the twenty bytes of the audio object, as forty hex characters.
FID_LEN = 40
# The record the client builds is 24 bytes, or 28 with the four the machine also
# reads. The engine expands either; a longer or shorter blob is not a record.
RECORD_LENS = (24, 28)


def data_dir() -> Path:
    """`<data>/streamrip`: what the app fetches and keeps, engine included."""
    if base := os.environ.get("XDG_DATA_HOME"):
        return Path(base) / "streamrip"
    if os.name == "nt":
        local = os.environ.get("LOCALAPPDATA")
        return Path(local or Path.home() / "AppData" / "Local") / "streamrip"
    return Path.home() / ".local" / "share" / "streamrip"


def store_dir() -> Path:
    """Where the states live: one JSON per file id, as the engine writes them."""
    return data_dir() / STORE


@dataclass(frozen=True)
class Entry:
    """One file id's key material, as the store holds it."""

    fid: str
    state: bytes | None
    record: bytes | None
    source: str

    @property
    def usable(self) -> bool:
        """Whether the engine can take this file without a client playing it."""
        return self.state is not None or self.record is not None


@dataclass(frozen=True)
class Imported:
    """What an import did, so a caller can say it in one line."""

    added: int
    updated: int
    skipped: int


def valid_fid(fid: str) -> bool:
    """Whether `fid` is a file id: forty hex characters, nothing else."""
    return len(fid) == FID_LEN and all(c in "0123456789abcdef" for c in fid)


def valid_state(raw: bytes | None) -> bool:
    """Whether `raw` is a state: the right length and the client's marker."""
    return (
        raw is not None
        and len(raw) == STATE_LEN
        and raw[MARKER_AT : MARKER_AT + len(MARKER)] == MARKER
    )


def _hex(value: object) -> bytes | None:
    """Hex out of a store file, or None when it is not hex at all."""
    if not isinstance(value, str) or not value:
        return None
    try:
        return bytes.fromhex(value)
    except ValueError:
        return None


def valid_record(raw: bytes | None) -> bool:
    """Whether `raw` is a record: the twenty-four or twenty-eight bytes."""
    return raw is not None and len(raw) in RECORD_LENS


def _state_of(fields: dict) -> bytes | None:
    """The state in one entry, if it is a state at all.

    A sweep that guessed wrong used to leave a text blob of the right length
    behind; the marker is what tells a state from a memory dump, so an entry
    without it is not offered as one.
    """
    raw = _hex(fields.get("state"))
    return raw if valid_state(raw) else None


def _record_of(fields: dict) -> bytes | None:
    """The record in one entry, if it is a record at all."""
    raw = _hex(fields.get("key24"))
    return raw if valid_record(raw) else None


def read(fid: str) -> dict:
    """One entry as it is on disk: every field, not only the ones we know."""
    try:
        raw = (store_dir() / f"{fid}.json").read_text()
    except OSError:
        return {}
    try:
        fields = json.loads(raw)
    except ValueError:
        return {}
    return fields if isinstance(fields, dict) else {}


def entries() -> list[Entry]:
    """Everything in the store, in file id order."""
    folder = store_dir()
    if not folder.is_dir():
        return []
    found: list[Entry] = []
    for path in sorted(folder.glob("*.json")):
        fid = path.stem
        if not valid_fid(fid):
            continue
        fields = read(fid)
        found.append(
            Entry(
                fid=fid,
                state=_state_of(fields),
                record=_record_of(fields),
                source=str(fields.get("source") or ""),
            )
        )
    return found


def state(fid: str) -> bytes | None:
    """The state this file id is known by, if a usable one is on disk."""
    return _state_of(read(fid))


def usable(fid: str) -> bool:
    """Whether this file id can be taken without a client."""
    fields = read(fid)
    return bool(_state_of(fields) or _record_of(fields))


def remember(fid: str, state_hex: str, *, source: str) -> Path:
    """Keep a state for `fid`, leaving every other field of the entry alone.

    A state is written as it came: the caller has already checked it, or has it
    from the engine, which only reports a state it proved against a file's own
    first bytes.
    """
    if not valid_fid(fid):
        raise ValueError(f"{fid!r} is not a file id")
    raw = _hex(state_hex)
    if not valid_state(raw):
        raise ValueError(f"{fid}: {len(state_hex) // 2} bytes is not a state")
    path = store_dir() / f"{fid}.json"
    fields = read(fid)
    fields["state"] = raw.hex()
    fields["source"] = source
    _write(path, fields)
    return path


def forget(fid: str) -> bool:
    """Drop one entry, and say whether there was one."""
    path = store_dir() / f"{fid}.json"
    try:
        path.unlink()
    except OSError:
        return False
    return True


def _write(path: Path, fields: dict) -> None:
    """Write one entry whole: a reader never sees half a store file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_name(path.name + ".tmp")
    pending.write_text(json.dumps(fields, indent=2, sort_keys=True) + "\n")
    Path(pending).chmod(0o600)
    pending.replace(path)


def bundle_text() -> str:
    """The store as one shareable JSON: states, and nothing else about them."""
    states = {entry.fid: entry.state.hex() for entry in entries() if entry.state}
    return json.dumps(
        {BUNDLE: BUNDLE_VERSION, "states": states}, indent=2, sort_keys=True
    )


def import_bundle(text: str) -> Imported:
    """Add the states of a bundle to the store, one entry per file id.

    A bundle is a claim about states, not about entries: what it carries is
    written beside whatever the machine already knows for that file id, so an
    obf or a record from a capture here is not lost. Anything that is not a
    state of the right length is counted and skipped rather than refused whole,
    so one bad line does not cost the rest of the file.
    """
    try:
        data = json.loads(text)
    except ValueError as error:
        raise ValueError(f"not JSON: {error}") from error
    if not isinstance(data, dict) or BUNDLE not in data:
        raise ValueError(f"not a {BUNDLE} bundle")
    states = data.get("states")
    if not isinstance(states, dict):
        raise ValueError(f"a {BUNDLE} bundle carries a map of states")
    added = updated = skipped = 0
    for fid, raw_hex in states.items():
        raw = _hex(raw_hex)
        if not valid_fid(fid) or not valid_state(raw):
            skipped += 1
            continue
        if read(fid):
            updated += 1
        else:
            added += 1
        remember(fid, raw.hex(), source="imported")
    return Imported(added=added, updated=updated, skipped=skipped)
