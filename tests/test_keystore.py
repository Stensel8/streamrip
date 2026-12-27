"""The key store: what it accepts, what it keeps, and what it hands over.

The store is the app's door to the folder the engine reads, so these tests are
about the two things a door can get wrong: letting in something that is not a
state, and losing the rest of an entry on the way out.
"""

import json

import pytest

from streamrip import keystore


@pytest.fixture(autouse=True)
def a_store(tmp_path, monkeypatch):
    """An empty store of our own, so nothing here reads the real one."""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    return tmp_path / "streamrip" / "keys"


def a_state(fill: int = 0xA0) -> bytes:
    """A state-shaped blob: the right length, the client's marker at 0x0e."""
    raw = bytearray([fill] * keystore.STATE_LEN)
    raw[keystore.MARKER_AT : keystore.MARKER_AT + 2] = keystore.MARKER
    return bytes(raw)


FID = "0123456789abcdef0123456789abcdef01234567"
OTHER = "fedcba9876543210fedcba9876543210fedcba98"


def test_the_store_lives_under_the_data_directory(a_store):
    assert keystore.store_dir() == a_store
    assert keystore.entries() == []


def test_a_state_comes_back_byte_for_byte():
    kept = a_state()
    keystore.remember(FID, kept.hex(), source="test")
    assert keystore.state(FID) == kept
    assert keystore.usable(FID)


def test_a_state_of_the_wrong_length_is_refused():
    with pytest.raises(ValueError, match="is not a state"):
        keystore.remember(FID, a_state()[:-1].hex(), source="test")


def test_a_blob_without_the_marker_is_refused():
    without = bytearray(a_state())
    without[keystore.MARKER_AT : keystore.MARKER_AT + 2] = b"\x00\x00"
    with pytest.raises(ValueError, match="is not a state"):
        keystore.remember(FID, bytes(without).hex(), source="test")


def test_what_is_not_a_file_id_is_refused():
    with pytest.raises(ValueError, match="not a file id"):
        keystore.remember("nope", a_state().hex(), source="test")


def test_a_record_alone_is_enough_to_be_usable():
    """The engine expands a record itself, so an entry without a state counts."""
    path = keystore.store_dir() / f"{FID}.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"key24": "ab" * 24, "source": "capture"}))
    assert keystore.usable(FID)
    assert keystore.state(FID) is None
    assert keystore.entries()[0].record == bytes.fromhex("ab" * 24)


def test_a_state_leaves_the_rest_of_the_entry_alone():
    path = keystore.store_dir() / f"{FID}.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"obf": "cd" * 16, "tail": "ef" * 4}))
    keystore.remember(FID, a_state().hex(), source="imported")
    fields = json.loads(path.read_text())
    assert fields["obf"] == "cd" * 16
    assert fields["tail"] == "ef" * 4
    assert fields["state"] == a_state().hex()
    assert fields["source"] == "imported"


def test_a_bundle_carries_states_and_nothing_else():
    keystore.remember(FID, a_state().hex(), source="here")
    bundle = json.loads(keystore.bundle_text())
    assert bundle[keystore.BUNDLE] == keystore.BUNDLE_VERSION
    assert bundle["states"] == {FID: a_state().hex()}


def test_an_import_adds_then_updates(tmp_path):
    bundle = keystore.bundle_text()
    assert keystore.import_bundle(bundle).added == 0  # the store it came from

    fresh = tmp_path / "bundle.json"
    other = a_state(fill=0x11)
    fresh.write_text(json.dumps({keystore.BUNDLE: 1, "states": {OTHER: other.hex()}}))
    added = keystore.import_bundle(fresh.read_text())
    assert (added.added, added.updated, added.skipped) == (1, 0, 0)
    assert keystore.state(OTHER) == other

    again = keystore.import_bundle(fresh.read_text())
    assert (again.added, again.updated) == (0, 1)


def test_one_bad_state_does_not_cost_the_rest_of_the_bundle():
    text = json.dumps(
        {
            keystore.BUNDLE: 1,
            "states": {
                OTHER: a_state().hex(),
                FID: "not-hex",
                "also-not-a-fid": a_state().hex(),
            },
        }
    )
    result = keystore.import_bundle(text)
    assert (result.added, result.skipped) == (1, 2)
    assert keystore.state(OTHER) == a_state()


def test_a_json_that_is_not_a_bundle_is_refused():
    with pytest.raises(ValueError, match="not a streamrip-keys bundle"):
        keystore.import_bundle(json.dumps({"states": {}}))
    with pytest.raises(ValueError, match="not JSON"):
        keystore.import_bundle("{")


def test_forgetting_an_entry_says_whether_there_was_one():
    keystore.remember(FID, a_state().hex(), source="test")
    assert keystore.forget(FID)
    assert not keystore.forget(FID)


def test_a_file_that_is_not_a_file_id_is_left_out_of_the_listing():
    folder = keystore.store_dir()
    folder.mkdir(parents=True)
    (folder / "notes.json").write_text("{}")
    keystore.remember(FID, a_state().hex(), source="test")
    assert [entry.fid for entry in keystore.entries()] == [FID]


def test_a_state_without_the_marker_is_not_offered():
    """A wrong sweep used to leave a text blob of the right length: not a state."""
    path = keystore.store_dir() / f"{FID}.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"state": "6c69" * (keystore.STATE_LEN // 2)}))
    assert keystore.state(FID) is None
    assert not keystore.usable(FID)
    assert keystore.entries()[0].usable is False
    assert json.loads(keystore.bundle_text())["states"] == {}


def test_a_record_of_the_wrong_length_is_not_offered():
    path = keystore.store_dir() / f"{FID}.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"key24": "ab" * 17}))
    assert not keystore.usable(FID)
    path.write_text(json.dumps({"key24": "ab" * 28}))
    assert keystore.usable(FID)
