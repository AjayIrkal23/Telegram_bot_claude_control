package main

import (
	"bytes"
	"crypto/rand"
	"crypto/tls"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"slices"
	"strings"
	"syscall"
	"testing"
	"time"
)

func TestWholeWay(t *testing.T) {
	w := newRoute(t)
	_, mercyAgent, _ := w.newPC(mercy)
	girnisPC, girniAgent, _ := w.newPC(girni)
	os.WriteFile(girnisPC.dir+"/web/index.html", []byte("girni's own page"), 0o600)
	pages := map[string]*http.Client{mercy: w.client(mercy), girni: w.client(girni)}
	if _, body := get(t, pages[mercy], "GET", "/"); !strings.Contains(body, "browser door") {
		t.Fatalf("mercy's page is %q", body)
	}
	if _, body := get(t, pages[girni], "GET", "/"); body != "girni's own page" {
		t.Fatalf("girni's page is %q", body)
	}
	for name, a := range map[string]*agentStandIn{mercy: mercyAgent, girni: girniAgent} {
		v := w.socket(name)
		if got := (<-a.asked).Header["X-Vpc-Addr"]; !slices.Equal(got, []string{"203.0.113.9:51234"}) {
			t.Errorf("the agent of %s was told %q", name, got)
		}
		var took []time.Duration
		for range 30 { // a socket and pages at the same time
			if res, body := get(t, pages[name], "GET", "/assets/app-1a2b.js"); res.ProtoMajor != 2 || body != pageScript {
				t.Fatalf("%s %q", res.Proto, body)
			}
			start := time.Now()
			if err := says(v, "k"); err != nil {
				t.Fatal(err)
			}
			took = append(took, time.Since(start))
		}
		slices.Sort(took)
		if m := took[len(took)/2]; m > 20*time.Millisecond {
			t.Errorf("a key took %v there and back", m)
		}
		v.Close()
	}
	if strings.Contains(w.front.log.String(), "203.0.113") {
		t.Errorf("the front wrote an address down: %s", w.front.log)
	}
}

func TestLargeFilesArriveWhole(t *testing.T) {
	w := newRoute(t)
	_, a, _ := w.newPC(mercy)
	file := make([]byte, 20<<20)
	rand.Read(file)
	var got []byte
	a.handle = func(rw http.ResponseWriter, r *http.Request) {
		got, _ = io.ReadAll(r.Body)
		rw.Write(file)
	}
	c := w.client(mercy)
	for method, path := range map[string]string{"GET": "/dl/", "PUT": "/up/"} {
		req, _ := http.NewRequest(method, ours+path+token, nil)
		req.Header.Set("Origin", ours)
		if method == "PUT" {
			req.Body, req.ContentLength = io.NopCloser(bytes.NewReader(file)), int64(len(file))
		}
		res, err := c.Do(req)
		if err != nil {
			t.Fatal(err)
		}
		if down, err := io.ReadAll(res.Body); err != nil || !bytes.Equal(down, file) {
			t.Fatalf("%s: %d of %d bytes down, %v", method, len(down), len(file), err)
		}
		if method == "PUT" && !bytes.Equal(got, file) {
			t.Fatalf("%d of %d bytes up", len(got), len(file))
		}
	}
}

func files(p *program) int {
	list, _ := os.ReadDir(fmt.Sprintf("/proc/%d/fd", p.Process.Pid))
	return len(list)
}

func wait(t *testing.T, what string, ok func() bool) {
	t.Helper()
	for end := time.Now().Add(15 * time.Second); !ok(); time.Sleep(50 * time.Millisecond) {
		if time.Now().After(end) {
			t.Fatal("not within 15 seconds: ", what)
		}
	}
}

// The front and the door as programs: after visitors of every kind, and after the end of a PC in the middle of them, both are back where they began.
func TestProgramsKeepNothing(t *testing.T) {
	w := newRoute(t)
	p, _, d := w.newPC(mercy)
	time.Sleep(200 * time.Millisecond)
	front, door := files(w.front), files(d)
	var open []*tls.Conn
	for i := range 40 {
		switch i % 4 {
		case 0, 1: // from several addresses, because one has 16 places
			open = append(open, w.socketFrom(fmt.Sprintf("198.51.100.%d", i%3), mercy))
		case 2:
			get(t, w.client(mercy), "GET", "/")
		case 3:
			w.visitFrom(fmt.Sprintf("192.0.2.%d", i%3), mercy).NetConn().Close()
		}
	}
	for _, v := range open[:10] {
		v.NetConn().(*net.TCPConn).SetLinger(0)
		v.NetConn().Close()
	}
	for _, v := range open[10:15] {
		v.Close()
	}
	left := 5 + 10 // sockets that are open, and pages whose connection waits for the next request
	wait(t, "the door lets go of those who left", func() bool { return files(d) <= door+2*left })

	d.Process.Kill() // no goodbye
	<-d.ended
	for _, v := range open[15:] {
		if _, err := v.Read(make([]byte, 1)); err == nil || os.IsTimeout(err) {
			t.Errorf("a visitor of the dead PC got %v", err)
		}
		v.Close()
	}
	wait(t, "the front lets go of the dead PC", func() bool { return files(w.front) <= front-6 })

	d = p.door(t)
	d.wantLinks(t, 6)
	if err := says(w.socket(mercy), "back again"); err != nil {
		t.Error(err)
	}
}

func TestFrontStartsAgain(t *testing.T) {
	w := newRoute(t)
	_, _, d := w.newPC(mercy)
	v := w.socket(mercy)
	w.front.Process.Signal(syscall.SIGTERM)
	<-w.front.ended
	if code := w.front.ProcessState.ExitCode(); code != 0 {
		t.Errorf("the front ended with %d", code)
	}
	if _, err := v.Read(make([]byte, 1)); err == nil || os.IsTimeout(err) {
		t.Errorf("the visitor got %v", err)
	}
	d.wantLinks(t, 0)
	w.startFront()
	d.wantLinks(t, 6)
	if err := says(w.socket(mercy), "hello"); err != nil {
		t.Error(err)
	}
}

// Two doors with the same name and key: the old one of an update, or a copied folder. Visitors get through, also when one of the two ends.
func TestTwoDoorsOfOnePC(t *testing.T) {
	w := newRoute(t)
	p, _, first := w.newPC(mercy)
	second := p.door(t)
	second.wantLinks(t, 6)
	for range 3 {
		if err := says(w.socket(mercy), "hello"); err != nil {
			t.Fatal(err)
		}
	}
	second.Process.Kill()
	<-second.ended
	time.Sleep(200 * time.Millisecond)
	for range 8 {
		if err := says(w.socket(mercy), "hello"); err != nil {
			t.Fatal(err)
		}
	}
	first.Process.Signal(syscall.SIGHUP) // and after a change of the network
	first.wantLinks(t, 0)
	first.wantLinks(t, 6)
	if err := says(w.socket(mercy), "hello"); err != nil {
		t.Fatal(err)
	}
}
