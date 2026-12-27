//! Where the desktop client is, and how to ask it to play something.
//!
//! Two things in this crate need the client itself: the sweep reads its memory
//! (that is [`crate::scan`]) and the record route has to start a track so the
//! client builds a key. Both need the same answer first — *which* of the
//! client's many processes is the one that holds the keys — and that answer does
//! not depend on how the client was installed.
//!
//! The client is a Chromium application: one browser process, a crashpad
//! handler, two zygotes, and a gpu/network/storage/renderer helper per job. All
//! of them run the same image and all of them inherit `argv[0]`, so a name is
//! not enough to tell them apart; the browser process is the one whose parent is
//! not another client process (see [`client_pid`]).
//!
//! Starting a track goes through MPRIS, the interface the client publishes on
//! the session bus. That is the same door a desktop user takes, it works for a
//! flatpak and for a native install alike, and it does not start a second
//! process. Only when the bus does not answer is the image executed directly.

use crate::{Error, Result};
use std::process::{Command, Stdio};

/// The first field of a `/proc/<pid>/cmdline`: the image path. The client
/// rewrites its own title, and a rewritten cmdline comes back space-separated
/// instead of NUL-separated, so both separators end the field.
fn first_field(line: &str) -> &str {
    line.split(['\0', ' ']).next().unwrap_or("")
}

/// Whether a command line's first field is the desktop client's image: the
/// flatpak's path, a deb install under `/usr/share/spotify`, or a copy of that
/// payload somewhere else (this machine runs one under `~/.local/opt`).
fn is_client_image(argv0: &str) -> bool {
    argv0.ends_with("/spotify")
        && (argv0.contains("/share/spotify/") || argv0.contains("/opt/spotify"))
}

/// The client's pid, by its command line: a flatpak app runs as a normal
/// process here, and so does a native install, so `/proc/<pid>/cmdline` names it.
///
/// The client is a family of processes that all share that argv[0]: the crashpad
/// handler, the zygotes, the gpu and network helpers, and the browser process
/// that holds the keys. Chromium makes the helpers children of the browser
/// process, so a candidate whose parent is also the client is not the one we
/// want; the helpers that escape that test (they rewrite their own title) are
/// skipped by `--type=` when that switch survives. When neither test separates
/// them, the browser process is the one that has children of its own.
pub fn client_pid() -> Option<u32> {
    let mut candidates: Vec<u32> = Vec::new();
    let dir = std::fs::read_dir("/proc").ok()?;
    for e in dir.flatten() {
        let name = e.file_name();
        let Some(pid) = name.to_str().and_then(|n| n.parse::<u32>().ok()) else {
            continue;
        };
        let Some(argv0) = image_of(pid) else {
            continue;
        };
        // Not the first NUL-separated field: the client rewrites its own title,
        // and a rewritten cmdline comes back space-separated. A prefix test works
        // for both shapes.
        if !is_client_image(&argv0) {
            continue;
        }
        if cmdline_has(pid, "--type=") {
            continue;
        }
        candidates.push(pid);
    }
    // A helper hangs under the browser process; the browser process does not
    // hang under another client process.
    if let Some(top) = candidates
        .iter()
        .copied()
        .find(|pid| !parent_is_client(*pid))
    {
        return Some(top);
    }
    // Last resort: the one with children is the browser process.
    candidates
        .iter()
        .copied()
        .find(|pid| children(*pid).is_some_and(|n| n > 0))
        .or_else(|| candidates.first().copied())
}

/// The image at the front of a process's command line.
fn image_of(pid: u32) -> Option<String> {
    let raw = std::fs::read(format!("/proc/{pid}/cmdline")).ok()?;
    let line = String::from_utf8_lossy(&raw);
    let argv0 = first_field(&line);
    if argv0.is_empty() {
        None
    } else {
        Some(argv0.to_string())
    }
}

/// Whether the command line carries `needle` somewhere after the image.
fn cmdline_has(pid: u32, needle: &str) -> bool {
    let Ok(raw) = std::fs::read(format!("/proc/{pid}/cmdline")) else {
        return false;
    };
    String::from_utf8_lossy(&raw).contains(needle)
}

/// Whether this process hangs directly under another client process.
fn parent_is_client(pid: u32) -> bool {
    let Ok(stat) = std::fs::read_to_string(format!("/proc/{pid}/stat")) else {
        return false;
    };
    // `stat` is `pid (comm) state ppid ...`, and `comm` may hold spaces, so the
    // parent is counted from the last closing parenthesis.
    let Some((_, rest)) = stat.rsplit_once(')') else {
        return false;
    };
    let ppid: u32 = rest
        .split_whitespace()
        .nth(1)
        .and_then(|v| v.parse().ok())
        .unwrap_or(0);
    ppid != 0 && image_of(ppid).is_some_and(|argv0| is_client_image(&argv0))
}

/// How many children a process has, from `/proc/<pid>/task/<tid>/children`.
fn children(pid: u32) -> Option<usize> {
    let tid = std::fs::read_dir(format!("/proc/{pid}/task"))
        .ok()?
        .flatten()
        .next()?
        .file_name();
    let raw = std::fs::read_to_string(format!(
        "/proc/{pid}/task/{}/children",
        tid.to_string_lossy()
    ))
    .ok()?;
    Some(raw.split_whitespace().count())
}

/// The path of the image the running client was started from: what to execute
/// to hand it a URI. `None` when no client is running.
pub fn client_exe() -> Option<String> {
    let pid = client_pid()?;
    let raw = std::fs::read(format!("/proc/{pid}/cmdline")).ok()?;
    let line = String::from_utf8_lossy(&raw);
    let argv0 = first_field(&line);
    if argv0.is_empty() {
        None
    } else {
        Some(argv0.to_string())
    }
}

/// Start a track in the client without catching anything: the first half of
/// the record route, for a caller that wants to sweep while it plays.
pub fn start(track: &str) -> Result<()> {
    play(track)
}

/// Start a track in the client: the same door the app itself takes.
///
/// MPRIS first: the client is a player and it takes a URI over its own
/// interface, which works the same for a flatpak and for a native install and
/// does not start a second process. Starting the image is the fallback for a
/// client whose MPRIS name is not on the bus.
fn play(track: &str) -> Result<()> {
    let uri = if track.starts_with("spotify:") {
        track.to_string()
    } else {
        format!("spotify:track:{track}")
    };
    if mpris(&format!("OpenUri string:{uri}")) && mpris("Play") {
        return Ok(());
    }
    let exe = client_exe()
        .ok_or_else(|| Error::new("the client is not running, so no track can be started"))?;
    let mut cmd = if exe.starts_with("/app/") {
        let mut c = Command::new("flatpak");
        c.args(["run", "com.spotify.Client", "--uri", &uri]);
        c
    } else {
        let mut c = Command::new(&exe);
        c.args(["--uri", &uri]);
        c
    };
    cmd.stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .map(|_| ())
        .map_err(|e| Error::new(format!("cannot start the track in the client: {e}")))
}

/// One MPRIS call on the player interface, true when the bus accepted it.
fn mpris(method: &str) -> bool {
    Command::new("dbus-send")
        .args([
            "--session",
            "--print-reply",
            "--dest=org.mpris.MediaPlayer2.spotify",
            "/org/mpris/MediaPlayer2",
            &format!("org.mpris.MediaPlayer2.Player.{method}"),
        ])
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status()
        .map(|s| s.success())
        .unwrap_or(false)
}

/// What the client says it is playing, for the error that caught nothing: a
/// record can only be built by a client that actually started this track.
pub fn now_playing() -> String {
    let out = Command::new("dbus-send")
        .args([
            "--session",
            "--print-reply",
            "--dest=org.mpris.MediaPlayer2.spotify",
            "/org/mpris/MediaPlayer2",
            "org.freedesktop.DBus.Properties.Get",
            "string:org.mpris.MediaPlayer2.Player",
            "string:Metadata",
        ])
        .output();
    let Ok(out) = out else {
        return String::new();
    };
    let text = String::from_utf8_lossy(&out.stdout);
    let mut fields = Vec::new();
    for key in ["xesam:title", "xesam:artist", "mpris:trackid"] {
        if let Some(at) = text.find(key) {
            let rest = &text[at + key.len()..];
            if let Some(v) = rest.lines().find(|l| l.contains("string \"")) {
                let value = v.trim().trim_matches(|c: char| c == '"' || c == '\\');
                fields.push(format!("{key}={value}"));
            }
        }
    }
    fields.join(" ")
}

/// Stop whatever the client is playing. A record is built when playback
/// *starts*, so a capture that waits for one has to stop first: a client that
/// is already running this track builds nothing new.
pub fn stop_playback() {
    let _ = mpris("Pause");
    std::thread::sleep(std::time::Duration::from_millis(400));
}
