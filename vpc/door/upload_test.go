package main

import (
	"bufio"
	"bytes"
	"context"
	"crypto/rand"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"slices"
	"strings"
	"sync"
	"testing"
	"time"
)

func TestUpload(t *testing.T) {
	r := newRig(t)
	file := make([]byte, 5<<20)
	rand.Read(file)
	var got []byte
	r.agent.handle = func(w http.ResponseWriter, req *http.Request) {
		got, _ = io.ReadAll(req.Body)
		io.WriteString(w, `{"saved": "/x"}`)
	}
	for _, proto := range []string{"h2", "http/1.1"} {
		for _, origin := range []string{ours, "https://" + girni} {
			req, _ := http.NewRequest("PUT", ours+"/up/"+token, bytes.NewReader(file))
			req.Header.Set("Origin", origin)
			req.Header.Set("X-Offset", "4096")
			req.Header.Set("X-Vpc-Addr", "6.6.6.6:1")
			res, err := r.client(proto).Do(req)
			if err != nil {
				t.Fatal(err)
			}
			answer, _ := io.ReadAll(res.Body)
			wantAlways(t, "PUT", res)
			asked := <-r.agent.asked
			if res.StatusCode != 200 || string(answer) != `{"saved": "/x"}` || !bytes.Equal(got, file) || asked.Header.Get("X-Offset") != "4096" ||
				asked.Header.Get("Origin") != origin || asked.Header.Get("X-Vpc-Addr") != "203.0.113.9:51234" {
				t.Errorf("%s: %s %q, %d of %d bytes, %v", proto, res.Status, answer, len(got), len(file), asked.Header)
			}
			if a := res.Header["Access-Control-Allow-Origin"]; !slices.Equal(a, []string{origin}) || res.Header.Get("Vary") != "Origin" {
				t.Errorf("allowed origin %q, Vary %q", a, res.Header.Get("Vary"))
			}
		}
	}
}

func TestUploadOfOtherPages(t *testing.T) {
	r := newRig(t)
	c := r.client("h2")
	for _, method := range []string{"PUT", "OPTIONS"} {
		for _, origin := range []string{"", "https://example.org", "null", ours + ".example.org"} {
			header := []string{"Access-Control-Request-Method", "PUT"}
			if origin != "" {
				header = append(header, "Origin", origin)
			}
			res, _ := get(t, c, method, "/up/"+token, header...)
			if res.StatusCode != 403 || res.Header.Get("Access-Control-Allow-Origin") != "" {
				t.Errorf("%s from %q: %s, allowed %q", method, origin, res.Status, res.Header.Get("Access-Control-Allow-Origin"))
			}
		}
	}
	res, body := get(t, c, "OPTIONS", "/up/"+token, "Origin", ours, "Access-Control-Request-Method", "PUT", "Access-Control-Request-Headers", "x-offset")
	h := res.Header
	if res.StatusCode != 204 || body != "" || h.Get("Access-Control-Allow-Origin") != ours || h.Get("Access-Control-Allow-Methods") != "PUT" ||
		!strings.Contains(strings.ToLower(h.Get("Access-Control-Allow-Headers")), "x-offset") || h.Get("Vary") != "Origin" {
		t.Errorf("preflight: %s %v", res.Status, h)
	}
	if n := len(r.agent.asked); n != 0 {
		t.Errorf("%d requests reached the agent", n)
	}
}

// The disk is full: the agent says so before it has read the file. The visitor gets the answer at once, also when he sends nothing more, and then he cannot
// stay either: net/http by itself would wait for the rest of a small file for ever.
func TestRefusedUploadAnswersAtOnce(t *testing.T) {
	r := newRig(t)
	r.agent.handle = func(w http.ResponseWriter, _ *http.Request) {
		http.Error(w, "the disk is full", http.StatusInsufficientStorage)
	}
	var all sync.WaitGroup
	for name, tc := range map[string]struct {
		rest string
		more bool // he goes on, byte by byte
	}{
		"small":       {"Content-Length: 1000\r\n\r\nbeginning", false},
		"large":       {"Content-Length: 5000000\r\n\r\nbeginning", false},
		"slow":        {"Content-Length: 5000000\r\n\r\nbeginning", true},
		"without end": {"Transfer-Encoding: chunked\r\n\r\n9\r\nbeginning\r\n", false},
	} {
		v := r.visit("203.0.113.9:1", "http/1.1")
		all.Go(func() {
			start := time.Now()
			v.SetDeadline(start.Add(10 * time.Second))
			io.WriteString(v, "PUT /up/"+token+" HTTP/1.1\r\nHost: x\r\nOrigin: "+ours+"\r\n"+tc.rest)
			in := bufio.NewReader(v)
			res, err := http.ReadResponse(in, nil)
			if err != nil || res.StatusCode != http.StatusInsufficientStorage || time.Since(start) > 2*time.Second {
				t.Errorf("%s: %v, %v after %v", name, res, err, time.Since(start))
				return
			}
			if tc.more {
				all.Go(func() {
					for _, err := io.WriteString(v, "x"); err == nil; _, err = io.WriteString(v, "x") {
						time.Sleep(20 * time.Millisecond)
					}
				})
			}
			if _, err := io.Copy(io.Discard, in); os.IsTimeout(err) {
				t.Errorf("%s: he is still there after %v", name, time.Since(start))
			}
		})
	}
	all.Wait()
	ctx, cancel := context.WithTimeout(t.Context(), 3*time.Second)
	defer cancel()
	stuck, more := io.Pipe()
	defer more.Close()
	req, _ := http.NewRequestWithContext(ctx, "PUT", ours+"/up/"+token, stuck)
	req.Header.Set("Origin", ours)
	if res, err := r.client("h2").Do(req); err != nil || res.StatusCode != http.StatusInsufficientStorage {
		t.Errorf("h2: %v, %v", res, err)
	}
}

// He pauses an upload, cancels a download or loses his connection. The agent has to hear of it at once, because for so long it keeps the file open, and what
// has come of an upload must not look like all of it.
func TestVisitorBreaksOff(t *testing.T) {
	r := newRig(t)
	begun, ended := make(chan bool, 1), make(chan error, 1)
	r.agent.handle = func(w http.ResponseWriter, req *http.Request) {
		_, err := io.CopyN(io.Discard, req.Body, 1000)
		begun <- true
		if req.Method == "PUT" {
			_, err = io.Copy(io.Discard, req.Body)
		} else {
			for err = nil; err == nil; {
				_, err = w.Write(make([]byte, 1000))
			}
		}
		ended <- err
	}
	for _, proto := range []string{"h2", "http/1.1"} { // the first takes back one request, the second hangs up
		for method, path := range map[string]string{"GET": "/dl/", "PUT": "/up/"} {
			ctx, leave := context.WithCancel(t.Context())
			req, _ := http.NewRequestWithContext(ctx, method, ours+path+token, nil)
			req.Header.Set("Origin", ours)
			if method == "PUT" {
				body, more := io.Pipe()
				req.Body = body
				go more.Write(make([]byte, 1000))
			}
			go r.client(proto).Do(req)
			<-begun
			time.Sleep(50 * time.Millisecond)
			leave()
			select {
			case err := <-ended:
				if err == nil {
					t.Errorf("%s %s: it looks whole", proto, method)
				}
			case <-time.After(2 * time.Second):
				t.Errorf("%s %s: the agent still waits for him", proto, method)
			}
		}
	}
}

// The agent takes nothing more and says why a moment later. That writing to it fails must not count as its answer.
func TestAgentStopsReadingAndAnswers(t *testing.T) {
	r := newRig(t)
	r.agent.handle = func(w http.ResponseWriter, _ *http.Request) {
		c, _, err := http.NewResponseController(w).Hijack()
		if err != nil {
			return
		}
		defer c.Close()
		c.(*net.UnixConn).CloseRead()
		time.Sleep(200 * time.Millisecond)
		io.WriteString(c, "HTTP/1.1 400 Bad Request\r\nContent-Length: 4\r\n\r\nfull")
	}
	for _, proto := range []string{"h2", "http/1.1"} {
		req, _ := http.NewRequest("PUT", ours+"/up/"+token, bytes.NewReader(make([]byte, 5<<20)))
		req.Header.Set("Origin", ours)
		res, err := r.client(proto).Do(req)
		if err != nil {
			t.Fatal(err)
		}
		if answer, err := io.ReadAll(res.Body); res.StatusCode != 400 || string(answer) != "full" || err != nil {
			t.Errorf("%s: %s %q, %v", proto, res.Status, answer, err)
		}
	}
}

// Nothing gets around the headers that the door takes out: not behind the body of an upload, and only an upload has a body.
func TestBodiesAndTrailers(t *testing.T) {
	r := newRig(t)
	seen := make(chan string, 1)
	r.agent.handle = func(_ http.ResponseWriter, req *http.Request) {
		body, _ := io.ReadAll(req.Body)
		seen <- fmt.Sprintf("%q %v %q", body, req.Trailer, req.Header["Trailer"])
	}
	r.do("PUT /up/" + token + " HTTP/1.1\r\nHost: x\r\nOrigin: " + ours + "\r\nTransfer-Encoding: chunked\r\nTrailer: X-Vpc-Addr\r\n\r\n" +
		"4\r\nfile\r\n0\r\nX-Vpc-Addr: 6.6.6.6:1\r\n\r\n")
	if got := <-seen; got != `"file" map[] []` {
		t.Errorf("an upload arrived as %s", got)
	}
	r.do("GET /dl/" + token + " HTTP/1.1\r\nHost: x\r\nContent-Length: 4\r\n\r\nbody")
	if got := <-seen; got != `"" map[] []` {
		t.Errorf("a download arrived as %s", got)
	}
}
