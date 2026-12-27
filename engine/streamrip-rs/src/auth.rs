//! Where our token comes from: our own file first, the old Go tool's second.
//!
//! Two shapes are read, and nothing here writes: `token.json` (ours, what
//! `streamrip login spotify` leaves behind) and `gospot/state.json` (the Go
//! tool's, so an install that had it keeps working without a new login). A
//! token is an access string plus the moment it was saved; anything else in
//! either file is ignored.
//!
//! The login itself is the Python app's: it holds the client id, the redirect
//! and the browser. This module only answers "what do we send".

use std::path::PathBuf;

use crate::Result;

// ------------------------------------------------------------------- token

/// One credential pair, with the shape of gospot's `state.json` alongside
/// (`access_token`, `refresh_token`, `saved_unix`, `username`).
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Token {
    pub access: String,
    pub refresh: String,
    pub saved: u64,
    /// Canonical account name; kept only, our chain does not ask for it.
    pub username: String,
}

// ------------------------------------------------------------ request bodies

// --------------------------------------------------------------------- json
//
// No serde: the answers are flat JSON with string and number fields, and this
// crate does that by hand elsewhere too (`net::token`, `store_field`).

/// The first field `"key"` from a JSON object, as a string or as a number.
pub fn json_field(raw: &str, key: &str) -> Option<String> {
    let pat = format!("\"{key}\"");
    let at = raw.find(&pat)?;
    let rest = &raw[at + pat.len()..];
    let colon = rest.find(':')?;
    let tail = rest[colon + 1..].trim_start();
    if let Some(v) = tail.strip_prefix('"') {
        let end = v.find('"')?;
        Some(v[..end].to_string())
    } else {
        let end = tail
            .find(|c: char| !c.is_ascii_digit())
            .unwrap_or(tail.len());
        if end == 0 {
            None
        } else {
            Some(tail[..end].to_string())
        }
    }
}

/// Reading what `to_json` wrote (and what gospot wrote: the same field names).
pub fn from_json(raw: &str) -> Option<Token> {
    let access = json_field(raw, "access_token")?;
    if access.is_empty() {
        return None;
    }
    Some(Token {
        access,
        refresh: json_field(raw, "refresh_token").unwrap_or_default(),
        saved: json_field(raw, "saved_unix")
            .and_then(|v| v.parse().ok())
            .unwrap_or(0),
        username: json_field(raw, "username").unwrap_or_default(),
    })
}

// -------------------------------------------------------------------- paths

fn data_dir() -> Result<PathBuf> {
    Ok(crate::net::home()?.join(".local/share/streamrip"))
}

/// `~/.local/share/streamrip/token.json` — our own store.
pub fn token_path() -> Result<PathBuf> {
    Ok(data_dir()?.join("token.json"))
}

/// `~/.config/gospot/state.json` — the old store (fallback, and as long as
/// gospot exists we keep it up to date after a refresh).
pub fn legacy_path() -> Result<PathBuf> {
    if let Some(dir) = std::env::var_os("XDG_CONFIG_HOME") {
        let dir = PathBuf::from(dir);
        if dir.is_absolute() {
            return Ok(dir.join("gospot/state.json"));
        }
    }
    Ok(crate::net::home()?.join(".config/gospot/state.json"))
}

/// Reading our own store.
pub fn load() -> Option<Token> {
    let raw = std::fs::read_to_string(token_path().ok()?).ok()?;
    from_json(&raw)
}

/// Reading the old gospot store.
pub fn load_legacy() -> Option<Token> {
    let raw = std::fs::read_to_string(legacy_path().ok()?).ok()?;
    from_json(&raw)
}

/// Where the pair came from (for the output and for writing back).
pub const SOURCE_OWN: &str = "token.json";
pub const SOURCE_LEGACY: &str = "gospot state.json";

/// The pair we would use, with the source alongside.
pub fn load_any() -> Option<(Token, &'static str)> {
    if let Some(t) = load() {
        if !t.access.is_empty() {
            return Some((t, SOURCE_OWN));
        }
    }
    load_legacy()
        .filter(|t| !t.access.is_empty())
        .map(|t| (t, SOURCE_LEGACY))
}

/// Only the access token, for `net::token()`.
pub fn access_token() -> Option<String> {
    load_any().map(|(t, _)| t.access)
}

// -------------------------------------------------------------------- http

// -------------------------------------------------------------- the pair screen

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_pair_without_access_token_is_not_a_pair() {
        assert!(from_json("{\"refresh_token\":\"AQAB\"}").is_none());
        assert!(from_json("{}").is_none());
        assert!(from_json("no json").is_none());
    }
}
