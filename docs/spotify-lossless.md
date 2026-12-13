# Lossless Spotify through gospot (no client, no extra info)

`streamrip/client/rip/gospot.go` wires the client-free download path in as an
external tool. It never starts the Spotify client: `gospot` logs in with a
plain device-code token, asks the public metadata API which representations a
track has, and walks them from best to worst.

## Contract

```
gospot get -track spotify:track:<id> -o <path>
```

* One line per attempted step goes to **stderr**.
* The last of those lines is the winner:

```
FLAC24  verified (flac-frames), downloading the whole object
winner: FLAC24 (FLAC, flac-frames, 22033856 bytes) -> /music/a.flac
```

Order: `FLAC24` -> `FLAC16` -> `OGG_320` (all AES-128-CTR) and finally the
unencrypted `HLS` AAC 256 rendition, which needs no key at all. Every encrypted
candidate is verified against its own plaintext (`head/<fid>`) before it may
win, so a wrong key can never be reported as a success.

## From Go

`RipWithGospot` runs the contract above and parses the log:

```go
r, err := RipWithGospot("spotify:track:2rbDhOo9Fh61Bbu23T2qCk", "/music/a.flac")
// r.Step   "HLS 256000 bps mp4a.40.2"
// r.Kind   "AAC"
// r.Bytes  "6880170"
// r.Log    every step line, for your own logging
```

`ParseGospotLog` is exported and pure, so callers can feed it a captured log in
tests without touching the network.

## Binary lookup

`$GOSPOT_BIN` when set, otherwise `gospot` from `$PATH`. No root, no sudo, no
packet capture.

## The direct backend: the real cipher

The lossless objects on the CDN are **not** AES-encrypted. They are XORed with a
block stream: 16 bytes per step out of a table-driven function over a **744-byte
state per audio file**, with a d-chain folded in whenever that state wraps. The
tables are part of the protocol and ship in `tables_gen.go`; the state is the
only per-file input.

Where the code lives, and why:

| file | what it is |
|---|---|
| `decrypt.go` | the readable half: the state's layout, the d-chain, the wrap, the XOR, and a `Decryptor` that hands out blocks |
| `block_gen.go` | the block function itself — still the mechanical lift of the client's routine, one call per block (generated, marked as such) |
| `tables_gen.go` | the read-only tables and the d-chain permutation, base64, so one binary needs nothing beside it |
| `keys.go` | where the per-file key states live, and how one is read |
| `chain.go` | the state's own d-sequence: the orbit of one state byte through one row of the permutation |
| `download.go` | `Rip(trackID, duration, outPath, token)`: the whole download as an importable call, with `ExitCode(err)` giving the CLI's exit code |
| `cmd/rip/main.go` | the CLI around it: three arguments, the token from `STREAMRIP_SPOTIFY_TOKEN`, progress on stderr |

The state is kept per file id, next to the user's data, and is read from
`$STREAMRIP_KEYS_DIR` or `~/.local/share/streamrip/keys/<file id>.json`:

```json
{"state": "<1488 hex characters>", "note": "which track, which capture, how verified"}
```

Without it the tool refuses with a named error (exit 4) instead of writing a
file that is not the track. Nothing in the public API yields that state: the
playplay answer's `eph` is not its source, so it is the one thing that has to be
captured rather than fetched.

### Why the state cannot be re-derived from a key, measured

The tempting model — `state = f(key material)` with the key material from the
playplay answer — does not survive measurement. Feeding the client's own
derivation routine (`state_from_key24`, an emulator over the desktop binary) with
the **three different 24-byte key blocks that were captured for one and the same
file** yields the **identical** 744-byte state, with an identical instruction
count (1,506,947) and an identical trace hash; while an unrelated 24-byte input
follows the *same* trace and yields a different state. Every single bit of a real block
matters (all 24 byte flips and all 192 bit flips change the state, 216/216), and
the per-file half of the state differs between files in 221 bytes while the table
half differs in 0. That is a redundant encoding with a canonicalising decoder:
each bit flip breaks the redundancy, while every valid encoding of the same
per-file payload lands on the same state. The key block is therefore not a unique
input, and the payload itself is produced by the KDF inside the client — not by
the playplay answer. Hence: a per-file capture, never a public derivation.
The state stays a per-file capture — which is exactly why `keys.go` exists and
why the tool refuses instead of guessing.

## Verifying a rip

Three checks, all of them on the artefact and none of them on the code path:

* the first bytes of the first chunk must be `fLaC`, or the tool deletes the file
  and exits 6 (`the first bytes are not fLaC: the key material is wrong`);
* `ffprobe`'s duration must match the track's, or the file is removed and the tool
  exits 7;
* `flac -t` on the result must be green — that also proves the decoded PCM MD5
  equals the MD5 in the file's own STREAMINFO.

## Status

The direct backend produces real FLAC24 today. Measured on two files against
states captured for exactly those files: 50,044,059 and 58,423,720 bytes, both
`flac -t` green, both durations within a tenth of a second, and byte-identical to
an independent implementation of the same cipher.

`gospot get` reads exactly the same directory (`$STREAMRIP_KEYS_DIR`, else
`~/.local/share/streamrip/keys/<file id>.json`), so the CLI and the library share
one key store: when the state is there, `get` produces FLAC24 without asking the
API for anything but the CDN url, and logs the state's note. Without one it still
falls through to `OGG_320`/HLS and says so step by step: it verifies every
encrypted candidate against `head/<fid>` and reports
`key does not open the object -> next step` rather than guessing. Its FLAC steps
become usable the moment a state is available for that file, which is the one
open end.

## The key service, as a client-free step

Next to the stored key state there is a second, older way to get the key for one
file: the Access Point protocol, the same one Spotify's own client and librespot
speak (Shannon after a Diffie-Hellman handshake on TCP 4070). `gospot apkey` and
the first step of `lib.Get` use it:

```
request   0x0c   file_id(20) track_gid(16) seq(4) 00 00
answer    0x0d   seq(4) key(16)
refusal   0x0e   seq(4) code(1) kind(1)
```

Three details matter. The login must be repeated with the 176-byte reusable
credential from `APWelcome` (field 40), because a session that logged in with an
OAuth token may not use the key service. The pong for a ping (`0x04`) is `0x49`,
not `0x05`; the wrong one makes the server drop the session halfway through its
welcome burst. And the request is paced: one at a time, with growing waits after
a rate-limit refusal.

Measured on 2026-12-13 with our own device-code login: the service answers this
account with `code 0, kind 1` for every file id, every track gid, every format,
every device id and both session kinds, and the answer does not change after
waiting. That matches the `error audio key 0 1` reports for librespot and
go-librespot since late 2025, where `kind 2` behaves like a rate limit that
passes and `kind 1` never does. So the order in `gospot get` is:

```
key state on disk -> key service -> playplay answer -> HLS AAC 256
```

The key service step is fully implemented and verified up to the service's
answer: it logs `key service: key service refused the audio key (code 0, kind 1)`
and the chain carries on. On an account that the service still serves, that step
replaces both the client and the stored state.

### What the other clients know

The ecosystem is in the same place, which is worth writing down because it says
the refusal is not our bug:

| project | state |
|---|---|
| `librespot` `dev`, December 2026 | `core/src/audio_key.rs` still only speaks `0x0c`; no licence fallback was added. Its session code says *"token authed sessions cannot use keymaster"*, which is why our key step logs in twice. |
| `devgianlu/go-librespot` | *"license-gated tracks are refused (AesKeyError, e.g. code 1) in ordinary playlist playback ... We cannot decrypt a refused track, so skip it."* |
| `ots-downloader/onthespot` | fails on every track with `Audio key error, code: 1`; the maintainer pinned *"spotify is limbo right now ... the audio key error appears to be related to the API endpoint used to retrieve the crypto keys."* |

Two habits from those projects are now in `gospot`: one Access Point session for
all key requests of a run (`KeySession`), and a key cache on disk
(`~/.config/gospot/keys/<file id>.key`, `GOSPOT_NO_KEYCACHE=1` to disable) —
Spotify's own product info advertises `key-caching-max-count 10000`. The chain in
`get` is therefore:

```
key state on disk -> key cache -> keymaster -> playplay -> HLS AAC 256
```
