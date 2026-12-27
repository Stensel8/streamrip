//! The two things the client sends that we did not: a device id and its session.
//!
//! `connect-state` wants a 40-hex device id, and the client keeps one in its
//! own session file. When that file is there we read its id; when it is not, a
//! fresh one is made and stored, so the id stays the same across runs — a new
//! id on every call looks like a new device to the other side.

use std::path::PathBuf;

use crate::net;
use crate::{Error, Result};

// ------------------------------------------------------------------ session

/// What we keep of a session: the device id we announced ourselves with, the
/// connection id of the dealer, and when that happened.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct SessionInfo {
    pub device_id: String,
    pub connection_id: String,
    pub ts: u64,
}

fn session_path() -> Result<PathBuf> {
    Ok(net::home()?.join(".local/share/streamrip/session"))
}

/// Reading what `session_text` wrote. Unknown lines are ignored, so that a file
/// from a later version is not immediately unreadable.
pub fn parse_session(raw: &str) -> Option<SessionInfo> {
    let (mut dev, mut cid, mut ts) = (String::new(), String::new(), 0u64);
    for line in raw.lines() {
        let mut it = line.split_whitespace();
        match (it.next(), it.next()) {
            (Some("device_id"), Some(v)) => dev = v.to_string(),
            (Some("connection_id"), Some(v)) => cid = v.to_string(),
            (Some("ts"), Some(v)) => ts = v.parse().unwrap_or(0),
            _ => {}
        }
    }
    if is_device_id(&dev) && !cid.is_empty() && ts > 0 {
        Some(SessionInfo {
            device_id: dev,
            connection_id: cid,
            ts,
        })
    } else {
        None
    }
}

/// The stored session, if there is one and it is still readable.
pub fn load() -> Option<SessionInfo> {
    let raw = std::fs::read_to_string(session_path().ok()?).ok()?;
    parse_session(&raw)
}

// ------------------------------------------------------------------ dealer

// ------------------------------------------------------------ connect-state

/// Is this a 40-character hex id (the shape the service accepts as device id)?
pub fn is_device_id(s: &str) -> bool {
    s.len() == 40 && s.bytes().all(|b| b.is_ascii_hexdigit())
}

/// A fresh device id from `/dev/urandom` (20 bytes -> 40 hex). The service
/// accepts an unknown id: §57 did the PUT with a random id and got 200.
/// `STREAMRIP_SESSION_DEVICE_ID` pins it for repeatability.
pub fn fresh_device_id() -> Result<String> {
    if let Ok(v) = std::env::var("STREAMRIP_SESSION_DEVICE_ID") {
        let v = v.trim().to_lowercase();
        if is_device_id(&v) {
            return Ok(v);
        }
        return Err(Error::new("STREAMRIP_SESSION_DEVICE_ID must be 40 hex"));
    }
    // `read` on /dev/urandom never runs dry; hence exactly 20 bytes.
    let mut buf = [0u8; 20];
    std::fs::File::open("/dev/urandom")
        .and_then(|mut f| {
            use std::io::Read;
            f.read_exact(&mut buf)
        })
        .map_err(|e| Error::new(format!("/dev/urandom: {e}")))?;
    Ok(crate::hex(&buf))
}

// -------------------------------------------------------------------- gzip
//
// `x-transfer-encoding: gzip` asks for a gzip member. We write a "stored"
// deflate member ourselves (no compression, but valid): header, one or more
// blocks, CRC-32 and ISIZE. That is ~25 lines, it is pure Rust (so testable
// without a subprocess) and every zlib reads it.

// ------------------------------------------------------------------ base64

// ------------------------------------------------------------------- curl
