import asyncio
import json
import logging
import re
import sqlite3
import sys
from itertools import starmap
lazy from pathlib import Path

import click
lazy from rich.markup import escape
lazy from rich.progress_bar import ProgressBar
lazy from rich.table import Table
lazy from rich.text import Text

from .. import db, lyrics
from ..client import CLIENTS, Client
from ..client.youtube import YouTubeClient
from ..console import console, plural
from ..exceptions import (
    AccountBlockedError,
    APIError,
    AuthenticationError,
    MissingCredentialsError,
)
from ..media import (
    Album,
    Artist,
    Label,
    Media,
    Pending,
    PendingCsvPlaylist,
    PendingLastfmPlaylist,
    Playlist,
    Track,
    pending_item,
    remove_artwork_tempdirs,
)
from ..media.media import resolve_or_none
from ..metadata import SearchResults
from ..progress import clear_progress, clear_screen, show_load
from ..utils.ffmpeg_utils import require_ffmpeg
from .interactive import Confirm
from .notices import notice_for
from .parse_url import parse_url
from .prompter import get_prompter
lazy from ..client.audio_match import MatchTrack
lazy from ..config import Config
lazy from .search_menu import choose_results

logger = logging.getLogger("streamrip")

# What an album counts as until it is resolved, in an artist's or a label's
# tracks to come.
ALBUM_TRACKS = 10


def fallback_chain(sources: str | None, primary: str) -> list[str]:
    """The sources of a fallback chain, in order: "tidal, deezer" is Tidal, then
    Deezer. The primary source and repeats are left out."""
    chain: list[str] = []
    for name in re.split(r"[,\s]+", (sources or "").lower()):
        if name and name != primary and name not in chain:
            chain.append(name)
    return chain


def open_table(config: Config, key: str) -> db.Downloads | db.Failed:
    """The table at [database] `key`, downloads_path or failed_downloads_path.

    A config copied from another machine can name a folder that cannot be made
    here (another user's home, in a container): one clear error, not a traceback.
    """
    path = getattr(config.session.database, key)
    table = db.Downloads if key == "downloads_path" else db.Failed
    try:
        return table(path)
    except (OSError, sqlite3.Error) as e:
        why = getattr(e, "strerror", None) or e
        raise click.ClickException(
            f"Cannot use {key} = {path!r} of the config at {config.path}: {why}. "
            'Set it to a place this machine can write to, or empty ("") for the '
            "default place, next to the config."
        ) from e


def planned_tracks(media: list[Media]) -> dict[Client, int]:
    """How many tracks each account is about to download, for its pace
    (Client.pace). An artist's or a label's albums are not resolved yet, so
    each counts as ALBUM_TRACKS."""
    planned: dict[Client, int] = {}

    def add(client: Client | None, count: int):
        if client is not None:
            planned[client] = planned.get(client, 0) + count

    for item in media:
        match item:
            case Artist() | Label():
                add(item.client, len(item.albums) * ALBUM_TRACKS)
            case Album() | Playlist():
                # A playlist's tracks can come from a fallback source.
                for track in item.tracks:
                    add(track.client, 1)
            case Track():
                add(item.client, 1)
    return planned


def load_table(clients: list[Client]) -> Table:
    """Each account's load as one line: under the progress bars while a run
    goes, and once more at its end.

    The bar is this clock hour's tracks out of the hourly line (HOURLY_DANGER,
    a margin under where Tidal began refusing requests, or the service's own) (see the notes on
    Tidal in client.client): green within the active tier's own hourly cap,
    yellow past it, red at the line. The text after it says so, then the
    pace, how long until the next track's turn when one waits for it, the
    rate limits of the last hour when there are any, the risk of a ban those
    make, and from medium at full speed what to do about it.
    """
    table = Table.grid(padding=(0, 1))
    table.add_column(no_wrap=True)
    table.add_column(no_wrap=True)
    table.add_column()
    for client in clients:
        load = client.load()
        pace = "full speed" if load.tier == "fast" else f"{load.tier} pace"
        if load.pace == "auto":
            pace += " (auto)"
        zone = (
            "green"
            if load.this_hour <= load.cap
            else "yellow"
            if load.this_hour < load.hourly_line
            else "red"
        )
        risk = {
            "low": "green",
            "medium": "yellow",
            "high": "red",
            "very high": "bold red",
        }[load.risk]
        text = Text.assemble(
            f"{load.this_hour} of {load.hourly_line} tracks this hour",
            (f" · {pace}", "dim"),
        )
        if load.next_in >= 1:
            minutes, seconds = divmod(int(load.next_in), 60)
            text.append(f" · next track in {minutes}:{seconds:02d}", "dim")
        if load.limited:
            text.append(f" · {plural(load.limited, 'rate limit')}", "red")
        text.append(" · ", "dim").append(f"ban risk {load.risk}", risk)
        if load.risk == "very high":
            text.append(" · stop now, and rerun with --pace slow", risk)
        elif load.risk != "low" and not load.slow:
            text.append(" · don't keep this up for long", risk)
        table.add_row(
            Text(client.label, "bold"),
            ProgressBar(
                total=load.hourly_line,
                completed=min(load.this_hour, load.hourly_line),
                width=14,
                complete_style=zone,
                finished_style="red",
            ),
            text,
        )
    return table


class Main:
    """Provides all of the functionality called into by the CLI.

    * Logs in to Clients and prompts for credentials
    * Handles output logging
    * Handles downloading Media
    * Handles interactive search

    User input (urls) -> Main --> Download files & Output messages to terminal
    """

    # Not interactive (the web interface): a source without a working login
    # is an error, never a question asked in the terminal.
    interactive: bool = True

    def __init__(self, config: Config, *, interactive: bool = True):
        """Set up the clients, the databases and an empty pipeline for one run.

        Not `interactive` (the web interface), a source without a working login
        is an error, never a question asked in the terminal.
        """
        self.interactive = interactive
        # Data pipeline:
        # input URL -> (URL) -> (Pending) -> (Media) -> (Downloadable) -> audio file
        self.pending: list[Pending] = []
        self.media: list[Media] = []
        self.config = config
        # Sources the user has been told about (see rip/notices.py).
        self._announced: set[str] = set()
        # Before the clients, which would be left open if this fails.
        c = self.config.session.database
        self.database = db.Database(
            open_table(config, "downloads_path") if c.downloads_enabled else db.Dummy(),
            open_table(config, "failed_downloads_path")
            if c.failed_downloads_enabled
            else db.Dummy(),
        )
        self.clients: dict[str, Client] = {s: c(config) for s, c in CLIENTS.items()}

    async def add_by_id(self, source: str, media_type: str, item_id: str):
        """Queue one item by its id."""
        await self.add_all_by_id([(source, media_type, item_id)])

    async def add_all_by_id(self, info: list[tuple[str, str, str]]):
        """Queue items given as (source, media type, id).

        Each source is logged in to once.
        """
        sources = {s for s, _, _ in info}
        clients = {s: await self.get_logged_in_client(s) for s in sources}
        for source, media_type, item_id in info:
            self.pending.append(
                pending_item(
                    media_type, item_id, clients[source], self.config, self.database
                )
            )

    async def add_all(self, urls: list[str]):
        """Add multiple urls concurrently as pending items.

        A url that fails is logged and costs only itself, as in resolve().
        """
        jobs = []
        for url in urls:
            if (parsed := parse_url(url)) is None:
                # escape: what was typed is text, a "[/x]" in it no markup.
                console.print(
                    f"[red]Found invalid url [cyan]{escape(url)}[/cyan], skipping."
                )
                continue
            jobs.append((url, parsed, await self.get_logged_in_client(parsed.source)))
        pendings = await asyncio.gather(*starmap(self._pending_or_none, jobs))
        self.pending.extend(p for p in pendings if p is not None)

    async def _pending_or_none(self, url: str, parsed, client) -> Pending | None:
        try:
            return await parsed.into_pending(client, self.config, self.database)
        except Exception as e:
            logger.error("Error with %s: %s: %s", url, type(e).__name__, e)
            return None

    async def get_logged_in_client(self, source: str):
        """Return a functioning client instance for `source`."""
        if source == "youtube" and source not in self.clients:
            # For its links only: nothing to log in to, but where to look first.
            youtube = self.clients[source] = YouTubeClient(self.config)
            youtube.lookup = await self._lookup_clients()
        client = self.clients.get(source)
        if client is None:
            raise ValueError(
                f"No client named {source} available. Only have {self.clients.keys()}",
            )
        if not client.logged_in:
            prompter = get_prompter(client, self.config)
            if not prompter.has_creds() and not self.interactive:
                raise MissingCredentialsError(
                    f"Not logged in to {source.title()} yet: log in on the Accounts page."
                )
            if not prompter.has_creds():
                # Get credentials from user and log into client
                await prompter.prompt_and_login()
                prompter.save()
            else:
                try:
                    with console.status(f"[cyan]Logging into {source}", spinner="dots"):
                        # Log into client using credentials from config
                        await client.login()
                except AccountBlockedError:
                    raise  # no new login unblocks it
                except (AuthenticationError, MissingCredentialsError) as e:
                    # has_creds() only checks that something is *stored*, not
                    # that it still works. Saved tokens expire, so the usual
                    # way to discover a lapsed login is a failure here -- which
                    # used to be a bare traceback, even though the prompter
                    # that fixes it is already built and sitting right there.
                    await self._reauthenticate(source, prompter, e)

        if not client.logged_in:
            raise AuthenticationError(f"Could not log in to {source}")
        self._announce(source, client)
        return client

    async def _lookup_clients(self) -> list[Client]:
        """Where a YouTube link's tracks are looked for first: the [lastfm]
        sources, in turn, that have a login saved. One whose login fails is
        left out, as is one without: a YouTube link asks for no other login."""
        c = self.config.session.lastfm
        found = []
        for name in [c.source, *fallback_chain(c.fallback_source, c.source)]:
            if name not in CLIENTS:
                continue
            if not get_prompter(self.clients[name], self.config).has_creds():
                continue
            try:
                found.append(await self.get_logged_in_client(name))
            except Exception as e:
                logger.warning("YouTube links are not looked for on %s: %s", name, e)
        return found

    def _announce(self, source: str, client):
        """Tell the user what they should know about `source`, the first time:
        in a terminal, not on the web page, which says it in its own words."""
        if source in self._announced or not self.interactive:
            return
        self._announced.add(source)
        # Without a key, or on a machine that cannot record (a container), the
        # audio is YouTube Music's, whatever `backend` says.
        backend = None
        if source == "spotify":
            # A lossless backend, whichever it is, keeps the audio Spotify's own;
            # otherwise it is YouTube Music's, and the notice says so.
            backend = "spotify" if client._lossless() else "youtube"
        if (notice := notice_for(source, backend)) is not None:
            console.print(notice)

    async def _reauthenticate(self, source: str, prompter, cause: Exception):
        """Offer a fresh login after stored credentials stop working."""
        console.print(
            f"{source.title()} login failed: {cause}", style="yellow", markup=False
        )

        # Never block on a prompt nobody is there to answer: streamrip is run from
        # cron and from scripts, where a hidden y/n means hanging forever
        # rather than failing.
        if not self.interactive:
            raise AuthenticationError(
                f"{source.title()} needs logging in again: log in on the Accounts page."
            ) from cause
        if not sys.stdin.isatty():
            raise AuthenticationError(
                f"{source} needs authorising again. Re-run this from an "
                f"interactive terminal and you will be prompted to log in."
            ) from cause

        if not Confirm.ask(f"Log into {source} again now?"):
            raise cause

        await prompter.prompt_and_login()
        prompter.save()

    async def resolve(self):
        """Resolve all currently pending items."""
        with console.status("Resolving URLs...", spinner="dots"):
            resolved = await asyncio.gather(*map(resolve_or_none, self.pending))
            new_media: list[Media] = [m for m in resolved if m is not None]

        self.media.extend(new_media)
        self.pending.clear()

    async def rip(self) -> bool:
        """Download all resolved items, one at a time, top to bottom; whether
        every one of them came through.

        An Artist or Label is its entire discography -- running several of
        those at once means every one of them has an album's worth of tracks
        in flight together, which both interleaves the progress display
        beyond following and multiplies how hard the streaming service's
        rate limit gets hit at once. Finishing one item completely before
        starting the next keeps both predictable, in exchange for not
        overlapping items that could otherwise run independently.
        """
        if not self.media:
            return True  # nothing resolved, such as a search written to a file
        planned = planned_tracks(self.media)
        for client, count in planned.items():
            client.pace(self.config.session.downloads.pacing, count)
        clients = [client for client in planned if client.paced]
        bars = self.config.session.cli.progress_bars

        def time_for(tracks: int) -> float | None:
            """The slowest paced account's time for `tracks`; None if none is."""
            times = (c.time_for(tracks) for c in clients)
            return max((t for t in times if t is not None), default=None)

        # Nothing to show when no account keeps a pace (only Spotify, say).
        show_load((lambda: load_table(clients)) if clients else None, bars, time_for)
        failed_items = 0
        for i, item in enumerate(self.media):
            # An artist or label logs a whole discography's worth of lines;
            # clear the previous item's off screen so only the one now
            # running is shown.
            if i > 0 and isinstance(item, Artist | Label):
                clear_screen(self.config.session.cli.progress_bars)
            try:
                await item.rip()
            except Exception as e:
                logger.error("Error processing media item: %s: %s", type(e).__name__, e)
                failed_items += 1

        show_load(None, bars)
        # In tracks, not items: an item can be a whole discography, so "1
        # item downloaded" said nothing about what actually happened.
        d = self.database
        parts = [f"{plural(d.downloaded_now, 'track')} downloaded"]
        if d.skipped_now:
            parts.append(f"{d.skipped_now} already downloaded")
        if d.failed_now:
            parts.append(f"{d.failed_now} failed")
        summary = "Download completed: " + ", ".join(parts)
        if failed_items:
            summary += (
                f"; {failed_items} of {len(self.media)} items could not be processed"
            )
        logger.info(summary)
        if d.failed_now and not isinstance(d.failed, db.Dummy):
            logger.info("Run `streamrip repair` to retry the failed tracks.")
        if clients:
            console.print(load_table(clients))
        return not (failed_items or d.failed_now)

    async def search_client(self, source: str):
        """`source`'s client to search with: logged in, unless its search is
        open to anyone (the login is asked for when a result is downloaded)."""
        client = self.clients.get(source)
        if client is None or client.search_needs_login:
            return await self.get_logged_in_client(source)
        client._ensure_session()
        return client

    async def _search(
        self, source: str, media_type: str, query: str, limit: int
    ) -> SearchResults | None:
        """Search results, or None (with a message) if there are none."""
        client = await self.search_client(source)
        with console.status(f"[bold]Searching {source}", spinner="dots"):
            try:
                pages = await client.search(media_type, query, limit=limit)
            except APIError as e:
                console.print(f"Search failed: {e}", style="red", markup=False)
                return None
        # A page can come back with no items in it, so count results, not pages.
        search_results = SearchResults.from_pages(source, media_type, pages)
        if not search_results.results:
            console.print(
                f"No search results found for query {query}", style="red", markup=False
            )
            return None
        return search_results

    async def search_interactive(
        self, source: str, media_type: str, query: str, limit: int = 100
    ):
        """Search, then let the user pick results from an interactive menu."""
        search_results = await self._search(source, media_type, query, limit)
        if search_results is None:
            return

        chosen = await choose_results(
            search_results,
            source,
            media_type,
            query,
            verify_ssl=self.config.session.downloads.verify_ssl,
        )
        if chosen is None:
            console.print("[yellow]No items chosen. Exiting.")
            return
        await self.add_all_by_id(
            [
                (source, item.media_type, item.id)
                for item in search_results.get_choices(chosen)
            ]
        )

    async def search_take_first(self, source: str, media_type: str, query: str):
        """Search and queue only the first result, with no user interaction."""
        search_results = await self._search(source, media_type, query, 1)
        if search_results is not None:
            first = search_results.results[0]
            await self.add_by_id(source, first.media_type, first.id)

    async def search_output_file(
        self, source: str, media_type: str, query: str, filepath: Path, limit: int
    ):
        """Search and write the results to filepath as JSON, without downloading."""
        search_results = await self._search(source, media_type, query, limit)
        if search_results is None:
            return

        file_contents = json.dumps(search_results.as_list(source), indent=4)
        await asyncio.to_thread(Path(filepath).write_text, file_contents)

        console.print(
            f"Wrote [purple]{len(search_results.results)}[/purple] results to "
            f"[cyan]{escape(str(filepath))}[/cyan] as JSON!"
        )

    async def resolve_lastfm(self, playlist_url: str):
        """Resolve a last.fm playlist."""
        c = self.config.session.lastfm
        client = await self.get_logged_in_client(c.source)

        fallbacks = [
            await self.get_logged_in_client(name)
            for name in fallback_chain(c.fallback_source, c.source)
        ]

        pending_playlist = PendingLastfmPlaylist(
            playlist_url,
            client,
            fallbacks,
            self.config,
            self.database,
        )
        playlist = await pending_playlist.resolve()

        if playlist is not None:
            self.media.append(playlist)

    async def resolve_csv(
        self,
        name: str,
        tracks: list[MatchTrack],
        source: str,
        fallback_source: str | None = None,
    ):
        """Search the tracks of a CSV list on `source`, and queue what is found.

        A track `source` does not have is looked for on each of `fallback_source`
        ("tidal, deezer": one after the other) until one has it.
        """
        client = await self.get_logged_in_client(source)
        fallbacks = [
            await self.get_logged_in_client(name)
            for name in fallback_chain(fallback_source, source)
        ]
        playlist = await PendingCsvPlaylist(
            name, tracks, client, fallbacks, self.config, self.database
        ).resolve()
        if playlist is not None:
            self.media.append(playlist)

    async def __aenter__(self):
        """Return this session, raising FFmpegNotFoundError if ffmpeg is missing."""
        # ffmpeg is required whatever is downloaded (Tidal hi-res, SoundCloud,
        # conversion), so check before logging in to anything.
        require_ffmpeg()
        return self

    async def __aexit__(self, *_):
        """Close every client session and clean up progress bars and artwork."""
        for client in self.clients.values():
            await client.close()

        await lyrics.close()

        # close global progress bar manager
        clear_progress()
        # We remove artwork tempdirs here because multiple singles
        # may be able to share downloaded artwork in the same `streamrip` session
        # We don't know that a cover will not be used again until end of execution
        remove_artwork_tempdirs()
