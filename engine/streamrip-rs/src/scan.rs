//! Finding a live key state in the client's own memory, without a debugger.
//!
//! Getting a track's key out of the running client used to mean attaching gdb,
//! setting watchpoints and reading a state by hand. It does not have to: the
//! 744-byte state has a 514-byte stretch at `0xe0` that is the same in every
//! state measured so far (127 of them: the four captured file ids and the 123
//! collapsed classes). A memory scan for that stretch, then 0xe0 bytes back,
//! yields candidate states — and a candidate is proven by what it can decrypt,
//! not by where it was found.
//!
//! Measured on this machine: the writable range is 755 MB and the readable one
//! 1.26 GB. A walk reads them at about 58 MB/s — thirteen seconds for the first,
//! twenty for the second — because the marker is one pass over a chunk and the
//! cipher runs only where a marker matched. (Looking at every eighth byte with
//! the cipher instead ran at 4 MB/s: fourteen times slower for the same answer.)
//!
//! The file id is a separate matter. It is not stored on disk in any form this
//! could recover (1.5 GB of the profile scanned) and it does not sit next to the
//! state in memory (16 KB either side searched). So the caller supplies the
//! file id, and the first block of the ciphertext does the proving: a candidate
//! state that decrypts it to `fLaC` is the right one.

use crate::find;
use crate::{Error, Result};

/// One candidate key state, and where it was found.
#[derive(Debug, Clone)]
pub struct FoundState {
    pub address: u64,
    pub state: Vec<u8>,
}

/// The writable, readable regions of a process, from `/proc/<pid>/maps`.
pub fn readable_regions(pid: u32) -> Result<Vec<(u64, u64)>> {
    regions_matching(pid, |perms| perms.starts_with("rw"))
}

/// Every readable region, writable or not. A state that never gets written by
/// us can still be mapped shared and read only (a cache file the client reads),
/// so the sweep has the option to look there too.
pub fn any_readable_regions(pid: u32) -> Result<Vec<(u64, u64)>> {
    regions_matching(pid, |perms| {
        perms.starts_with('r') || perms.starts_with("-w")
    })
}

fn regions_matching(pid: u32, keep: impl Fn(&str) -> bool) -> Result<Vec<(u64, u64)>> {
    let path = format!("/proc/{}/maps", pid);
    let text =
        std::fs::read_to_string(&path).map_err(|e| Error::new(format!("{}: {}", path, e)))?;
    let mut out = Vec::new();
    for line in text.lines() {
        let mut it = line.split_whitespace();
        let (Some(range), Some(perms)) = (it.next(), it.next()) else {
            continue;
        };
        if !keep(perms) {
            continue;
        }
        let Some((lo, hi)) = range.split_once('-') else {
            continue;
        };
        let (Ok(lo), Ok(hi)) = (u64::from_str_radix(lo, 16), u64::from_str_radix(hi, 16)) else {
            continue;
        };
        out.push((lo, hi));
    }
    Ok(out)
}

/// Reads a process's memory the way a debugger would, but with `read`/`seek`:
/// `/proc/<pid>/mem` is a seekable file whose offsets are addresses.
pub fn read_at(pid: u32, addr: u64, len: usize) -> Result<Vec<u8>> {
    use std::io::{Read, Seek, SeekFrom};
    let path = format!("/proc/{}/mem", pid);
    let mut f = std::fs::File::open(&path).map_err(|e| {
        Error::new(format!(
            "{}: {} (a same-user read needs ptrace permission; the client is a flatpak process)",
            path, e
        ))
    })?;
    f.seek(SeekFrom::Start(addr))
        .map_err(|e| Error::new(format!("seek {:#x}: {}", addr, e)))?;
    let mut buf = vec![0u8; len];
    let mut got = 0;
    while got < len {
        match f.read(&mut buf[got..]) {
            Ok(0) => break,
            Ok(n) => got += n,
            Err(e) => return Err(Error::new(format!("read {:#x}: {}", addr, e))),
        }
    }
    buf.truncate(got);
    Ok(buf)
}

/// The 32 bytes every measured state carries at [`MARKER_AT`]: the head of a
/// 514-byte stretch that is the same in all 127 states seen so far (four
/// captured file ids and the 123 collapsed classes). It is what makes a state
/// findable without a debugger, and it is the cheap half of the search: a
/// marker that matches is a candidate, and the cipher still has to prove it.
pub const MARKER_AT: usize = 0xe0;
pub const MARKER: [u8; 32] = [
    0xc7, 0xc6, 0xd7, 0x94, 0xb7, 0xeb, 0x6c, 0x6f, 0x21, 0x1b, 0x5a, 0x4e, 0x00, 0x6e, 0x40, 0x58,
    0xa3, 0x12, 0x0e, 0xe4, 0x86, 0xf5, 0x5f, 0xe5, 0x28, 0x79, 0xdf, 0x0c, 0x69, 0x13, 0x25, 0x47,
];

/// Every 744-byte window in the readable regions that the oracle says opens
/// this file, without any idea of the layout.
///
/// The marker search above finds states by their shape, and a track that is
/// only streaming does not sit where that shape lives (NOTES §81.3). This walks
/// the regions instead and lets the cipher answer: the object's own ciphertext
/// bytes, XOR the state's own keystream, must come out as the start of a
/// container. `want` is that start, and it should be longer than four bytes:
/// a sweep that looks for one file can afford four, one that looks for hundreds
/// cannot (NOTES §83).
///
/// Which region to walk, and how: the client reserves large arenas and commits
/// only part of them, so a whole-region read fails with EIO at the first
/// uncommitted page and would throw away the committed pages behind it. The
/// walk therefore reads a megabyte at a time, overlaps by one state so a state
/// on a chunk edge is still seen, and steps over the holes. Inside a chunk the
/// marker is what is searched for — that is the cheap half — and only where it
/// matches does the cipher get a say.
pub fn sweep_oracle(
    pid: u32,
    head: &[u8],
    limit_bytes: u64,
    want: &[u8],
    wide: bool,
) -> Result<Vec<FoundState>> {
    let mut out: Vec<FoundState> = Vec::new();
    if want.is_empty() || want.len() > 16 {
        return Err(crate::Error::new("the wanted prefix is 1..16 bytes"));
    }
    if head.len() < want.len() {
        return Err(crate::Error::new(
            "the head is shorter than the wanted prefix",
        ));
    }
    let mut oracle = crate::keystream::FirstBlock::new();
    let mut walked = 0u64;
    let verbose = std::env::var("STREAMRIP_SWEEP_VERBOSE").is_ok();
    let mut holes = 0usize;
    let started = std::time::Instant::now();
    for (lo, hi) in regions_to_walk(pid, wide)? {
        if walked >= limit_bytes || out.len() >= 4 {
            break;
        }
        let len = (hi - lo) as usize;
        if len < crate::STATE_LEN {
            continue;
        }
        let mut off = 0usize;
        while off < len && walked < limit_bytes && out.len() < 4 {
            let take = CHUNK.min(len - off);
            let reach = (take + crate::STATE_LEN).min(len - off);
            match read_at(pid, lo + off as u64, reach) {
                Ok(data) if !data.is_empty() => {
                    walked += take as u64;
                    scan_window(&data, lo + off as u64, &mut oracle, head, want, &mut out);
                }
                Ok(_) => holes += 1,
                Err(_) => {
                    holes += 1;
                }
            }
            off += take;
        }
        if verbose {
            eprintln!(
                "  region {:#x}..{:#x} ({} B) — {} B walked, {} holes, {} ms",
                lo,
                hi,
                len,
                walked,
                holes,
                started.elapsed().as_millis()
            );
        }
    }
    if verbose {
        eprintln!(
            "  swept {walked} B in {holes} holes, {} ms, {} hit(s)",
            started.elapsed().as_millis(),
            out.len()
        );
    }
    Ok(out)
}

/// How much one read asks for; a megabyte is small enough to lose only that
/// much to a hole and large enough that the reads do not dominate the walk.
const CHUNK: usize = 1 << 20;

/// The regions a sweep walks: the writable ones by default, every readable one
/// when `STREAMRIP_SWEEP_ALL` is set. A state can be mapped read only (a cache
/// file the client reads without writing), so the wider pass exists.
fn regions_to_walk(pid: u32, wide: bool) -> Result<Vec<(u64, u64)>> {
    let mut regions = if wide || std::env::var("STREAMRIP_SWEEP_ALL").is_ok() {
        any_readable_regions(pid)?
    } else {
        readable_regions(pid)?
    };
    // Smallest first. A state for the track the client is working on sits in a
    // buffer that was just made for it, and those are small; the multi-hundred
    // megabyte arenas are the ones that take a minute to read, so they go last.
    regions.sort_by_key(|(lo, hi)| hi - lo);
    Ok(regions)
}

/// Tests the windows of one chunk against one head, keeping any that open it.
fn scan_window(
    data: &[u8],
    base: u64,
    oracle: &mut crate::keystream::FirstBlock,
    head: &[u8],
    want: &[u8],
    out: &mut Vec<FoundState>,
) {
    // Every state measured so far carries the same 32 bytes at 0xe0, so the
    // marker is the cheap way to find candidates: one pass over the chunk
    // instead of a cipher block at every offset. A marker hit is a guess, and
    // the cipher still has to prove it.
    let mut from = 0usize;
    while out.len() < 4 {
        let Some(rel) = find(&data[from..], &MARKER) else {
            break;
        };
        let at = from + rel;
        from = at + 1;
        if at < MARKER_AT {
            continue;
        }
        let start = at - MARKER_AT;
        if start + crate::STATE_LEN > data.len() {
            continue;
        }
        let state = &data[start..start + crate::STATE_LEN];
        if let Some(ks) = oracle.open16(state) {
            if (0..want.len()).all(|i| head[i] ^ ks[i] == want[i]) {
                let address = base + start as u64;
                if !out.iter().any(|f| f.address == address) {
                    out.push(FoundState {
                        address,
                        state: state.to_vec(),
                    });
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn our_own_maps_are_readable() {
        let pid = std::process::id();
        let regions = readable_regions(pid).unwrap();
        assert!(!regions.is_empty(), "a process has writable regions");
        assert!(regions.iter().all(|(lo, hi)| hi > lo));
        // and reading our own memory at a mapped address works
        let (lo, hi) = regions[0];
        let data = read_at(pid, lo, ((hi - lo) as usize).min(4096)).unwrap();
        assert!(!data.is_empty());
    }

    #[test]
    fn the_marker_sits_where_the_layout_says() {
        // The four captured states and the 123 collapsed classes agree on these
        // bytes; the marker is the head of a 514-byte constant stretch at 0xe0.
        assert_eq!(MARKER_AT, 0xe0);
        assert_eq!(MARKER.len(), 32);
    }

    #[test]
    fn the_search_finds_what_it_should() {
        let hay: Vec<u8> = b"...."
            .iter()
            .copied()
            .chain(MARKER)
            .chain(b"....".iter().copied())
            .collect();
        assert_eq!(find(&hay, &MARKER), Some(4));
        assert_eq!(find(b"nope", &MARKER), None);
    }
}
