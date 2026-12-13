// The service side of the rip: the wire format, the two questions the
// backend asks (which lossless file a track has, where it is served), and
// the file itself, in range chunks.
package rip

import (
	"bytes"
	"compress/gzip"
	"encoding/binary"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"strconv"
	"strings"
	"time"
)

const (
	api      = "https://spclient.wg.spotify.com"
	flac     = 16
	flac24   = 22
	chunkLen = 3 * 1024 * 1024 // one CDN request's worth
)

var headers = map[string]string{
	"User-Agent":          "Spotify/129500453 Linux/Unknown",
	"spotify-app-version": "129500453",
	"app-platform":        "Linux",
	"Accept":              "application/x-protobuf",
	"Content-Type":        "application/x-protobuf",
}

// --- the wire format (protobuf, the fields the service uses) ---------------

type val struct {
	n uint64
	b []byte
}
type msg map[uint64][]val

var errWire = errors.New("the service answered something the wire format cannot hold")

func putVarint(out []byte, n uint64) []byte {
	for {
		b := byte(n & 0x7f)
		n >>= 7
		if n != 0 {
			out = append(out, b|0x80)
			continue
		}
		return append(out, b)
	}
}

func putFieldInt(out []byte, number, value uint64) []byte {
	out = putVarint(out, number<<3)
	return putVarint(out, value)
}

func putFieldBytes(out []byte, number uint64, value []byte) []byte {
	out = putVarint(out, number<<3|2)
	out = putVarint(out, uint64(len(value)))
	return append(out, value...)
}

func readVarint(buf []byte, at *int) (uint64, error) {
	var v uint64
	var shift uint
	for {
		if *at >= len(buf) {
			return 0, errWire
		}
		b := buf[*at]
		*at++
		v |= uint64(b&0x7f) << shift
		if b&0x80 == 0 {
			return v, nil
		}
		shift += 7
	}
}

func parseMsg(buf []byte) (msg, error) {
	m := msg{}
	at := 0
	for at < len(buf) {
		tag, err := readVarint(buf, &at)
		if err != nil {
			return nil, err
		}
		number, wire := tag>>3, tag&7
		switch wire {
		case 0:
			v, err := readVarint(buf, &at)
			if err != nil {
				return nil, err
			}
			m[number] = append(m[number], val{n: v})
		case 2:
			l, err := readVarint(buf, &at)
			if err != nil {
				return nil, err
			}
			if at+int(l) > len(buf) {
				return nil, errWire
			}
			m[number] = append(m[number], val{b: buf[at : at+int(l)]})
			at += int(l)
		case 5:
			if at+4 > len(buf) {
				return nil, errWire
			}
			m[number] = append(m[number], val{n: uint64(binary.LittleEndian.Uint32(buf[at:]))})
			at += 4
		case 1:
			if at+8 > len(buf) {
				return nil, errWire
			}
			m[number] = append(m[number], val{n: binary.LittleEndian.Uint64(buf[at:])})
			at += 8
		default:
			return nil, errWire
		}
	}
	return m, nil
}

// --- the service's answers ---------------------------------------------------

// audioFile is the track's lossless file: its format and 20-byte file id.
type audioFile struct {
	format uint64
	fileID []byte
}

func ask(client *http.Client, token, url string, body []byte) ([]byte, int, error) {
	method := http.MethodGet
	if body != nil {
		method = http.MethodPost
	}
	request, err := http.NewRequest(method, url, bytes.NewReader(body))
	if err != nil {
		return nil, 0, err
	}
	for name, value := range headers {
		request.Header.Set(name, value)
	}
	request.Header.Set("Authorization", "Bearer "+token)
	response, err := client.Do(request)
	if err != nil {
		return nil, 0, err
	}
	defer response.Body.Close()
	raw, err := io.ReadAll(response.Body)
	if err != nil {
		return nil, response.StatusCode, err
	}
	return raw, response.StatusCode, nil
}

// whichLossless asks the service which lossless file the track has.
func whichLossless(client *http.Client, token, trackID string) (audioFile, error) {
	body := putFieldBytes(nil, 1, []byte("spotify:track:"+trackID))
	body = putFieldBytes(body, 2, putFieldInt(nil, 1, 10))
	body = putFieldBytes(body, 2, putFieldInt(nil, 1, 5))
	body = putFieldBytes(nil, 2, body)

	raw, status, err := ask(client, token, api+"/extended-metadata/v0/extended-metadata", body)
	if err != nil {
		return audioFile{}, fmt.Errorf("the service is unreachable: %w", err)
	}
	if status != http.StatusOK {
		return audioFile{}, &statusError{status}
	}
	whole, err := parseMsg(raw)
	if err != nil {
		return audioFile{}, err
	}
	files := losslessFiles(whole)
	for _, wanted := range []uint64{flac24, flac} {
		for _, file := range files {
			if file.format == wanted {
				return file, nil
			}
		}
	}
	return audioFile{}, errors.New("the track has no lossless file (only lossy formats)")
}

// losslessFiles digs the FLAC24 and FLAC16 entries out of the extended-metadata
// answer. The envelope is
//
//	{2: entity*} -> {2: extension_kind, 3: extension_data*}
//	  -> Any{3: value} -> {2: response} -> {1: entry*}
//	  -> {1: ExtendedAudioFile{1: file{1: 20-byte id, 2: format}}}
//
// Every level is read by the same two helpers, so a level that gains a field
// cannot silently shift the ones under it.
func losslessFiles(whole msg) []audioFile {
	var found []audioFile
	for _, entity := range submessages(whole[2]) {
		if kind, ok := firstInt(entity, 2); !ok || kind != 5 { // extension_kind
			continue
		}
		for _, any := range submessages(entity[3]) { // extension_data[] holds an Any
			value, ok := firstMessage(any, 3) // Any{1: type, 3: value}
			if !ok {
				continue
			}
			response, ok := firstMessage(value, 2)
			if !ok {
				continue
			}
			for _, entry := range submessages(response[1]) { // AudioFilesExtensionResponse
				audio, ok := firstMessage(entry, 1) // ExtendedAudioFile.file{1: id, 2: format}
				if !ok {
					continue
				}
				id, ok := firstBytes(audio, 1)
				format, hasFormat := firstInt(audio, 2)
				if !ok || !hasFormat || len(id) != 20 {
					continue
				}
				found = append(found, audioFile{format: format, fileID: id})
			}
		}
	}
	return found
}

// firstMessage is the first length-delimited field n of m, parsed.
func firstMessage(m msg, n uint64) (msg, bool) {
	b, ok := firstBytes(m, n)
	if !ok {
		return nil, false
	}
	sub, err := parseMsg(b)
	if err != nil {
		return nil, false
	}
	return sub, true
}

// firstBytes is the first length-delimited field n of m.
func firstBytes(m msg, n uint64) ([]byte, bool) {
	values := m[n]
	if len(values) == 0 || len(values[0].b) == 0 {
		return nil, false
	}
	return values[0].b, true
}

// firstInt is the first varint field n of m.
func firstInt(m msg, n uint64) (uint64, bool) {
	values := m[n]
	if len(values) == 0 {
		return 0, false
	}
	return values[0].n, true
}

// submessages parses every length-delimited value of one field.
func submessages(values []val) []msg {
	out := make([]msg, 0, len(values))
	for _, one := range values {
		if sub, err := parseMsg(one.b); err == nil {
			out = append(out, sub)
		}
	}
	return out
}

type statusError struct{ code int }

func (e *statusError) Error() string {
	return fmt.Sprintf("the service answered %d", e.code)
}

// where serves the file: storage-resolve's first CDN url, signed, no auth.
func where(client *http.Client, token string, file audioFile) (string, error) {
	url := fmt.Sprintf(
		"%s/storage-resolve/v2/files/audio/interactive/%d/%x?version=10000000&product=9&platform=39&alt=json",
		api, file.format, file.fileID,
	)
	raw, status, err := ask(client, token, url, nil)
	if err != nil {
		return "", fmt.Errorf("the service is unreachable: %w", err)
	}
	if status != http.StatusOK {
		return "", &statusError{status}
	}
	var urls []string
	if bytes.HasPrefix(raw, []byte{0x1f, 0x8b}) { // gzip protobuf: {2: the CDN urls}
		zipped, err := gzip.NewReader(bytes.NewReader(raw))
		if err != nil {
			return "", err
		}
		plain, err := io.ReadAll(zipped)
		if err != nil {
			return "", err
		}
		whole, err := parseMsg(plain)
		if err != nil {
			return "", err
		}
		for _, one := range whole[2] {
			if len(one.b) > 0 {
				urls = append(urls, string(one.b))
			}
		}
	} else { // alt=json: {"cdnurl": [...]}
		var answer struct {
			CDN []string `json:"cdnurl"`
		}
		if err := json.Unmarshal(raw, &answer); err != nil {
			return "", err
		}
		urls = answer.CDN
	}
	if len(urls) == 0 {
		return "", errors.New("the service named no address for the file")
	}
	return urls[0], nil
}

// rangeRequest is one range GET of the file at url, with the headers the CDN
// wants; it is the one thing both the length probe and the download do.
func rangeRequest(url string, from, to int) (*http.Request, error) {
	request, err := http.NewRequest(http.MethodGet, url, nil)
	if err != nil {
		return nil, err
	}
	request.Header.Set("Range", fmt.Sprintf("bytes=%d-%d", from, to))
	request.Header.Set("User-Agent", headers["User-Agent"])
	return request, nil
}

// howLong is how long the whole file is, from one small range request.
func howLong(client *http.Client, url string) (int, error) {
	request, err := rangeRequest(url, 0, 15)
	if err != nil {
		return 0, err
	}
	response, err := client.Do(request)
	if err != nil {
		return 0, err
	}
	defer response.Body.Close()
	if response.StatusCode != http.StatusPartialContent {
		return 0, &cdnError{response.StatusCode}
	}
	// Content-Range: bytes 0-15/12345
	content := response.Header.Get("Content-Range")
	slash := strings.LastIndex(content, "/")
	if slash < 0 {
		return 0, fmt.Errorf("the file's length is not in %q", content)
	}
	total, err := strconv.Atoi(content[slash+1:])
	if err != nil || total <= 0 {
		return 0, fmt.Errorf("the file's length is not in %q", content)
	}
	return total, nil
}

type cdnError struct{ code int }

func (e *cdnError) Error() string {
	return fmt.Sprintf("the storage answered %d", e.code)
}

// take reads the file from its CDN, in range chunks, and hands each one over.
func take(client *http.Client, url string, total int, write func([]byte) error) error {
	for offset := 0; offset < total; {
		end := offset + chunkLen
		if end > total {
			end = total
		}
		request, err := rangeRequest(url, offset, end-1)
		if err != nil {
			return err
		}
		response, err := client.Do(request)
		if err != nil {
			return fmt.Errorf("the storage is unreachable: %w", err)
		}
		if response.StatusCode != http.StatusPartialContent {
			response.Body.Close()
			return &cdnError{response.StatusCode}
		}
		chunk, err := io.ReadAll(response.Body)
		response.Body.Close()
		if err != nil {
			return err
		}
		if len(chunk) == 0 {
			return fmt.Errorf("the storage stopped sending at byte %d", offset)
		}
		if err := write(chunk); err != nil {
			return err
		}
		offset += len(chunk)
	}
	return nil
}

func newClient() *http.Client {
	return &http.Client{Timeout: 120 * time.Second}
}
