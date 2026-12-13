// The audio's cipher, as something you can read a file through.
//
// The lossless objects on the CDN are not encrypted with a standard cipher: they
// are XORed with 16-byte blocks from a table-driven function over a 744-byte
// key state, one state per audio file. Every so often that state wraps and the
// next byte of the d-chain is folded in, which is why the chain travels with
// the state.
//
// This file is the readable half of the cipher: the state's layout, the chain,
// the wrap, the XOR, and a Decryptor that hands out blocks. The block function
// itself is the lift in block.go, one call per block.
package rip

// Where things live in the flat image the block function works on. These are
// offsets in that image, not in the key state: the state is its first 744
// bytes, and the block function writes each new block just past it.
const (
	stateAt  = 0
	blockAt  = 0x2E8
	dAt      = 0x0D
	rowKeyAt = 0x2E4
	tablesAt = 0x58CC74
	memSpan  = 0x5A8C74
)

// chainLen is how many d values one chain holds: four full turns of the
// permutation, which is more than a file needs.
const chainLen = 4 * 256

// Decryptor is one file's cipher. A half-used block is kept, so a caller may
// hand it chunks of any size and the blocks stay in phase.
type Decryptor struct {
	mem     []byte // the flat image: key state, and the tables past it
	chain   []byte // this state's d-chain
	wrapped int    // how often the state wrapped so far
	buf     [16]byte
	pos     int
}

// newDecryptor takes a file's key state and its d-chain and sets them in place.
// The state is copied, so the caller keeps ownership of its buffer.
func newDecryptor(state, chain []byte) (*Decryptor, error) {
	if len(state) != 744 {
		return nil, errStateSize
	}
	if len(chain) == 0 {
		return nil, errNoChain
	}
	mem := make([]byte, memSpan)
	copy(mem[tablesAt:], keystreamTables)
	copy(mem[stateAt:], state)
	return &Decryptor{mem: mem, chain: chain, pos: 16}, nil
}

// cipherError is a refusal of this file, not of the caller's.
type cipherError string

func (e cipherError) Error() string { return string(e) }

const (
	errStateSize = cipherError("the key state is 744 bytes")
	errNoChain   = cipherError("the key state comes with its d-chain")
)

// next advances the state by one block and reports whether it wrapped.
func (d *Decryptor) next() []byte {
	if blockStep(d.mem) {
		d.wrapped++
		if d.wrapped-1 < len(d.chain) {
			d.mem[dAt] = d.chain[d.wrapped-1]
		}
	}
	return d.mem[blockAt : blockAt+16]
}

// blockByte hands out the next keystream byte.
func (d *Decryptor) blockByte() byte {
	if d.pos == 16 {
		copy(d.buf[:], d.next())
		d.pos = 0
	}
	c := d.buf[d.pos]
	d.pos++
	return c
}

// Keystream returns the next n bytes of the keystream.
func (d *Decryptor) Keystream(n int) []byte {
	out := make([]byte, n)
	for i := 0; i < n; i++ {
		out[i] = d.blockByte()
	}
	return out
}

// Decrypt writes src XOR keystream into dst and returns how many bytes it
// wrote. dst must be at least as long as src.
func (d *Decryptor) Decrypt(dst, src []byte) int {
	if len(dst) < len(src) {
		panic("Decrypt: destination smaller than source")
	}
	for i := range src {
		dst[i] = src[i] ^ d.blockByte()
	}
	return len(src)
}

// Wraps is how often the state wrapped so far; it shows a cipher is advancing.
func (d *Decryptor) Wraps() int { return d.wrapped }
