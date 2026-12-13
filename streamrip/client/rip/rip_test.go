// The rip's own tests: the chain's shape, the wire format's round trip, and
// the first blocks of a known keystream, pinned.
package rip

import (
	"bytes"
	"encoding/hex"
	"path/filepath"
	"testing"
)

func TestEveryRowIsOneCycleOverAllBytes(t *testing.T) {
	table := dChain
	for row := 0; row < 128; row++ {
		seen := make([]bool, 256)
		d := byte(0)
		for i := 0; i < 256; i++ {
			d = table[row*256+int(d)]
			seen[d] = true
		}
		for v := 0; v < 256; v++ {
			if !seen[v] {
				t.Fatalf("row %d does not reach %d", row, v)
			}
		}
	}
}

func TestTheChainIsTheOrbitOfTheState(t *testing.T) {
	table := dChain
	state := make([]byte, 744)
	state[0x2e4] = 0x21 // a row key
	state[0x0d] = 0x7f
	chain, err := chainOf(state, table)
	if err != nil {
		t.Fatal(err)
	}
	if len(chain) != 1024 {
		t.Fatalf("the chain is %d long, not 1024", len(chain))
	}
	row := table[int(state[0x2e4]&0x7f)*256:]
	d := state[0x0d]
	for i := 0; i < 1024; i++ {
		d = row[d]
		if chain[i] != d {
			t.Fatalf("the chain walks off at %d", i)
		}
	}
}

func TestTheWireFormatRoundTrips(t *testing.T) {
	var body []byte
	body = putFieldBytes(body, 1, []byte("spotify:track:x"))
	sub := putFieldInt(nil, 1, 10)
	body = putFieldBytes(body, 2, sub)
	sub = putFieldInt(nil, 1, 5)
	body = putFieldBytes(body, 2, sub)
	whole, err := parseMsg(putFieldBytes(nil, 2, body))
	if err != nil {
		t.Fatal(err)
	}
	one, err := parseMsg(whole[2][0].b)
	if err != nil {
		t.Fatal(err)
	}
	if string(one[1][0].b) != "spotify:track:x" {
		t.Fatalf("the track came back as %q", one[1][0].b)
	}
	inner, err := parseMsg(one[2][0].b)
	if err != nil {
		t.Fatal(err)
	}
	if len(inner[1]) == 0 || inner[1][0].n != 10 {
		t.Fatal("the first subfield came back wrong")
	}
}

// The first four blocks of the all-zero state's keystream, as the backend's
// own reference measured them: a pin on the tables and the cipher together.
// The wraps fold an 0x41 chain in, the way the reference was pinned.
func TestTheStreamMakesTheKnownBlocks(t *testing.T) {
	state := make([]byte, 744) // the all-zero state
	chain := bytes.Repeat([]byte{0x41}, 8)
	ks, err := newDecryptor(state, chain)
	if err != nil {
		t.Fatal(err)
	}
	plain := make([]byte, 64)
	ks.Decrypt(plain, plain)
	want, err := hex.DecodeString(
		"8e169d765bad95f0d15d484bd2980573" +
			"0f6df2fda9eb3f237267534a77e12e2a" +
			"0f6df2fda9eb3f237267534a77e12e2a" +
			"0f6df2fda9eb3f237267534a77e12e2a")
	if err != nil {
		t.Fatal(err)
	}
	if !bytes.Equal(plain, want) {
		t.Fatalf("the first blocks are not the known ones:\n got: %x\nwant: %x", plain, want)
	}
}

// A chunked download hands the stream whatever the CDN gives back, so a block
// split over two chunks must not slip a byte. This pins that: the same bytes in
// uneven pieces have to give the same plaintext as one piece.
func TestUnevenChunksStayInPhase(t *testing.T) {
	state := make([]byte, 744)
	chain := bytes.Repeat([]byte{0x41}, 8)
	whole, err := newDecryptor(state, chain)
	if err != nil {
		t.Fatal(err)
	}
	want := make([]byte, 96)
	whole.Decrypt(want, want)

	split, err := newDecryptor(state, chain)
	if err != nil {
		t.Fatal(err)
	}
	got := make([]byte, 96)
	at := 0
	for _, n := range []int{7, 1, 16, 40, 32} {
		split.Decrypt(got[at:at+n], got[at:at+n])
		at += n
	}
	if !bytes.Equal(got, want) {
		t.Fatalf("uneven chunks drift:\n got: %x\nwant: %x", got, want)
	}
}

func TestAStreamNeedsItsStateAndChain(t *testing.T) {
	if _, err := newDecryptor(make([]byte, 743), []byte{1}); err == nil {
		t.Fatal("a short state was accepted")
	}
	if _, err := newDecryptor(make([]byte, 744), nil); err == nil {
		t.Fatal("a stream without a chain was accepted")
	}
}

func TestTheKeyMaterialLivesUnderTheUsersData(t *testing.T) {
	t.Setenv("STREAMRIP_KEYS_DIR", "")
	home := t.TempDir()
	t.Setenv("HOME", home)
	want := filepath.Join(home, ".local", "share", "streamrip", "keys")
	if got := keysDir(); got != want {
		t.Fatalf("keysDir() = %q, want %q", got, want)
	}
	// Naming another one is for tests, and it wins.
	t.Setenv("STREAMRIP_KEYS_DIR", "/tmp/elsewhere")
	if got := keysDir(); got != "/tmp/elsewhere" {
		t.Fatalf("keysDir() = %q, want the named one", got)
	}
}
