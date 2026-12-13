// The direct backend's helper, not a command anyone types: streamrip builds it
// and calls it once per track. The command you use is `streamrip`; this binary
// only exists so the decode runs in one small process of its own.
//
//	streamrip <track id> <duration s> <out path>
//
// The login comes in through the environment: STREAMRIP_SPOTIFY_TOKEN. The work
// itself is in the importable package; this file only parses arguments, passes
// progress through, and turns the returned error into an exit code.
package main

import (
	"fmt"
	"os"
	"strconv"

	rip "rip"
)

func main() {
	if len(os.Args) != 4 {
		say("usage: streamrip <track id> <duration s> <out path>")
		os.Exit(rip.ExitUsage)
	}
	trackID, outPath := os.Args[1], os.Args[3]
	duration, err := strconv.ParseFloat(os.Args[2], 64)
	if err != nil {
		say("the duration is a number of seconds")
		os.Exit(rip.ExitUsage)
	}

	rip.Progress = os.Stderr
	if err := rip.Rip(trackID, duration, outPath, os.Getenv("STREAMRIP_SPOTIFY_TOKEN")); err != nil {
		say(err.Error())
		os.Exit(rip.ExitCode(err))
	}
}

func say(message string) {
	fmt.Fprintln(os.Stderr, message)
}
