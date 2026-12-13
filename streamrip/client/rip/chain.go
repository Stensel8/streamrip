// The wrap d-chain: a key state's own advance.
//
// The state picks one row of the permutation (state[0x2E4] & 0x7F) and the
// chain is the orbit of state[0x0D] through it: one 256-byte row per key, and
// four turns so a whole file is covered.
package rip

import "os"

func chainOf(state, table []byte) ([]byte, error) {
	if len(state) != 744 {
		return nil, os.ErrInvalid
	}
	if len(table) != 128*256 {
		return nil, os.ErrInvalid
	}
	row := table[int(state[0x2e4]&0x7f)*256:]
	chain := make([]byte, 0, 1024)
	d := state[0x0d]
	for i := 0; i < 4; i++ {
		for j := 0; j < 256; j++ {
			d = row[d]
			chain = append(chain, d)
		}
	}
	return chain, nil
}
