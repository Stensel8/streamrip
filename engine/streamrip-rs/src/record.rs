//! One play, and the record the client builds for that track.
//!
//! Streaming a track does not leave its key state lying in the client's memory
//! (§85): the state exists while the client builds it, and is gone again once the
//! file is open. So a track nobody has downloaded has no state to sweep for, and
//! the only way in is to be there at the moment it is built — a breakpoint on the
//! record dispatcher, and one play.
//!
//! What lands in `rsi` at that breakpoint is 32 bytes: 24 of them are the key
//! material the machine eats, and the rest is the head of the round's answer.
//! Only one record of a play opens the file we are after, and the cipher decides
//! which: expand a candidate to a state, take its first block, and it must turn
//! our object's first bytes into `fLaC` (§88, §90).
//!
//! The offsets are per client build, so this is pinned with the version pin in
//! [`crate::net::CLIENT_VERSION`] and needs its own measurement round when
//! Spotify ships a new one.

use crate::{Error, Result, keystream, state};
use crate::{hex_decode, net};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::Duration;

/// Where the record dispatcher sits in the client image (build 1.2.95.453).
const DISPATCH_AT: u64 = 0x22cd8c0;
/// Timings. The breakpoint needs a moment to be in place; the record itself is
/// built within a second of playback, so a window that keeps checking is worth
/// more than one long wait at the end.
const SETTLE_S: u64 = 3;
const POLL: Duration = Duration::from_secs(2);
const WINDOW_S: u64 = 45;
/// When nothing has matched by these moments, ask the client again: a client
/// that was already playing something else does not always take the first URI.
const NUDGE_AT: [u64; 2] = [12, 28];

/// Take the record for `track` from one play, prove it against `fid`, and keep
/// the 24-byte key it carries. `want` is what the object's plaintext starts
/// with, so the proof needs no state of its own.
pub fn take(track: &str, fid: &str, want: &[u8], prefer: &[u64]) -> Result<()> {
    let pid = crate::client::client_pid()
        .ok_or_else(|| Error::new("the client is not running, so there is no record to catch"))?;
    // The proof needs the object's first bytes, and asking for them once is
    // enough for the whole window.
    let head = net::range_head_any(fid, 16, prefer)?;
    let n = want.len().min(head.len());
    let hits = scratch("hits");
    let script = write_script(&hits)?;
    let _ = std::fs::remove_file(&hits);
    // gdb's own words, kept: a hook that fires nothing is otherwise a silent
    // miss, and the reason (a refused attach, a bad breakpoint, no image base)
    // is the only thing that tells one kind of miss from another.
    let gdb_log = scratch("gdb.log");
    let log_file = std::fs::File::create(&gdb_log)
        .map_err(|e| Error::new(format!("{}: {e}", gdb_log.display())))?;
    // A record is built when playback *starts*: a client that is already
    // playing this track builds a second one only after a stop, so the pause
    // is part of the capture, not a courtesy.
    crate::client::stop_playback();
    let mut gdb = Command::new("gdb")
        .args(["-q", "-batch", "-p", &pid.to_string(), "-x"])
        .arg(&script)
        .args(["-ex", "continue"])
        .stdout(Stdio::null())
        .stderr(Stdio::from(log_file))
        .spawn()
        .map_err(|e| Error::new(format!("gdb: {e}")))?;
    std::thread::sleep(Duration::from_secs(SETTLE_S));
    crate::client::start(track)?;

    let started = std::time::Instant::now();
    let mut nudges = NUDGE_AT.into_iter();
    let mut next_nudge = nudges.next();
    let mut read = 0usize;
    let mut seen = 0usize;
    let mut key: Option<Vec<u8>> = None;
    while started.elapsed() < Duration::from_secs(WINDOW_S) {
        std::thread::sleep(POLL);
        if let Some(at) = next_nudge {
            if started.elapsed().as_secs() >= at {
                nudge(track);
                next_nudge = nudges.next();
            }
        }
        let text = std::fs::read_to_string(&hits).unwrap_or_default();
        for line in text.lines().skip(read) {
            let Some((_, tail)) = line.rsplit_once("in32=") else {
                continue;
            };
            let Some(raw) = hex_decode(tail.split_whitespace().next().unwrap_or("")) else {
                continue;
            };
            if raw.len() < 24 {
                continue;
            }
            seen += 1;
            if opens(&raw, &head, want, n) {
                key = Some(raw[..24].to_vec());
                break;
            }
        }
        read = text.lines().count();
        if key.is_some() {
            break;
        }
    }
    let _ = Command::new("kill")
        .args(["-INT", &gdb.id().to_string()])
        .status();
    let _ = gdb.kill();
    let _ = gdb.wait();
    let _ = std::fs::remove_file(&script);
    let _ = std::fs::remove_file(&hits);
    let playing = if key.is_none() {
        crate::client::now_playing()
    } else {
        String::new()
    };
    let key24 = key.ok_or_else(|| {
        Error::new(format!(
            "no record of {seen} opened {fid}: the client built none for this track{} [playing: {}]",
            gdb_tail(&gdb_log),
            playing
        ))
    })?;
    let _ = std::fs::remove_file(&gdb_log);
    let source = format!("recorded from one play ({track})");
    net::store_merge(fid, &[("key24", crate::hex(&key24)), ("source", source)])?;
    Ok(())
}

/// Whether one record's 24 or 28 bytes expand to a state that turns this
/// object's first bytes into the container's start. The cipher decides; the
/// length is only a guess at what the machine was handed.
fn opens(raw: &[u8], head: &[u8], want: &[u8], n: usize) -> bool {
    for len in [24usize, 28].into_iter().filter(|l| raw.len() >= *l) {
        let Some(state) = expand(&raw[..len]) else {
            continue;
        };
        let mut oracle = keystream::FirstBlock::new();
        let Some(ks) = oracle.open16(&state) else {
            continue;
        };
        if (0..n).all(|i| head[i] ^ ks[i] == want[i]) {
            return true;
        }
    }
    false
}

/// Ask the client for the track again, and restart it if it is already playing:
/// a record is built when playback starts, so a track that is already running
/// builds nothing new.
fn nudge(track: &str) {
    crate::client::stop_playback();
    let _ = crate::client::start(track);
    std::thread::sleep(Duration::from_secs(1));
}

/// The last few lines gdb wrote, for the error that says nothing was caught.
fn gdb_tail(path: &Path) -> String {
    let Ok(text) = std::fs::read_to_string(path) else {
        return String::new();
    };
    let lines: Vec<&str> = text
        .lines()
        .filter(|l| !l.trim().is_empty())
        .rev()
        .take(3)
        .collect();
    if lines.is_empty() {
        return String::new();
    }
    let mut out = String::from("\n  gdb: ");
    out.push_str(
        &lines
            .into_iter()
            .rev()
            .collect::<Vec<_>>()
            .join("\n  gdb: "),
    );
    out
}

/// One candidate, expanded. A wrong key makes the machine read outside its
/// image — a panic, not an error — so each try is caught.
fn expand(input: &[u8]) -> Option<Vec<u8>> {
    let quiet = std::panic::take_hook();
    std::panic::set_hook(Box::new(|_| {}));
    let got = std::panic::catch_unwind(|| state::expand_input(input));
    std::panic::set_hook(quiet);
    got.ok().and_then(|r| r.ok())
}

fn scratch(name: &str) -> PathBuf {
    std::env::temp_dir().join(format!("streamrip-{name}-{}", std::process::id()))
}

fn write_script(hits: &Path) -> Result<PathBuf> {
    let path = scratch("record.gdb");
    let script = SCRIPT
        .replace("@HITS@", &hits.display().to_string())
        .replace("@DISPATCH@", &format!("{DISPATCH_AT:#x}"));
    std::fs::write(&path, script).map_err(|e| Error::new(format!("{}: {e}", path.display())))?;
    Ok(path)
}

/// The script gdb runs: find the image base, break on the dispatcher, and write
/// one line per record. `rsi` holds the 32 bytes; the byte at `rdi` says which
/// kind of round it was (1 is the one that carries a track's key).
const SCRIPT: &str = r#"set pagination off
set confirm off
set width 0
python
import gdb
PID = gdb.selected_inferior().pid
base = None
with open("/proc/%d/maps" % PID) as f:
    for line in f:
        p = line.split()
        if len(p) >= 6 and p[2] == "00000000" and p[5].endswith("/spotify"):
            base = int(p[0].split("-")[0], 16); break
if base is None:
    raise SystemExit("no image base")
LOG = open("@HITS@", "w", buffering=1)
class H(gdb.Breakpoint):
    def stop(self):
        try:
            inf = gdb.selected_inferior()
            rsi = int(gdb.parse_and_eval("$rsi"))
            raw = inf.read_memory(rsi, 32).tobytes()
        except Exception:
            return False
        LOG.write("HIT rsi=%#x in32=%s\n" % (rsi, raw.hex()))
        return False
H("*0x%x" % (base + @DISPATCH@))
end
"#;
