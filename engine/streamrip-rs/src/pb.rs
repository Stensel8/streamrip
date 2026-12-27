//! Protobuf by hand: the service speaks it, and so do we.
//!
//! Two shapes are needed. Reading keeps *every* field in order — a file list is
//! field 1 repeated, and a reader that kept only the last value would lose it.
//! Writing needs only a varint and a length-delimited block.
//!
//! Deliberately tolerant: a block that stops making sense ends the walk and
//! what was read so far is returned. Half an answer is better than an error
//! when the question is "is my `Any` in here".

/// One field value: a varint, or a length-delimited block.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Val<'a> {
    Int(u64),
    Bytes(&'a [u8]),
}

/// A varint at `at`, and where the next field starts.
pub fn varint(buf: &[u8], mut at: usize) -> Option<(u64, usize)> {
    let mut v = 0u64;
    let mut shift = 0u32;
    while at < buf.len() {
        let b = buf[at];
        at += 1;
        v |= ((b & 0x7f) as u64) << shift;
        if b & 0x80 == 0 {
            return Some((v, at));
        }
        shift += 7;
        if shift > 63 {
            return None;
        }
    }
    None
}

/// Every field, in order, with repetition kept.
pub fn fields(buf: &[u8]) -> Vec<(u32, Val<'_>)> {
    let mut out = Vec::new();
    let mut i = 0usize;
    while i < buf.len() {
        let Some((tag, next)) = varint(buf, i) else {
            break;
        };
        i = next;
        let num = (tag >> 3) as u32;
        if num == 0 {
            break;
        }
        match tag & 7 {
            0 => {
                let Some((v, next)) = varint(buf, i) else {
                    break;
                };
                i = next;
                out.push((num, Val::Int(v)));
            }
            2 => {
                let Some((len, next)) = varint(buf, i) else {
                    break;
                };
                i = next;
                let len = len as usize;
                if i + len > buf.len() {
                    break;
                }
                out.push((num, Val::Bytes(&buf[i..i + len])));
                i += len;
            }
            5 => i += 4,
            1 => i += 8,
            _ => break,
        }
    }
    out
}

/// All length-delimited values with this field number, in order.
pub fn bytes_of<'a>(f: &[(u32, Val<'a>)], num: u32) -> Vec<&'a [u8]> {
    f.iter()
        .filter(|(n, _)| *n == num)
        .filter_map(|(_, v)| match v {
            Val::Bytes(b) => Some(*b),
            _ => None,
        })
        .collect()
}

/// The first varint with this field number.
pub fn int_of(f: &[(u32, Val<'_>)], num: u32) -> Option<u64> {
    f.iter()
        .find(|(n, _)| *n == num)
        .and_then(|(_, v)| match v {
            Val::Int(v) => Some(*v),
            _ => None,
        })
}

/// A varint, little-endian base 128.
fn raw_varint(mut v: u64) -> Vec<u8> {
    let mut out = Vec::new();
    loop {
        let byte = (v & 0x7f) as u8;
        v >>= 7;
        out.push(if v == 0 { byte } else { byte | 0x80 });
        if v == 0 {
            return out;
        }
    }
}

/// Field `number` as a varint.
pub fn vi(number: u32, value: u64) -> Vec<u8> {
    let mut out = raw_varint((number as u64) << 3);
    out.extend_from_slice(&raw_varint(value));
    out
}

/// Field `number` as a length-delimited block.
pub fn ld(number: u32, bytes: &[u8]) -> Vec<u8> {
    let mut out = raw_varint(((number as u64) << 3) | 2);
    out.extend_from_slice(&raw_varint(bytes.len() as u64));
    out.extend_from_slice(bytes);
    out
}
