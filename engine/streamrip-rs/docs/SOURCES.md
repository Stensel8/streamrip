# Where the app meets the engine

The app is Python. Per service it has a client under `streamrip/client/`, and every
one of them implements the same four methods of `streamrip/client/client.py`:
`login()`, `get_metadata()`, `search()` and `get_downloadable()`. The CLI, the
tagger and the downloader never ask *which* service, only for those four things.

The engine is one Rust binary with two commands, and `streamrip/rustbridge.py` is
the only module that knows where it lives:

| command | what it does |
|---|---|
| `capture <track> <seconds> <out.flac>` | one direct track, finished: key material, object, FLAC |
| `modern <key-hex> [first] [count]` | the current build's cipher alone, on a key you already have |

Both speak lines, not prose: `label<padding>value`, one thing per line, progress
on stderr, and the exit code says whether it worked — so a caller parses labels
and `$(...)` is always safe. Metadata stays Python (JSON, weekly changes); byte
work stays Rust.

| service | Python client | engine |
|---|---|---|
| Spotify | `spotify.py` | `capture` |
| Qobuz, Deezer, Tidal, SoundCloud | their own client | — |
| YouTube Music | `ytmusic.py` | — (yt-dlp) |
