package main

import (
	"crypto/tls"
	"fmt"
	"io"
	"net"
	"net/netip"
	"testing"
	"testing/synctest"
	"time"
)

// Fake time again: what holds for visitors once they have a link, and how many there may be.

func TestIdleVisitorStays(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		stop := b.keep(mercy, 1, echo)
		defer stop()
		v := b.visit(mercy, "203.0.113.9")
		defer v.Close()
		for range 3 {
			if err := says(v, "a key"); err != nil {
				t.Fatal(err)
			}
			time.Sleep(24 * time.Hour)
		}
	})
}

func TestPCThatDiesAfterOpen(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		l := b.link(mercy)
		defer l.NetConn().Close()
		go l.waitOpen() // and never a word more, like a PC without power
		v := b.dial()
		defer v.Close()
		io.WriteString(v, string(helloTo(mercy, "h2")))
		if got, d := closedAfter(v); got != "" || d != 10*time.Second {
			t.Fatalf("got %q after %v", got, d)
		}
	})
}

// A visitor who stops reading keeps the front from noticing that his PC has gone.
func TestVisitorWhoNeverReads(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		gone := make(chan time.Time, 1)
		stop := b.keep(mercy, 1, func(v net.Conn, _ string) {
			for {
				if _, err := v.Write(make([]byte, 1<<10)); err != nil {
					gone <- time.Now()
					return
				}
			}
		})
		defer stop()
		v := b.visit(mercy, "203.0.113.9")
		defer v.NetConn().Close()
		if err := v.Handshake(); err != nil {
			t.Fatal(err)
		}
		start := time.Now()
		if d := (<-gone).Sub(start); d != 5*time.Minute+5*time.Second {
			t.Fatalf("both connections were held for %v", d)
		}
	})
}

// visitors opens n visitors from one address and answers how many of them got through to the PC.
func (b *bench) crowd(n int, from string) (got int, leave func()) {
	var in []*tls.Conn
	for range n {
		v := b.visit(mercy, from)
		if says(v, "x") == nil {
			in = append(in, v)
		}
	}
	return len(in), func() {
		for _, v := range in {
			v.Close()
		}
	}
}

func TestVisitorsPerAddress(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		stop := b.keep(mercy, 6, echo)
		defer stop()
		n, leave := b.crowd(70, "203.0.113.9")
		if n != 60 {
			t.Fatalf("%d of 70 got in within a minute", n)
		}
		time.Sleep(time.Minute)
		n, leave2 := b.crowd(10, "203.0.113.9")
		if n != 4 {
			t.Fatalf("%d more got in beside 60 open ones", n)
		}
		n, leave3 := b.crowd(3, "198.51.100.7")
		if n != 3 {
			t.Fatalf("another address got in %d times of 3", n)
		}
		leave()
		synctest.Wait()
		n, leave4 := b.crowd(3, "203.0.113.9")
		if n != 3 {
			t.Fatalf("%d of 3 got in after the others had left", n)
		}
		leave2()
		leave3()
		leave4()
	})
}

func TestVisitorsPerPC(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		for _, name := range []string{mercy, girni} {
			defer b.keep(name, 6, echo)()
		}
		total := 0
		var leave []func()
		for i := range 5 {
			n, f := b.crowd(50, fmt.Sprintf("203.0.113.%d", i))
			leave = append(leave, f)
			total += n
		}
		if total != 200 {
			t.Fatalf("%d visitors at once on one PC", total)
		}
		v := b.visit(girni, "198.51.100.7")
		defer v.Close()
		if err := says(v, "x"); err != nil {
			t.Fatalf("the other PC suffers from it: %v", err)
		}
		for _, f := range leave {
			f()
		}
		synctest.Wait()
		n, f := b.crowd(3, "198.51.100.8")
		if n != 3 {
			t.Fatalf("%d of 3 got in after all had left", n)
		}
		f()
	})
}

func TestPlacesOfStrangersComeBack(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		for range 3 * maxUnproven {
			b.dial().Close()
		}
		synctest.Wait()
		if n := len(b.places); n != 0 {
			t.Fatalf("%d places are still taken", n)
		}
	})
}

// He and his PC share one address at home. Whatever visitors do there, the PC keeps its links; only failures count for it.
func TestVisitorsNeverKeepThePCOut(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		dial := b.dial
		b.dial = func() net.Conn {
			c := dial()
			io.WriteString(c, "PROXY TCP4 203.0.113.9 172.18.0.7 40000 8443\r\n")
			return c
		}
		defer b.keep(mercy, 6, echo)()
		n, leave := b.crowd(200, "")
		if n != 60 {
			t.Fatalf("%d got in", n)
		}
		synctest.Wait()
		if n := b.pools[mercy].idleNow(); n != 6 {
			t.Fatalf("%d idle links after the crowd", n)
		}
		leave()
		for range 60 { // now somebody there guesses keys
			l, answer, _ := b.greetFront(`{"v":1,"host":"` + mercy + `","key":"x"}` + "\n")
			l.Close()
			if answer != "" {
				t.Fatal("a guessed key fits")
			}
		}
		synctest.Wait()
		if b.unproven.enter(netip.MustParseAddr("203.0.113.9"), 0) {
			t.Fatal("60 wrong keys in a minute and still welcome")
		}
	})
}
