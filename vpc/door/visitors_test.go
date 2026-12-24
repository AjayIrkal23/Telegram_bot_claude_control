package main

import (
	"bufio"
	"fmt"
	"io"
	"net/http"
	"slices"
	"strings"
	"sync"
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

// fill lets n visitors sit down, each from the next address, and all have to get in.
func (r *rig) fill(n int, from func(i int) string) (in []*openLink) {
	r.t.Helper()
	r.agent.handle = echo
	r.agent.asked = make(chan *http.Request, 1000)
	for i := range n {
		l, ok := r.sitDown(from(i))
		if !ok {
			r.t.Fatalf("visitor %d, from %s, was not let in", i+1, from(i))
		}
		in = append(in, l)
	}
	return in
}

// lost answers which of them the door has cut off. Nothing is on its way there: every visitor has had his answer.
func lost(in []*openLink) (who []int) {
	var all sync.WaitGroup
	gone := make([]bool, len(in))
	for i, l := range in {
		all.Go(func() {
			l.SetReadDeadline(time.Now().Add(300 * time.Millisecond))
			_, err := l.r.Peek(1)
			gone[i] = err != nil && !strings.Contains(err.Error(), "timeout")
		})
	}
	all.Wait()
	for i := range in {
		if gone[i] {
			who = append(who, i)
		}
	}
	return who
}

func TestOneAddressHasSixteenPlaces(t *testing.T) {
	for name, from := range map[string]func(i int) string{
		"IPv4":         func(i int) string { return fmt.Sprintf("203.0.113.9:%d", 1000+i) },
		"IPv6 network": func(i int) string { return fmt.Sprintf("[2001:db8:1:2:%x::1]:443", i) },
	} {
		t.Run(name, func(t *testing.T) {
			r := newRig(t)
			in := r.fill(16, from)
			if _, ok := r.sitDown(from(16)); ok {
				t.Error("a seventeenth got in")
			}
			if _, ok := r.sitDown("[2001:db8:1:3::1]:443"); !ok {
				t.Error("another address suffers from it")
			}
			in[0].Close()
			time.Sleep(200 * time.Millisecond)
			if _, ok := r.sitDown(from(17)); !ok {
				t.Error("no place after one has left")
			}
			if who := lost(in[1:]); who != nil {
				t.Errorf("%v lost their places", who)
			}
		})
	}
}

// Two dozen addresses take every place that strangers can have. He comes from an address that nobody knows yet, and gets in: those with most give way.
func TestStrangersCannotFillTheDoor(t *testing.T) {
	r := newRig(t)
	crowd := func(i int) string { return fmt.Sprintf("203.0.113.%d:%d", i%24, 1000+i) }
	in := r.fill(384, crowd)
	if _, ok := r.sitDown(crowd(384)); ok {
		t.Error("one more of the crowd got in")
	}
	mine := r.fill(5, func(i int) string { return fmt.Sprintf("198.51.100.7:%d", 1+i) })
	if who := lost(in); !slices.Equal(who, []int{0, 1, 2, 3, 4}) { // the oldest of five addresses, which have 16 each
		t.Errorf("%v had to go for him", who)
	}
	if who := lost(mine); who != nil {
		t.Errorf("he lost his own %v", who)
	}
}

// Hundreds of addresses with one connection each: there is nobody with more than others. A quarter of the places is kept for addresses that the agent knows.
func TestPlacesAreKeptForKnownAddresses(t *testing.T) {
	r := newRig(t)
	in := r.fill(384, func(i int) string { return fmt.Sprintf("10.1.%d.%d:1", i>>8, i&255) })
	addresses := []string{"198.51.100.7:%d", "[2001:db8:1:2::%d]:443"}
	for _, from := range addresses {
		if _, ok := r.sitDown(fmt.Sprintf(from, 1)); ok {
			t.Fatalf("%s got in before the agent knew it", from)
		}
	}
	io.WriteString(r.door.stdin, "not for the door\n{}\n"+`{"known": ["198.51.100.7", "2001:db8:1:2::/64", "nonsense"]}`+"\n")
	time.Sleep(200 * time.Millisecond)
	var mine []*openLink
	for _, from := range addresses {
		mine = append(mine, r.fill(16, func(i int) string { return fmt.Sprintf(from, 1+i) })...)
		if _, ok := r.sitDown(fmt.Sprintf(from, 17)); ok {
			t.Errorf("a seventeenth from %s got in", from)
		}
	}
	if _, ok := r.sitDown("198.51.100.8:1"); ok {
		t.Error("a stranger got one of the places that are kept")
	}
	if who := lost(append(in, mine...)); who != nil {
		t.Errorf("%v had to go, although there were places", who)
	}
	io.WriteString(r.door.stdin, `{"known": ["2001:db8:1:2::/64"]}`+"\n") // the last login at the other address was too long ago: it is like any other now
	time.Sleep(200 * time.Millisecond)
	if _, ok := r.sitDown("198.51.100.8:1"); !ok {
		t.Error("nobody gave way to a newcomer")
	}
	if who := lost(mine); !slices.Equal(who, []int{0}) {
		t.Errorf("%v had to go for a newcomer", who)
	}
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
