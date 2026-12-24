package main

import (
	"io"
	"net"
	"strings"
	"testing"
	"testing/synctest"
	"time"
)

// Fake time: how connections end.

// pair is a visitor who has got a link: both ends, below the TLS that the two would speak with each other.
func (b *bench) pair() (visitor *memConn, pc *pcLink) {
	pc = b.link(mercy)
	visitor = b.dial().(*memConn)
	hello := string(helloTo(mercy, "h2"))
	io.WriteString(visitor, hello)
	if _, err := pc.waitOpen(); err != nil {
		b.t.Error(err)
	}
	got := make([]byte, len(hello))
	if _, err := io.ReadFull(pc, got); err != nil || string(got) != hello {
		b.t.Errorf("the hello did not arrive as it was sent: %v", err)
	}
	io.WriteString(pc, "hello back")
	io.ReadFull(visitor, make([]byte, 10))
	return visitor, pc
}

func TestLastWordsOfThePCArrive(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		v, pc := b.pair()
		last := strings.Repeat("the end ", 5000) // 40 KB
		io.WriteString(v, "words that nobody reads any more")
		io.WriteString(pc, last)
		pc.Close()
		if got, d := closedAfter(v); got != last || d != 0 {
			t.Fatalf("%d bytes after %v", len(got), d)
		}
		time.Sleep(4 * time.Second)
		if _, err := io.WriteString(v, "x"); err != nil {
			t.Fatal("the way of the visitor was cut at once:", err)
		}
		time.Sleep(time.Second)
		synctest.Wait()
		if _, err := io.WriteString(v, "x"); err == nil {
			t.Fatal("a visitor who does not hang up is kept")
		}
		v.Close()
	})
}

func TestVisitorStopsSending(t *testing.T) {
	for name, answer := range map[string]string{"and still gets the answer": "answer", "and the PC says nothing": ""} {
		t.Run(name, func(t *testing.T) {
			bubble(t, func(t *testing.T, b *bench) {
				v, pc := b.pair()
				io.WriteString(v, "question")
				v.CloseWrite()
				start := time.Now()
				if got, err := io.ReadAll(pc); string(got) != "question" || err != nil || time.Since(start) != 0 {
					t.Fatalf("the PC got %q, %v after %v", got, err, time.Since(start))
				}
				io.WriteString(pc, answer) // the PC does not hang up, as if it had not noticed
				if got, d := closedAfter(v); got != answer || d != 5*time.Second {
					t.Fatalf("got %q, closed after %v", got, d)
				}
				v.Close()
				pc.NetConn().Close()
			})
		})
	}
}

func TestOneSideVanishes(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		v, pc := b.pair()
		v.Close()
		if _, d := closedAfter(pc); d != 0 {
			t.Fatalf("the PC heard of it after %v", d)
		}
		pc.Close()

		v, pc = b.pair()
		pc.NetConn().Close() // the program on the PC was killed
		if _, d := closedAfter(v); d != 0 {
			t.Fatalf("the visitor heard of it after %v", d)
		}
		v.Close()
	})
}

func TestVisitorLeavesWhileWaiting(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		v := b.dial()
		io.WriteString(v, string(helloTo(mercy, "h2")))
		synctest.Wait()
		v.Close()
		pc := b.link(mercy) // is given to somebody who is not there any more
		defer pc.Close()
		if _, err := pc.waitOpen(); err != nil {
			t.Fatal(err)
		}
		if _, d := closedAfter(pc); d != 0 {
			t.Fatalf("the PC heard after %v that he has left", d)
		}
	})
}

// A visitor may get a link in the moment in which it breaks. He then takes the next one.
func TestDeadLinkIsSkipped(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		stop := b.keep(mercy, 1, echo)
		defer stop()
		synctest.Wait()
		dead := b.link(mercy)
		synctest.Wait()
		p := b.pools[mercy]
		p.mu.Lock()
		p.idle[len(p.idle)-1].dead = true
		p.mu.Unlock()
		v := b.visit(mercy, "203.0.113.9")
		if err := says(v, "hello"); err != nil {
			t.Fatal(err)
		}
		v.Close()
		dead.NetConn().Close()
	})
}

// The PC dies while it owes a pong and has just been given a visitor.
func TestPCDiesBetweenPingAndOpen(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		pc := b.link(mercy)
		time.Sleep(25 * time.Second) // the ping is out
		v := b.dial()
		defer v.Close()
		io.WriteString(v, string(helloTo(mercy, "h2")))
		synctest.Wait()
		pc.NetConn().Close()
		if got, d := closedAfter(v); got != "" || d != 0 {
			t.Fatalf("the visitor got %q and heard of it after %v", got, d)
		}
	})
}

// The time of a ping can come in the moment in which a visitor gets the link. It must not go out among his bytes.
func TestPingThatComesTooLate(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		pc := b.link(mercy)
		synctest.Wait()
		p := b.pools[mercy]
		p.mu.Lock()
		l := p.idle[0]
		p.mu.Unlock()
		v := b.dial()
		io.WriteString(v, string(helloTo(mercy, "h2")))
		pc.waitOpen()
		l.ping()
		v.Close()
		if got, _ := io.ReadAll(pc); strings.Contains(string(got), "ping") {
			t.Fatal("the PC got a ping among the bytes of the visitor")
		}
		pc.Close()
	})
}

func TestSmallPiecesAreNotGathered(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		v, pc := b.pair()
		piece := make([]byte, 100)
		for _, way := range [][2]net.Conn{{v, pc}, {pc, v}} {
			for range 100 {
				io.WriteString(way[0], "k") // one key
				start := time.Now()
				if n, err := way[1].Read(piece); n != 1 || err != nil || time.Since(start) != 0 {
					t.Fatalf("%d bytes, %v after %v", n, err, time.Since(start))
				}
			}
		}
		v.Close()
		pc.Close()
	})
}
