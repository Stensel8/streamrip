// The direct backend's fast keystream: the same bytes the built-in Python
// one writes, quicker about it.
//
//	keystream <state hex> <dseq hex> <blocks>
//
// The tables are keystream.bin next to this binary, or the file the
// STREAMRIP_KEYSTREAM_TABLES environment variable names. The keystream
// goes to standard output; errors go to standard error.
package main

import (
	"encoding/binary"
	"encoding/hex"
	"fmt"
	"os"
	"path/filepath"
	"strconv"
)

const (
	memSpan  = 0x5A8C74 // everything the PRF touches, state to tables
	tablesAt = 0x58CC74
	stateAt  = 0
	blockAt  = 0x2E8
	dAt      = 0x0D
)

func main() {
	if len(os.Args) != 4 {
		fmt.Fprintln(os.Stderr, "usage: keystream <state hex> <dseq hex> <blocks>")
		os.Exit(2)
	}
	state, err := hex.DecodeString(os.Args[1])
	if err != nil || len(state) != 744 {
		fmt.Fprintln(os.Stderr, "the state is 744 bytes, as hex")
		os.Exit(2)
	}
	dseq, err := hex.DecodeString(os.Args[2])
	if err != nil {
		fmt.Fprintln(os.Stderr, "the d-sequence is hex")
		os.Exit(2)
	}
	blocks, err := strconv.ParseUint(os.Args[3], 10, 64)
	if err != nil || blocks == 0 {
		fmt.Fprintln(os.Stderr, "the block count is a positive number")
		os.Exit(2)
	}
	tables, err := os.ReadFile(tablesPath())
	if err != nil {
		fmt.Fprintln(os.Stderr, "the tables:", err)
		os.Exit(2)
	}
	mem := make([]byte, memSpan)
	copy(mem[tablesAt:], tables)
	copy(mem[stateAt:], state)
	out := make([]byte, blocks*16)
	wrapped, at := 0, 0
	for i := uint64(0); i < blocks; i++ {
		if prfCall(mem) {
			wrapped++
			if wrapped-1 < len(dseq) {
				mem[dAt] = dseq[wrapped-1]
			}
		}
		binary.LittleEndian.PutUint64(out[at:], binary.LittleEndian.Uint64(mem[blockAt:]))
		binary.LittleEndian.PutUint64(out[at+8:], binary.LittleEndian.Uint64(mem[blockAt+8:]))
		at += 16
	}
	if _, err := os.Stdout.Write(out); err != nil {
		fmt.Fprintln(os.Stderr, "writing the keystream:", err)
		os.Exit(3)
	}
}

func tablesPath() string {
	if p := os.Getenv("STREAMRIP_KEYSTREAM_TABLES"); p != "" {
		return p
	}
	exe, err := os.Executable()
	if err != nil {
		return "keystream.bin"
	}
	return filepath.Join(filepath.Dir(exe), "keystream.bin")
}
