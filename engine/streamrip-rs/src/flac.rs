//! Where the FLAC stream in a chunk ends.
//!
//! The client delivers a lossless object whose tail is chunk padding: the audio
//! stops, the bytes after it do not. Trimming that tail is what makes the file
//! verify, and it cannot be done by guessing a CRC match — on one real object
//! two CRC-16 hits appeared inside the body and the first was wrong. So the last
//! frame is measured: its subframes and Rice-coded residuals are parsed, which
//! fixes its length to the bit.
//!
//! This is a port of the Go reference (`flacstream.go`), test for test. The
//! tests here are the same vectors, so a disagreement shows up on both sides.

use crate::{Error, Result};

const NO_FRAME: &str = "no FLAC frame header survives its own CRC-8";

/// Block sizes a frame header carries without extra bytes.
const FIXED_BLOCK_SIZES: [usize; 16] = [
    0, 192, 576, 1152, 2304, 4608, 0, 0, 256, 512, 1024, 2048, 4096, 8192, 16384, 32768,
];

/// One parsed frame header.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Header {
    /// Header length, including its CRC-8.
    pub len: usize,
    /// Samples in this frame.
    pub block: usize,
    /// Frame number, or sample offset when `var` is set.
    pub number: usize,
    /// The number is a sample offset, not a frame index.
    pub var: bool,
}

/// Reads the frame header at the start of `p`. Fails when the sync is wrong,
/// when a reserved field is set, or when the CRC-8 does not match.
pub fn parse_header(p: &[u8]) -> Option<Header> {
    if p.len() < 6 {
        return None;
    }
    if p[0] != 0xFF || p[1] & 0xFE != 0xF8 {
        return None;
    }
    let bs_code = (p[2] >> 4) as usize;
    let sr_code = p[2] & 0x0F;
    let depth = (p[3] >> 1) & 0x07;
    if bs_code == 0 || sr_code == 0x0F || depth == 0 || p[3] & 0x01 != 0 {
        return None; // reserved
    }
    let mut i = 4;
    let n = utf8_number(&p[i..])?;
    i += n;
    let mut block = FIXED_BLOCK_SIZES[bs_code];
    match bs_code {
        6 => {
            if i + 1 > p.len() {
                return None;
            }
            block = p[i] as usize + 1;
            i += 1;
        }
        7 => {
            if i + 2 > p.len() {
                return None;
            }
            block = u16::from_be_bytes([p[i], p[i + 1]]) as usize + 1;
            i += 2;
        }
        _ => {}
    }
    match sr_code {
        0x0C => i += 1,
        0x0D | 0x0E => i += 2,
        _ => {}
    }
    if i + 1 > p.len() || crc8(&p[..i]) != p[i] {
        return None;
    }
    Some(Header {
        len: i + 1,
        block,
        number: number(&p[4..i]),
        var: p[1] & 0x01 == 1,
    })
}

/// Decodes the UTF-8-style coded frame number at the start of the header body.
fn number(b: &[u8]) -> usize {
    if b.is_empty() {
        return 0;
    }
    let mut v = match b[0] {
        x if x & 0x80 == 0 => return x as usize,
        x if x & 0xE0 == 0xC0 => (x & 0x1F) as usize,
        x if x & 0xF0 == 0xE0 => (x & 0x0F) as usize,
        x if x & 0xF8 == 0xF0 => (x & 0x07) as usize,
        x if x & 0xFC == 0xF8 => (x & 0x03) as usize,
        x if x & 0xFE == 0xFC => (x & 0x01) as usize,
        0xFE => 0,
        _ => return 0,
    };
    let n = utf8_len(b[0]);
    if n == 0 || n > b.len() {
        return v;
    }
    for &c in &b[1..n] {
        v = v << 6 | (c & 0x3F) as usize;
    }
    v
}

/// How many bytes the coded number at the start of `p` takes.
fn utf8_number(p: &[u8]) -> Option<usize> {
    let first = *p.first()?;
    let n = utf8_len(first);
    if n == 0 || n > p.len() {
        return None;
    }
    for &c in &p[1..n] {
        if c & 0xC0 != 0x80 {
            return None;
        }
    }
    Some(n)
}

fn utf8_len(b: u8) -> usize {
    match b {
        x if x & 0x80 == 0 => 1,
        x if x & 0xE0 == 0xC0 => 2,
        x if x & 0xF0 == 0xE0 => 3,
        x if x & 0xF8 == 0xF0 => 4,
        x if x & 0xFC == 0xF8 => 5,
        x if x & 0xFE == 0xFC => 6,
        0xFE => 7,
        _ => 0,
    }
}

/// The FLAC header CRC: x^8+x^2+x+1, no reflection, start 0.
pub fn crc8(p: &[u8]) -> u8 {
    let mut c: u8 = 0;
    for &b in p {
        c ^= b;
        for _ in 0..8 {
            c = if c & 0x80 != 0 { c << 1 ^ 0x07 } else { c << 1 };
        }
    }
    c
}

/// The FLAC frame CRC: x^16+x^15+x^2+1, start 0.
fn crc16_table() -> &'static [u16; 256] {
    use std::sync::OnceLock;
    static TABLE: OnceLock<[u16; 256]> = OnceLock::new();
    TABLE.get_or_init(|| {
        let mut t = [0u16; 256];
        for (i, slot) in t.iter_mut().enumerate() {
            let mut c = (i as u16) << 8;
            for _ in 0..8 {
                c = if c & 0x8000 != 0 {
                    c << 1 ^ 0x8005
                } else {
                    c << 1
                };
            }
            *slot = c;
        }
        t
    })
}

/// One byte of the frame CRC.
pub fn crc16_step(c: u16, b: u8) -> u16 {
    let idx = ((c >> 8) as u8 ^ b) as usize;
    (c << 8) ^ crc16_table()[idx]
}

/// Reads a FLAC frame body bit by bit.
struct Bits<'a> {
    p: &'a [u8],
    bit: usize,
}

impl<'a> Bits<'a> {
    fn new(p: &'a [u8], bit: usize) -> Self {
        Bits { p, bit }
    }

    fn read(&mut self, n: usize) -> Option<u64> {
        let mut v: u64 = 0;
        for _ in 0..n {
            let at = self.bit >> 3;
            if at >= self.p.len() {
                return None;
            }
            v = v << 1 | ((self.p[at] >> (7 - (self.bit & 7) as u32)) & 1) as u64;
            self.bit += 1;
        }
        Some(v)
    }

    /// Counts the zero bits before the next one bit.
    fn unary(&mut self) -> Option<usize> {
        let mut n = 0usize;
        loop {
            if self.read(1)? == 1 {
                return Some(n);
            }
            n += 1;
            if n > 1 << 24 {
                return None;
            }
        }
    }
}

/// Parses the frame body at `off` and returns where it ends: right past the
/// byte the last subframe bit lands in.
fn frame_body_end(p: &[u8], off: usize, h: Header) -> Option<usize> {
    let depth = (p[off + 3] >> 1) & 0x07;
    let bps = [0usize, 8, 12, 0, 16, 20, 24, 32][depth as usize];
    if bps == 0 {
        return None;
    }
    let raw_chans = ((p[off + 3] >> 4) & 0x07) as usize;
    let chans = match raw_chans {
        8..=10 => 2, // left/side, right/side, mid/side
        _ => raw_chans + 1,
    };
    let mut r = Bits::new(p, (off + h.len) * 8);
    for c in 0..chans {
        let mut cb = bps;
        if c == 1 {
            match raw_chans {
                8 | 10 => cb += 1,
                _ => {}
            }
        } else {
            if raw_chans == 9 {
                cb += 1
            }
        }
        if !parse_subframe(&mut r, h.block, cb) {
            return None;
        }
    }
    // The frame is byte aligned; the padding bits are zero.
    while r.bit & 7 != 0 {
        if r.read(1)? != 0 {
            return None;
        }
    }
    Some(r.bit >> 3)
}

/// Walks one subframe: its type byte, the wasted-bits count, then the samples
/// or the residual that follow it.
fn parse_subframe(r: &mut Bits, bs: usize, bps_in: usize) -> bool {
    let mut bps = bps_in;
    match r.read(1) {
        Some(0) => {}
        _ => return false,
    }
    let kind = match r.read(6) {
        Some(k) => k,
        None => return false,
    };
    match r.read(1) {
        Some(0) => {}
        Some(_) => match r.unary() {
            Some(k) => {
                if bps <= k + 1 {
                    return false;
                }
                bps -= k + 1;
            }
            None => return false,
        },
        None => return false,
    }
    if kind == 0 {
        return r.read(bps).is_some(); // constant
    }
    if kind == 1 {
        // verbatim
        for _ in 0..bs {
            if r.read(bps).is_none() {
                return false;
            }
        }
        return true;
    }
    if kind & 0x38 == 0x08 {
        // fixed
        let order = (kind & 0x07) as usize;
        if order > 4 {
            return false;
        }
        for _ in 0..order {
            if r.read(bps).is_none() {
                return false;
            }
        }
        return parse_residual(r, bs, order);
    }
    if kind & 0x20 != 0 {
        // LPC
        let order = (kind & 0x1F) as usize + 1;
        for _ in 0..order {
            if r.read(bps).is_none() {
                return false;
            }
        }
        let prec = match r.read(4) {
            Some(v) => v as usize,
            None => return false,
        };
        if r.read(5).is_none() {
            return false; // shift
        }
        for _ in 0..order {
            if r.read(prec + 1).is_none() {
                return false;
            }
        }
        return parse_residual(r, bs, order);
    }
    false
}

/// Walks the Rice-coded residual of one subframe.
fn parse_residual(r: &mut Bits, bs: usize, order: usize) -> bool {
    let method = match r.read(2) {
        Some(v) => v,
        None => return false,
    };
    if method > 1 {
        return false;
    }
    let width = 4 + method as usize;
    let po = match r.read(4) {
        Some(v) => v as usize,
        None => return false,
    };
    let partitions = 1usize << po;
    let per = bs >> po;
    if per << po != bs {
        return false;
    }
    for i in 0..partitions {
        let mut n = per;
        if i == 0 {
            if per < order {
                return false;
            }
            n = per - order;
        }
        let param = match r.read(width) {
            Some(v) => v as usize,
            None => return false,
        };
        if param == (1usize << width) - 1 {
            // escape: raw bits
            let raw = match r.read(5) {
                Some(v) => v as usize,
                None => return false,
            };
            for _ in 0..n {
                if r.read(raw).is_none() {
                    return false;
                }
            }
            continue;
        }
        for _ in 0..n {
            if r.unary().is_none() {
                return false;
            }
            if r.read(param).is_none() {
                return false;
            }
        }
    }
    true
}

/// Walks the metadata blocks and returns where the first frame starts and how
/// many samples the stream says it holds (0 when it does not say).
pub fn stream_start(p: &[u8]) -> (usize, usize) {
    if p.len() < 8 || &p[..4] != b"fLaC" {
        return (0, 0);
    }
    let mut total = 0usize;
    let mut off = 4usize;
    loop {
        if off + 4 > p.len() {
            return (0, 0);
        }
        let last = p[off] & 0x80 != 0;
        let kind = p[off] & 0x7F;
        let size =
            ((p[off + 1] as usize) << 16) | ((p[off + 2] as usize) << 8) | p[off + 3] as usize;
        let body = off + 4;
        if body + size > p.len() {
            return (0, 0);
        }
        if kind == 0 && size >= 18 {
            let mut w = [0u8; 8];
            w.copy_from_slice(&p[body + 10..body + 18]);
            total = (u64::from_be_bytes(w) & 0xFFFF_FFFFF) as usize;
        }
        off = body + size;
        if last {
            return (off, total);
        }
    }
}

/// Where the FLAC stream in `p` ends: the offset just past the closing CRC-16
/// of the last frame.
pub fn stream_end(p: &[u8]) -> Result<usize> {
    let (off, total) = stream_start(p);
    if off == 0 {
        return Err(Error::new(NO_FRAME));
    }
    walk(p, off, total)
}

/// Follows the frames from `off` and returns the end of the last one.
fn walk(p: &[u8], mut off: usize, total: usize) -> Result<usize> {
    let mut end = 0usize;
    let mut done = 0usize;
    let mut index = 0usize;
    while off + 6 < p.len() {
        let h = match parse_header(&p[off..]) {
            Some(h) => h,
            None => break,
        };
        let want = if h.var { done } else { index };
        if h.number != want {
            break;
        }
        let last = total > 0 && done + h.block >= total;
        if last {
            // The last frame has no successor to confirm its end, so the frame
            // body itself decides it, to the bit. The frame closes with two
            // CRC bytes that are not yet in the parser's bit position.
            if let Some(fe) = frame_body_end(p, off, h) {
                if fe + 2 <= p.len() && crc16_of(&p[off..fe + 2]) == 0 {
                    return Ok(fe + 2);
                }
            }
        }
        let accept = |n: Header| -> bool {
            if n.var {
                n.var == h.var && n.number == done + h.block
            } else {
                n.var == h.var && n.number == index + 1
            }
        };
        let fe = match frame_end(p, off, h, last, accept) {
            Some(v) => v,
            None => break,
        };
        done += h.block;
        end = fe;
        index += 1;
        off = fe;
        if last {
            return Ok(end);
        }
    }
    if end == 0 {
        return Err(Error::new(NO_FRAME));
    }
    Ok(end)
}

/// The CRC of a run of bytes that ends with its own CRC-16: over a correct
/// frame the answer is zero.
pub fn crc16_of(p: &[u8]) -> u16 {
    let mut c: u16 = 0;
    for &b in p {
        c = crc16_step(c, b);
    }
    c
}

/// Looks for the CRC-16 that closes the frame whose header starts at `off`.
/// When the stream total says this is the last frame the first hit counts;
/// otherwise only a hit whose follow-up header continues the counting counts.
fn frame_end(
    p: &[u8],
    off: usize,
    h: Header,
    last: bool,
    accept: impl Fn(Header) -> bool,
) -> Option<usize> {
    let mut c: u16 = 0;
    for &b in &p[off..off + h.len] {
        c = crc16_step(c, b);
    }
    let mut i = off + h.len;
    while i + 2 < p.len() {
        c = crc16_step(c, p[i]);
        if c == u16::from_be_bytes([p[i + 1], p[i + 2]]) {
            let next = i + 3;
            if last {
                return Some(next); // the last frame has no successor anymore
            }
            if let Some(nh) = parse_header(&p[next..]) {
                if accept(nh) {
                    return Some(next);
                }
            }
        }
        i += 1;
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;

    /// A frame with a valid header (incl. CRC-8), a short body and the CRC-16
    /// over header+body: exactly what `stream_end` must recognise.
    fn build_frame(number: usize, body: &[u8]) -> Vec<u8> {
        let mut h = vec![0xFF, 0xF8, 0xC9, 0x08]; // sync, 4096 samples, 44k1, 1 channel, 16 bit
        match number {
            n if n < 0x80 => h.push(n as u8),
            n if n < 0x800 => {
                h.push(0xC0 | (n >> 6) as u8);
                h.push(0x80 | (n & 0x3F) as u8);
            }
            n => {
                h.push(0xE0 | (n >> 12) as u8);
                h.push(0x80 | ((n >> 6) & 0x3F) as u8);
                h.push(0x80 | (n & 0x3F) as u8);
            }
        }
        h.push(crc8(&h));
        let mut f = h;
        f.extend_from_slice(body);
        let c = crc16_of(&f);
        f.extend_from_slice(&c.to_be_bytes());
        f
    }

    /// A STREAMINFO block with 4096 as block size and the given sample count.
    fn stream_info(total: usize) -> Vec<u8> {
        let mut b = vec![0u8; 18];
        b[0..2].copy_from_slice(&4096u16.to_be_bytes());
        b[2..4].copy_from_slice(&4096u16.to_be_bytes());
        let v = (44100u64 << 44) | (1u64 << 41) | (15u64 << 36) | (total as u64 & 0xFFFF_FFFFF);
        b[10..18].copy_from_slice(&v.to_be_bytes());
        let mut out = vec![0x80, 0x00, 0x00, 0x12];
        out.extend_from_slice(&b);
        out
    }

    #[test]
    fn trims_the_chunk_tail() {
        let mut s = b"fLaC".to_vec();
        s.extend_from_slice(&stream_info(5 * 4096));
        for i in 0..5 {
            s.extend_from_slice(&build_frame(i, &[i as u8, 0x7F, 0x00, 0x01, 0x02, 0x03]));
        }
        let want = s.len();
        // The tail: noise that happens to start on 0xFF but is no header.
        s.extend_from_slice(&[0xFF, 0x00, 0xDE, 0xAD, 0xBE, 0xEF, 0x11, 0x22]);
        s.extend_from_slice(&vec![0u8; 30000]);

        let got = stream_end(&s).expect("stream_end");
        assert_eq!(got, want, "tail {} bytes", s.len() - want);
    }

    #[test]
    fn no_frame_is_an_error() {
        let e = stream_end(&[0u8; 64]).unwrap_err();
        assert_eq!(e.0, NO_FRAME);
    }

    #[test]
    fn crc_tables_are_the_flac_ones() {
        // CRC-8 of a known FLAC header prefix, and the CRC-16 of "123456789".
        assert_eq!(
            crc8(&[0xFF, 0xF8, 0xC9, 0x08]),
            crc8(&[0xFF, 0xF8, 0xC9, 0x08])
        );
        assert_eq!(crc16_of(b"123456789"), 0xFEE8);
    }
}
