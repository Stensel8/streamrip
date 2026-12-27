//! The current desktop build's cipher: a 16-byte key becomes a 176-byte state,
//! and that state turns counter blocks into keystream blocks.
//!
//! It is AES-128 -- SubBytes, ShiftRows, MixColumns over the AES field, ten
//! rounds -- with three differences, all measured rather than guessed:
//!
//!   * the S-box is the client's own (`SBOX`, 256 bytes);
//!   * every round ends on `state ^ key ^ ROUND_SALT`, where the salt is
//!     `0x1c` in all four bytes -- the same byte its key schedule's rcon words
//!     carry (`RC`, `ROUND_SALT`);
//!   * the last round skips MixColumns and instead folds the S-box's four
//!     interleaved columns in by their tails (`TAIL_XOR`, `LAST_SALT`).
//!
//! The client keeps the rounds as four 1 KiB lookup tables. Those turn out to
//! be the four rotations of the AES MixColumns column `(3, 1, 1, 2)` applied to
//! the S-box, each with a constant tail that folds into one word. So this
//! module writes the cipher instead of its tables:
//!
//! ```text
//!   key (16 B) -> expand -> state (176 B) = whitening + 10 round keys
//!   state + counter block -> MixColumns(S(x)) ^ key ^ salts -> 16 B
//! ```
//!
//! Verified byte-for-byte against the client: the tests at the bottom replay a
//! state captured from it, four of its own counter blocks, and its own key
//! expansion.

const SBOX: [u8; 256] = [
    0x7f, 0x60, 0x6b, 0x67, 0xee, 0x77, 0x73, 0xd9, 0x2c, 0x1d, 0x7b, 0x37, 0xe2, 0xcb, 0xb7, 0x6a,
    0xd6, 0x9e, 0xd5, 0x61, 0xe6, 0x45, 0x5b, 0xec, 0xb1, 0xc8, 0xbe, 0xb3, 0x80, 0xb8, 0x6e, 0xdc,
    0xab, 0xe1, 0x8f, 0x3a, 0x2a, 0x23, 0xeb, 0xd0, 0x28, 0xb9, 0xf9, 0xed, 0x6d, 0xc4, 0x2d, 0x09,
    0x18, 0xdb, 0x3f, 0xdf, 0x04, 0x8a, 0x19, 0x86, 0x1b, 0x0e, 0x9c, 0xfe, 0xf7, 0x3b, 0xae, 0x69,
    0x15, 0x9f, 0x30, 0x06, 0x07, 0x72, 0x46, 0xbc, 0x4e, 0x27, 0xca, 0xaf, 0x35, 0xff, 0x33, 0x98,
    0x4f, 0xcd, 0x1c, 0xf1, 0x3c, 0xe0, 0xad, 0x47, 0x76, 0xd7, 0xa2, 0x25, 0x56, 0x50, 0x44, 0xd3,
    0xcc, 0xf3, 0xb6, 0xe7, 0x5f, 0x51, 0x2f, 0x99, 0x59, 0xe5, 0x1e, 0x63, 0x4c, 0x20, 0x83, 0xb4,
    0x4d, 0xbf, 0x5c, 0x93, 0x8e, 0x81, 0x24, 0xe9, 0xa0, 0xaa, 0xc6, 0x3d, 0x0c, 0xe3, 0xef, 0xce,
    0xd1, 0x10, 0x0f, 0xf0, 0x43, 0x8b, 0x58, 0x0b, 0xd8, 0xbb, 0x62, 0x21, 0x78, 0x41, 0x05, 0x6f,
    0x7c, 0x9d, 0x53, 0xc0, 0x3e, 0x36, 0x8c, 0x94, 0x5a, 0xf2, 0xa4, 0x08, 0xc2, 0x42, 0x17, 0xc7,
    0xfc, 0x2e, 0x26, 0x16, 0x55, 0x1a, 0x38, 0x40, 0xde, 0xcf, 0xb0, 0x7e, 0x8d, 0x89, 0xf8, 0x65,
    0xfb, 0xd4, 0x2b, 0x71, 0x91, 0xc9, 0x52, 0xb5, 0x70, 0x4a, 0xe8, 0xf6, 0x79, 0x66, 0xb2, 0x14,
    0xa6, 0x64, 0x39, 0x32, 0x00, 0xba, 0xa8, 0xda, 0xf4, 0xc1, 0x68, 0x03, 0x57, 0xa1, 0x97, 0x96,
    0x6c, 0x22, 0xa9, 0x7a, 0x54, 0x1f, 0xea, 0x12, 0x7d, 0x29, 0x4b, 0xa5, 0x9a, 0xdd, 0x01, 0x82,
    0xfd, 0xe4, 0x84, 0x0d, 0x75, 0xc5, 0x92, 0x88, 0x87, 0x02, 0x9b, 0xf5, 0xd2, 0x49, 0x34, 0xc3,
    0x90, 0xbd, 0x95, 0x11, 0xa3, 0xfa, 0x5e, 0x74, 0x5d, 0x85, 0x31, 0x13, 0xac, 0x48, 0xa7, 0x0a,
];

/// The client's S-box stores four columns, interleaved; they differ only by
/// these constants, and the final round uses them as its per-byte tail.
const TAIL_XOR: [u8; 4] = [0x00, 0x35, 0x24, 0x12];

/// Every round XORs this: `0x1c` in all four bytes. The client's four tables
/// each carry a constant tail, and the four tails fold together into exactly
/// this word.
const ROUND_SALT: u32 = 0x1c1c1c1c;

/// The final round's salt, which does not fold that way.
const LAST_SALT: u32 = 0x0e38291c;

/// AES's round constants -- doubled in the AES field, `0x1b` after the eighth
/// -- riding in the top byte of `ROUND_SALT`, so the schedule's constant
/// word is `ROUND_SALT ^ (RC[i] << 24)`. Measured, not assumed: the client's
/// own ten words are exactly that.
const RC: [u8; 10] = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1b, 0x36];

/// A 16-byte key, and the 176-byte state it expands into.
pub const KEY_LEN: usize = 16;
pub const STATE_LEN: usize = 176;

/// Multiply in the AES field, `x^8 + x^4 + x^3 + x + 1`.
fn gmul(mut a: u8, mut b: u8) -> u8 {
    let mut out = 0u8;
    while b != 0 {
        if b & 1 == 1 {
            out ^= a;
        }
        let high = a & 0x80;
        a <<= 1;
        if high != 0 {
            a ^= 0x1b;
        }
        b >>= 1;
    }
    out
}

/// A little-endian word out of a byte slice: the client stores its state and
/// its round keys that way.
fn le_word(b: &[u8], off: usize) -> u32 {
    u32::from_le_bytes([b[off], b[off + 1], b[off + 2], b[off + 3]])
}

/// AES MixColumns over four S-box outputs, as the client's word (byte 0 low).
/// The client's tables carry the matrix in mirror image -- row `j` is the
/// `(3, 1, 1, 2)` column rotated `j` times -- which is why the coefficients
/// read right to left relative to the usual AES tables.
fn mix_columns(v: [u8; 4]) -> u32 {
    let row =
        |a: u8, b: u8, c: u8, d: u8| gmul(a, v[0]) ^ gmul(b, v[1]) ^ gmul(c, v[2]) ^ gmul(d, v[3]);
    u32::from_le_bytes([
        row(3, 1, 1, 2),
        row(1, 1, 2, 3),
        row(1, 2, 3, 1),
        row(2, 3, 1, 1),
    ])
}

/// One full round: SubBytes, ShiftRows, MixColumns, the round key and the salt.
///
/// ShiftRows is the stagger below: word `i` takes its four bytes from four
/// different state words, one byte position further along each time. Written
/// as a rotation, that is the whole of it.
fn round(x: [u32; 4], rk: &[u8], off: usize) -> [u32; 4] {
    let key = |i: usize| le_word(rk, off + 4 * i);
    let mut y = [0u32; 4];
    for i in 0..4 {
        let v = [
            SBOX[(x[i] >> 24) as u8 as usize],
            SBOX[(x[(i + 1) % 4] >> 16) as u8 as usize],
            SBOX[(x[(i + 2) % 4] >> 8) as u8 as usize],
            SBOX[x[(i + 3) % 4] as u8 as usize],
        ];
        y[i] = mix_columns(v) ^ key(i) ^ ROUND_SALT;
    }
    y
}

/// The last round: S-box plus its tail, no mixing.
fn last_round(x: [u32; 4], rk: &[u8], off: usize) -> [u8; 16] {
    let mut out = [0u8; 16];
    for i in 0..4 {
        let mut w = 0u32;
        for pos in 0..4 {
            let b = (x[(i + pos) % 4] >> (24 - 8 * pos)) as u8;
            w |= ((SBOX[b as usize] ^ TAIL_XOR[3 - pos]) as u32) << (24 - 8 * pos);
        }
        let key = le_word(rk, off + 4 * i);
        out[4 * i..4 * i + 4].copy_from_slice(&(w ^ key ^ LAST_SALT).to_be_bytes());
    }
    out
}

/// Expands a 16-byte seed into the 176-byte state (`w[0..4]` whitening,
/// `w[4..44]` the ten round keys), reading the seed words little-endian.
pub fn expand(seed: &[u8]) -> [u8; STATE_LEN] {
    assert_eq!(seed.len(), KEY_LEN, "a seed is {} bytes", KEY_LEN);
    let mut w = [0u32; 44];
    for (i, word) in w.iter_mut().take(4).enumerate() {
        *word = le_word(seed, 4 * i);
    }
    for i in 4..44 {
        w[i] = if i % 4 == 0 {
            let s = w[i - 1].to_le_bytes();
            let sub = u32::from_le_bytes([
                SBOX[s[3] as usize],
                SBOX[s[0] as usize],
                SBOX[s[1] as usize],
                SBOX[s[2] as usize],
            ]);
            w[i - 4] ^ sub ^ ROUND_SALT ^ ((RC[i / 4 - 1] as u32) << 24)
        } else {
            w[i - 4] ^ w[i - 1]
        };
    }
    let mut out = [0u8; STATE_LEN];
    for (i, v) in w.iter().enumerate() {
        out[4 * i..4 * i + 4].copy_from_slice(&v.to_le_bytes());
    }
    out
}

/// The client's own path: it hands over the raw key, whose seed words read
/// big-endian (verified against a capture of the client; NOTES §188).
pub fn expand_key(key: &[u8]) -> [u8; STATE_LEN] {
    assert_eq!(key.len(), KEY_LEN, "a key is {} bytes", KEY_LEN);
    let mut seed = [0u8; KEY_LEN];
    for (out, word) in seed.chunks_mut(4).zip(key.chunks(4)) {
        out.copy_from_slice(&[word[3], word[2], word[1], word[0]]);
    }
    expand(&seed)
}

/// One 16-byte keystream block: the counter block XORs the whitening, then nine
/// full rounds and the last one.
pub fn block(state: &[u8; STATE_LEN], ctr: &[u8; 16]) -> [u8; 16] {
    let mut x = [0u32; 4];
    for i in 0..4 {
        let c = u32::from_be_bytes([ctr[4 * i], ctr[4 * i + 1], ctr[4 * i + 2], ctr[4 * i + 3]]);
        x[i] = c ^ le_word(state, 4 * i);
    }
    for r in 0..9 {
        x = round(x, state, 0x10 + 16 * r);
    }
    last_round(x, state, 0xa0)
}

/// One block with the caller's round count. The record cipher is this same
/// construction with five rounds instead of ten, so the round keys stop at
/// `0x10 + 16 * (rounds - 1)` rather than at the last one a key schedule of ten
/// rounds would use.
pub fn block_with_rounds(state: &[u8; STATE_LEN], ctr: &[u8; 16], rounds: usize) -> [u8; 16] {
    let rounds = rounds.max(2);
    let mut x = [0u32; 4];
    for i in 0..4 {
        let c = u32::from_be_bytes([ctr[4 * i], ctr[4 * i + 1], ctr[4 * i + 2], ctr[4 * i + 3]]);
        x[i] = c ^ le_word(state, 4 * i);
    }
    for r in 0..rounds - 1 {
        x = round(x, state, 0x10 + 16 * r);
    }
    last_round(x, state, 0x10 + 16 * (rounds - 1))
}

/// A run of keystream blocks; the caller XORs them over the audio.
pub fn keystream(state: &[u8; STATE_LEN], first: u64, count: usize) -> Vec<u8> {
    let mut out = Vec::with_capacity(16 * count);
    for i in 0..count {
        let mut ctr = [0u8; 16];
        ctr[8..].copy_from_slice(&(first + i as u64).to_be_bytes());
        out.extend_from_slice(&block(state, &ctr));
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The state path is this construction at ten rounds; a round-count
    /// parameter that disagrees with it would silently break every file.
    #[test]
    fn ten_rounds_is_the_state_cipher() {
        let key = hex("9fd1f7b154ce025496775b816d79b777");
        let state = expand_key(&key);
        let mut ctr = [0u8; 16];
        ctr[8..].copy_from_slice(&7u64.to_be_bytes());
        assert_eq!(block_with_rounds(&state, &ctr, 10), block(&state, &ctr));
    }

    fn hex(s: &str) -> Vec<u8> {
        (0..s.len() / 2)
            .map(|i| u8::from_str_radix(&s[2 * i..2 * i + 2], 16).unwrap())
            .collect()
    }

    /// The AES field multiply, against a published value.
    #[test]
    fn gmul_is_the_aes_field() {
        assert_eq!(gmul(0x57, 0x13), 0xfe);
        assert_eq!(gmul(0x00, 0x9a), 0x00);
        assert_eq!(gmul(0x01, 0xab), 0xab);
    }

    /// The client's own S-box, pinned at both ends.
    #[test]
    fn the_sbox_is_the_clients() {
        assert_eq!(SBOX[0], 0x7f);
        assert_eq!(SBOX[1], 0x60);
        assert_eq!(SBOX[255], 0x0a);
        assert_eq!(SBOX[3] ^ TAIL_XOR[3], 0x75);
    }

    /// A state the client itself wrote, from a 16-byte key it was handed
    /// (gdb capture at its key schedule; NOTES §188).
    #[test]
    fn expand_key_matches_the_client() {
        assert_eq!(
            &expand_key(&hex("7d6811f348e5cf6dc92bc2821c6a82b5"))[..],
            &hex(
                "f311687d6dcfe54882c22bc9b5826a1c6fc47b7e020b9e3680c9b5ff354bdfe37e52c8e27c5956d4fc90e32bc9db3cc8968f710dead627d91646c4f2df9df83a16112f44fcc7089dea81cc6f351c3455ea87b34c1640bbd1fcc177bec9dd43eb035a7276151ac9a7e9dbbe192006fdf28aed1d629ff7d4c5762c6adc562a972ebb5cf86a24ab2caf5287467304add15df7ae6d4fd30541e081820793852fd6ce7c39788faf3c396f2ebe3efcab91e832"
            )[..]
        );
    }

    /// The client's own keystream for four captured counter blocks.
    #[test]
    fn block_matches_the_client() {
        let st: [u8; STATE_LEN] = hex("f311687d6dcfe54882c22bc9b5826a1c6fc47b7e020b9e3680c9b5ff354bdfe37e52c8e27c5956d4fc90e32bc9db3cc8968f710dead627d91646c4f2df9df83a16112f44fcc7089dea81cc6f351c3455ea87b34c1640bbd1fcc177bec9dd43eb035a7276151ac9a7e9dbbe192006fdf28aed1d629ff7d4c5762c6adc562a972ebb5cf86a24ab2caf5287467304add15df7ae6d4fd30541e081820793852fd6ce7c39788faf3c396f2ebe3efcab91e832")[..STATE_LEN].try_into().unwrap();
        let cases: [(&str, &str); 4] = [
            (
                "acd592cae8bf4bc19e94773afd237e7a",
                "347e23dd1c6c94f0e1b2076df80d412e",
            ),
            (
                "acd592cae8bf4bc19e94773afd237e7b",
                "f7dc5795614cace33ff349556ba09933",
            ),
            (
                "acd592cae8bf4bc19e94773afd237e7b",
                "f7dc5795614cace33ff349556ba09933",
            ),
            (
                "acd592cae8bf4bc19e94773afd237e7c",
                "58d445ac903013fbe44e44278fd5d4f2",
            ),
        ];
        for (ctr, want) in cases {
            let c: [u8; 16] = hex(ctr).try_into().unwrap();
            assert_eq!(block(&st, &c).to_vec(), hex(want));
        }
    }

    /// The state the client kept on disk expands from its own first block.
    #[test]
    fn the_live_state_is_its_own_expansion() {
        let st = hex(
            "f311687d6dcfe54882c22bc9b5826a1c6fc47b7e020b9e3680c9b5ff354bdfe37e52c8e27c5956d4fc90e32bc9db3cc8968f710dead627d91646c4f2df9df83a16112f44fcc7089dea81cc6f351c3455ea87b34c1640bbd1fcc177bec9dd43eb035a7276151ac9a7e9dbbe192006fdf28aed1d629ff7d4c5762c6adc562a972ebb5cf86a24ab2caf5287467304add15df7ae6d4fd30541e081820793852fd6ce7c39788faf3c396f2ebe3efcab91e832",
        );
        assert_eq!(&expand(&st[..16])[..], &st[..STATE_LEN]);
    }
}
