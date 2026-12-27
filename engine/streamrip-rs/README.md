# streamrip-rs

The Rust workhorse behind streamrip. The **application stays Python** — the CLI, the config
and the user experience live there — and this crate is what the app calls for everything
where Rust earns its place.

## Where this crate sits

| layer | language | owns |
|---|---|---|
| application | **Python** | CLI (`streamrip …`), config, library layout, provider plumbing |
| workhorse | **Rust** (this crate) | decoding (`state`, `keystream`, `block`, `flac`, `cache`) **and** the Spotify protocol side: device-code login, token refresh + storage, `client-token`, dealer connection id + connect-state, key fetching and its pacing |
| nobody | ~~Go~~ | the old `gospot` tool is absorbed here; its docs carry a deprecation banner |

Python calls the binary through one door, `streamrip/rustbridge.py`: it finds the engine
(`$STREAMRIP_RS`, else `/usr/local/lib/streamrip/streamrip-rs`, else
`~/.local/share/streamrip/streamrip-rs`), runs a subcommand and keeps the last line the
engine said as the reason when it refuses. The direct backend's tool is that engine
(`capture`); the rest of the surface follows as it is ported. The contract is the subcommand
surface, not the language on top.

A headless Spotify lossless ripper, in Rust. The Go implementation in
`streamrip/client/rip` stays the reference until this crate reproduces its
vectors; it does for everything marked PORTED below.

## Status, per link of the chain

| step | module | status | evidence |
|---|---|---|---|
| FLAC stream end (chunk-tail trim) | `flac.rs` | **PORTED** | same 13 tests as Go; identical offsets on four real decrypted objects |
| state → d-chain | `chain.rs` | **PORTED** | same tests as Go (`every_row_is_one_cycle`, `the_chain_is_the_orbit_of_the_state`) |
| key24 → state (744): the program | `state.rs` | **DECODED** | same 92 bodies, 202834 ops and the same fingerprint (2323184965287619288) as Go |
| key24 → state (744): the interpreter | `vm.rs` | **PORTED** | 30/30 key24s give the same 744-byte state (sha256) as Go |
| block function (the cipher) | `block.rs` | **PORTED** | transcribed by `lift2rust.py`; byte-identical to Go on a 5 934 196-byte image over 200 000 steps (3 wraps) |
| state → keystream | `keystream.rs` | **PORTED** | 4/4 states give the same 65536-byte keystream as Go |
| cache search / unwrap | `cache.rs` | spec only | refuses; Go `cache.go` walks `Data/` and `Storage/` |

## Verified equivalence (this is the point of the port)

`flac-end` on the four real decrypted objects, Go vs Rust:

The whole chain, Go vs Rust, `key24 -> state -> 4096 B keystream`, over all 30
captured key24s: **30 identical, 0 different, 0 errors**.

Keystream, Go vs Rust, over all four known states (65536 bytes each):

| state's file id | sha256 of the stream (Go == Rust) |
|---|---|
| 4785d060b3e0 | 4dbe61d0159bf574 |
| a5c351006ffc | 90609f5db96e87b7 |
| a8d87eb2bbb2 | 122f9ca964beba4a |
| dec900974f66 | 6cb7b65d05bc53bf |

Block function, Go vs Rust on the same start image:

| steps | wraps | result |
|---|---|---|
| 1 000 | 0 | identical |
| 20 000 | 0 | identical |
| 200 000 | 3 | identical |

`flac-end` on the four real decrypted objects:

| object | end | trimmed tail |
|---|---|---|
| A2 | 56221696 | 30304 |
| A3 | 50044059 | 28796 |
| Jaded | 58423720 | 30840 |
| Numb | 24920782 | 22664 |

Byte for byte the same numbers from both implementations. The trim is not a
CRC guess: the last frame's subframes and Rice-coded residuals are parsed, which
is what fixes its length to the bit (on A3 a first CRC-16 hit appeared inside the
body and was wrong).

## The client's own cache

A track the desktop client has downloaded is already on disk, and getting it out
is the shortest path to a lossless file: no CDN request, no rate limit. The
blob is the service's object with one more layer on top — AES-128-CTR under a
key the whole cache shares, with a counter that starts at the audio file id with
two middle bytes changed and walks down the file one block at a time.

The two changed bytes are nowhere on disk. There are 65536 possibilities, and
the fact that every unwrapped object starts with `fLaC` picks the right one out
of a cache full of blobs in well under a second, because the file's own key
state supplies the keystream that magic has to survive. So a hit is proven, not
guessed.

AES is written here rather than pulled in: the crate has no dependencies, and
CTR needs only the encryption direction. It is checked against the FIPS-197
block vector and the SP 800-38A CTR vector.

Measured, 2026-12-16, against the Go reference on this machine's cache:

| case | result |
|---|---|
| unwrap, one real 58 MB blob | 58454560 B, sha256 `fd4ac59c…` in both |
| find, four known file ids | same HIT/MISS and the same counters in both |
| find, a constructed cache with one object | both recover counter `47851234…` |
| blob -> FLAC, 58 MB | first 58423720 B byte-identical to the validated Jaded rip |
| blob -> FLAC, 12.6 MB | 12613216 B, sha256 `0fd3fa1d…` in both |

Both finished FLACs decode with no error and report sensible durations
(262.6 s and 256.0 s); the tail past the stream end is the object's padding, and
`flac-end` finds where it stops.

What the cache does *not* give is the key: the 744-byte state per track is the
one thing the client keeps in memory only. Measured: 1.5 GB of the client's
profile scanned for the four known states, the thirty known key24s and the
install constant — not one of them is on disk.

## No debugger: the key out of the running client

Everything above needs one thing: a 744-byte key state per track. That state used
to come out of gdb with watchpoints and a hand-written script. It does not have
to. Every state measured so far — the four captured file ids and the 123
collapsed classes, 127 in all — is identical across a 514-byte stretch at
`0xe0`, so a scan of the client's memory finds candidates, and `0xe0` back from
a hit is the state.

Measured on the live client:

| | |
|---|---|
| writable regions | 350 |
| memory read | 288 MB |
| marker hits turned into states | 2 |
| time | 352 ms |
| cross-check | one hit sat at `0x7fb67c64dbf8`, exactly the address a watchpoint run had called the canonical copy |

`keyscan` prints them; `keyscan <pid> <fid>` also tries each one against the
cache. What the scan cannot supply is the file id: it is on disk nowhere (1.5 GB
of the profile searched) and it does not sit within 16 KB of the state, so it is
the one input `unlock` takes. The counter base is not in memory either (measured:
the file id is, thirty-seven times over, at eight-byte alignment; the base with
its two changed bytes never appears), which is why the pairing goes through the
four `fLaC` bytes per blob instead: one AES decides for all 234 blobs at once, and
only a four-byte match pays for a full decrypt.

`unlock auto fids.txt out/` therefore does the whole thing with no debugger and no
manual step: 2 states × 4 file ids × 234 blobs = 524 288 combinations in 323 ms.
On this cache it found nothing, and that is the honest result: the two states the
client held belonged to tracks that are not among those four file ids.

## Usage

```sh
cargo test
cargo build
./target/debug/streamrip-rs flac-end /path/to/object.flac
./target/debug/streamrip-rs keystream <state-hex> 65536 out.bin
./target/debug/streamrip-rs block-step image.bin 1000 out.bin
./target/debug/streamrip-rs expand <key24-hex> state.bin
./target/debug/streamrip-rs chain  <key24-hex> 4096 ks.bin
./target/debug/streamrip-rs cache-unwrap <blob> <ctr-hex> out.bin
./target/debug/streamrip-rs cache-find   <fid-hex> <state-hex> out.bin
./target/debug/streamrip-rs cache-flac   <fid-hex> <state-hex> track.flac
./target/debug/streamrip-rs keyscan auto
./target/debug/streamrip-rs unlock auto fids.txt out/
```

### gospot coverage: which Go commands live here now

The Go tool (`gospot`) is being replaced by this crate plus a Python front end.
Per command:

| gospot | here | note |
|---|---|---|
| `login`, `refresh`, state file | **`login` / `refresh` / `token`** | device-code grant, own `token.json` (0600), old `state.json` still read |
| `url` (storage-resolve) | **`net::resolve_as`** | the format is part of the path now (22 = FLAC24, 16 = FLAC16) |
| `key` (playplay half) | **`net::key_for`** | cached per fid; no burst (§59) |
| `id`, `ids` (extended-metadata) | **`meta::audio_files`, `ids`, `audio-id`** | one real answer is the fixture in `assets/extended_metadata.bin` |
| `state` (state -> keystream/FLAC) | **`expand`, `chain`, `fetch_as`** | the whole downstream chain |
| `auto` / `get` | **`track`** | FLAC24 -> FLAC16 -> OGG_320 -> HLS, in that order |
| HLS master / variants | **`hls::variants`** | playlist + variants only; the fMP4 download refuses with a TODO |
| `key` (second half: obf -> key24) | — | that is the open extract lane (`NOTES §27`, `§60`), not ported |
| `apkey`, `approbe`, login5 | **dropped** | the Access Point route needs a username + stored credential and gives nothing our token does not |
| `shannon`, `hls` download, `download`, `flac`, `verify` | **dropped** | the crate has its own FLAC trim/verify; the HLS payload is transformed anyway |
| `oracle`, `check` | **dropped** | research/verification instruments; `flac -t` covers the check |

What is still missing before the Go directory can go: the OGG header trim (so
`OGG_320` can be written, not just listed) and the `obf -> key24` extract lane.
Everything a track download needs *today* is here: `track` writes FLAC whenever a
key state for one of its file ids is on disk, and says so plainly when there is
none.

### The login side and the network session (Rust)

Both live here now, so nothing outside this crate has to hold a token or a
dealer connection (`NOTES §54` and `§57`):

```sh
./target/release/streamrip-rs login              # pair screen: prints the URL + code, polls
./target/release/streamrip-rs login dry          # only ask for a code (approve elsewhere)
./target/release/streamrip-rs refresh            # rotate the pair, written back at once
./target/release/streamrip-rs token              # length + last four characters only
./target/release/streamrip-rs session [new]      # dealer connection id + connect-state PUT
./target/release/streamrip-rs ids <track>        # extended-metadata: file ids, format, bitrate
./target/release/streamrip-rs audio-id <track>   # the 16-byte HLS source id
./target/release/streamrip-rs track <track> dir  # FLAC24 -> FLAC16 -> OGG_320 -> HLS, like gospot
./target/release/streamrip-rs capture <track> <seconden> <uit.flac>  # one track, one file: the app's contract
./target/release/streamrip-rs addr auto 0x22ceaf0                     # module offset -> address, with the Ghidra one
```

`addr` prints three numbers per offset: the live address (`module+off`, base from `/proc/<pid>/maps`),
the first eight bytes (a prologue shows at once) and **the address in the Ghidra project**. That last
one is `module+off + 0x100000`, because `14_ghidra` loads this ELF on imagebase `0x100000`; pasting a
live offset into Ghidra without it describes code a megabyte early (`NOTES §66`).

- `token.json` (`~/.local/share/streamrip/token.json`, mode 0600) is the store;
  `net::token()` reads `$STREAMRIP_TOKEN`, then that file, then the old
  `~/.config/gospot/state.json` as a fallback.
- A refresh invalidates the old refresh token, so the new pair is written to both
  files while the Go tool is still around.
- `session` mints a dealer connection id (a WebSocket via `curl`, which writes the
  frame *payload* to stdout) and PUTs the recorded 623-byte connect-state body,
  gzip-compressed by our own writer. `key_for` mints one on a 429 and retries the
  key request exactly once. Measured: `PUT -> 200`, and the key request right
  after it returns 200 with the same headers that used to get a 429.

## How the Python app calls this (measured, 2026-12-16)

`streamrip/rustbridge.py` is the door: `path()` asks `$STREAMRIP_RS` (also
`$STREAMRIP_RS_BIN`), then `/usr/local/lib/streamrip/streamrip-rs`, then
`~/.local/share/streamrip/streamrip-rs`; `run(*args)` runs one subcommand and raises
`RustError` holding the last line the engine said. No engine is not an error — `path()`
says `None` and the caller decides.

The direct backend's tool is chosen in `streamrip/client/direct.py`:

```text
STREAMRIP_RS names the engine  -> [streamrip-rs capture]
else the Go tool is there      -> [<go tool>]            (still the reference chain)
else the engine is there       -> [streamrip-rs capture]
neither                        -> the Go tool is fetched once, or the track is refused
```

`capture` is the app's contract, not a new one: `capture <track> <seconden> <uit.flac>`,
`stdout` unread, `stderr` a bare number for the *cumulative* bytes on the way (a watcher polls
the cipher file that is being written, 200 ms) and exactly one line when it refuses. The
engine brings its own login, so the app hands it no `STREAMRIP_SPOTIFY_TOKEN` (the Go tool
gets one).

Measured through the Python backend itself (`DirectBackend.capture`, engine named by
`STREAMRIP_RS`), on `spotify:track:6IdyYbGg1jxiWhfwm2Ykjn`: 20 progress deltas, then
**58423720 B** at `/tmp/py_capture.flac`; `file` says *FLAC audio bitstream data, 24 bit,
stereo, 44.1 kHz*, `streamrip-rs flac-end` says 58423720, and `flac -t` says *ok*. The same
track through `streamrip-rs capture` alone gave the identical size. 31 tests are green with
a stand-in engine: 14 in `tests/test_direct.py`, 7 in `tests/test_riptool.py`, 10 in
`tests/test_rustbridge.py`.

## The state program is data too

`assets/program.bin` (2443479 B, sha256 `562dec2db77cf45c…`) is the shipped
derivation program, and `assets/progtables.bin` (1294376 B, sha256
`8bfa70e7eb8687df…`) its two read tables (the first at `0x49a000`).
`assets/meta.txt` carries the layout and the 124 records.

The Rust decoder reads them and proves it read the same thing as the Go
reference: 92 bodies, 202834 operations, and FNV-1a fingerprint
`2323184965287619288` over every decoded operation.

## The tables are data, not code

`assets/tables.bin` (114688 B, sha256 `e6ae39f0…`) and `assets/dchain.bin`
(32768 B, sha256 `715d61da…`) are the client's own tables, taken from the same
measured source as the Go reference. They are inputs to the cipher, not
something to reimplement.

## Why nothing here guesses

The state expansion and the block function are lifted from the client's own VM.
A plausible-looking Rust reimplementation would be worse than an error: the
output decrypts to noise, and nothing downstream says which link lied. Every
module carries its measured specification in its doc comment, and every claim in
this README has a number or a digest next to it.

One link is still open, and it is the only one: the derivation of the key's
16-byte tail (the "dress" lane) is not closed, so a track's key still has to
come from somewhere. Everything downstream of the key — expand, chain,
keystream, cache, FLAC — is ported and proven.

## The branch that needs nothing from the service

`unlock` needs a running client for the states and a file id for the counter. Once a track
has been ripped, both halves are on disk in `~/.local/share/streamrip/keys/<fid>.json`, and
from then on the whole thing is offline:

```
./target/release/streamrip-rs unlock-cache out/
```

That reads every stored `(file id, state)`, sweeps the 65 536 counter variants against the
234 blobs in the client's cache, and writes each FLAC trimmed to its stream end. Measured
here: `4 sleutels op schijf, 2 blobs geopend, in 5 482 ms`, 12 568 188 B and 58 423 720 B.

Note for anyone reading the older notes: `verify` used to require `fLaC` on the *ciphertext*
as well as on the plaintext, so every `unlock` run reported zero hits no matter what. The
offline branch is what exposed it. Any "0 treffers" from `unlock` before this fix is void.

## The state machine, seen from the inside (NOTES §74/§75)

`assets/program.bin` is the same machine the client runs at `module+0x22ceaf0`. Proof: the
program's 124 `records` (`lane`/`subop`) are, in order, identical to the 124-token chain measured
live in the client (`lane` = op, `subop` = tag). There is no second program and no bytecode text:
each handler returns the *next* token, and it stops on `0x0001000f`.

Tooling that comes with that:

| command | what it prints |
|---|---|
| `streamrip-rs layout` | the flat image: `arena=0x0 buf=0x20000 keyb=0x30000 status=0x40000 tls=0x50000 stack_top=0x100000 tab=0x180000 fsize=0x5d5000` |
| `streamrip-rs records` | 124 lines `lane/subop/body` — the executed chain |
| `streamrip-rs tables` | the image's table chunks (`0x49a000` len 1290240 starting `profile_disabled`, `0x180000` len 4096) |
| `streamrip-rs image <off> [len]` | bytes of the image after `reset`, to build needles for `tools/memscan.py` |
| `streamrip-rs expand28 <hex>` | runs the machine on a caller input of 1..28 bytes, so the record's `kind` dword stays visible (unlike `expand`, which zeroes `keyb+24..+32`) |
| `STREAMRIP_VMTRACE=1` | prints which body runs per record — the way to see where an input goes off the rails |

Known gap: on the 28-byte record path the machine dies in record 20 (`lane=7 subop=16`) with an
out-of-image address, while the client completes that step. The live step-20 registers and the
heap object it uses are captured in `11_agents/keyhunter/round2/vmrun/trace/step20_*.log`; the
difference is in the *initial image* (our `arena` is zero), not in the program.
