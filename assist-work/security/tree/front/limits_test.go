package main

import (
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
	for i := range 3 {
		if !l.enter(stranger, 1) {
			t.Fatalf("connection %d refused", i+1)
		}
	}
	if l.enter(stranger, 1) {
		t.Fatal("a fourth open connection got in")
	}
	if !l.enter(owner, 1) {
		t.Fatal("another address suffers from it")
	}
	l.leave(stranger, 0)
	if !l.enter(stranger, 1) {
		t.Fatal("no place after one has left")
	}
}

func TestLimiterMinute(t *testing.T) {
	synctest.Test(t, func(t *testing.T) {
		l := newLimiter(64, 60)
		pass := func() (n int) {
			for range 100 {
				if l.enter(stranger, 1) {
					l.leave(stranger, 0)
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
		if !l.enter(stranger, 0) {
			t.Fatal("refused without a failure")
		}
		l.leave(stranger, 0)
	}
	for range 60 {
		l.enter(stranger, 0)
		l.leave(stranger, 1)
	}
	if l.enter(stranger, 0) {
		t.Fatal("still welcome after 60 failures in a minute")
	}
}

func TestLimiterNetworks(t *testing.T) {
	l := newLimiter(1, 60)
	l.enter(netip.MustParseAddr("2001:db8:0:1::1"), 0)
	if l.enter(netip.MustParseAddr("2001:db8:0:1:ffff::2"), 0) {
		t.Fatal("one IPv6 network, which one household has to itself, counts as many addresses")
	}
	if !l.enter(netip.MustParseAddr("2001:db8:0:2::1"), 0) {
		t.Fatal("two networks count as one")
	}
}

func TestLimiterForgets(t *testing.T) {
	synctest.Test(t, func(t *testing.T) {
		l := newLimiter(64, 60)
		l.enter(owner, 1) // stays
		for i := range 10_000 {
			a := netip.AddrFrom4([4]byte{10, 0, byte(i >> 8), byte(i)})
			l.enter(a, 1)
			l.leave(a, 0)
		}
		time.Sleep(2 * time.Minute)
		l.enter(stranger, 1)
		if len(l.sources) != 2 {
			t.Fatalf("still knows %d addresses", len(l.sources))
		}
	})
}
