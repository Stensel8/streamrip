//! A Spotify track from the client's own bytes, in Rust — nothing else.
//!
//! The engine has two commands and one job. `capture` takes a track and finishes
//! it: resolve the file, get its key state (from the store, or from the running
//! client when it is playing that track), fetch the CDN object, XOR it with the
//! keystream and trim the client's chunk tail. `modern` runs the current build's
//! cipher on its own, on an audio key you already have.
//!
//! ```text
//!   fid ──resolve──► signed CDN URL ──GET──► ciphertext
//!                                              │
//!   state (744 B) ──chain──► keystream ────────┼──► XOR ──► FLAC ──► trim
//!        ▲                                     │
//!        └── store, or swept from the client ──┘
//! ```
//!
//! Everything is measured, not guessed: `state`, `chain`, `keystream` and `block`
//! reproduce the Go reference byte for byte and are pinned to live vectors (a
//! known key24 expands to the state the client kept on disk; a live derive
//! starts with the client's own bytes), `flac` trims where the stream ends, and
//! `modern` matches the 1.3.12 cipher's own state and first blocks.
//!
//! # The modules
//!
//! | module | what it owns |
//! |---|---|
//! | [`net`] | resolve, download, the key store, and `curl` as the transport (no dependencies) |
//! | [`scan`] | finding a live key state in the client's memory |
//! | [`record`] | one play, and the record the client builds for that track |
//! | [`auth`], [`session`] | the token we send, and the device id the client wants |
//! | [`meta`] | track → file ids, formats, bitrates (`extended-metadata`) |
//! | [`pb`] | protobuf by hand: the two readers and the two writers |
//! | [`policy`] | one HTTP status → what it means (retry, permanent, empty) |
//! | [`state`], [`vm`] | the 744-byte key state, and the interpreter that expands a key24 into it |
//! | [`chain`], [`keystream`], [`block`] | the cipher: d-chain, block loop, and its transcribed block function |
//! | [`modern`] | the 1.3.12 cipher, standalone: audio key in, keystream out |
//! | [`flac`] | where the FLAC stream in a chunk ends |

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
