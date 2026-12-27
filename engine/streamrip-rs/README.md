# streamrip-rs

The engine behind streamrip's direct Spotify backend. The app stays Python; this
crate does the one job the app hands it: take a track and leave a finished file.

```sh
cargo build --release
./target/release/streamrip-rs capture spotify:track:<id> 0 out.flac
```

`capture` prints the byte count on stderr as the file grows, and one plain line
when it refuses. Exit code 0 means the file is there and it is the track.

## Key material

Every audio file needs one value the servers do not hand out. The engine keeps
those in `~/.local/share/streamrip/keys/<file id>.json`, so a file that is in
there downloads with nothing else running. For a file that is not in there yet,
the engine reads it out of the running client once (see `src/client.rs` and
`src/net.rs`), and keeps it.

`streamrip keys list|export|import` is the app's door to that folder.

## Notes

The modules carry the short version of what each step does and why; the
measurements behind them stay out of this tree. `cargo fmt --check` and
`cargo clippy --all-targets -- -D warnings` are part of CI.

Licence: AGPL-3.0, like the app.
