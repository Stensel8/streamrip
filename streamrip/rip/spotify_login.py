"""Log in to Spotify (or Tidal's API): catch the redirect of the browser login
on a local port.

The login is OAuth with PKCE. After the user has allowed streamrip in their
browser, Spotify sends the browser to the redirect URI, which is a port on this
computer; this catches that one request. The playlist tools log in to Tidal's
official API the same way, at another path on the same port. The loopback
redirect is what spotDL does as well.

Where the browser is on another machine than streamrip (over SSH, say), the
redirect cannot arrive, and the user pastes the address they ended up on.
"""

import asyncio
import json
import socket
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, cast
from urllib.parse import parse_qs, urlencode, urlsplit

from ..exceptions import NonStreamableError
from .browser_login import has_screen, open_login_link

_DONE_PAGE = (
    b"<!doctype html><meta charset=utf-8><title>streamrip</title>"
    b"<body style='font-family:sans-serif;text-align:center;margin-top:4rem'>"
    b"<h2>Done</h2><p>You can close this tab and go back to streamrip.</p></body>"
)
_LOOPBACK = ("127.0.0.1", "localhost", "::1")
# Seconds to wait for the user to finish logging in.
LOGIN_TIMEOUT = 300


class SpotifyLoginError(Exception):
    """The browser login did not give a code."""


class _CallbackServer(HTTPServer):
    """Waits for the single redirect the browser makes back after the login."""

    def __init__(self, address: tuple[str, int], path: str):
        if ":" in address[0]:  # ::1, which Spotify takes as a loopback too
            self.address_family = socket.AF_INET6
        super().__init__(address, _CallbackHandler)
        self.path = path
        self.params: dict[str, str] = {}
        # handle_request() then returns after a second, so the caller can watch
        # its deadline.
        self.timeout = 1


class _CallbackHandler(BaseHTTPRequestHandler):
    # Seconds a connection gets to send its request. Browsers open spare
    # connections that say nothing; the server takes one at a time, so without
    # a limit one of those keeps it from the redirect, past the deadline and
    # past a cancel too.
    timeout = 3

    def do_GET(self):
        """Take the query of the redirect, and tell the user they can go back."""
        server = cast(_CallbackServer, self.server)
        url = urlsplit(self.path)
        if url.path != server.path:
            self.send_error(404)  # for instance the browser asking for /favicon.ico
            return
        server.params = {key: values[0] for key, values in parse_qs(url.query).items()}
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(_DONE_PAGE)))
        self.end_headers()
        self.wfile.write(_DONE_PAGE)

    def log_message(self, fmt: str, *args: Any):
        """Stay quiet: the terminal belongs to streamrip."""


def check_redirect(
    params: dict[str, str], expected_state: str, service: str = "Spotify"
) -> str:
    """The code in the redirect's query; raises SpotifyLoginError if it is no good."""
    if "error" in params:
        raise SpotifyLoginError(f"{service} refused the login: {params['error']}")
    if params.get("state") != expected_state:
        raise SpotifyLoginError(
            "The login does not belong to this attempt (state mismatch). "
            "Please try again."
        )
    if not params.get("code"):
        raise SpotifyLoginError(f"{service} sent no authorization code.")
    return params["code"]


def redirect_params(address: str) -> dict[str, str]:
    """The query of a redirect URL the user pasted."""
    query = urlsplit(address.strip()).query
    params = {key: values[0] for key, values in parse_qs(query).items()}
    if not params:
        raise SpotifyLoginError(
            "That address has no login in it. Paste the whole address of the page "
            "you ended up on, starting with the redirect URI."
        )
    return params


def code_from_redirect_url(
    address: str, expected_state: str, service: str = "Spotify"
) -> str:
    """The code in a redirect URL the user pasted."""
    return check_redirect(redirect_params(address), expected_state, service)


def _wait_for_redirect(
    redirect_uri: str, timeout: float, stop: threading.Event
) -> dict[str, str]:
    """Listen at the redirect URI until the browser comes, the time is up, or
    `stop` is set."""
    target = urlsplit(redirect_uri)
    try:
        host, port = target.hostname or "", target.port or 80
    except ValueError:  # a port that is no number, or no port number
        host, port = "", 0
    if host not in _LOOPBACK:
        raise SpotifyLoginError(
            f"streamrip can only catch a login on this computer: the redirect URI "
            f"should be http://127.0.0.1:<port>/..., not {redirect_uri}"
        )
    try:
        server = _CallbackServer((host, port), target.path or "/")
    except OSError as e:
        raise SpotifyLoginError(
            f"Cannot listen on {host}:{port} ({e}). Something else uses "
            "that port: stop it, or choose the other way to log in."
        ) from e
    with server:  # closes the socket on the way out
        deadline = time.monotonic() + timeout
        while not server.params and not stop.is_set() and time.monotonic() < deadline:
            server.handle_request()
    if not server.params:
        raise SpotifyLoginError(
            "The login was cancelled."
            if stop.is_set()
            else "Timed out waiting for the login to finish."
        )
    return server.params


async def wait_for_redirect(redirect_uri: str) -> dict[str, str]:
    """Wait for the browser to come back to redirect_uri: its query."""
    # A cancelled await leaves its thread running: Ctrl-C would wait out the
    # whole LOGIN_TIMEOUT, with the port still taken, unless it is told to stop.
    stop = threading.Event()
    try:
        return await asyncio.to_thread(
            _wait_for_redirect, redirect_uri, LOGIN_TIMEOUT, stop
        )
    finally:
        stop.set()


async def capture_code(
    redirect_uri: str, expected_state: str, service: str = "Spotify"
) -> str:
    """Wait for the browser to come back to redirect_uri, and return the code."""
    return check_redirect(
        await wait_for_redirect(redirect_uri), expected_state, service
    )


# --- the desktop role's pairing -------------------------------------------------

# The desktop client's public app id, and the device-code flow the TV and
# `spotify.com/pair` UI uses. The token it returns carries the app role that
# the lossless endpoints of Spotify's own service accept.
DESKTOP_CLIENT_ID = "65b708073fc0480ea92a077233ca87bd"
DESKTOP_AUTHZ = "https://accounts.spotify.com/oauth2/device/authorize"
DESKTOP_TOKEN = "https://accounts.spotify.com/api/token"
DESKTOP_UA = {
    "User-Agent": "Spotify/129500453 Linux/0 (PC desktop)",
    "content-type": "application/x-www-form-urlencoded",
}


def _device_post(url, fields, timeout=25):
    """One url-encoded POST, as (status, the json answer it gave)."""

    req = urllib.request.Request(
        url, data=urlencode(fields).encode(), headers=DESKTOP_UA
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read())
        except Exception:
            return e.code, {}


def pair_desktop(config, say=print) -> None:
    """Pair the desktop role once: show the pair url, wait for the approval.

    The desktop access token and its refresh token are kept with the rest of
    the Spotify login (state.toml), so the direct backend can refresh them
    itself. A pairing that the user does not finish in time is not an error:
    the direct backend refuses its tracks cleanly until they do.
    """
    status, body = _device_post(DESKTOP_AUTHZ, {"client_id": DESKTOP_CLIENT_ID})
    if status != 200 or "device_code" not in body:
        say("The desktop role could not ask for a pairing code; try again later.")
        return
    device_code = body["device_code"]
    interval = int(body.get("interval", 5))
    # The pairing asks for a person's click: it does not hold the login
    # hostage for the code's whole lifetime, only for a couple of minutes.
    deadline = time.monotonic() + min(int(body.get("expires_in", 3599)), 120)
    # The desktop role is a second login: open it too, like the browser login.
    url = str(body.get("verification_url") or "https://www.spotify.com/pair")
    user_code = str(body.get("user_code") or "")
    if user_code:
        say(
            "Spotify needs one more login: the desktop role.\n"
            f"Enter the code {user_code} on {url}"
        )
    else:
        say(f"Spotify needs one more login: the desktop role, at {url}")
    if has_screen():
        open_login_link(f"{url}?user_code={user_code}" if user_code else url)
    while time.monotonic() < deadline:
        status, answer = _device_post(
            DESKTOP_TOKEN,
            {
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                "device_code": device_code,
                "client_id": DESKTOP_CLIENT_ID,
            },
        )
        if "access_token" in answer:
            values = {
                "desktop_access_token": answer["access_token"],
                "desktop_token_expiry": str(
                    int(time.time()) + int(answer.get("expires_in", 3600))
                ),
            }
            if answer.get("refresh_token"):
                values["desktop_refresh_token"] = answer["refresh_token"]
            config.update_logins("spotify", values)
            say("The desktop role is paired.")
            return
        if answer.get("error") == "authorization_pending":
            time.sleep(interval)
            continue
        if answer.get("error") == "slow_down":
            interval += 2
            time.sleep(interval)
            continue
        say("The desktop role was not paired: try again when it is needed.")
        return
    say("The pairing ran out of time: try again when it is needed.")


def desktop_token(spotify, save=None) -> str:
    """The token the lossless endpoints accept: the desktop role's own, kept
    fresh when it is stale (and written back through `save`)."""
    expiry = float(spotify.desktop_token_expiry or 0)
    if spotify.desktop_access_token and expiry > time.time() + 60:
        return spotify.desktop_access_token
    if not spotify.desktop_refresh_token:
        raise NonStreamableError(
            "[direct] the desktop role is not logged in: streamrip login spotify "
            "pairs it"
        )
    status, answer = _device_post(
        DESKTOP_TOKEN,
        {
            "grant_type": "refresh_token",
            "refresh_token": spotify.desktop_refresh_token,
            "client_id": DESKTOP_CLIENT_ID,
        },
    )
    if status != 200 or "access_token" not in answer:
        raise NonStreamableError(
            "[direct] the desktop role's login is stale: streamrip login spotify "
            "pairs it again"
        )
    spotify.desktop_access_token = answer["access_token"]
    if answer.get("refresh_token"):
        spotify.desktop_refresh_token = answer["refresh_token"]
    spotify.desktop_token_expiry = str(
        int(time.time()) + int(answer.get("expires_in", 3600))
    )
    if save is not None:
        save(
            desktop_access_token=spotify.desktop_access_token,
            desktop_refresh_token=spotify.desktop_refresh_token,
            desktop_token_expiry=spotify.desktop_token_expiry,
        )
    return spotify.desktop_access_token
