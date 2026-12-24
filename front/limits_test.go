package main

import (
	"cmp"
	"net/netip"
	"testing"
	"testing/synctest"
	"time"
)

var (
	stranger = netip.MustParseAddr("203.0.113.9")
	owner    = netip.MustParseAddr("198.51.100.7")
)

func TestLimiterOpen(t *testing.T) {
	l := newLimiter(3, 60)
	var last *source
	for i := range 3 {
		if last = l.enter(stranger, 1); last == nil {
			t.Fatalf("connection %d refused", i+1)
		}
	}
	if l.enter(stranger, 1) != nil {
		t.Fatal("a fourth open connection got in")
	}
	if l.enter(owner, 1) == nil {
		t.Fatal("another address suffers from it")
	}
	l.leave(last, 0)
	if l.enter(stranger, 1) == nil {
		t.Fatal("no place after one has left")
	}
}

func TestLimiterMinute(t *testing.T) {
	synctest.Test(t, func(t *testing.T) {
		l := newLimiter(64, 60)
		pass := func() (n int) {
			for range 100 {
				if s := l.enter(stranger, 1); s != nil {
					l.leave(s, 0)
					n++
				}
			}
			return n
		}
		if n := pass(); n != 60 {
			t.Fatalf("%d of 100 in the first minute", n)
		}
		time.Sleep(59 * time.Second)
		if n := pass(); n != 0 {
			t.Fatalf("%d more before the minute was over", n)
		}
		time.Sleep(time.Second)
		if n := pass(); n != 60 {
			t.Fatalf("%d in the next minute", n)
		}
	})
}

func TestLimiterCountsOnLeaving(t *testing.T) {
	l := newLimiter(64, 60)
	for range 1000 { // a PC that shows its key leaves no trace
		s := l.enter(stranger, 0)
		if s == nil {
			t.Fatal("refused without a failure")
		}
		l.leave(s, 0)
	}
	for range 60 {
		l.leave(l.enter(stranger, 0), 1)
	}
	if l.enter(stranger, 0) != nil {
		t.Fatal("still welcome after 60 failures in a minute")
	}
}

func TestLimiterNetworks(t *testing.T) {
	l := newLimiter(1, 60)
	l.enter(netip.MustParseAddr("2001:db8:0:1::1"), 0)
	if l.enter(netip.MustParseAddr("2001:db8:0:1:ffff::2"), 0) != nil {
		t.Fatal("one IPv6 network, which one household has to itself, counts as many addresses")
	}
	if l.enter(netip.MustParseAddr("2001:db8:0:2::1"), 0) == nil {
		t.Fatal("two networks count as one")
	}
}

// First whoever has come least often in this minute, of those who has least open.
func TestLimiterCompares(t *testing.T) {
	l := newLimiter(64, 60)
	has := func(addr string, open, count int) (s *source) {
		for i := range max(open, count) {
			n := 0
			if i < count {
				n = 1
			}
			if s = l.enter(netip.MustParseAddr(addr), n); i >= open {
				l.leave(s, 0)
			}
		}
		return s
	}
	order := []*source{has("10.0.0.1", 1, 1), has("10.0.0.2", 12, 1), has("10.0.0.3", 1, 7), has("10.0.0.4", 5, 7)}
	for i, a := range order {
		for j, b := range order {
			if cmp.Compare(l.compare(a, b), 0) != cmp.Compare(i, j) {
				t.Errorf("%+v and %+v: %d", a, b, l.compare(a, b))
			}
		}
	}
}

// A new minute does not make a crowd equal to somebody who comes for the first time. Two minutes without a sign of it do.
func TestLimiterRemembersTheLastMinute(t *testing.T) {
	synctest.Test(t, func(t *testing.T) {
		l := newLimiter(64, 60)
		comes := func(addr netip.Addr, n int) (s *source) {
			for range n {
				s = l.enter(addr, 1)
				l.leave(s, 0)
			}
			return s
		}
		comes(stranger, 30)
		time.Sleep(61 * time.Second)
		if l.compare(comes(owner, 5), comes(stranger, 1)) >= 0 {
			t.Error("the crowd is as good as he is, a minute later")
		}
		time.Sleep(2 * time.Minute)
		if l.compare(comes(owner, 1), comes(stranger, 1)) != 0 {
			t.Error("what was three minutes ago still counts")
		}
	})
}

func TestLimiterForgets(t *testing.T) {
	synctest.Test(t, func(t *testing.T) {
		l := newLimiter(64, 60)
		l.enter(owner, 1) // stays
		for i := range 10_000 {
			l.leave(l.enter(netip.AddrFrom4([4]byte{10, 0, byte(i >> 8), byte(i)}), 1), 0)
		}
		time.Sleep(2 * time.Minute)
		l.enter(stranger, 1)
		if len(l.sources) != 2 {
			t.Fatalf("still knows %d addresses", len(l.sources))
		}
	})
}
