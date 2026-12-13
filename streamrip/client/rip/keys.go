// The key material: the 744-byte key state a file's audio is wrapped with.
//
// One state per audio file id, kept where streamrip keeps its own things, and
// never something the user has to assemble by hand. The file is JSON so the
// note that came with the capture travels with it.
package rip

import (
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
)

// keysDir is the directory the per-file states live in. Naming another one
// is for tests.
func keysDir() string {
	if dir := os.Getenv("STREAMRIP_KEYS_DIR"); dir != "" {
		return dir
	}
	home, err := os.UserHomeDir()
	if err != nil {
		return filepath.Join(os.TempDir(), "streamrip", "keys")
	}
	return filepath.Join(home, ".local", "share", "streamrip", "keys")
}

// loadState reads the 744-byte state this file's audio is wrapped with. One
// file per audio file id, next to the user's data, JSON so the note travels
// with it.
func loadState(fileID []byte) ([]byte, error) {
	path := filepath.Join(keysDir(), hex.EncodeToString(fileID)+".json")
	raw, err := os.ReadFile(path)
	if err != nil {
		return nil, fmt.Errorf(
			"Spotify's audio key for %x is not here (%s), and this build cannot "+
				"work one out: the track comes from YouTube Music", fileID, path)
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
