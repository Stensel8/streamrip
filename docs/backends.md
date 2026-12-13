# The backends, side by side

Five services, five different APIs, one surface streamrip talks to. This is that
surface, and the vocabulary the private helpers use, so that `qobuz.py`,
`tidal.py`, `deezer.py`, `spotify.py` and `soundcloud.py` read the same way even
though the maths and the wire formats behind them do not.

`tests/test_backend_contract.py` enforces the table: a backend that renames a
method or makes an extra argument mandatory fails the suite.

## What every backend answers

| method | what it is for |
|---|---|
| `login()` | log in with what the config holds; raise `AuthenticationError` when it cannot |
| `account_plan()` | `(plan name, quality cap or None)`, as the service reports the account |
| `get_metadata(item_id, media_type)` | one item, in the shape its media class reads: `track`, `album`, `playlist`, `artist`, `label` |
| `search(media_type, query, limit)` | pages of `{"items": [...]}`, in the shape the search menu reads |
| `get_downloadable(item_id, quality)` | a `Downloadable` for one track at one quality |
| `get_lyrics(track_id, plain)` | the lyrics, or `""` |
| `close()` | drop sessions and files |

Every one of these is `async`. `get_lyrics` is the only method a backend may leave
to the base class, and it then says so by returning `""`.

Extra arguments are allowed, but only keyword-only and with a default:
`deezer.get_downloadable(..., *, is_retry=False)` and
`search(..., *, offset=0)` where a service pages. A caller that does not know
about them passes nothing, so the surface stays one surface.

## The vocabulary of the helpers

| name | what it is |
|---|---|
| `_api_request(...)` | one HTTPS call, the backend's own shape: qobuz and tidal take a path and params, soundcloud adds its auth headers |
| `_paged(path, params)` | every page of a paginated list, flattened (tidal) |
| `_get_track` / `_get_album` / `_get_playlist` / `_get_artist` | one entity by id, in the service's own JSON (deezer, spotify); the media classes turn it into what streamrip uses |
| `_favorites(kind)` | the account's liked tracks or albums, as a playlist or a label (qobuz, tidal: one endpoint answers both) |
| `_favorite_tracks()` / `_favorite_albums(user_id)` | the same question where the two are separate calls (deezer) |
| `_tracks_at(url)` | the tracks of a URL-shaped list, such as a mix (tidal) |
| `get_downloadable`-side helpers | `_file_url` (qobuz), `_playback_info` / `_try_hires` (tidal), `_target_quality` (deezer): the service's own route to the audio, named after what it asks for |

A service keeps its own word where the concept really is its own: Tidal's mixes,
Qobuz's app-id bundle, Spotify's lossless backend choice. Standardising those
would hide what they do.

## Where a backend is genuinely different

- **Qobuz and Tidal** return their own JSON and let the media classes read it.
- **Deezer and Spotify** have no `Downloadable` in the same sense: deezer wraps a
  gateway that signs every call, spotify hands the work to the lossless backend
  (Soloist, the direct tool, or YouTube), so `get_downloadable` there returns
  what that backend makes.
- **SoundCloud** needs no login for a search, and says so with
  `search_needs_login = False`.
