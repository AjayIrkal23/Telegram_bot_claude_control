package main

import (
	"bufio"
	"io"
	"net"
	"net/http"
	"os"
	"slices"
	"strings"
	"sync/atomic"
	"syscall"
	"testing"
	"time"
)

func TestSixIdleLinks(t *testing.T) {
	f := newFrontStandIn(t)
	p := newPC(t, mercy, f.addr, f.cert)
	d := p.door(t)
	if way := d.wantLinks(t, 6); !slices.Equal(way, []int{1, 2, 3, 4, 5, 6}) {
		t.Fatalf("the door counted %v", way)
	}
	for range 6 {
		if got, want := <-f.seen, mercy+` vpc-link/1 {"v":1,"host":"`+mercy+`","key":"`+keyOf(mercy)+`"}`+"\n"; got != want {
			t.Fatalf("a link began with %q, not %q", got, want)
		}
	}
	time.Sleep(300 * time.Millisecond)
	if n := len(f.idle); n != 6 {
		t.Fatalf("the door keeps %d links", n)
	}
	for range 10 { // each visitor takes one, and the next is there at once
		f.open("203.0.113.9:51234")
		if way := d.wantLinks(t, 6); !slices.Equal(way, []int{5, 6}) {
			t.Fatalf("the door counted %v", way)
		}
	}
}

// closed says whether the door has ended this connection. It reads what is still on the way.
func closed(l *openLink) bool {
	l.SetReadDeadline(time.Now().Add(3 * time.Second))
	_, err := io.Copy(io.Discard, l)
	return err == nil || !os.IsTimeout(err)
}

func TestHangUpSignal(t *testing.T) {
	r := newRig(t)
	r.agent.handle = echo
	for range 3 {
		var before []*openLink
		browser := r.front.open("203.0.113.9:1") // one visitor in the middle of a handshake, one with an open socket
		before = append(before, browser)
		r.door.wantLinks(t, 6)
		v := r.visit("203.0.113.9:51234", "http/1.1")
		io.WriteString(v, upgrade("/ws/rpc", ours))
		if res, err := http.ReadResponse(bufio.NewReader(v), nil); err != nil || res.StatusCode != 101 {
			t.Fatal(res, err)
		}
		before = append(before, v.NetConn().(*openLink))
		r.door.wantLinks(t, 6)
		for range 6 {
			before = append(before, <-r.front.idle)
		}

		start := time.Now()
		r.door.Process.Signal(syscall.SIGHUP)
		if way := r.door.wantLinks(t, 0); !slices.Equal(way, []int{5, 4, 3, 2, 1, 0}) {
			t.Errorf("the door counted %v", way)
		}
		r.door.wantLinks(t, 6)
		if d := time.Since(start); d > time.Second {
			t.Errorf("the links were back after %v", d)
		}
		for i, l := range before {
			if !closed(l) {
				t.Errorf("connection %d outlived the signal", i)
			}
		}
	}
	if res, _ := get(t, r.client("h2"), "GET", "/healthz"); res.StatusCode != 200 {
		t.Error(res.Status)
	}
}

func TestFrontComesBack(t *testing.T) {
	r := newRig(t)
	r.front.down.Store(true)
	for range 6 {
		(<-r.front.idle).NetConn().Close()
	}
	r.door.wantLinks(t, 0)
	time.Sleep(3 * time.Second)
	start := time.Now()
	r.front.down.Store(false)
	r.door.wantLinks(t, 6)
	if d := time.Since(start); d > 5*time.Second { // the pause has grown to 4 seconds at most
		t.Errorf("the links were back after %v", d)
	}
	if n := strings.Count(r.door.log.String(), "\n"); n > 10 {
		t.Errorf("%d lines in the log for one outage:\n%s", n, r.door.log)
	}
}

// Traefik takes the connection and cuts it, all night. Every such error names another port of this PC, and still it is one trouble and one line.
func TestOneOutageIsOneLine(t *testing.T) {
	ln, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer ln.Close()
	var tries atomic.Int32
	go func() {
		for {
			conn, err := ln.Accept()
			if err != nil {
				return
			}
			conn.Read(make([]byte, 1))
			conn.(*net.TCPConn).SetLinger(0)
			conn.Close()
			tries.Add(1)
		}
	}()
	d := newPC(t, mercy, ln.Addr().String(), selfSigned(t, "vpc-link")).door(t)
	wait(t, "every link has been tried twice", func() bool { return tries.Load() >= 12 })
	if log := d.log.String(); strings.Count(log, "\n") != 1 || !strings.Contains(log, "connection reset") {
		t.Errorf("after %d tries the log says:\n%s", tries.Load(), log)
	}
}

// The agent's signal comes when the network has just changed. Nobody then waits for the end of a long pause.
func TestSignalEndsThePause(t *testing.T) {
	f := newFrontStandIn(t)
	f.down.Store(true)
	d := newPC(t, mercy, f.addr, f.cert).door(t)
	time.Sleep(4 * time.Second) // by now the pauses are 2 seconds and more
	f.down.Store(false)
	d.Process.Signal(syscall.SIGHUP)
	start := time.Now()
	d.wantLinks(t, 6)
	if took := time.Since(start); took > time.Second {
		t.Errorf("the links were there after %v", took)
	}
}

func TestDoorEndsWithTheAgent(t *testing.T) {
	r := newRig(t)
	open := r.front.open("203.0.113.9:1")
	r.door.stdin.Close()
	select {
	case <-r.door.ended:
	case <-time.After(3 * time.Second):
		t.Fatal("the door stays when its agent has gone")
	}
	if code := r.door.ProcessState.ExitCode(); code != 0 {
		t.Errorf("exit code %d", code)
	}
	for _, l := range []*openLink{open, <-r.front.idle} {
		if !closed(l) {
			t.Error("a connection outlived the door")
		}
	}
}

// Somebody else answers at the address of the front. He must not get the key.
func TestOnlyThePinnedFrontGetsTheKey(t *testing.T) {
	f := newFrontStandIn(t)
	d := newPC(t, mercy, f.addr, selfSigned(t, "vpc-link")).door(t)
	select {
	case line := <-f.seen:
		t.Fatalf("a stranger got %q", line)
	case line := <-d.lines:
		t.Fatalf("the door says %s", line)
	case <-time.After(2 * time.Second):
	}
	if log := d.log.String(); !strings.Contains(log, "another certificate") || strings.Contains(log, keyOf(mercy)) {
		t.Errorf("the log says %q", log)
	}
}

func TestFrontThatDoesNotKnowTheKey(t *testing.T) {
	f := newFrontStandIn(t)
	p := newPC(t, mercy, f.addr, f.cert)
	p.settings["front"].(map[string]string)["key"] = strings.Repeat("0", 64)
	d := p.door(t)
	time.Sleep(3500 * time.Millisecond)
	if n := len(f.seen); n < 12 || n > 24 { // six workers: at once, after about 1, 2 and 4 seconds
		t.Errorf("%d tries in 3.5 seconds", n)
	}
	select {
	case line := <-d.lines:
		t.Errorf("the door says %s", line)
	default:
	}
	if log := d.log.String(); strings.Count(log, "does it know this key?") != 1 {
		t.Errorf("the log says %q", log)
	}
}
