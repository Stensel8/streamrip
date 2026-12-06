// The rip itself: one track, taken from the service and finished as a file.
//
//	rip <track id> <duration s> <out path>
//
// The login (the desktop role's access token) and the key material (the
// keys directory) come in through the environment: STREAMRIP_SPOTIFY_TOKEN
// and STREAMRIP_DIRECT_KEYS. The tables (keystream.bin, dchain.bin) sit
// next to this binary, or in the directory STREAMRIP_TABLES_DIR names.
//
// Exit: 0 the file is the track's. 2 usage. 3 the track has no lossless
// file. 4 the track's key material is missing. 5 the login is stale.
// 6 the key material is not this track's. 7 the file is not about the
// track's length. 8 the service is unreachable. 10 ffprobe is missing.
package main

import (
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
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
		say("usage: rip <track id> <duration s> <out path>")
		os.Exit(2)
	}
	trackID, outPath := os.Args[1], os.Args[3]
	duration, err := strconv.ParseFloat(os.Args[2], 64)
	if err != nil || duration <= 0 {
		say("the duration is a number of seconds")
		os.Exit(2)
	}
	token := os.Getenv("STREAMRIP_SPOTIFY_TOKEN")
	if token == "" {
		say("no login in STREAMRIP_SPOTIFY_TOKEN")
		os.Exit(5)
	}
	keysDir := os.Getenv("STREAMRIP_DIRECT_KEYS")
	if keysDir == "" {
		say("no keys directory in STREAMRIP_DIRECT_KEYS")
		os.Exit(4)
	}

	client := newClient()

	file, err := whichLossless(client, token, trackID)
	if err != nil {
		exitFor(err)
	}

	state, err := keyState(keysDir, file.fileID)
	if err != nil {
		say(err.Error())
		os.Exit(4)
	}

	tablesDir := os.Getenv("STREAMRIP_TABLES_DIR")
	if tablesDir == "" {
		tablesDir = tablesNextToBinary()
	}
	table, err := os.ReadFile(filepath.Join(tablesDir, "dchain.bin"))
	if err != nil {
		say("the d-chain table: " + err.Error())
		os.Exit(4)
	}
	chain, err := wrapChain(state, table)
	if err != nil {
		say("the d-chain: " + err.Error())
		os.Exit(4)
	}

	ks, err := os.ReadFile(filepath.Join(tablesDir, "keystream.bin"))
	if err != nil {
		say("the keystream table: " + err.Error())
		os.Exit(4)
	}
	mem := make([]byte, memSpan)
	copy(mem[tablesAt:], ks)
	copy(mem[stateAt:], state)

	url, err := where(client, token, file)
	if err != nil {
		exitFor(err)
	}
	total, err := howLong(client, url)
	if err != nil {
		say(err.Error())
		os.Exit(8)
	}

	out, err := os.Create(outPath)
	if err != nil {
		say(err.Error())
		os.Exit(2)
	}
	wrapped, wrote := 0, 0
	first := true
	write := func(chunk []byte) error {
		plain, err := undo(chunk, mem, &wrapped, chain)
		if err != nil {
			return err
		}
		if first {
			if string(plain[:4]) != "fLaC" {
				return &wrongKeys{}
			}
			first = false
		}
		if _, err := out.Write(plain); err != nil {
			return err
		}
		wrote += len(chunk)
		fmt.Fprintf(os.Stderr, "%d\n", wrote) // the progress, one line per chunk
		return nil
	}
	if err := take(client, url, total, write); err != nil {
		out.Close()
		os.Remove(outPath)
		if _, ok := err.(*wrongKeys); ok {
			say("the first bytes are not fLaC: the key material is wrong")
			os.Exit(6)
		}
		say(err.Error())
		os.Exit(8)
	}
	if err := out.Close(); err != nil {
		say(err.Error())
		os.Exit(2)
	}

	if err := aboutRight(outPath, duration); err != nil {
		os.Remove(outPath)
		say(err.Error())
		os.Exit(7)
	}
}

func say(message string) {
	fmt.Fprintln(os.Stderr, message)
}

// exitFor maps the service's own refusals to the tool's exit codes.
func exitFor(err error) {
	if status, ok := err.(*statusError); ok && status.code == 401 {
		say("the login is stale")
		os.Exit(5)
	}
	if strings.Contains(err.Error(), "no lossless file") {
		say(err.Error())
		os.Exit(3)
	}
	say(err.Error())
	os.Exit(8)
}

type wrongKeys struct{}

func (*wrongKeys) Error() string { return "the key material is wrong" }

// keyState reads the track's saved state from the keys directory.
func keyState(keysDir string, fileID []byte) ([]byte, error) {
	path := filepath.Join(keysDir, hex.EncodeToString(fileID)+".json")
	raw, err := os.ReadFile(path)
	if err != nil {
		return nil, fmt.Errorf("no key material for %x: save its state once as %s",
			fileID, path)
	}
	var entry struct {
		State string `json:"state"`
	}
	if err := json.Unmarshal(raw, &entry); err != nil || entry.State == "" {
		return nil, fmt.Errorf("the entry for %x carries no state: save the 744-byte state, not the key it came with",
			fileID)
	}
	state, err := hex.DecodeString(entry.State)
	if err != nil || len(state) != 744 {
		return nil, fmt.Errorf("the entry for %x carries no 744-byte state", fileID)
	}
	return state, nil
}

// undo turns one chunk of the file into the track: one keystream block per
// 16 bytes, wrapping the chain in as the state wraps. The blocks stay in
// order, so the chunk boundaries do not matter.
func undo(chunk []byte, mem []byte, wrapped *int, chain []byte) ([]byte, error) {
	plain := make([]byte, len(chunk))
	for i := 0; i < len(chunk); i += 16 {
		if prfCall(mem) {
			*wrapped++
			if *wrapped-1 < len(chain) {
				mem[dAt] = chain[*wrapped-1]
			}
		}
		block := mem[blockAt : blockAt+16]
		n := len(chunk) - i
		if n > 16 {
			n = 16
		}
		for j := 0; j < n; j++ {
			plain[i+j] = chunk[i+j] ^ block[j]
		}
	}
	return plain, nil
}

// aboutRight: the file is a track of about the track's length.
func aboutRight(path string, duration float64) error {
	ffprobe, err := exec.LookPath("ffprobe")
	if err != nil {
		return fmt.Errorf("ffprobe is missing, and the file cannot be checked")
	}
	done := exec.Command(ffprobe, "-v", "error", "-show_entries", "format=duration",
		"-of", "default=noprint_wrappers=1:nokey=1", path)
	out, err := done.Output()
	if err != nil || len(out) == 0 {
		return fmt.Errorf("the file is not one ffprobe can read")
	}
	seconds, err := strconv.ParseFloat(strings.TrimSpace(string(out)), 64)
	if err != nil {
		return fmt.Errorf("the file has no readable length")
	}
	if seconds < duration*0.5 || seconds > duration*1.5+15 {
		return fmt.Errorf("the file is %.0fs, not about %.0fs: the key material is not this track's",
			seconds, duration)
	}
	return nil
}

func tablesNextToBinary() string {
	exe, err := os.Executable()
	if err != nil {
		return "."
	}
	return filepath.Dir(exe)
}
