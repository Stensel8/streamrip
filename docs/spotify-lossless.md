# Spotify lossless, without the client playing

The `direct` backend gets Spotify's own lossless audio. It needs one thing the
servers do not hand out: a per-file key state that the app keeps in
`~/.local/share/streamrip/keys`. With that on disk, a track downloads with
nothing else running.

```sh
streamrip keys list                 # what is here, and what needs no client
streamrip keys export keys.json     # states only, one small JSON
streamrip keys import keys.json     # add them to this machine
```

## Where a state comes from

A file that has no state yet is picked up once, from the Spotify client running
on this machine: streamrip starts the track, reads the value the client derives
while it opens the file, and keeps it. After that the track downloads without
the client, on this machine or on any other — the value is the same everywhere,
which is why `keys export` is worth keeping.

The servers are not the way in; the code says next to each attempt what was
tried and why it stays closed. Nothing is guessed: without a state and without a
running client, a `direct` track refuses and says so, and with
`backend = "youtube"` it comes from YouTube Music instead.

## Verifying a rip

Three checks, all of them on the file and none of them on the code path:

* the first bytes must be `fLaC`, or the file is deleted and the track is refused;
* the FLAC stream has to end where the client's chunk tail says, or the file is
  trimmed again;
* `flac -t` on the result says whether the whole thing decodes.

## Pairing and the client role

`streamrip login spotify` pairs the desktop role the lossless endpoints want,
and the backend refreshes that login itself. Naming a `SOLOIST_API_KEY` and the
`soloist` backend is the other lossless path: it plays through Spotify's own
client and records what it renders, so it needs no key state at all.

## Where the details live

In the code, as short comments next to the step they describe — what a request
looks like, how an answer is shaped, why a value is needed. This page stays at
the level of what a user has to know.
