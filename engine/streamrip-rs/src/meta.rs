//! Track → file ids, format and bitrate: the `extended-metadata` call.
//!
//! This is the port of gospot's `audioFilesAndID` (`internal/spot/identity.go`)
//! and of `FormatName`/`AudioID` (`internal/spot/api.go`). Without this step
//! our chain only knew fids someone had already written down somewhere; now it
//! asks for them itself, the way the client does.
//!
//! ```text
//!   POST spclient.wg.spotify.com/extended-metadata/v0/extended-metadata
//!   Authorization: Bearer <our token>          (+ client-token, §54)
//!   body: 1 { 1: "NL", 2: "spotify" }
//!         2 { 1: "spotify:track:<id>", 2 { 1: 5 }, 2 { 1: 10 } }
//! ```
//!
//! The answer is a series of `Any` messages (`{ 1: type_url, 2: value }`);
//! the message whose type-url contains `AudioFiles` carries the file list:
//!
//! ```text
//!   AudioFilesExtensionResponse
//!     1[]  file: 1[0] { 1: file_id (20 B), 2: format }, 4[0]: bitrate
//!     4[0] audio_id (16 B)   <- the id the HLS playlists address on
//! ```
//!
//! We look the `Any` wrapper up recursively, just like gospot (depth ≤ 8),
//! because the service returns answers in different nestings.
//!
//! Fixture: `assets/extended_metadata.bin` is one real answer (recorded with
//! the `assets/` dump, see the test) — the parser is tested on that, not on
//! made-up bytes.

use std::path::PathBuf;

use crate::pb::{Val, bytes_of, fields, int_of, ld, vi};
use crate::{Error, Result};

pub const EXT_METADATA_URL: &str =
    "https://spclient.wg.spotify.com/extended-metadata/v0/extended-metadata";

/// The format numbers the client knows (same names as gospot's `FormatName`).
pub const FORMAT_FLAC24: u64 = 22;
pub const FORMAT_FLAC: u64 = 16;

// -------------------------------------------------------------------- the answer

/// One media variant of a track.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct AudioFile {
    pub format: u64,
    pub file_id: Vec<u8>,
    /// For completeness only: the chain picks on format, not on bitrate.
    pub bitrate: u64,
}

/// What we take from one extended-metadata answer.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Metadata {
    pub files: Vec<AudioFile>,
    /// The 16-byte `audio_id` that `sneaktables/v2/hls/4/<id>/master.m3u8`
    /// addresses (empty if the answer did not include it).
    pub audio_id: Vec<u8>,
}

impl AudioFile {
    /// The fid as 40 hex, the way the rest of the crate uses it.
    pub fn fid_hex(&self) -> String {
        crate::hex(&self.file_id)
    }
}

impl Metadata {
    /// The first variant with this format (the service delivers at most one).
    pub fn pick(&self, format: u64) -> Option<&AudioFile> {
        self.files.iter().find(|f| f.format == format)
    }
}

/// Find the `Any` message with `AudioFiles` in its type-url and return the value.
fn find_audio_files(buf: &[u8], depth: usize) -> Option<Vec<u8>> {
    if depth > 8 {
        return None;
    }
    let f = fields(buf);
    let mut type_url: Option<&[u8]> = None;
    let mut value: Option<&[u8]> = None;
    for (num, v) in &f {
        if let Val::Bytes(b) = v {
            if *num == 1 && crate::find(b, b"type.googleapis.com").is_some() {
                type_url = Some(b);
            } else if *num == 2 && type_url.is_some() {
                value = Some(b);
            }
        }
    }
    if let (Some(t), Some(v)) = (type_url, value) {
        if crate::find(t, b"AudioFiles").is_some() {
            return Some(v.to_vec());
        }
    }
    // No hit at this level: search one layer deeper.
    for (_, v) in &f {
        if let Val::Bytes(b) = v {
            if let Some(found) = find_audio_files(b, depth + 1) {
                return Some(found);
            }
        }
    }
    None
}

/// Reading the answer: file list + audio-id. Pure, so testable on the
/// recorded fixture.
pub fn parse_response(raw: &[u8]) -> Metadata {
    let mut out = Metadata::default();
    let Some(payload) = find_audio_files(raw, 0) else {
        return out;
    };
    let f = fields(&payload);
    if let Some(id) = bytes_of(&f, 4).into_iter().next() {
        if id.len() == 16 {
            out.audio_id = id.to_vec();
        }
    }
    for entry in bytes_of(&f, 1) {
        let e = fields(entry);
        let Some(audio) = bytes_of(&e, 1).into_iter().next() else {
            continue;
        };
        let a = fields(audio);
        let Some(fid) = bytes_of(&a, 1).into_iter().next() else {
            continue;
        };
        out.files.push(AudioFile {
            format: int_of(&a, 2).unwrap_or(0),
            file_id: fid.to_vec(),
            bitrate: int_of(&e, 4).unwrap_or(0),
        });
    }
    out
}

// -------------------------------------------------------------------- request

/// The request body. Pure: field 1 is the country header, field 2 the track
/// with two extension wishes (5 = AUDIO_FILES, 10 = what gospot asked as well).
pub fn request_body(track_uri: &str) -> Vec<u8> {
    let mut header = ld(1, b"NL");
    header.extend_from_slice(&ld(2, b"spotify"));
    let mut entity = ld(1, track_uri.as_bytes());
    entity.extend_from_slice(&ld(2, &vi(1, 5)));
    entity.extend_from_slice(&ld(2, &vi(1, 10)));
    let mut body = ld(1, &header);
    body.extend_from_slice(&ld(2, &entity));
    body
}

/// What the user types: a full uri, an open.spotify link or just
/// the 22-character track id.
pub fn track_uri(arg: &str) -> Result<String> {
    let t = arg.trim().trim_matches('"');
    let id = if let Some(rest) = t.strip_prefix("spotify:track:") {
        rest
    } else if t.starts_with("spotify:") {
        return Err(Error::new(format!(
            "not a track uri: {t} (only spotify:track:<id>)"
        )));
    } else if let Some(at) = t.find("/track/") {
        let rest = &t[at + "/track/".len()..];
        rest.split(['?', '/']).next().unwrap_or("")
    } else {
        t
    };
    let ok = id.len() == 22 && id.chars().all(|c| c.is_ascii_alphanumeric());
    if !ok {
        return Err(Error::new(format!(
            "not a track id: {:?} (22 base62 characters, or spotify:track:<id>)",
            id
        )));
    }
    Ok(format!("spotify:track:{id}"))
}

/// Where we keep answers: `~/.local/share/streamrip/meta/<id>.bin`.
fn cache_dir() -> Result<PathBuf> {
    Ok(crate::net::home()?.join(".local/share/streamrip/meta"))
}

fn cache_path(track_id: &str) -> Result<PathBuf> {
    Ok(cache_dir()?.join(format!("{track_id}.bin")))
}

fn cache_on() -> bool {
    std::env::var("STREAMRIP_META_CACHE")
        .map(|v| v != "0")
        .unwrap_or(true)
}

/// The raw answer: from the cache if we already asked for this track, otherwise
/// one POST. A track's file list does not change, so the cache does not go
/// stale (turn it off with `STREAMRIP_META_CACHE=0`).
pub fn raw_metadata(track: &str) -> Result<Vec<u8>> {
    let uri = track_uri(track)?;
    let id = uri.trim_start_matches("spotify:track:").to_string();
    if cache_on() {
        if let Ok(p) = cache_path(&id) {
            if let Ok(raw) = std::fs::read(&p) {
                if !raw.is_empty() {
                    return Ok(raw);
                }
            }
        }
    }
    let tok = crate::net::token()?;
    let body = request_body(&uri);
    // The same headers as the client (and gospot): app version, platform and
    // protobuf accept; a client token may come along (§54) and costs nothing.
    let ct = crate::net::client_token(false).unwrap_or_default();
    let headers = [
        format!("Authorization: Bearer {tok}"),
        format!("client-token: {ct}"),
        "spotify-app-version: 129500453".to_string(),
        "app-platform: Linux".to_string(),
        "Accept: application/x-protobuf".to_string(),
        "Content-Type: application/x-protobuf".to_string(),
    ];
    let (status, raw) = crate::net::post_file(EXT_METADATA_URL, &headers, &body, "meta")?;
    if status != 200 {
        return Err(Error::new(format!(
            "extended-metadata {status} for {uri}{}",
            if raw.is_empty() {
                String::new()
            } else {
                format!(
                    ": {}",
                    String::from_utf8_lossy(&raw[..raw.len().min(160)]).trim()
                )
            }
        )));
    }
    if let Ok(p) = cache_path(&id) {
        if let Some(dir) = p.parent() {
            let _ = std::fs::create_dir_all(dir);
        }
        let _ = std::fs::write(&p, &raw);
    }
    Ok(raw)
}

/// The file list + audio-id of a track (one request, then from the cache).
pub fn audio_files(track: &str) -> Result<Metadata> {
    let raw = raw_metadata(track)?;
    let meta = parse_response(&raw);
    if meta.files.is_empty() {
        return Err(Error::new(format!(
            "no AudioFiles in the answer for {track} ({} bytes)",
            raw.len()
        )));
    }
    Ok(meta)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The recorded answer (one real request, December 2026).
    fn fixture() -> Vec<u8> {
        std::fs::read(concat!(
            env!("CARGO_MANIFEST_DIR"),
            "/assets/extended_metadata.bin"
        ))
        .expect("assets/extended_metadata.bin")
    }

    #[test]
    fn the_request_body_is_the_measured_shape() {
        let b = request_body("spotify:track:1PVD8pnxk9bRaiBnGTJRA1");
        // field 1 = header { 1: "NL", 2: "spotify" } (13 bytes), field 2 = entity
        assert_eq!(&b[..2], &[0x0a, 0x0d]);
        assert_eq!(&b[2..4], &[0x0a, 0x02]);
        assert_eq!(&b[4..6], b"NL");
        assert_eq!(&b[6..8], &[0x12, 0x07]);
        assert_eq!(&b[8..15], b"spotify");
        let top = fields(&b);
        let header = fields(bytes_of(&top, 1)[0]);
        assert_eq!(bytes_of(&header, 1)[0], b"NL");
        assert_eq!(bytes_of(&header, 2)[0], b"spotify");
        let entity = fields(bytes_of(&top, 2)[0]);
        assert_eq!(
            std::str::from_utf8(bytes_of(&entity, 1)[0]).unwrap(),
            "spotify:track:1PVD8pnxk9bRaiBnGTJRA1"
        );
        // two extension wishes: 5 (AUDIO_FILES) and 10
        let wants: Vec<u64> = bytes_of(&entity, 2)
            .into_iter()
            .map(|e| int_of(&fields(e), 1).unwrap())
            .collect();
        assert_eq!(wants, vec![5, 10]);
    }

    #[test]
    fn a_track_argument_becomes_a_uri() {
        let want = "spotify:track:1PVD8pnxk9bRaiBnGTJRA1";
        assert_eq!(track_uri("1PVD8pnxk9bRaiBnGTJRA1").unwrap(), want);
        assert_eq!(track_uri(want).unwrap(), want);
        assert_eq!(
            track_uri("https://open.spotify.com/track/1PVD8pnxk9bRaiBnGTJRA1?si=x").unwrap(),
            want
        );
        assert_eq!(
            track_uri("  spotify:track:1PVD8pnxk9bRaiBnGTJRA1  ").unwrap(),
            want
        );
        assert!(track_uri("spotify:album:1PVD8pnxk9bRaiBnGTJRA1").is_err());
        assert!(track_uri("too-short").is_err());
    }

    #[test]
    fn the_recorded_answer_yields_the_files() {
        let meta = parse_response(&fixture());
        // The audio-id is 16 bytes, every fid 20 — otherwise this is the wrong
        // Any message and the rest of the chain does not add up.
        assert_eq!(meta.audio_id.len(), 16, "audio_id");
        assert!(!meta.files.is_empty(), "no files");
        for f in &meta.files {
            assert_eq!(f.file_id.len(), 20, "fid of {} bytes", f.file_id.len());
            assert!(f.bitrate > 0, "bitrate is missing for format {}", f.format);
        }
        // Lossless must be there: this is a premium account and an ordinary track.
        assert!(
            meta.pick(FORMAT_FLAC24).is_some() || meta.pick(FORMAT_FLAC).is_some(),
            "no lossless variant in {:?}",
            meta.files.iter().map(|f| f.format).collect::<Vec<_>>()
        );
    }

    #[test]
    fn a_messy_answer_is_not_a_panic() {
        assert_eq!(parse_response(b"").files.len(), 0);
        assert_eq!(parse_response(b"\xff\xff\xff").files.len(), 0);
        // An Any without AudioFiles in the type-url yields nothing.
        let mut any = ld(1, b"type.googleapis.com/spotify.Other");
        any.extend_from_slice(&ld(2, b"payload"));
        assert_eq!(parse_response(&any).files.len(), 0);
    }

    #[test]
    fn the_field_walker_keeps_repetition_and_order() {
        let mut buf = vi(1, 7);
        buf.extend_from_slice(&ld(2, b"a"));
        buf.extend_from_slice(&vi(1, 9));
        buf.extend_from_slice(&ld(2, b"bb"));
        let f = fields(&buf);
        assert_eq!(f.len(), 4);
        assert_eq!(int_of(&f, 1), Some(7));
        assert_eq!(bytes_of(&f, 2), vec![&b"a"[..], &b"bb"[..]]);
        // A truncated block stops the walker, it does not raise an error.
        assert_eq!(fields(&[0x0a, 0x09, 0x01]).len(), 0);
    }
}
