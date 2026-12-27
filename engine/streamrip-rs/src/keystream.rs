//! The audio's cipher: 16-byte blocks over the state, with the d-chain folded in
//! every time the state wraps.
//!
//! The block function is [`crate::block`]; this module owns the flat image (the
//! state at 0, the new block just past it, the tables at `TABLES_AT`), the wrap
//! and the XOR. The cipher is not AES, so the transcribed block is the only
//! correct implementation we have.

use crate::chain::chain_of;
use crate::{Error, Result, STATE_LEN};

pub const STATE_AT: usize = 0;
pub const BLOCK_AT: usize = 0x2E8;
pub const D_AT: usize = 0x0D;
/// Where the tables sit in the image. They are addressed relative to this,
/// so the image is only as big as the tables are, not as big as their address
/// in the client's own address space.
pub const TABLES_AT: usize = 0x1000;
/// The image the block function runs in: the tables at `TABLES_AT` and the
/// client's own scratch stack, which starts at 0x20000 and grows down.
pub const MEM_SPAN: usize = 0x20000;

/// The client's own tables, taken from the same measured source as the Go
/// reference (`tables_gen.go`); `assets/tables.bin`, sha256
/// `e6ae39f0e866e9bc8d66a08ce4088f5ba489db5c60a8baf7fbc38edba8d1d7dc`.
const TABLES: &[u8] = include_bytes!("../assets/tables.bin");

/// The d-chain permutation table (128x256), from the same source; sha256
/// `715d61daef4a205fffe53618490dc9b4ba4e3b3a6790d7a60904fd494e966a8b`.
const DCHAIN: &[u8] = include_bytes!("../assets/dchain.bin");

/// Hands out one file's keystream from its state and d-chain.
pub struct Keystream {
    mem: Vec<u8>,
    chain: Vec<u8>,
    wrapped: usize,
    buf: [u8; 16],
    pos: usize,
}

impl Keystream {
    /// Sets a state and its chain in place.
    pub fn new(state: &[u8], chain: &[u8]) -> Result<Self> {
        if state.len() != STATE_LEN {
            return Err(Error::new("the key state is 744 bytes"));
        }
        if chain.is_empty() {
            return Err(Error::new("the key state comes with its d-chain"));
        }
        let mut mem = vec![0u8; MEM_SPAN];
        mem[TABLES_AT..TABLES_AT + TABLES.len()].copy_from_slice(TABLES);
        mem[STATE_AT..STATE_AT + STATE_LEN].copy_from_slice(state);
        Ok(Keystream {
            mem,
            chain: chain.to_vec(),
            wrapped: 0,
            buf: [0u8; 16],
            pos: 16,
        })
    }

    /// Advances one block and returns it; folding the next chain byte in when it
    /// took the wrap exit.
    fn next_block(&mut self) -> [u8; 16] {
        if crate::block::block_step(&mut self.mem) {
            self.wrapped += 1;
            if self.wrapped - 1 < self.chain.len() {
                self.mem[D_AT] = self.chain[self.wrapped - 1];
            }
        }
        let mut b = [0u8; 16];
        b.copy_from_slice(&self.mem[BLOCK_AT..BLOCK_AT + 16]);
        b
    }

    /// The next keystream byte.
    pub fn byte(&mut self) -> u8 {
        if self.pos == 16 {
            self.buf = self.next_block();
            self.pos = 0;
        }
        let c = self.buf[self.pos];
        self.pos += 1;
        c
    }

    /// The next `n` bytes of keystream.
    pub fn bytes(&mut self, n: usize) -> Vec<u8> {
        (0..n).map(|_| self.byte()).collect()
    }

    /// XORs `buf` in place, a block at a time: the audio path never holds the
    /// keystream itself, only the bytes it is working on.
    pub fn xor(&mut self, buf: &mut [u8]) {
        let mut at = 0;
        while at < buf.len() {
            if self.pos == 16 {
                self.buf = self.next_block();
                self.pos = 0;
            }
            let take = (16 - self.pos).min(buf.len() - at);
            for (i, byte) in buf[at..at + take].iter_mut().enumerate() {
                *byte ^= self.buf[self.pos + i];
            }
            self.pos += take;
            at += take;
        }
    }
}

/// Hands out the stream a 744-byte state produces, with no file in the way: the
/// same blocks the audio path XORs with, from the first block on.
pub fn bytes_from_state(state: &[u8], n: usize) -> Result<Vec<u8>> {
    let chain = chain_of(state, DCHAIN)?;
    let mut ks = Keystream::new(state, &chain)?;
    Ok(ks.bytes(n))
}

/// XORs `buf` with the keystream a state produces, in place.
pub fn xor_state(state: &[u8], buf: &mut [u8]) -> Result<()> {
    let chain = chain_of(state, DCHAIN)?;
    Keystream::new(state, &chain)?.xor(buf);
    Ok(())
}

/// Asks many candidate states for their first block, which is what a memory
/// sweep needs: it runs over tens of millions of windows in a live heap.
///
/// Two things make this cheap enough to be worth its own type: the image is
/// allocated once instead of per candidate, and the d-chain is left out because
/// the first block cannot see it (a chain byte is folded in only on the wrap
/// exit). So one candidate is a 744-byte copy and one block step.
pub struct FirstBlock {
    mem: Vec<u8>,
}

impl FirstBlock {
    pub fn new() -> Self {
        let mut mem = vec![0u8; MEM_SPAN];
        mem[TABLES_AT..TABLES_AT + TABLES.len()].copy_from_slice(TABLES);
        FirstBlock { mem }
    }

    /// The whole first block: sixteen keystream bytes from one block step, so a
    /// caller can check more than four of them. Four is not as unique as it
    /// sounds once a sweep is looking for hundreds of files at once.
    pub fn open16(&mut self, state: &[u8]) -> Option<[u8; 16]> {
        if state.len() != STATE_LEN {
            return None;
        }
        self.mem[STATE_AT..STATE_AT + STATE_LEN].copy_from_slice(state);
        self.mem[BLOCK_AT..BLOCK_AT + 16].fill(0);
        crate::block::block_step(&mut self.mem);
        let mut block = [0u8; 16];
        block.copy_from_slice(&self.mem[BLOCK_AT..BLOCK_AT + 16]);
        Some(block)
    }
}

impl Default for FirstBlock {
    fn default() -> Self {
        Self::new()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_stream_needs_its_state_and_chain() {
        assert!(Keystream::new(&[0u8; 10], &[0u8; 4]).is_err());
        assert!(Keystream::new(&[0u8; STATE_LEN], &[]).is_err());
        assert!(Keystream::new(&[0u8; STATE_LEN], &[0u8; 4]).is_ok());
    }

    /// The audio path XORs in place; that has to be the same bytes as the
    /// keystream a caller would have asked for, also when a buffer ends
    /// mid-block.
    #[test]
    fn xoring_in_place_is_the_keystream_it_says() {
        let key = crate::hex_decode("8dc6b471f6cebead2c69463e61415cedf9e6787190d72298")
            .expect("the measured key24 is hex");
        let state = crate::state::expand_key24(&key).expect("the derivation program");
        for n in [1usize, 15, 16, 17, 64, 1000] {
            let want = bytes_from_state(&state, n).expect("keystream");
            let mut buf = vec![0u8; n];
            xor_state(&state, &mut buf).expect("keystream");
            assert_eq!(buf, want, "the same {n} bytes");
        }
        let mut ones = vec![0xFFu8; 40];
        let stream = bytes_from_state(&state, 40).expect("keystream");
        xor_state(&state, &mut ones).expect("keystream");
        xor_state(&state, &mut ones).expect("keystream");
        assert_eq!(ones, vec![0xFFu8; 40], "XOR twice is where it started");
        assert_eq!(stream.len(), 40);
    }
}
