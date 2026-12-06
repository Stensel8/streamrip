// The wrap d-chain: the state's own advance, from the keyed table the
// backend ships (dchain.bin, one 256-byte row per 7-bit key).
package main

import "os"

func wrapChain(state []byte, table []byte) ([]byte, error) {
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
