"""A throwaway browser window to log in to a service with.

Qobuz and Deezer have no login streamrip can do for you (Tidal's device code
aside), but both leave a credential in a logged-in web session. Playwright
drives a fresh browser profile -- no existing session to work around -- and
the caller reads that credential once you've logged in yourself. Prefers a
Chrome-family browser already on the machine; asks before downloading its
own if there is none.
"""

import asyncio
import contextlib
import logging
import os
import shutil
import subprocess
import sys
from contextlib import asynccontextmanager

import click

from ..console import console
from .interactive import Confirm

logger = logging.getLogger("streamrip")


def launch(url: str) -> None:
    """Open `url` in the browser already open, keeping it off the terminal.

    A login page is printed before it is opened, so a machine without a browser
    (a container, an SSH session) reads the link and opens it elsewhere.
    """
    if sys.platform.startswith("linux") and shutil.which("xdg-open"):
        # xdg-open echoes "Opening in existing browser session." over the prompt.
        subprocess.Popen(
            ["xdg-open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
    else:
        click.launch(url)


def open_login_link(url: str) -> None:
    """Ask the system default browser to open a link already printed to the user."""
    with contextlib.suppress(Exception):
        launch(url)


def has_screen() -> bool:
    """Whether the user's browser runs on this machine.

    On Linux that takes a display: a container or an SSH session has none, and a
    browser elsewhere cannot reach a server streamrip starts on 127.0.0.1.
    """
    if sys.platform.startswith("linux"):
        return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
    return True


def browser_login_available() -> bool:
    """Whether the isolated browser window can work here: it needs a screen."""
    return has_screen()


# Playwright's own channel names for already-installed browsers, tried
# first; then common binary names on PATH for browsers Playwright doesn't
# recognize as a channel (Brave, Vivaldi, plain Chromium builds, ...).
# Either way nothing is ever downloaded -- if none of these are found, the
# caller should fall back to another login method.
_CHROME_CHANNELS = ("chrome", "msedge")
_CHROME_BINARY_NAMES = (
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
    "brave-browser",
    "brave",
    "brave-origin",
    "microsoft-edge",
    "microsoft-edge-stable",
    "vivaldi",
    "vivaldi-stable",
)


# A login can include a captcha or a second factor, so be generous.
LOGIN_TIMEOUT_S = 300


class BrowserLoginError(Exception):
    """Raised when logging in through a browser window fails or times out."""


async def launch_installed_chromium(pw, headless: bool):
    """Try to drive a browser already on this machine. Never downloads.

    Returns (browser, name) or (None, None) if nothing usable was found.
    """
    for channel in _CHROME_CHANNELS:
        try:
            browser = await pw.chromium.launch(channel=channel, headless=headless)
        except Exception:
            continue
        return browser, channel
    for name in _CHROME_BINARY_NAMES:
        path = shutil.which(name)
        if not path:
            continue
        try:
            browser = await pw.chromium.launch(executable_path=path, headless=headless)
        except Exception:
            continue
        return browser, name
    return None, None


async def download_playwright_chromium(service: str) -> None:
    """Run `playwright install chromium`. Only called after the user agrees."""
    console.print(
        f"[cyan]Downloading a browser for {service} auto-login "
        "(one-time, ~150 MB)...[/cyan]"
    )
    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "playwright",
        "install",
        "chromium",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    out, _ = await proc.communicate()
    if proc.returncode != 0:
        raise BrowserLoginError(
            "Could not download a browser automatically "
            f"(exit {proc.returncode}): {out.decode(errors='replace')[-500:]}"
        )


@asynccontextmanager
async def open_login_browser(service: str, headless: bool = False):
    """Yield a browser to log in to `service` with, closed again afterwards.

    Prefers driving a Chrome-family browser already on this machine (Chrome,
    Edge, Brave, Chromium, Vivaldi, ...). Playwright can't drive an
    already-installed Firefox or LibreWolf the same way (it needs its own
    specially patched build for that engine), so if no Chrome-family
    browser is found, this asks before downloading one -- that download is
    Playwright's own browser, not the one you use day to day, and it's worth
    being upfront about that.

    `headless` exists for tests; real callers should leave it off, since
    this drives your actual login.

    Raises BrowserLoginError if no browser could be used (nothing found and
    the download was declined or failed).
    """
    try:
        from playwright.async_api import async_playwright
    except ImportError as e:
        raise BrowserLoginError(
            "Playwright isn't available; use another login method."
        ) from e

    async with async_playwright() as pw:
        browser, found_as = await launch_installed_chromium(pw, headless)
        if browser is not None:
            console.print(f"[cyan]Driving your installed browser ({found_as})…[/cyan]")
        else:
            if not Confirm.ask(
                "\n[yellow]No installed Chrome, Edge, Brave, or Chromium "
                "found.[/yellow] Playwright would need to download its own "
                "browser (not the one you use day to day) to log in "
                "automatically -- about 150 MB, once. Download it?",
                default=False,
            ):
                raise BrowserLoginError(
                    "Skipped downloading a browser; use another login method."
                )
            await download_playwright_chromium(service)
            browser = await pw.chromium.launch(headless=headless)
            console.print("[cyan]Using the downloaded browser…[/cyan]")
        try:
            yield browser
        finally:
            await browser.close()


@asynccontextmanager
async def login_page(
    service: str,
    login_url: str,
    error: type[BrowserLoginError],
    reads: str,
    headless: bool = False,
):
    """Yield a page on `login_url`, in a throwaway browser, to log in on.

    Whatever goes wrong comes out as `error`, the caller's own
    BrowserLoginError, so the caller can fall back to another way of logging
    in. `reads` names what the caller will read from the logged-in session.
    """
    try:
        async with open_login_browser(service, headless) as browser:
            context = await browser.new_context()
            page = await context.new_page()
            await page.goto(login_url)
            console.print(
                f"\n[cyan]Log in to {service} in the browser window that just "
                f"opened.[/cyan]\nstreamrip never sees your password and "
                f"keeps only {reads} once you're logged in.\n"
            )
            yield page
    except error:
        raise
    except BrowserLoginError as exc:
        raise error(str(exc)) from exc
    except Exception as exc:
        raise error(f"Browser login failed: {exc}") from exc


async def wait_for_login(probe, timeout_s: int, error: type[BrowserLoginError]):
    """Call `probe` every second until it returns something, and return that.

    Raises `error` if nothing turns up within `timeout_s` seconds.
    """
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout_s
    while loop.time() < deadline:
        found = await probe()
        if found:
            return found
        await asyncio.sleep(1)
    raise error(f"No login detected within {timeout_s}s.")
