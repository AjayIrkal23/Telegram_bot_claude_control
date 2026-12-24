package main

import (
	"bufio"
	"fmt"
	"io"
	"net/http"
	"strings"
	"testing"
	"time"
)

// sitDown opens a WebSocket and keeps it. It answers false when the door did not let the visitor in.
func (r *rig) sitDown(from string) (*openLink, bool) {
	l := r.front.open(from)
	r.door.wantLinks(r.t, 6)
	v := r.over(l, "http/1.1")
	v.SetDeadline(time.Now().Add(5 * time.Second))
	if err := v.Handshake(); err != nil {
		return l, false
	}
	io.WriteString(v, upgrade("/ws/rpc", ours))
	res, err := http.ReadResponse(bufio.NewReader(v), nil)
	v.SetDeadline(time.Time{})
	return l, err == nil && res.StatusCode == 101
}

func TestVisitorsAtOnce(t *testing.T) {
	r := newRig(t)
	r.agent.handle = echo
	var in []*openLink
	for i := range 64 { // 8 addresses with 8 connections each: nobody has more than his share
		l, ok := r.sitDown(fmt.Sprintf("203.0.113.%d:%d", i%8, 1000+i))
		if !ok {
			t.Fatalf("visitor %d was not let in", i+1)
		}
		in = append(in, l)
	}
	if _, ok := r.sitDown("198.51.100.7:1"); ok {
		t.Fatal("one more than 64 got in")
	}
	in[0].Close()
	time.Sleep(200 * time.Millisecond)
	if _, ok := r.sitDown("198.51.100.7:1"); !ok {
		t.Fatal("no place after one has left")
	}
	for i, l := range in[1:] {
		if closedNow(l) {
			t.Errorf("visitor %d lost his place", i+2)
		}
	}
}

// The front lets one address open as many connections as fit into the door. That must not lock the owner out, and he must not suffer from it.
func TestOneAddressCannotTakeEveryPlace(t *testing.T) {
	r := newRig(t)
	r.agent.handle = echo
	owner, ok := r.sitDown("198.51.100.7:1")
	if !ok {
		t.Fatal("the owner was not let in")
	}
	var greedy []*openLink
	for i := range 70 {
		l, ok := r.sitDown(fmt.Sprintf("203.0.113.9:%d", 1000+i))
		if want := i < 63; ok != want {
			t.Fatalf("connection %d of one address: let in is %v", i+1, ok)
		}
		if ok {
			greedy = append(greedy, l)
		}
	}
	for i := range 20 {
		if _, ok := r.sitDown(fmt.Sprintf("198.51.100.7:%d", 2+i)); !ok {
			t.Fatalf("connection %d of the owner was not let in", 2+i)
		}
	}
	if closedNow(owner) {
		t.Error("the owner lost his first connection")
	}
	for i, l := range greedy {
		if want := i < 20; closedNow(l) != want { // the oldest go first
			t.Errorf("connection %d of the stranger: ended is %v", i+1, !want)
		}
	}
}

// closedNow says whether the door has ended this connection already. Nothing is on its way there: every visitor has had his answer.
func closedNow(l *openLink) bool {
	l.SetReadDeadline(time.Now().Add(50 * time.Millisecond))
	_, err := l.r.Peek(1)
	return err != nil && !strings.Contains(err.Error(), "timeout")
}

func TestRequestLimits(t *testing.T) {
	r := newRig(t)
	if res, _ := r.do("OPTIONS * HTTP/1.1\r\nHost: x\r\n\r\n"); res.StatusCode != 404 { // net/http would answer this one by itself
		t.Errorf("OPTIONS *: %s", res.Status)
	}
	head := "GET /healthz HTTP/1.1\r\nHost: x\r\nX: "
	if res, _ := r.do(head + strings.Repeat("x", 15_000) + "\r\n\r\n"); res.StatusCode != 200 {
		t.Errorf("15 KB of headers: %s", res.Status)
	}
	v := r.visit("203.0.113.9:1", "http/1.1")
	defer v.Close()
	io.WriteString(v, head+strings.Repeat("x", 25_000)+"\r\n\r\n")
	if res, err := http.ReadResponse(bufio.NewReader(v), nil); err != nil || res.StatusCode != 431 {
		t.Errorf("25 KB of headers: %v, %v", res, err)
	}
}
