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
- `backend = "direct"` is the same lossless audio, taken from the service and finished in-house:
  it needs your key material (its `direct_keys`); the keystream is built in.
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
the FLAC in-house. One thing of your own makes it work:

- `direct_keys`: a directory of files named by the audio file's id, each
  holding the saved state for that file (`{"state": "<744 bytes hex>"}`).

The keystream is streamrip's own, in three speeds: a helper the installer
builds when it finds Go (`~/.local/share/streamrip/keystream/keystream`,
about a second per track), or without it the built-in one (pure Python, a
minute or so per track) — or a command of your own that stands in
(`direct_cmd`), run once per track as

    <direct_cmd>  <state hex>  <dseq hex>  <block count>

writing the keystream to standard output (its own logs, if any, to standard
error). What it runs on the side is its own business.

The rest is streamrip's: it asks the service which lossless file a track has,
gets the file's address, reads it in one pass and turns it into the track
with the keystream. The login is streamrip's too — `streamrip login spotify` also pairs
the desktop role the lossless endpoints want, and the backend refreshes it
itself. While `direct_keys` is empty the backend is off and the audio is
YouTube Music's.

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
`soloist` backend and `direct_cmd` for the `direct` one; and
`audio_format` (`m4a` or `mp3`), `audio_bitrate` (only
used when audio has to be re-encoded) and `match_videos` (accept an official
video when YouTube Music has no matching song; turn it off to be strict) for the
`youtube` backend; and `redirect_uri` (for your own app).

## Credits

The Spotify support borrows from a few projects. Thank you:

- **[Spotify Soloist](https://github.com/spotify/soloist)** (MIT), Spotify's own
  official client, which streamrip drives for Spotify's own audio
  (`streamrip/client/soloist.py`).
- **[spotDL](https://github.com/spotDL/spotify-downloader)** (MIT), for the idea
  of taking the metadata from Spotify and the audio from YouTube Music, and of
  looking a track up by ISRC first and then scoring candidates by name, artist,
  album and length (`streamrip/client/ytmusic.py`). The loopback redirect on
  `127.0.0.1` for the login comes from it too.
- **[MediaHarbor](https://github.com/MediaHarbor/mediaharbor)** (GPL-3.0), used
  as a reference for how an app talks to Spotify's Web API: client credentials
  and user tokens, following `next` links to the end of a list, and backing off
  when Spotify answers 429. No code is taken from it.
