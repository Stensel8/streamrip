[← Back to the README](../README.md)

# Spotify

Spotify supplies the metadata: title, artists, album, track number, ISRC, cover,
and which tracks belong to an album, artist or playlist. The audio comes from one
of three backends, in the `[spotify]` section of the config, and streamrip picks a
working one for every track:

- `backend = "soloist"` (the default) is Spotify's own lossless audio, at the
  account's quality, played and recorded through
  [Soloist](https://github.com/spotify/soloist). A track takes about as long as
  it lasts, so this is slower than the other sources. It runs on Linux only.
- `backend = "direct"` is the same lossless audio, taken from the service and
  finished in-house by one small tool the installer builds; there is nothing to
  set up beyond the login.
- `backend = "youtube"` finds the same recording on **YouTube Music** (by ISRC
  first, then by artist, title and length) and downloads it, the way
  [spotDL](https://github.com/spotDL/spotify-downloader) does. It is AAC at
  about 128 kbps (`audio_format = "m4a"`, kept as is) or MP3 at `audio_bitrate`.

A track a lossless backend cannot do, because it is not available to this
account or is a podcast episode, goes to YouTube Music either way. So choosing it costs nothing, and a list is never half-empty.

Like every source it needs [ffmpeg](https://ffmpeg.org). The `youtube` backend
reads YouTube with yt-dlp, which needs a JavaScript runtime: streamrip fetches
[QuickJS-ng](https://github.com/quickjs-ng/quickjs) (2.5 MB) the first time.

## Logging in

One login, in `state.toml` next to the config, does the downloads and the
[playlist tools](playlists.md) alike, and it renews itself. The `soloist`
backend takes it as it is; the `direct` one pairs the desktop role in the
same login, and even then Spotify can refuse the login or a
quality. It needs **an app of
your own** from Spotify's developer dashboard, and **the account that owns the
app needs Spotify Premium**: without Premium, Spotify refuses every request. If
you don't have it, someone who does can create the app and add your Spotify
account under *Settings > User Management*. It takes about a minute:

1. Go to the [Spotify Developer Dashboard](https://developer.spotify.com/dashboard),
   log in and choose **Create app**. The name and description can be anything.
2. Set the **Redirect URI** to exactly `http://127.0.0.1:9900/callback`. Spotify
   no longer accepts `localhost`.
3. Under *Which API/SDKs are you planning to use?*, tick only **Web API**.

   ![Only Web API is ticked.](images/spotify-web-api-ticked.avif)

4. Save, open the app's *Settings* and copy the **Client ID**. You don't need the
   client secret.

Then `streamrip login spotify` asks for the Client ID and opens your browser so
you can log in. streamrip picks up the response itself on `127.0.0.1:9900`. If
streamrip runs on another machine, you can paste the address your browser ends
up on instead. The [web interface](web.md) does the same on its Accounts page.

![What you see without Premium: "Your application is blocked from accessing the Web API since you do not have a Spotify Premium subscription."](images/spotify-premium-required.avif)

Without Premium, the dashboard shows this banner and every request fails with
HTTP 403.

## Spotify's own lossless audio

The `soloist` and `direct` backends both take Spotify's own lossless audio, at
the account's quality. They differ in how the audio is turned into a file.

### The `soloist` backend (the default)

It needs three things, each once or automatic:

**A Soloist API key.** One per person, free for a Premium account, made at
[developer.spotify.com/dashboard/soloist](https://developer.spotify.com/dashboard/soloist).
It is a secret, like a password. streamrip never prints it, logs it, or sends it
anywhere but Spotify. When it asks, paste it in, and it is saved in
`state.toml`, next to the config.

**A pairing, once.** In the Spotify app on a device on this network, press play,
tap *Connect to a device*, and pick the device named `device_name` (default
`streamrip`) to play a track. The session is stored on this machine and replayed
by every later run. The Accounts page of the [web interface](web.md) does this
too: paste the key, press *Pair*, and pick the device in the app.

**Linux, with PipeWire or PulseAudio** and their tools `pactl` and `parec`,
and `ffprobe` (it comes with most ffmpeg packages, not with the one bundled in
the wheel). On
macOS, Windows or in a container (which has no sound server), or if any of the
above is missing, streamrip does not fail: it falls back to YouTube Music for
that track, so you still get the file.

streamrip changes a few of Soloist's own settings before each track; if you
use that Soloist as a player too, they apply there as well.

streamrip keeps its own copy of the Soloist binary. The official builds expire
after 90 days, and when one does, streamrip downloads a fresh one and carries on.
There is nothing else to install.

### The `direct` backend

This one takes the same lossless audio from the service itself and finishes
the FLAC in-house. It works through one small program, and `streamrip verify`
says when it is not there. streamrip looks in three places, in order:

- `$STREAMRIP_TOOL`, when an install names it (a package or a container can
  put it outside anyone's home that way);
- `/usr/local/lib/streamrip/streamrip`, for a system-wide install;
- `~/.local/share/streamrip/streamrip`, where `install.sh` builds it.

`install.sh` builds it from `streamrip/client/rip` when `go` is on PATH. When
it is not, nothing is lost: the first direct track fetches this release's
build for your platform once (`streamrip-<os>-<arch>`, about 6.5 MB), checks it against the `SHA256SUMS`
published with that release, and keeps it at the third path. Nothing is fetched
when the program is already there, and no Go is needed either way — a wheel and
an sdist carry the Python only.

To build it yourself, for a machine that fetches nothing: `go build -o
<somewhere>/streamrip ./cmd/streamrip` in `streamrip/client/rip`, and point
`$STREAMRIP_TOOL` at it. The rest of that directory is the library it uses;
`./...` builds both.

The same job is also done by the Rust engine (`streamrip-rs`), which takes
`capture` in front of the same three arguments and brings its own login. It is
asked at `$STREAMRIP_RS` when an install names it, else
`/usr/local/lib/streamrip/streamrip-rs`, else
`~/.local/share/streamrip/streamrip-rs`. Naming the engine is asking for it,
even where the Go tool is there as well; otherwise the Go tool is the one, and
the engine stands in on a machine that has no Go build at all.

The tool takes and finishes each track in one pass, fast; streamrip hands it
the track and the login, and says its progress.

What it needs is the audio key: one 744-byte state per file, kept in
`~/.local/share/streamrip/keys`. A state there is a track that comes down with
nothing playing, and the folder is the only place the engine looks first. Two
server-side routes were measured and both stay closed: the HTTPS `keymaster`
answers `code 0, kind 1` for these accounts, and the Access Point's `Key`
request comes back as command `0xad`, which is not the response librespot's
protocol describes — a gap in our request, not in Spotify's willingness. So the
state cannot be asked for; it has to be picked up once, from a client that is
running (see below), and after that it is a file on disk like any other.

For a file that has no state yet, the engine takes it from the running client:
it starts the track, walks the client's memory with the file's own ciphertext as
the oracle, and — only if that finds nothing — catches the 24-byte key block the
client builds at playback start with a breakpoint. That is why a `direct` track
without a state and without a client ends at "no audio key for file …" (and,
with `backend = "youtube"`, comes from YouTube Music instead). The client may be
a flatpak or a native install; nothing in the engine depends on which, and on a
native one no `pkexec` is involved. Naming a `SOLOIST_API_KEY` and the `soloist`
backend is the working lossless path without any of this. The login is
streamrip's too — `streamrip login spotify` also pairs the desktop role the
lossless endpoints want, and the backend refreshes it itself.

```bash
streamrip url https://open.spotify.com/album/<album id>
streamrip url https://open.spotify.com/playlist/<id of a playlist of yours> spotify:track:<track id>
streamrip search spotify track 'daft punk get lucky'
```

Spotify's own audio comes at the account's quality. For a smaller file or
another format, turn on `[conversion]` in the config (MP3, AAC, ...), or set
`backend = "youtube"` for YouTube Music's AAC or MP3.

## What works

Spotify limits what apps like this can do:

- **Tracks, albums, artists and search** work for anything on Spotify. Search
  returns at most 50 results.
- **Playlists** only work if you **own them or collaborate on them**. Spotify
  blocks the tracks of playlists you only follow, including its own editorial
  ones. Copy those into a playlist of your own first.
- Podcasts and local files in a playlist are skipped.
- At most five people can use an app: the ones you add under *User Management*.
  That's Spotify's limit for apps in development mode.

The options are in the `[spotify]` section of `streamrip config open`:
`backend` (`soloist`, `direct`, or `youtube`); `device_name` for the
`soloist` backend; and
`audio_format` (`m4a` or `mp3`), `audio_bitrate` (only
used when audio has to be re-encoded) and `match_videos` (accept an official
video when YouTube Music has no matching song; turn it off to be strict) for the
`youtube` backend; and `redirect_uri` (for your own app).

## Credits

The Spotify support borrows from a few projects. Thank you:

- **[Spotify Soloist](https://github.com/spotify/soloist)** (MIT), Spotify's own
  official client, which streamrip drives for Spotify's own audio
  (`streamrip/client/soloist.py`).
- **[librespot](https://github.com/librespot-org/librespot)** (MIT), for the
  Access Point protocol: the packet layout of the audio-key request, the `0x49`
  pong and the credential re-login are taken from it (`docs/spotify-lossless.md`,
  `internal/spot/audiokey.go` in gospot, which is archived under
   `streamrip_drm_private/99_archive/gospot_2026-12-16`).
- **[spotDL](https://github.com/spotDL/spotify-downloader)** (MIT), for the idea
  of taking the metadata from Spotify and the audio from YouTube Music, and of
  looking a track up by ISRC first and then scoring candidates by name, artist,
  album and length (`streamrip/client/ytmusic.py`). The loopback redirect on
  `127.0.0.1` for the login comes from it too.
- **[MediaHarbor](https://github.com/MediaHarbor/mediaharbor)** (GPL-3.0), used
  as a reference for how an app talks to Spotify's Web API: client credentials
  and user tokens, following `next` links to the end of a list, and backing off
  when Spotify answers 429. No code is taken from it.
