//! A Spotify track from the client's own bytes, in Rust.
//!
//! `capture <track> <seconds> <out>` resolves the file, gets its key (from the
//! store, or from the running client), fetches the object and writes the FLAC.
//! `modern` runs the current build's cipher on an audio key you already have.
//!
//! [`net`] speaks to the services and keeps the key store; [`state`] and [`vm`]
//! turn key material into a state; [`chain`], [`keystream`] and [`block`] are the
//! cipher; [`flac`] finds where the stream ends.

pub mod auth;
pub mod block;
pub mod chain;
pub mod client;
pub mod flac;
pub mod keystream;
pub mod meta;
pub mod modern;
pub mod net;
pub mod pb;
pub mod policy;
pub mod record;
pub mod scan;
pub mod session;
pub mod state;
pub mod vm;

/// Sizes that the chain is built on.
pub const STATE_LEN: usize = 744;
pub const KEY24_LEN: usize = 24;
pub const CHAIN_LEN: usize = 4 * 256;

/// Bytes as lowercase hex. One spelling of it, for the whole crate.
pub fn hex(bytes: &[u8]) -> String {
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

/// Where `needle` sits in `hay`, if it is in there at all.
pub fn find(hay: &[u8], needle: &[u8]) -> Option<usize> {
    if needle.is_empty() || hay.len() < needle.len() {
        return None;
    }
    hay.windows(needle.len()).position(|w| w == needle)
}

/// Hex back to bytes; `None` for an odd length or a character that is not hex.
pub fn hex_decode(s: &str) -> Option<Vec<u8>> {
    let s = s.trim();
    if !s.len().is_multiple_of(2) {
        return None;
    }
    let b = s.as_bytes();
    let mut out = Vec::with_capacity(b.len() / 2);
    for i in (0..b.len()).step_by(2) {
        let hi = (b[i] as char).to_digit(16)?;
        let lo = (b[i + 1] as char).to_digit(16)?;
        out.push((hi * 16 + lo) as u8);
    }
    Some(out)
}

/// The one error type the chain hands out.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Error(pub String);

impl std::fmt::Display for Error {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str(&self.0)
    }
}

impl std::error::Error for Error {}

impl Error {
    pub fn new(s: impl Into<String>) -> Self {
        Error(s.into())
    }
}

pub type Result<T> = std::result::Result<T, Error>;
