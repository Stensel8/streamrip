//! The network side: resolve, download, and the key store — `curl` does the
//! transport.
//!
//! The CDN answers `error code: 1010` to a user agent it does not know, so every
//! request carries the client's. The store is one JSON per file id under
//! `~/.local/share/streamrip/keys`; [`state_or_acquire`] fills in what is missing.

use std::path::{Path, PathBuf};
use std::process::Command;

use crate::pb::{bytes_of, fields, ld};
use crate::policy::{Outcome, classify};
use crate::{Error, Result, hex_decode};
use std::time::Duration;

pub const UA: &str = "Spotify/129500453 Linux/Unknown";
pub const RESOLVE_BASE: &str =
    "https://spclient.wg.spotify.com/storage-resolve/v2/files/audio/interactive/";
/// Where the proven fid → state pairs live (the same place the Go side uses).
pub const KEYS_DIR: &str = ".local/share/streamrip/keys";

pub(crate) fn home() -> Result<PathBuf> {
    std::env::var_os("HOME")
        .map(PathBuf::from)
        .ok_or_else(|| Error::new("HOME is not set"))
}

/// Write a private file (token.json, the session file, the old gospot state):
/// directory 0700, file 0600, and through a temporary file + rename so that a
/// crash never leaves half a file behind. `mode` on `open` only applies when
/// creating, so an existing file is explicitly tightened afterwards.
pub(crate) fn write_private(path: &Path, body: &str) -> Result<()> {
    use std::io::Write;
    use std::os::unix::fs::{OpenOptionsExt, PermissionsExt};
    if let Some(dir) = path.parent() {
        std::fs::create_dir_all(dir).map_err(|e| Error::new(format!("{}: {e}", dir.display())))?;
        let _ = std::fs::set_permissions(dir, std::fs::Permissions::from_mode(0o700));
    }
    let tmp = path.with_extension("tmp");
    {
        let mut f = std::fs::OpenOptions::new()
            .create(true)
            .write(true)
            .truncate(true)
            .mode(0o600)
            .open(&tmp)
            .map_err(|e| Error::new(format!("{}: {e}", tmp.display())))?;
        f.write_all(body.as_bytes())
            .map_err(|e| Error::new(format!("{}: {e}", tmp.display())))?;
        let _ = f.sync_all();
    }
    let _ = std::fs::set_permissions(&tmp, std::fs::Permissions::from_mode(0o600));
    std::fs::rename(&tmp, path).map_err(|e| Error::new(format!("{}: {e}", path.display())))
}

/// One reply, with the status and the headers included.
///
/// Until now `curl` threw the status away and every caller had to guess what
/// an empty body meant ("then it will be a 429"). With `-D -` and
/// `-w '\n%{http_code}'` we really read it: status, headers, body.
pub struct Reply {
    pub status: u16,
    pub headers: String,
    pub body: Vec<u8>,
}

fn find(hay: &[u8], needle: &[u8]) -> Option<usize> {
    hay.windows(needle.len()).position(|w| w == needle)
}

/// `curl` with our UA and its output unpacked: status, headers, body.
///
/// `max_time` is a ceiling, not a wait: a request that answers in 200 ms costs
/// 200 ms. The `-D -` / `-w` shape is what [`parse_reply`] unpacks.
fn curl_reply(args: &[&str], max_time: u32) -> Result<Reply> {
    let mut cmd = Command::new("curl");
    cmd.arg("-sS")
        .arg("--max-time")
        .arg(max_time.to_string())
        .arg("-A")
        .arg(UA)
        .arg("-D")
        .arg("-")
        .arg("-w")
        .arg("\n%{http_code}");
    for a in args {
        cmd.arg(a);
    }
    let out = cmd
        .output()
        .map_err(|e| Error::new(format!("cannot start curl: {e}")))?;
    // curl exit 22 = HTTP >= 400: that is a valid reply, not an error.
    let stderr = String::from_utf8_lossy(&out.stderr).trim().to_string();
    let raw = out.stdout;
    if !out.status.success() && raw.is_empty() {
        return Ok(Reply {
            status: 0,
            headers: String::new(),
            body: Vec::new(),
        });
    }
    let _ = stderr;
    Ok(parse_reply(&raw))
}

/// Unpacking the `curl -D - -w '\n%{http_code}'` output, separate from curl so
/// that every edge case can be covered by a test.
///
/// The shape is: headers, empty line, body, and then the newline that we added
/// ourselves with `-w` plus the status code. There is **no** `-f`, so curl's
/// exit 22 does not exist here: a 400 or 429 simply arrives as a reply.
fn parse_reply(raw: &[u8]) -> Reply {
    let nl = raw
        .iter()
        .rposition(|b| *b == b'\n')
        .map(|i| i + 1)
        .unwrap_or(0);
    let status = std::str::from_utf8(&raw[nl..])
        .ok()
        .and_then(|s| s.trim().parse::<u16>().ok())
        .unwrap_or(0);
    let head_and_body = &raw[..nl.saturating_sub(1)];
    let (headers, body) = match find(head_and_body, b"\r\n\r\n") {
        Some(at) => (
            String::from_utf8_lossy(&head_and_body[..at]).to_string(),
            head_and_body[at + 4..].to_vec(),
        ),
        None => (String::new(), head_and_body.to_vec()),
    };
    Reply {
        status,
        headers,
        body,
    }
}

#[cfg(test)]
mod reply_tests {
    use super::*;

    fn raw(head: &str, body: &[u8], status: u16) -> Vec<u8> {
        let mut v = head.as_bytes().to_vec();
        v.extend_from_slice(body);
        v.push(b'\n');
        v.extend_from_slice(status.to_string().as_bytes());
        v
    }

    /// The body is binary protobuf and may come back byte for byte, also with
    /// a 0x0a or a 0x0d in it.
    #[test]
    fn a_key_reply_survives_the_split() {
        // field 1 (16-byte key, with a 0x0a and a 0x0d in it) + field 2 (4-byte tail)
        let mut body = vec![0x0a, 0x10];
        body.extend_from_slice(&[
            0x0d, 0x0a, 0x00, 0xff, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12,
        ]);
        body.extend_from_slice(&[0x12, 0x04, 1, 2, 3, 4]);
        let r = parse_reply(&raw(
            "HTTP/2 200\r\ncontent-type: application/protobuf\r\n\r\n",
            &body,
            200,
        ));
        assert_eq!(r.status, 200);
        assert_eq!(r.body, body);
        assert_eq!(classify(r.status, r.body.len()), Outcome::Ok);
        let f = fields(&r.body);
        let one = bytes_of(&f, 1);
        assert_eq!(one.first().map(|v| v.len()), Some(16));
        assert_eq!(one.first().map(|v| v[0]), Some(0x0d));
        assert_eq!(bytes_of(&f, 2).first().copied(), Some(&[1u8, 2, 3, 4][..]));
    }

    /// An empty reply without a status (curl dropped out) is "suspicious", not
    /// "succeeded" and not "permanent".
    #[test]
    fn no_reply_at_all_is_transient() {
        let r = parse_reply(b"");
        assert_eq!(r.status, 0);
        assert_eq!(classify(r.status, r.body.len()), Outcome::Transient);
    }
}

/// Our own access token, in this order:
///
/// 1. `$STREAMRIP_TOKEN` (handy for one measurement without writing anything),
/// 2. `~/.local/share/streamrip/token.json` — our own store since the
///    login/refresh gate (`auth.rs`),
/// 3. `~/.config/gospot/state.json` — the old tool, as a fallback, so that
///    nothing breaks before gospot is gone.
pub fn token() -> Result<String> {
    if let Ok(t) = std::env::var("STREAMRIP_TOKEN") {
        let t = t.trim().to_string();
        if !t.is_empty() {
            return Ok(t);
        }
    }
    if let Some(t) = crate::auth::access_token() {
        return Ok(t);
    }
    Err(Error::new(
        "no access token: `streamrip-rs login`, $STREAMRIP_TOKEN, \
         ~/.local/share/streamrip/token.json or ~/.config/gospot/state.json",
    ))
}

/// One `https://…` URL that starts at `at`: where it ends and the URL itself.
fn take_url(raw: &[u8], at: usize) -> Option<(usize, String)> {
    let mut end = at;
    while end < raw.len() {
        let b = raw[end];
        let ok = b.is_ascii_alphanumeric()
            || matches!(
                b,
                b':' | b'/' | b'?' | b'&' | b'=' | b'.' | b'_' | b'-' | b'+' | b'%' | b'~'
            );
        if !ok {
            break;
        }
        end += 1;
    }
    std::str::from_utf8(&raw[at..end])
        .ok()
        .map(str::to_string)
        .map(|url| (end, url))
}

/// Every `https://…` in the protobuf reply from storage-resolve, in the order
/// the service wrote them. The reply carries one per CDN host (a Cloudflare host
/// and a Google one, as measured): a host that is unreachable from here is not a
/// failed download when the next one answers.
fn urls_from_resolve(raw: &[u8]) -> Vec<String> {
    let mut urls: Vec<String> = Vec::new();
    let mut at = 0;
    while let Some(found) = raw
        .get(at..)
        .and_then(|rest| rest.windows(8).position(|w| w == b"https://"))
    {
        let start = at + found;
        let Some((end, url)) = take_url(raw, start) else {
            break;
        };
        if !urls.contains(&url) {
            urls.push(url);
        }
        at = end.max(start + 8);
    }
    urls
}

/// The signed CDN URLs for one fid at an explicit format: 22 = FLAC24 (what
/// `resolve` works with) and 16 = FLAC16. The path carries the format and the
/// service uses it as a hint; gospot did the same (`StorageResolve`).
///
/// The answer lists one URL per CDN host, so the caller can fall through to the
/// next host instead of giving up on the first one that will not answer.
pub fn resolve_urls(fid: &str, format: u64) -> Result<Vec<String>> {
    let tok = token()?;
    let url = format!("{RESOLVE_BASE}{format}/{fid}?product=0&country=NL");
    let auth = format!("Authorization: Bearer {tok}");
    let rep = curl_reply(&["-H", &auth, &url], 600)?;
    match classify(rep.status, rep.body.len()) {
        Outcome::Ok => {
            let urls = urls_from_resolve(&rep.body);
            if urls.is_empty() {
                return Err(Error::new(format!(
                    "no URL in the resolve answer (HTTP {})",
                    rep.status
                )));
            }
            Ok(urls)
        }
        outcome => Err(Error::new(format!(
            "resolve refused: HTTP {} ({outcome:?}, {} B)",
            rep.status,
            rep.body.len()
        ))),
    }
}

/// The first URL the resolve endpoint hands back, for the callers that only
/// want one (the range reads, which need a single answer to a single range).
pub fn resolve_as(fid: &str, format: u64) -> Result<String> {
    resolve_urls(fid, format)?
        .into_iter()
        .next()
        .ok_or_else(|| Error::new("no URL in the resolve answer"))
}

/// The first `n` bytes of a URL that is already resolved.
pub fn range_at(url: &str, n: usize) -> Result<Vec<u8>> {
    let range = format!("Range: bytes=0-{}", n.saturating_sub(1));
    let rep = curl_reply(&["-H", &range, url], 600)?;
    if !(200..=299).contains(&rep.status) {
        return Err(Error::new(format!(
            "range refused: HTTP {} ({} B)",
            rep.status,
            rep.body.len()
        )));
    }
    if rep.body.len() < n {
        return Err(Error::new(format!(
            "range gave {} bytes, wanted {n}",
            rep.body.len()
        )));
    }
    Ok(rep.body[..n].to_vec())
}

/// The first `n` bytes of a file id, at the formats the caller expects first: a
/// resolve for a lossless format answers with the lossless CDN host, and a Range
/// on that host for an Ogg file id is a 404. So the caller names the order, and a
/// 404 costs nothing.
pub fn range_head_any(fid: &str, n: usize, prefer: &[u64]) -> Result<Vec<u8>> {
    let mut first: Option<Error> = None;
    let mut order: Vec<u64> = prefer.to_vec();
    for format in [22u64, 16, 2, 1, 0] {
        if !order.contains(&format) {
            order.push(format);
        }
    }
    for format in order {
        match resolve_as(fid, format) {
            Ok(url) => match range_at(&url, n) {
                Ok(head) => return Ok(head),
                Err(e) => {
                    if first.is_none() {
                        first = Some(e);
                    }
                }
            },
            Err(e) => {
                if first.is_none() {
                    first = Some(e);
                }
            }
        }
    }
    Err(first.unwrap_or_else(|| Error::new(format!("{fid}: no format resolved"))))
}

/// One object from the CDN straight to disk. Keeps the status: a 401 there used
/// to look like "empty", and a 403 like a wrong state.
pub fn download(url: &str, dest: &Path) -> Result<u64> {
    if let Some(dir) = dest.parent() {
        std::fs::create_dir_all(dir).map_err(|e| Error::new(format!("{}: {e}", dir.display())))?;
    }
    let part = part_of(dest);
    let mut last = String::from("the CDN was not asked");
    for attempt in 1..=DOWNLOAD_TRIES {
        let have = size_of(&part);
        let out = curl_to(url, &part, have > 0)
            .map_err(|e| Error::new(format!("cannot start curl: {e}")))?;
        let status: u16 = String::from_utf8_lossy(&out.stdout)
            .trim()
            .parse()
            .unwrap_or(0);
        let len = size_of(&part);
        if out.status.success() && (200..=299).contains(&status) && len > 0 {
            std::fs::rename(&part, dest)
                .map_err(|e| Error::new(format!("{}: {e}", dest.display())))?;
            return Ok(len);
        }
        // A server that will not continue a file (416, or a full answer to a
        // range request) gets one clean run instead of a stuck half file.
        if have > 0 && (status == 416 || status == 200) {
            let _ = std::fs::remove_file(&part);
            last = format!("it would not continue the file (HTTP {status})");
            continue;
        }
        match crate::policy::classify(status, len as usize) {
            crate::policy::Outcome::Ok => {
                // curl's exit says the body stopped early: keep the bytes and ask
                // for the rest.
                last = format!("the body stopped after {len} B");
            }
            crate::policy::Outcome::Transient | crate::policy::Outcome::Quota { .. } => {
                last = format!("HTTP {status}");
            }
            _ => {
                let _ = std::fs::remove_file(&part);
                return Err(Error::new(format!(
                    "CDN answered HTTP {status} ({len} B): {}",
                    &url[..url.len().min(80)]
                )));
            }
        }
        std::thread::sleep(std::time::Duration::from_millis(500 * attempt as u64));
    }
    Err(Error::new(format!(
        "CDN did not finish the file after {DOWNLOAD_TRIES} tries ({last}): {}",
        &url[..url.len().min(80)]
    )))
}

/// How many times one CDN URL is asked before the caller tries the next one.
const DOWNLOAD_TRIES: u32 = 3;

/// Where an unfinished download waits: beside the file it will become, so the
/// next try (and the next host) continues instead of starting over.
fn part_of(dest: &Path) -> PathBuf {
    let mut name = dest.as_os_str().to_owned();
    name.push(".part");
    PathBuf::from(name)
}

fn size_of(path: &Path) -> u64 {
    std::fs::metadata(path).map(|m| m.len()).unwrap_or(0)
}

/// One `curl` to `url`, continuing `part` when it already has bytes.
fn curl_to(url: &str, part: &Path, resume: bool) -> std::io::Result<std::process::Output> {
    let mut cmd = Command::new("curl");
    cmd.args([
        "-sS",
        "--max-time",
        "600",
        "--connect-timeout",
        "10",
        "-A",
        UA,
    ]);
    if resume {
        cmd.args(["-C", "-"]);
    }
    cmd.arg("-o")
        .arg(part)
        .arg("-w")
        .arg("%{http_code}")
        .arg(url)
        .output()
}

/// The whole chain for one file id whose state is already stored: resolve ->
/// CDN -> keystream -> FLAC. Returns the FLAC path and its length.
pub fn fetch_as(fid: &str, format: u64, dir: &Path) -> Result<(PathBuf, u64)> {
    let state = state_for(fid)?;
    let urls = resolve_urls(fid, format)?;
    std::fs::create_dir_all(dir).map_err(|e| Error::new(format!("{}: {e}", dir.display())))?;
    let enc = dir.join(format!("{fid}.enc"));
    // One host at a time, in the order the service listed them: a CDN that
    // answers 404 or drops the connection here is not the end of the download.
    let mut refused: Option<Error> = None;
    for url in &urls {
        match download(url, &enc) {
            Ok(_) => {
                refused = None;
                break;
            }
            Err(e) => refused = Some(e),
        }
    }
    if let Some(e) = refused {
        return Err(e);
    }
    let mut raw = std::fs::read(&enc).map_err(|e| Error::new(format!("{}: {e}", enc.display())))?;
    // In place: the file is the ciphertext, so one buffer is enough for the
    // whole path instead of a copy beside it.
    crate::keystream::xor_state(&state, &mut raw)?;
    // The CDN object is the ciphertext: the magic only appears after the
    // keystream. No magic here means the state does not belong to this fid —
    // that is a different verdict from a refused request, so say so.
    if raw.len() < 4 || &raw[..4] != b"fLaC" {
        return Err(Error::new(format!(
            "{fid}: not a FLAC after decryption ({} B): the state does not belong to this fid",
            raw.len()
        )));
    }
    let end = crate::flac::stream_end(&raw)?.min(raw.len());
    let out = dir.join(format!("{fid}.flac"));
    std::fs::write(&out, &raw[..end]).map_err(|e| Error::new(format!("{}: {e}", out.display())))?;
    Ok((out, end as u64))
}

// --- the key store: one JSON per file id ------------------------------------

fn store_path(fid: &str) -> Result<PathBuf> {
    Ok(home()?.join(KEYS_DIR).join(format!("{fid}.json")))
}

/// Every field of one store entry, in file order. The file is a flat JSON
/// object of strings, so a line reader is enough and nothing else is needed.
fn store_fields(fid: &str) -> Vec<(String, String)> {
    let Ok(raw) = std::fs::read_to_string(store_path(fid).unwrap_or_default()) else {
        return Vec::new();
    };
    let mut out = Vec::new();
    for line in raw.lines() {
        let line = line.trim().trim_end_matches(',').trim();
        let Some(rest) = line.strip_prefix('"') else {
            continue;
        };
        let Some((key, tail)) = rest.split_once('"') else {
            continue;
        };
        let Some((_, value)) = tail.split_once(':') else {
            continue;
        };
        out.push((key.to_string(), value.trim().trim_matches('"').to_string()));
    }
    out
}

/// One field of the store entry for `fid`, if it is there.
pub fn store_field(fid: &str, key: &str) -> Option<String> {
    store_fields(fid)
        .into_iter()
        .find(|(k, _)| k == key)
        .map(|(_, v)| v)
}

/// Merge fields into the store entry (keeping the ones we do not touch) and
/// write it back privately.
pub fn store_merge(fid: &str, pairs: &[(&str, String)]) -> Result<()> {
    let mut fields = store_fields(fid);
    for (key, value) in pairs {
        match fields.iter_mut().find(|(k, _)| k == key) {
            Some(slot) => slot.1 = value.clone(),
            None => fields.push(((*key).to_string(), value.clone())),
        }
    }
    let mut body = String::from("{\n");
    for (i, (k, v)) in fields.iter().enumerate() {
        let comma = if i + 1 == fields.len() { "" } else { "," };
        body.push_str(&format!("  \"{k}\": \"{v}\"{comma}\n"));
    }
    body.push_str("}\n");
    write_private(&store_path(fid)?, &body)
}

/// The 744-byte state that opens this file id, from the store.
///
/// A store entry may hold either the state itself or the twenty-four bytes of key
/// material that produce it. The second form is nine hundred bytes lighter and is
/// what a live capture yields most often, so it is expanded here rather than
/// treated as a different kind of knowledge: `expand_key24` is the client's own
/// machine, checked against states it kept.
pub fn state_for(fid: &str) -> Result<Vec<u8>> {
    if let Some(hex) = store_field(fid, "state") {
        return hex_decode(&hex)
            .ok_or_else(|| Error::new(format!("{fid}: the stored state is not hex")));
    }
    if let Some(hex) = store_field(fid, "key24") {
        let key24 = hex_decode(&hex)
            .ok_or_else(|| Error::new(format!("{fid}: the stored key24 is not hex")))?;
        return crate::state::expand_key24(&key24)
            .map_err(|e| Error::new(format!("{fid}: the stored key24 does not expand: {e}")));
    }
    Err(Error::new(format!("no state stored for {fid}")))
}

/// The state a track's file needs: from the store, or from the client.
///
/// A state already on disk costs nothing, so it wins. When there is none, the
/// client is swept once for it — free and silent, and it works whenever the
/// client has that track loaded. Only when that comes up empty and `may_play`
/// is set does the track get started in the client, which is the audible part:
/// a state appears in the client's memory while it downloads a track, and a track
/// nobody has played has no state anywhere.
pub fn state_or_acquire(track: &str, fid: &str, format: u64, may_play: bool) -> Result<Vec<u8>> {
    if let Ok(state) = state_for(fid) {
        return Ok(state);
    }
    // The container decides both what the plaintext starts with and which
    // format the object is resolved at.
    let (want, prefer): (&[u8], &[u64]) = match format {
        16 | 22 => (b"fLaC\0\0\0\x22", &[22, 16]),
        0..=2 => (b"OggS\0\x02\0\0\0\0", &[2, 1, 0]),
        _ => {
            return Err(Error::new(format!(
                "{fid}: no state stored, and format {format} is not one we sweep for"
            )));
        }
    };
    let pid = crate::client::client_pid().ok_or_else(|| {
        Error::new(format!(
            "{fid}: no state stored, and the client is not running"
        ))
    })?;
    let head = range_head_any(fid, 16, prefer)?;
    // A silent probe first, over a small part of the client's memory: a hit
    // costs a second, and a miss (the usual case for a track nobody played)
    // costs a second too instead of a full walk.
    if let Some((state, at)) = sweep_for_state(pid, &head, want, sweep_budget(PROBE_BYTES), false)?
    {
        return remember(fid, &state, &format!("swept at {at:#x}"));
    }
    if !may_play {
        return Err(Error::new("the client holds no state for it"));
    }
    // Start the track and keep sweeping while it plays: the state lives in the
    // client's memory for as long as the file is open, and a sweep costs nothing
    // but time. The breakpoint route comes after, because attaching a debugger can
    // take the client down with it — and then the play that was meant to build the
    // record never happens.
    crate::client::start(track)?;
    for attempt in 0..SWEEP_ROUNDS {
        std::thread::sleep(SWEEP_GAP);
        // The client is a program a user can close, and a sweep over a pid that
        // is gone says "/proc/<pid>/maps: no such file" — true, and useless.
        if crate::client::client_pid() != Some(pid) {
            return Err(Error::new(
                "the client exited while the track was starting, so no state could be read",
            ));
        }
        if let Some((state, at)) =
            sweep_for_state(pid, &head, want, sweep_budget(SWEEP_BYTES), true)?
        {
            return remember(fid, &state, &format!("swept at {at:#x} (round {attempt})"));
        }
    }
    // Nothing in memory: fall back to the one record the client builds while it
    // opens the file, and catch it at the dispatcher.
    crate::record::take(track, fid, want, prefer)?;
    state_for(fid)
}

/// How far the silent probe reaches before the client is asked to play. The
/// writable range is 755 MB here and a walk reads about 58 MB/s, so this is a
/// few seconds and a miss still leaves the track playable.
const PROBE_BYTES: u64 = 1 << 27;
/// How long the sweep keeps looking after the track has been started, and how
/// much of the client's memory each round may walk. Eight rounds of a second
/// cover the moment the client opens the file, and the wider walk takes the
/// arenas a whole.
const SWEEP_ROUNDS: usize = 6;
const SWEEP_GAP: Duration = Duration::from_millis(800);
const SWEEP_BYTES: u64 = 1 << 28;

/// A sweep's ceiling, overridable for a machine where reading another process
/// is slow: `STREAMRIP_SWEEP_MAX` in bytes.
fn sweep_budget(default: u64) -> u64 {
    std::env::var("STREAMRIP_SWEEP_MAX")
        .ok()
        .and_then(|v| v.parse().ok())
        .unwrap_or(default)
}

/// One sweep of the client's memory, and the first state that proves itself.
fn sweep_for_state(
    pid: u32,
    head: &[u8],
    want: &[u8],
    limit: u64,
    wide: bool,
) -> Result<Option<(Vec<u8>, u64)>> {
    let hits = crate::scan::sweep_oracle(pid, head, limit, want, wide)
        .map_err(|e| Error::new(format!("the sweep failed: {e}")))?;
    Ok(hits.first().map(|h| (h.state.clone(), h.address)))
}

/// Store one state under its fid, and hand back what the store now says.
fn remember(fid: &str, state: &[u8], source: &str) -> Result<Vec<u8>> {
    store_merge(
        fid,
        &[("state", crate::hex(state)), ("source", source.to_string())],
    )?;
    state_for(fid)
}

// --- the client token (optional, exactly as the client does it) --------------

pub const CLIENT_ID: &str = "65b708073fc0480ea92a077233ca87bd";
/// The desktop build string. Not verified against the token service: a wrong
/// value costs a 400 and no header, which the key request survives.
/// The desktop build this engine speaks for. A newer client is not
/// automatically compatible: the derive changed between 1.2.95 and 1.3.12, so a
/// bump needs its own measurement round before this pin moves.
pub const CLIENT_VERSION: &str = "1.2.95.453";

/// `ClientDataRequest`: what a fresh client sends to the token service. The
/// shape is measured (189 bytes from the client); `uname` is
/// (sysname, release, version, machine).
pub fn client_data_request(device_id: &str, uname: &(String, String, String, String)) -> Vec<u8> {
    let linux = {
        let mut m = ld(1, uname.0.as_bytes());
        m.extend_from_slice(&ld(2, uname.1.as_bytes()));
        m.extend_from_slice(&ld(3, uname.2.as_bytes()));
        m.extend_from_slice(&ld(4, uname.3.as_bytes()));
        m
    };
    let platform = ld(5, &linux);
    let sdk = {
        let mut m = ld(1, &platform);
        m.extend_from_slice(&ld(2, device_id.as_bytes()));
        m
    };
    let client_data = {
        let mut m = ld(1, CLIENT_VERSION.as_bytes());
        m.extend_from_slice(&ld(2, CLIENT_ID.as_bytes()));
        m.extend_from_slice(&ld(3, &sdk));
        m
    };
    // request_type = 1 (REQUEST_CLIENT_DATA_REQUEST), as a big-endian 64-bit
    let mut out = ld(1, &1u64.to_be_bytes());
    out.extend_from_slice(&ld(2, &client_data));
    out
}

fn client_token_path() -> Result<PathBuf> {
    Ok(home()?.join(".local/share/streamrip/client_token"))
}

fn client_token_cached() -> Option<(String, u64)> {
    let raw = std::fs::read_to_string(client_token_path().ok()?).ok()?;
    let (mut tok, mut exp) = (String::new(), 0u64);
    for line in raw.lines() {
        let mut it = line.splitn(2, ' ');
        match (it.next(), it.next()) {
            (Some("token"), Some(v)) => tok = v.trim().to_string(),
            (Some("expires"), Some(v)) => exp = v.trim().parse().unwrap_or(0),
            _ => {}
        }
    }
    if tok.is_empty() || exp == 0 {
        return None;
    }
    Some((tok, exp))
}

/// The `client-token` header the desktop client sends on every request. Optional:
/// when minting fails the header is left out, which costs a little headroom and
/// nothing else.
pub fn client_token(force: bool) -> Result<String> {
    let now = now_s();
    if !force {
        if let Some((tok, exp)) = client_token_cached() {
            if exp > now + 3600 {
                return Ok(tok);
            }
        }
    }
    let device = crate::session::load()
        .map(|s| s.device_id)
        .or_else(|| crate::session::fresh_device_id().ok())
        .ok_or_else(|| Error::new("no device id for the client token"))?;
    let body = client_data_request(&device, &uname());
    let path = body_path("clienttoken")?;
    write_private_bytes(&path, &body)?;
    let rep = curl_reply(
        &[
            "-X",
            "POST",
            "-H",
            "Content-Type: application/x-www-form-urlencoded",
            "-H",
            "App-Platform: Linux",
            "--data-binary",
            &format!("@{}", path.display()),
            "https://clienttoken.spotify.com/v1/clienttoken",
        ],
        30,
    );
    let _ = std::fs::remove_file(&path);
    let rep = rep?;
    // The answer is `{ 2: granted_token { 1: token, 2: ttl } }`, and the ttl
    // arrives as a little-endian varint block.
    let outer = fields(&rep.body);
    let granted = bytes_of(&outer, 2)
        .into_iter()
        .next()
        .map(fields)
        .ok_or_else(|| {
            Error::new(format!(
                "no granted_token (HTTP {}, {} B)",
                rep.status,
                rep.body.len()
            ))
        })?;
    let token = bytes_of(&granted, 1)
        .into_iter()
        .next()
        .map(|b| String::from_utf8_lossy(b).to_string())
        .filter(|t| !t.is_empty())
        .ok_or_else(|| Error::new("granted_token without a token"))?;
    let ttl = bytes_of(&granted, 2)
        .into_iter()
        .next()
        .map(|b| {
            let mut v: u64 = 0;
            for (i, byte) in b.iter().enumerate().take(8) {
                v |= (*byte as u64) << (8 * i);
            }
            v
        })
        .unwrap_or(0);
    let expires = now + ttl.max(60);
    write_private(
        &client_token_path()?,
        &format!("token {token}\nexpires {expires}\n"),
    )?;
    Ok(token)
}

/// (sysname, release, version, machine) of this machine, for the token request.
fn uname() -> (String, String, String, String) {
    let mut out = (
        "Linux".to_string(),
        String::new(),
        String::new(),
        std::env::consts::ARCH.to_string(),
    );
    if let Ok(o) = Command::new("uname").arg("-srvm").output() {
        if let Ok(text) = String::from_utf8(o.stdout) {
            let mut it = text.split_whitespace();
            if let Some(v) = it.next() {
                out.0 = v.to_string();
            }
            if let Some(v) = it.next() {
                out.1 = v.to_string();
            }
            if let Some(v) = it.next() {
                out.2 = v.to_string();
            }
            if let Some(v) = it.next() {
                out.3 = v.to_string();
            }
        }
    }
    out
}

// --- the key request --------------------------------------------------------

/// `curl` with the body from a file and the answer in a file: `(status, body)`.
/// The body never goes on the command line, where a NUL or a length would hurt,
/// and a 4xx comes back as a status rather than an error.
pub fn post_file(url: &str, headers: &[String], body: &[u8], tag: &str) -> Result<(u32, Vec<u8>)> {
    let req = body_path(tag)?;
    write_private_bytes(&req, body)?;
    let at = format!("@{}", req.display());
    let mut args = vec!["--data-binary", at.as_str(), url];
    for h in headers {
        args.insert(0, h);
        args.insert(0, "-H");
    }
    let rep = curl_reply(&args, 30);
    let _ = std::fs::remove_file(&req);
    let rep = rep?;
    if rep.status == 0 {
        return Err(Error::new(format!("{url}: no answer at all")));
    }
    Ok((rep.status as u32, rep.body))
}

fn body_path(tag: &str) -> Result<PathBuf> {
    Ok(key_state_path()?
        .parent()
        .map(|d| d.to_path_buf())
        .unwrap_or_else(|| PathBuf::from("."))
        .join(format!("{tag}-{}.bin", std::process::id())))
}

fn write_private_bytes(path: &std::path::Path, body: &[u8]) -> Result<()> {
    use std::io::Write;
    use std::os::unix::fs::{OpenOptionsExt, PermissionsExt};
    if let Some(dir) = path.parent() {
        std::fs::create_dir_all(dir).map_err(|e| Error::new(format!("{}: {e}", dir.display())))?;
        let _ = std::fs::set_permissions(dir, std::fs::Permissions::from_mode(0o700));
    }
    let mut f = std::fs::OpenOptions::new()
        .create(true)
        .write(true)
        .truncate(true)
        .mode(0o600)
        .open(path)
        .map_err(|e| Error::new(format!("{}: {e}", path.display())))?;
    f.write_all(body)
        .map_err(|e| Error::new(format!("{}: {e}", path.display())))
}

/// Where a request body waits for curl, beside the other per-user files.
fn key_state_path() -> Result<PathBuf> {
    Ok(home()?.join(".local/share/streamrip/key_state"))
}

pub(crate) fn now_s() -> u64 {
    std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::hex;

    #[test]
    fn url_from_a_real_resolve_answer() {
        // Protobuf shape of the reply: a few fields and then the URL.
        let mut raw = vec![0x0a, 0x08, b'a', b'u', b'd', b'i', b'o', 0x00, 0x01, 0x02];
        raw.extend_from_slice(b"\x12\x91\x01https://audio-cf-l.spotifycdn.com/audio/ab?verify=1-2");
        let urls = urls_from_resolve(&raw);
        assert_eq!(
            urls,
            ["https://audio-cf-l.spotifycdn.com/audio/ab?verify=1-2"]
        );
    }

    #[test]
    fn no_url_is_no_url() {
        assert!(urls_from_resolve(b"\x0a\x04nope").is_empty());
    }

    #[test]
    fn both_cdn_hosts_come_out_in_order() {
        // The shape of a real answer: two hosts, one URL each, the lengths of
        // the protobuf fields around them, and the same url twice must not be
        // handed out twice.
        let mut raw: Vec<u8> = Vec::new();
        raw.extend_from_slice(b"\x08\x00\x12\x95\x01");
        raw.extend_from_slice(
            b"https://audio-cf-l.spotifycdn.com/audio/ab?verify=1-2%2F3\x12\x90\x01",
        );
        raw.extend_from_slice(b"https://audio-fa-l.spotifycdn.com/audio/ab?1_2");
        let urls = urls_from_resolve(&raw);
        assert_eq!(
            urls,
            [
                "https://audio-cf-l.spotifycdn.com/audio/ab?verify=1-2%2F3",
                "https://audio-fa-l.spotifycdn.com/audio/ab?1_2",
            ]
        );
        assert_eq!(urls_from_resolve(&raw).len(), 2);
    }

    #[test]
    fn key_response_gives_key_and_tail() {
        // From the same capture: the reply of 24 bytes.
        let raw: Vec<u8> = hex_decode("0a104479cd1ccb33edc29a64ec90fc0676ab12044fc6c623").unwrap();
        let f = fields(&raw);
        assert_eq!(hex(bytes_of(&f, 1)[0]), "4479cd1ccb33edc29a64ec90fc0676ab");
        assert_eq!(hex(bytes_of(&f, 2)[0]), "4fc6c623");
    }

    #[test]
    fn hex_and_classes() {
        assert_eq!(hex_decode("0aff").unwrap(), vec![0x0a, 0xff]);
        assert!(hex_decode("0af").is_none());
        assert!(hex_decode("zz").is_none());
    }
}

#[cfg(test)]
mod client_token_tests {
    use super::*;
    use crate::pb::vi;

    fn uname() -> (String, String, String, String) {
        (
            "Linux".into(),
            "7.3.8-1-cachyos".into(),
            "#1 SMP PREEMPT_DYNAMIC Sun, 06 Dec 2026".into(),
            "x86_64".into(),
        )
    }

    #[test]
    fn client_data_request_has_the_client_shape() {
        // Walking nested messages is the same three lines every time, so the
        // test says it once.
        fn inner(buf: &[u8], num: u32) -> Vec<u8> {
            bytes_of(&fields(buf), num)
                .first()
                .map(|b| b.to_vec())
                .unwrap_or_default()
        }
        let b = client_data_request("be3f2f9e003004d7333d36e2defd2b4de9cb00db", &uname());
        // request_type = 1 (REQUEST_CLIENT_DATA_REQUEST), varint wire -> big endian
        assert_eq!(inner(&b, 1), vec![0, 0, 0, 0, 0, 0, 0, 1]);
        let cd = inner(&b, 2);
        assert_eq!(String::from_utf8_lossy(&inner(&cd, 1)), CLIENT_VERSION);
        assert_eq!(String::from_utf8_lossy(&inner(&cd, 2)), CLIENT_ID);
        let sdk = inner(&cd, 3);
        assert_eq!(
            String::from_utf8_lossy(&inner(&sdk, 2)),
            "be3f2f9e003004d7333d36e2defd2b4de9cb00db"
        );
        let linux = inner(&inner(&sdk, 1), 5);
        assert_eq!(String::from_utf8_lossy(&inner(&linux, 1)), "Linux");
        assert_eq!(String::from_utf8_lossy(&inner(&linux, 4)), "x86_64");
    }

    #[test]
    fn request_length_is_in_the_measured_range() {
        // The client sent 189 bytes; our uname is a bit longer, so 190-240.
        let b = client_data_request("be3f2f9e003004d7333d36e2defd2b4de9cb00db", &uname());
        assert!(b.len() > 120 && b.len() < 260, "len {}", b.len());
    }

    #[test]
    fn varint_and_field_helpers_roundtrip() {
        let b = ld(3, b"abc");
        assert_eq!(bytes_of(&fields(&b), 3)[0], b"abc");
        assert_eq!(vi(1, 1), vec![0x08, 0x01]);
    }
}
