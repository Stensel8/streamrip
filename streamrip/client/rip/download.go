// Rip: one track, taken from the service and finished as a file.
//
// This is the importable side of the tool. A caller hands in the track id, the
// duration the service reports, the path to write, and the login token; it gets
// back either nothing or an error that carries the exit code the CLI uses.
//
//	rip.Rip(trackID, duration, outPath, token)
//
// Exit codes, also what ExitCode returns:
//
//	2 usage · 3 no lossless file · 4 key material missing · 5 login stale
//	6 the key material is not this track's · 7 the file is not the track's
//	length · 8 the service is unreachable · 10 ffprobe is missing
package rip

import (
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"os/exec"
	"strconv"
	"strings"
)

// Exit codes of the CLI, and of ExitCode.
const (
	ExitUsage      = 2
	ExitNoLossless = 3
	ExitNoKeys     = 4
	ExitStaleLogin = 5
	ExitWrongKeys  = 6
	ExitWrongFile  = 7
	ExitService    = 8
	ExitNoFFprobe  = 10
)

// Progress receives the number of plain bytes written so far, one line per
// chunk. A nil Progress means "nothing".
var Progress io.Writer

// wrongKeys says the keystream did not turn the object into fLaC, so the state
// on disk is not this file's.
type wrongKeys struct{}

func (*wrongKeys) Error() string { return "the key material is wrong" }

// stageError carries the exit code that belongs to a failure.
type stageError struct {
	code int
	err  error
}

func (e *stageError) Error() string { return e.err.Error() }
func (e *stageError) Unwrap() error { return e.err }

func fail(code int, err error) error {
	if err == nil {
		return nil
	}
	if status, ok := err.(*statusError); ok && status.code == 401 {
		return &stageError{ExitStaleLogin, errors.New("the login is stale")}
	}
	if strings.Contains(err.Error(), "no lossless file") {
		return &stageError{ExitNoLossless, err}
	}
	return &stageError{code, err}
}

// ExitCode is the code the CLI exits with for this error; 0 for nil.
func ExitCode(err error) int {
	if err == nil {
		return 0
	}
	var staged *stageError
	if errors.As(err, &staged) {
		return staged.code
	}
	return ExitService
}

// Rip downloads one track with the key state that is on disk for its lossless
// file, checks the result against the duration, and returns when the file is
// the track's.
func Rip(trackID string, duration float64, outPath, token string) error {
	if duration <= 0 {
		return fail(ExitUsage, errors.New("the duration is a number of seconds"))
	}
	if token == "" {
		return fail(ExitStaleLogin, errors.New("no login in STREAMRIP_SPOTIFY_TOKEN"))
	}
	client := newClient()
	job, err := prepare(client, token, trackID)
	if err != nil {
		return err
	}
	if err := writeFLAC(outPath, client, job); err != nil {
		return err
	}
	if err := aboutRight(outPath, duration); err != nil {
		os.Remove(outPath)
		return fail(ExitWrongFile, err)
	}
	return nil
}

// job is everything one rip needs before its first byte: where the file is, how
// long it is, and how to unwrap it.
type job struct {
	url   string
	total int
	keys  *Decryptor
}

// prepare asks the service for the track's lossless file, loads that file's key
// state, and builds the keystream. It returns the failure already coded, since
// every step has its own exit code.
func prepare(client *http.Client, token, trackID string) (job, error) {
	file, err := whichLossless(client, token, trackID)
	if err != nil {
		return job{}, fail(ExitService, err)
	}
	state, err := loadState(file.fileID)
	if err != nil {
		return job{}, fail(ExitNoKeys, err)
	}
	chain, err := chainOf(state, dChain)
	if err != nil {
		return job{}, fail(ExitNoKeys, fmt.Errorf("the d-chain: %w", err))
	}
	keys, err := newDecryptor(state, chain)
	if err != nil {
		return job{}, fail(ExitNoKeys, fmt.Errorf("the keystream: %w", err))
	}
	url, err := where(client, token, file)
	if err != nil {
		return job{}, fail(ExitService, err)
	}
	total, err := howLong(client, url)
	if err != nil {
		return job{}, fail(ExitService, err)
	}
	return job{url: url, total: total, keys: keys}, nil
}

// writeFLAC takes the file from its CDN and writes it unwrapped, reporting the
// bytes written as it goes. A file that does not start with fLaC means the key
// state belongs to another file, and a half-written file is removed again.
func writeFLAC(outPath string, client *http.Client, job job) error {
	out, err := os.Create(outPath)
	if err != nil {
		return fail(ExitUsage, err)
	}
	wrote := 0
	first := true
	write := func(chunk []byte) error {
		plain := make([]byte, len(chunk))
		job.keys.Decrypt(plain, chunk)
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
		if Progress != nil {
			fmt.Fprintf(Progress, "%d\n", wrote)
		}
		return nil
	}
	err = take(client, job.url, job.total, write)
	if err != nil {
		out.Close()
		os.Remove(outPath)
		if _, ok := err.(*wrongKeys); ok {
			return fail(ExitWrongKeys, errors.New("the first bytes are not fLaC: the key material is wrong"))
		}
		return fail(ExitService, err)
	}
	if err := out.Close(); err != nil {
		return fail(ExitUsage, err)
	}
	return nil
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
