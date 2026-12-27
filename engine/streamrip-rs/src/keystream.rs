//! The audio's cipher: table-driven 16-byte blocks over the state, with the
//! d-chain folded in every time the state wraps.
//!
//! The block function is `block.rs` (transcribed from the Go reference's lift, so
//! both sides come from one source). This module is the readable half: the flat
//! image, the wrap, and the XOR.
//!
//! Layout of the image the block function works on — offsets in the image, not
//! in the key state; the state is its first 744 bytes and each new block is
//! written just past it:
//!
//! ```text
//!   0x000000  state (744 bytes)
//!   0x0002E8  the block this call writes (16 bytes)
//!   0x001000  the tables (114688 bytes, assets/tables.bin), seven banks of 0x4000
//!   0x01D000  end of the tables
//!   0x020000  the block function's own scratch stack, growing down
//! ```
//!
//! Measured: the cipher is NOT standard AES (5/5 openssl comparisons differ), so
//! the lifted block function is the only correct implementation we have.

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
}

/// Hands out the stream a 744-byte state produces, with no file in the way: the
/// same blocks the audio path XORs with, from the first block on.
pub fn bytes_from_state(state: &[u8], n: usize) -> Result<Vec<u8>> {
    let chain = chain_of(state, DCHAIN)?;
    let mut ks = Keystream::new(state, &chain)?;
    Ok(ks.bytes(n))
}

/// Asks many candidate states for their first block, which is what a memory
/// sweep needs: it runs over tens of millions of windows in a live heap.
///
/// Two things make this cheap enough to be worth its own type. The image is
/// allocated once instead of once per candidate (that allocation, five and a
/// half megabytes, was the whole cost of a sweep), and the d-chain is left out
/// because the first block cannot see it: a chain byte is folded in only on the
/// wrap exit, and nothing has wrapped before the first block. So one candidate
/// is a 744-byte copy and one block step, not a keystream.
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
}
