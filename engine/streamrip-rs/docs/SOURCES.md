# One shape for every service

The app is Python and stays Python. Per service it has a client
(`streamrip/client/{qobuz,deezer,tidal,soundcloud,spotify}.py`), and every one of
them implements the same four methods from `streamrip/client/client.py`:

| method | what it means |
|---|---|
| `login()` | prove who we are; writes the saved session |
| `get_metadata(item_id, media_type)` | album/artist/playlist/track → the dict the tagger wants |
| `search(media_type, query, limit)` | the same dicts, from a query |
| `get_downloadable(item_id, quality)` | one track → where its audio comes from |

That is the contract. It is what makes a new service a module instead of a
rewrite, and it is what the CLI, the tagger and the downloader are allowed to
assume: they never ask *which* service, only for those four things.

## The engine is one backend behind that contract

The native part — key chain, keystream, block steps, decode — is this crate, one
binary with subcommands. `streamrip/rustbridge.py` is the only place that knows
where it lives; no other Python module builds a command line of its own.

Because the engine serves one service today (Spotify) and will serve more, it
follows the same shape as the Python clients. `src/source.rs` holds:

```rust
pub trait Source {
    fn name(&self) -> &'static str;
    fn label(&self) -> String;                              // "spotify <account>"
    fn qualities(&self) -> Vec<Quality>;                    // what it can serve, best first
    fn login(&self) -> Result<String>;                      // like login()
    fn file_id(&self, track: &str, quality: &Quality) -> Result<String>;  // like get_downloadable()
    fn fetch(&self, file_id: &str, quality: &Quality, dir: &Path) -> Result<(PathBuf, u64)>;
    fn key(&self, file_id: &str) -> Result<Key>;            // licence, service specific
    fn session(&self) -> Result<String>;                    // a live device session, or empty
}
```

Two rules keep that honest.

**Output is made of lines, never of prose.** Every subcommand prints
`label<padding>value`, one thing per line, and the exit code says whether it
worked. A caller parses labels, not sentences, so the same parser works for
every service and every verb. Progress and warnings go to stderr; only the
answer goes to stdout, so `$(...)` is always safe.

**The verbs are the same for every service.** `login`, `session`, `key`,
`source`, `fetch`, `capture`, `search`, `meta`, `ids`, `clienttoken`, `keystat`.
Where a service has no such concept (a service without licence keys), the verb
says so in one line on stderr and exits with a code — it never silently does
something else.

## Where the two sides meet

```
Python client (per service)                Rust engine (per service)
  login()                    ──────────►   source <name> login
  get_metadata()             ──────────►   (Python: the service's own Web API)
  search()                   ──────────►   (Python)
  get_downloadable()         ──────────►   source <name> file-id <track> <quality>
      └─ the audio itself    ──────────►   source <name> fetch <file-id> <quality> <dir>
```

Metadata stays Python: it is JSON, it changes weekly, and every service has its
own dialect. The audio path stays Rust: it is byte work, it is measured, and it
is the part that must not drift.

A new service on the engine side is therefore: one `impl Source` in
`src/source/<name>.rs`, one arm in `source::get(name)`, and one row in the table
below. Nothing in the Python clients changes, and nothing in the CLI parser
changes.

## Today

| service | Python client | engine backend | audio route |
|---|---|---|---|
| Spotify | `spotify.py` | `source::spotify` | licence key → state → keystream → FLAC, or HLS/AAC |
| Qobuz | `qobuz.py` | — | its own signed URLs (Python) |
| Deezer | `deezer.py` | — | its own signed URLs (Python) |
| Tidal | `tidal.py` | — | its own signed URLs (Python) |
| SoundCloud | `soundcloud.py` | — | its own signed URLs (Python) |
| YouTube Music | `ytmusic.py` | — | yt-dlp, as a subprocess |
| local file | `direct.py` | `streamrip-rs` for decode | cache blob → FLAC |

Only Spotify needs the engine for audio today. The others can follow without
touching this document, because the shape is already the same.
