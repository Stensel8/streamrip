package rip

import "testing"

// A real gospot log for a track that has no lossless file: the encrypted steps
// are not offered and the HLS rendition wins.
const hlsLog = `FLAC24  not offered for this track
FLAC16  not offered for this track
OGG_320 playplay: the app-role token has no playplay right: 
winner: HLS 256000 bps mp4a.40.2 (AAC, plain, 6880170 bytes) -> /tmp/a.m4a`

// And one where the encrypted path wins.
const flacLog = `FLAC24  verified (flac-frames), downloading the whole object
winner: FLAC24 (FLAC, flac-frames, 22033856 bytes) -> /music/a.flac`

func TestParseGospotLogHLS(t *testing.T) {
	r, err := ParseGospotLog(hlsLog)
	if err != nil {
		t.Fatalf("ParseGospotLog: %v", err)
	}
	if r.Step != "HLS 256000 bps mp4a.40.2" || r.Kind != "AAC" || r.Bytes != "6880170" || r.Path != "/tmp/a.m4a" {
		t.Fatalf("unexpected: %+v", r)
	}
	if len(r.Log) != 4 {
		t.Fatalf("want 4 log lines, got %d", len(r.Log))
	}
}

func TestParseGospotLogFLAC(t *testing.T) {
	r, err := ParseGospotLog(flacLog)
	if err != nil {
		t.Fatalf("ParseGospotLog: %v", err)
	}
	if r.Step != "FLAC24" || r.Kind != "FLAC" || r.Bytes != "22033856" || r.Path != "/music/a.flac" {
		t.Fatalf("unexpected: %+v", r)
	}
}

func TestParseGospotLogNeedsWinner(t *testing.T) {
	if _, err := ParseGospotLog("FLAC24  not offered for this track\n"); err == nil {
		t.Fatal("want an error when no winner line is present")
	}
}

func TestRipWithGospotRejectsBadURI(t *testing.T) {
	if _, err := RipWithGospot("https://open.spotify.com/track/x", ""); err == nil {
		t.Fatal("want an error for a non-spotify:track uri")
	}
}
