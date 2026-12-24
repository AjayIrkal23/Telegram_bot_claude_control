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

// The same with hundreds of them: what waits for them would fill the memory of the container. 300 may be stuck, then the one that has been so for longest has to
// go. Somebody who is only slow is never that one.
func TestCrowdThatNeverReads(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		gone := make(chan string, 400)
		stop := b.keep(mercy, 6, func(v net.Conn, from string) {
			for {
				if _, err := v.Write(make([]byte, 1<<10)); err != nil {
					gone <- from
					return
				}
			}
		})
		defer stop()
		slow := b.visit(mercy, he)
		defer slow.NetConn().Close()
		go func() {
			for {
				if _, err := slow.Read(make([]byte, 1<<10)); err != nil {
					return
				}
				time.Sleep(100 * time.Millisecond)
			}
		}()
		for i := range 310 {
			v := b.visit(mercy, fmt.Sprintf("203.0.%d.%d", i>>8, i&255))
			defer v.NetConn().Close()
			if err := v.Handshake(); err != nil {
				t.Fatal(err)
			}
			time.Sleep(time.Second)
		}
		if n := len(gone); n < 10 || n > 11 { // the slow one is among the 300 now and then
			t.Errorf("%d of 310 had to go", n)
		}
		for i := range len(gone) {
			if who := <-gone; who != fmt.Sprintf("203.0.0.%d:51234", i) {
				t.Errorf("number %d of those who had to go was %s", i+1, who)
			}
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
		for _, name := range []string{mercy, girni} {
			defer b.keep(name, 6, echo)()
		}
		want := func(n int, tries int, from, when string) (leave func()) {
			t.Helper()
			got, end := b.crowd(tries, from)
			if got != n {
				t.Errorf("%s: %d of %d got in, not %d", when, got, tries, n)
			}
			return func() { end(); synctest.Wait() }
		}
		leave := want(16, 20, "203.0.113.9", "at once")
		want(3, 3, he, "from another address")()
		v := b.visit(girni, "203.0.113.9") // he uses both PCs from one address
		if err := says(v, "x"); err != nil {
			t.Errorf("at the other PC: %v", err)
		}
		v.Close()
		leave()
		for range 2 {
			want(16, 20, "203.0.113.9", "after they had left")()
		}
		want(60-3*16, 20, "203.0.113.9", "at the end of the minute")()
		time.Sleep(time.Minute)
		want(16, 20, "203.0.113.9", "in the next minute")()
	})
}

// All 512 places of one PC are taken by visitors who have a link. Nobody loses his, however many come after them, and the other PC does not suffer from it.
func TestVisitorsPerPC(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		for _, name := range []string{mercy, girni} {
			defer b.keep(name, 6, echo)()
		}
		total := 0
		var leave []func()
		for i := range 33 {
			n, f := b.crowd(16, fmt.Sprintf("203.0.113.%d", i))
			leave = append(leave, f)
			total += n
		}
		if total != 512 {
			t.Errorf("%d visitors at once on one PC", total)
		}
		if n, _ := b.crowd(3, he); n != 0 {
			t.Errorf("%d more got in", n)
		}
		v := b.visit(girni, he)
		if err := says(v, "x"); err != nil {
			t.Errorf("the other PC suffers from it: %v", err)
		}
		v.Close()
		for _, f := range leave {
			f()
		}
		synctest.Wait()
		n, f := b.crowd(3, he)
		if n != 3 {
			t.Errorf("%d of 3 got in after all had left", n)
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
		if n != 16 {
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
		if b.unproven.enter(netip.MustParseAddr("203.0.113.9"), 0) != nil {
			t.Fatal("60 wrong keys in a minute and still welcome")
		}
	})
}
