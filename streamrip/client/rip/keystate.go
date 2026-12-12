// The key material: what a file's audio is wrapped with, kept per file id.
//
// It is the tool's own, not the user's to point at or look after: one file per
// audio file id, in the place streamrip keeps its own things.
package main

import (
	"os"
	"path/filepath"
)

// keptStates is the directory the per-file states live in. Naming another one
// is for tests.
func keptStates() string {
	if dir := os.Getenv("STREAMRIP_KEYS_DIR"); dir != "" {
		return dir
	}
	home, err := os.UserHomeDir()
	if err != nil {
		return filepath.Join(os.TempDir(), "streamrip", "keys")
	}
	return filepath.Join(home, ".local", "share", "streamrip", "keys")
}
