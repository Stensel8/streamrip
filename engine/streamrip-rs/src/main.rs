use std::process::ExitCode;

// --- capture: the contract of the direct backend in the Python app --------------
//
// The app starts one program per track and reads its stderr: a line that
// consists entirely of digits is the *cumulative* count in bytes, every other
// line is the reason it failed (and then the exit code is non-zero). That is
// what this belongs to: on success only digits, on a refusal exactly one line.

/// The highest count we have reported. A reader watching the download grow may
/// see a count that the unpacked FLAC never reaches; never go back.
fn say_bytes(seen: &std::sync::atomic::AtomicU64, n: u64) {
    let before = seen.fetch_max(n, std::sync::atomic::Ordering::Relaxed);
    if n > before {
        eprintln!("{n}");
    }
}

/// Watches how the digits file grows while the download runs, so that the bar
/// in the app follows along instead of only jumping at the end.
fn watch_growth(
    path: std::path::PathBuf,
    seen: std::sync::Arc<std::sync::atomic::AtomicU64>,
    stop: std::sync::Arc<std::sync::atomic::AtomicBool>,
) -> std::thread::JoinHandle<()> {
    std::thread::spawn(move || {
        while !stop.load(std::sync::atomic::Ordering::Relaxed) {
            std::thread::sleep(std::time::Duration::from_millis(200));
            if let Ok(meta) = std::fs::metadata(&path) {
                say_bytes(&seen, meta.len());
            }
        }
    })
}

/// One track as FLAC at `out`: FLAC24 first, then FLAC16 — the same chain as
/// `track`, with a single target file instead of a directory.
fn capture(track: &str, out: &std::path::Path) -> std::result::Result<(), String> {
    use std::sync::Arc;
    use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};

    let meta = streamrip_rs::meta::audio_files(track).map_err(|e| e.to_string())?;
    if let Some(parent) = out.parent() {
        if !parent.as_os_str().is_empty() {
            std::fs::create_dir_all(parent).map_err(|e| format!("{}: {e}", parent.display()))?;
        }
    }
    // Why each lossless variant was turned down, in the order they were tried:
    // a track whose FLAC24 state is missing can still have a FLAC16 one, and the
    // line the app shows should name both instead of only the last (§237).
    let mut refused: Vec<String> = Vec::new();
    let mut played = false;
    for (format, name) in [
        (streamrip_rs::meta::FORMAT_FLAC24, "FLAC24"),
        (streamrip_rs::meta::FORMAT_FLAC, "FLAC16"),
    ] {
        let Some(pick) = meta.pick(format) else {
            continue;
        };
        let fid = pick.fid_hex();
        // The state comes from the store, or from the client playing this
        // track. Ask once, so the second variant does not start a second play.
        if let Err(e) = streamrip_rs::net::state_or_acquire(track, &fid, format, !played) {
            refused.push(format!("{name}: no state for fid {fid} ({e})"));
            continue;
        }
        played = true;
        let work =
            std::env::temp_dir().join(format!("streamrip-capture-{}-{format}", std::process::id()));
        let _ = std::fs::remove_dir_all(&work);
        let seen = Arc::new(AtomicU64::new(0));
        let stop = Arc::new(AtomicBool::new(false));
        let watcher = watch_growth(
            work.join(format!("{fid}.enc")),
            Arc::clone(&seen),
            Arc::clone(&stop),
        );
        let fetched = streamrip_rs::net::fetch_as(&fid, format, &work);
        stop.store(true, Ordering::Relaxed);
        let _ = watcher.join();
        match fetched {
            Ok((path, len)) => {
                std::fs::copy(&path, out).map_err(|e| format!("{}: {e}", out.display()))?;
                say_bytes(&seen, len);
                let _ = std::fs::remove_dir_all(&work);
                return Ok(());
            }
            Err(e) => {
                refused.push(format!("{name}: {e}"));
                let _ = std::fs::remove_dir_all(&work);
            }
        }
    }
    if refused.is_empty() {
        return Err("none of the lossless variants came through".to_string());
    }
    Err(refused.join("; "))
}

fn cmd_capture(args: &[String]) -> ExitCode {
    // The contract of the direct backend of the Python app, literally:
    //   streamrip-rs capture <track-uri|id> <seconds> <out.flac>
    // The app passes the duration (the contract of the Go tool); we do
    // nothing with it, because the download takes as long as it takes.
    let (Some(track), Some(_seconds), Some(out)) = (args.get(1), args.get(2), args.get(3)) else {
        eprintln!("usage: streamrip-rs capture <track-uri|id> <seconds> <out.flac>");
        return ExitCode::FAILURE;
    };
    match capture(track, std::path::Path::new(out)) {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("{e}");
            ExitCode::FAILURE
        }
    }
}

fn cmd_modern(args: &[String]) -> ExitCode {
    // `streamrip-rs modern <key-hex> [first] [count]` — the current
    // desktop build's cipher on its own: a 16-byte audio key in,
    // keystream out. No client running, no VM, no table blob: the four
    // round tables the client ships fold into one 256-byte S-box and a
    // handful of words (NOTES §189).
    let Some(key) = args.get(1).and_then(|k| streamrip_rs::hex_decode(k)) else {
        eprintln!("usage: streamrip-rs modern <key-hex> [first] [count]");
        return ExitCode::FAILURE;
    };
    if key.len() != streamrip_rs::modern::KEY_LEN {
        eprintln!(
            "modern: a key is {} bytes, not {}",
            streamrip_rs::modern::KEY_LEN,
            key.len()
        );
        return ExitCode::FAILURE;
    }
    let first: u64 = args.get(2).and_then(|v| v.parse().ok()).unwrap_or(0);
    let count: usize = args.get(3).and_then(|v| v.parse().ok()).unwrap_or(1);
    let state = streamrip_rs::modern::expand_key(&key);
    println!("state {}", streamrip_rs::hex(&state));
    for block in streamrip_rs::modern::keystream(&state, first, count).chunks(16) {
        println!("block {}", streamrip_rs::hex(block));
    }
    ExitCode::SUCCESS
}

/// Every state the captured bytes can expand to. Both the 24- and the 28-byte
/// candidate are tried: a wrong key makes the machine read outside its image,
/// which is a panic rather than an error, so the hook is muted and the panic is
/// caught — a capture must not die on candidate one (NOTES §90).
fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    match args.first().map(String::as_str) {
        Some("capture") => cmd_capture(&args),
        Some("modern") => cmd_modern(&args),
        _ => {
            eprintln!(
                "streamrip-rs {}\n\n\
                 commands:\n  \
                 capture <track> <seconds> <out.flac>   take one track and finish it\n  \
                 modern <key-hex> [first] [count]      the current build's cipher, on its own\n\n\
                 capture is the whole download: it finds the track's key material (from the\n\
                 store, or from the client when the client is playing that track), lets the\n\
                 cipher do its work, and trims the client's chunk tail. modern runs the\n\
                 cipher alone, on a key you already have.",
                env!("CARGO_PKG_VERSION")
            );
            ExitCode::FAILURE
        }
    }
}
