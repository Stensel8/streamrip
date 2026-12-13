// The client-free download path, as an external tool.
//
// gospot walks the representation chain (FLAC24, FLAC16, OGG_320 and finally the
// unencrypted HLS AAC rendition), verifies every encrypted candidate against its
// own plaintext before it may win, and prints one "winner:" line saying which
// step produced the bytes. Nothing here starts the Spotify client; only a plain
// device-code bearer token is used.
package rip

import (
	"bufio"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"strings"
)

// Ripped is what one gospot run produced.
type Ripped struct {
	Step  string   // FLAC24, FLAC16, OGG_320 or "HLS <bps> <codec>"
	Kind  string   // FLAC or AAC
	Bytes string   // byte count as gospot reported it
	Path  string   // where the audio landed
	Log   []string // every step line, for the caller's own logging
}

// GospotBinary resolves the gospot CLI: $GOSPOT_BIN first, then $PATH.
func GospotBinary() (string, error) {
	if p := os.Getenv("GOSPOT_BIN"); p != "" {
		if _, err := os.Stat(p); err != nil {
			return "", fmt.Errorf("GOSPOT_BIN=%s: %w", p, err)
		}
		return p, nil
	}
	return exec.LookPath("gospot")
}

// RipWithGospot downloads one track through gospot without starting the client.
// out empty means gospot writes to its stdout, which only makes sense for a
// pipe; callers normally pass a path.
func RipWithGospot(trackURI, out string) (Ripped, error) {
	bin, err := GospotBinary()
	if err != nil {
		return Ripped{}, err
	}
	if !strings.HasPrefix(trackURI, "spotify:track:") {
		return Ripped{}, fmt.Errorf("want spotify:track:<id>, got %q", trackURI)
	}
	args := []string{"get", "-track", trackURI}
	if out != "" {
		args = append(args, "-o", out)
	}
	cmd := exec.Command(bin, args...)
	var stderr strings.Builder
	cmd.Stderr = &stderr
	if out == "" {
		cmd.Stdout = os.Stdout
	}
	if err := cmd.Run(); err != nil {
		return Ripped{}, fmt.Errorf("gospot: %w: %s", err, strings.TrimSpace(stderr.String()))
	}

	res, err := ParseGospotLog(stderr.String())
	if err != nil {
		return Ripped{}, err
	}
	if res.Path == "" {
		res.Path = out
	}
	return res, nil
}

// ParseGospotLog turns gospot's stderr into a Ripped value. It is exported so it
// can be tested without the network, and it fails when no winner line is present.
func ParseGospotLog(log string) (Ripped, error) {
	res := Ripped{}
	sc := bufio.NewScanner(strings.NewReader(log))
	for sc.Scan() {
		line := strings.TrimRight(sc.Text(), "\r")
		if line == "" {
			continue
		}
		res.Log = append(res.Log, line)
		if !strings.HasPrefix(line, "winner: ") {
			continue
		}
		// winner: FLAC24 (FLAC, flac-frames, 22033856 bytes) -> /path
		rest := strings.TrimPrefix(line, "winner: ")
		if i := strings.Index(rest, " ("); i > 0 {
			res.Step = rest[:i]
		}
		if i := strings.Index(rest, "("); i >= 0 {
			inner := rest[i+1:]
			if j := strings.Index(inner, ")"); j > 0 {
				parts := strings.Split(inner[:j], ", ")
				if len(parts) > 0 {
					res.Kind = parts[0]
				}
				if len(parts) > 2 {
					res.Bytes = strings.TrimSuffix(parts[2], " bytes")
				}
			}
		}
		if i := strings.Index(rest, " -> "); i > 0 {
			res.Path = rest[i+4:]
		}
	}
	if res.Step == "" {
		return Ripped{}, errors.New("gospot produced no winner line")
	}
	return res, nil
}
