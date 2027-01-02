package main

import (
	"io"
	"strings"
	"testing"
	"testing/synctest"
	"time"
)

// Fake time: a visitor whose link says nothing gets all that he has said once more on a link where the PC is there.

// visitorSays is a visitor who has sent his hello. What the front sends him can be read from him.
func (b *bench) visitorSays() *memConn {
	v := b.dial().(*memConn)
	io.WriteString(v, string(helloTo(mercy, "h2")))
	synctest.Wait()
	return v
}

// He comes before the PC has dialled again, so his link is one of the dead ones. It was 10 s on it and then nothing.
func TestAVisitorOnADeadLinkGetsANewOne(t *testing.T) {
	for _, x := range []struct{ back, heard time.Duration }{
		{time.Second, 2 * time.Second}, // the PC is there before anybody is late
		{4750 * time.Millisecond, 4800 * time.Millisecond},
		{8750 * time.Millisecond, 8800 * time.Millisecond},
	} {
		t.Run(x.back.String(), func(t *testing.T) {
			bubble(t, func(t *testing.T, b *bench) {
				for range 6 {
					defer b.link(mercy).NetConn().Close() // dead
				}
				time.Sleep(time.Second)
				start, heard := time.Now(), b.call()
				time.AfterFunc(x.back, b.working)
				if got, d := <-heard, time.Since(start); got != "an answer" || d != x.heard {
					t.Errorf("he got %q after %v", got, d)
				}
			})
		})
	}
}

// Right after the first new link all good ones are taken, and the one that he gets was asked a moment ago: it may still be on its way, but it is dead.
func TestTheSecondVisitorAfterTheFirstNewLink(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		for range 6 {
			defer b.link(mercy).NetConn().Close() // dead
		}
		time.Sleep(time.Second)
		b.working()
		synctest.Wait()
		start, first, second := time.Now(), b.call(), b.call()
		time.AfterFunc(300*time.Millisecond, b.working)
		if got := <-first; got != "an answer" {
			t.Errorf("the first got %q", got)
		}
		if got, d := <-second, time.Since(start); got != "an answer" || d != 2*time.Second {
			t.Errorf("the second got %q after %v", got, d)
		}
	})
}

// The new link gets the same open line and the same hello, the old one is closed, and both directions go on over the new one.
func TestTheNewLinkGetsAllThatHeSaid(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		old := b.link(mercy)
		defer old.NetConn().Close()
		synctest.Wait()
		v := b.dial()
		defer v.Close()
		hello := string(helloTo(mercy, "h2"))
		io.WriteString(v, "PROXY TCP4 203.0.113.9 172.18.0.7 51234 8443\r\n"+hello)
		time.Sleep(time.Second)
		pc := b.link(mercy)
		defer pc.NetConn().Close()
		pc.SetReadDeadline(time.Now().Add(time.Minute)) // a front that never opens it would ping for ever
		defer pc.SetReadDeadline(time.Time{})
		if addr, err := pc.waitOpen(); addr != "203.0.113.9:51234" || err != nil {
			t.Fatalf("the new link was opened for %q, %v", addr, err)
		}
		got := make([]byte, len(hello))
		if _, err := io.ReadFull(pc, got); err != nil || string(got) != hello {
			t.Fatalf("the hello did not come again as it was: %v", err)
		}
		if said, d := closedAfter(old); !strings.HasSuffix(said, hello) || d != 0 {
			t.Errorf("the old link is still open after %v", d)
		}
		for _, way := range []struct {
			from, to io.ReadWriter
			word     string
		}{{pc, v, "an answer"}, {v, pc, "a question"}, {pc, v, "another answer"}} {
			io.WriteString(way.from, way.word)
			got := make([]byte, len(way.word))
			if _, err := io.ReadFull(way.to, got); string(got) != way.word {
				t.Fatalf("%q came as %q, %v", way.word, got, err)
			}
		}
	})
}

// Only his link is dead and the PC dials nothing. The others are asked, and one that answers is good enough.
func TestAVisitorWhoWaitsLongMakesTheOtherLinksAnswer(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		b.working() // there, and older
		dead := b.link(mercy)
		defer dead.NetConn().Close()
		time.Sleep(time.Second)
		start, heard := time.Now(), b.call()
		if got, d := <-heard, time.Since(start); got != "an answer" || d != 2100*time.Millisecond {
			t.Errorf("he got %q after %v", got, d)
		}
	})
}

// A link that came after him but has not answered since is as good as his own.
func TestALinkThatDoesNotAnswerIsNotTaken(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		defer b.link(mercy).NetConn().Close() // his, dead
		synctest.Wait()
		start, heard := time.Now(), b.call()
		time.Sleep(500 * time.Millisecond)
		defer b.link(mercy).NetConn().Close() // dead too
		time.Sleep(100 * time.Millisecond)
		b.working() // asks the one before it
		synctest.Wait()
		defer b.visitorSays().Close() // takes the working one
		time.AfterFunc(3150*time.Millisecond, b.working)
		if got, d := <-heard, time.Since(start); got != "an answer" || d != 3800*time.Millisecond {
			t.Errorf("he got %q after %v", got, d)
		}
	})
}

// The pong of a link that was asked when he got it says nothing about what he sent after it.
func TestAPongIsNoAnswer(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		l := b.link(mercy)
		defer l.NetConn().Close()
		time.Sleep(25 * time.Second) // the ping is out
		start, heard := time.Now(), b.call()
		for range 2 { // the ping, the open line
			l.r.ReadString('\n')
		}
		go io.Copy(io.Discard, l)
		io.WriteString(l, `{"t":"pong"}`+"\n")
		time.AfterFunc(time.Second, b.working)
		if got, d := <-heard, time.Since(start); got != "an answer" || d != 2*time.Second {
			t.Errorf("he got %q after %v", got, d)
		}
	})
}
