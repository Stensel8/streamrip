//! The wrap d-chain: a key state's own advance.
//!
//! The state picks one row of the permutation (`state[0x2E4] & 0x7F`) and the
//! chain is the orbit of `state[0x0D]` through it: one 256-byte row per key, and
//! four turns so a whole file is covered. Ported from the Go reference
//! (`chain.go`), which is verified against the shipped decoder's states.

use crate::{CHAIN_LEN, Error, Result, STATE_LEN};

const D_AT: usize = 0x0D;
const ROW_KEY_AT: usize = 0x2E4;

/// Builds a state's d-chain from the 128x256 permutation table.
///
/// `table` is the client's own table (`dChain` in the Go reference, 32768
/// bytes). It is a parameter and not shipped here on purpose: the table is
/// measured data, and the port should not pretend to own it until it is
/// embedded from the same source.
pub fn chain_of(state: &[u8], table: &[u8]) -> Result<Vec<u8>> {
    if state.len() != STATE_LEN {
        return Err(Error::new("the key state is 744 bytes"));
    }
    if table.len() != 128 * 256 {
        return Err(Error::new("the permutation table is 128*256 bytes"));
    }
    let row_start = (state[ROW_KEY_AT] & 0x7F) as usize * 256;
    let row = &table[row_start..row_start + 256];
    let mut chain = Vec::with_capacity(CHAIN_LEN);
    let mut d = state[D_AT];
    for _ in 0..4 {
        for _ in 0..256 {
            d = row[d as usize];
            chain.push(d);
        }
    }
    Ok(chain)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// A table whose every row is one cycle over all byte values: the property
    /// the real table has (see the Go test `TestEveryRowIsOneCycleOverAllBytes`).
    fn cycle_table() -> Vec<u8> {
        let mut t = vec![0u8; 128 * 256];
        for r in 0..128 {
            for i in 0..256 {
                t[r * 256 + i] = ((i + 1) % 256) as u8;
            }
        }
        t
    }

    #[test]
    fn every_row_is_one_cycle() {
        let t = cycle_table();
        for r in 0..128 {
            let mut seen = [false; 256];
            let mut d = 0u8;
            for _ in 0..256 {
                d = t[r * 256 + d as usize];
                assert!(!seen[d as usize], "row {} hits {} twice", r, d);
                seen[d as usize] = true;
            }
            assert!(
                seen.iter().all(|&x| x),
                "row {} does not cover every byte",
                r
            );
        }
    }

    #[test]
    fn the_chain_is_the_orbit_of_the_state() {
        let t = cycle_table();
        let mut state = vec![0u8; STATE_LEN];
        state[D_AT] = 7;
        state[ROW_KEY_AT] = 3;
        let chain = chain_of(&state, &t).unwrap();
        assert_eq!(chain.len(), CHAIN_LEN);
        // with the +1 table the orbit is simply 8,9,10,...
        assert_eq!(chain[0], 8);
        assert_eq!(chain[1], 9);
        assert_eq!(chain[255], 7);
    }

    #[test]
    fn a_state_needs_its_size() {
        assert!(chain_of(&[0u8; 10], &cycle_table()).is_err());
        assert!(chain_of(&[0u8; STATE_LEN], &[0u8; 16]).is_err());
    }
}
