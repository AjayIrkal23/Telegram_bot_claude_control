package main

import (
	"io"
	"testing"
	"testing/synctest"
	"time"
)

// Fake time: a PC that wakes up in another network dials new links, and the ones that it had here are dead without anybody having heard of it.

const ping = `{"t":"ping"}` + "\n"

// answers reads a link like a PC that is there, and tells when the front opens it.
func answers(l *pcLink) (opened chan struct{}) {
	opened = make(chan struct{})
	go func() {
		if _, err := l.waitOpen(); err == nil {
			close(opened)
		}
	}()
	return opened
}

// The newest link is normally the one that is most surely alive. One that has not answered its ping is not.
func TestAVisitorGetsALinkThatStillAnswers(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		alive := b.link(mercy)
		defer alive.NetConn().Close()
		opened := answers(alive)
		dead := b.link(mercy) // newer, and never read again
		defer dead.NetConn().Close()
		time.Sleep(26 * time.Second) // both have been asked, one has answered

		v := b.dial()
		defer v.Close()
		io.WriteString(v, string(helloTo(mercy, "h2")))
		synctest.Wait()
		select {
		case <-opened:
		default:
			t.Error("the visitor was given the link that does not answer")
		}
	})
}

// A new link makes the older ones answer. Who does not within the time that a visitor would give him is gone, not after a minute.
func TestANewLinkMakesTheOlderOnesAnswer(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		dead := b.link(mercy)
		defer dead.NetConn().Close()
		synctest.Wait()
		for range 2 { // the second one does not ask again, which would give the dead one more time
			fresh := b.link(mercy)
			defer fresh.NetConn().Close()
			answers(fresh)
			time.Sleep(3 * time.Second)
		}
		if got, d := closedAfter(dead); got != ping || d != 4*time.Second {
			t.Errorf("got %q, closed %v after the last link; want one ping and the end 10 s after the first new one", got, d)
		}
		synctest.Wait()
		if n := b.pools[mercy].idleNow(); n != 2 {
			t.Errorf("%d idle links", n)
		}
	})
}

// The usual ping of a dead link may be out already when the PC is back. It is not asked again, and has no more time than the others.
func TestALinkThatOwesAlreadyGetsNoMoreTime(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		dead := b.link(mercy)
		defer dead.NetConn().Close()
		synctest.Wait()
		time.Sleep(26 * time.Second)
		fresh := b.link(mercy)
		defer fresh.NetConn().Close()
		answers(fresh)
		if got, d := closedAfter(dead); got != ping || d != 10*time.Second {
			t.Errorf("got %q, closed %v after the new link; want one ping and 10 s", got, d)
		}
	})
}

// call is a visitor who sends his first bytes, and tells when he hears something, or nothing any more.
func (b *bench) call() (heard chan string) {
	heard = make(chan string, 1)
	v := b.dial()
	io.WriteString(v, string(helloTo(mercy, "h2")))
	go func() {
		defer v.Close()
		first := make([]byte, 10)
		n, _ := v.Read(first)
		heard <- string(first[:n])
	}()
	return heard
}

// working adds a link that answers pings and its visitor.
func (b *bench) working() {
	l := b.link(mercy)
	b.t.Cleanup(func() { l.NetConn().Close() })
	go func() {
		if _, err := l.waitOpen(); err == nil {
			io.WriteString(l, "an answer")
			io.Copy(io.Discard, l)
		}
		l.NetConn().Close()
	}()
}

// The app opens more connections at once than the PC has links that work: a page, its socket, terminals, the screen. The one too many waits for the next
// link, which comes at once. A dead one would hold him for 10 s and then hang up on him.
func TestNobodyGetsALinkWhoseAnswerIsLate(t *testing.T) {
	for _, away := range []time.Duration{5 * time.Second, 40 * time.Second} { // before and after the usual ping
		t.Run(away.String(), func(t *testing.T) {
			bubble(t, func(t *testing.T, b *bench) {
				for range 6 {
					defer b.link(mercy).NetConn().Close() // dead
				}
				time.Sleep(away)
				b.working()
				time.Sleep(time.Second)
				start, first, second := time.Now(), b.call(), b.call()
				time.AfterFunc(540*time.Millisecond, b.working)
				if got := <-first; got != "an answer" {
					t.Errorf("the first got %q", got)
				}
				if got, d := <-second, time.Since(start); got != "an answer" || d != 540*time.Millisecond {
					t.Errorf("the second got %q after %v", got, d)
				}
			})
		})
	}
}

// A PC far away, or a slow network: when the answer comes after all, whoever waits gets that link, and nobody has to dial.
func TestALateAnswerIsGoodEnough(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		l := b.link(mercy)
		time.Sleep(27 * time.Second) // asked two seconds ago
		start, heard := time.Now(), b.call()
		time.Sleep(time.Second)
		go func() {
			if _, err := l.waitOpen(); err == nil {
				io.WriteString(l, "an answer")
			}
			l.Close()
		}()
		if got, d := <-heard, time.Since(start); got != "an answer" || d != time.Second {
			t.Errorf("he got %q after %v", got, d)
		}
		if n := b.pools[mercy].idleNow(); n != 0 {
			t.Error("the link is there for a second visitor")
		}
	})
}

// Each new link asks anew: one that has answered before may be dead by now.
func TestALinkThatAnsweredIsAskedAgain(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		l := b.link(mercy)
		defer l.NetConn().Close()
		b.working()
		if line, err := l.r.ReadString('\n'); line != ping || err != nil {
			t.Fatalf("got %q, %v", line, err)
		}
		io.WriteString(l, `{"t":"pong"}`+"\n")
		time.Sleep(time.Second)
		b.working()
		if got, d := closedAfter(l); got != ping || d != 10*time.Second {
			t.Errorf("got %q, closed %v after the second new link", got, d)
		}
	})
}

// A new link may come in the moment in which a visitor gets an older one that owes a pong. His connection must not get the short time of that pong.
func TestAProbeThatComesTooLate(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		pc := b.link(mercy)
		defer pc.NetConn().Close()
		time.Sleep(25 * time.Second) // the ping is out
		p := b.pools[mercy]
		p.mu.Lock()
		l := p.idle[0]
		p.mu.Unlock()
		v := b.dial()
		defer v.Close()
		io.WriteString(v, string(helloTo(mercy, "h2")))
		synctest.Wait()
		l.probe()
		if _, err := pc.waitOpen(); err != nil {
			t.Fatal(err)
		}
		for _, word := range []string{"an answer", "an hour later"} {
			io.WriteString(pc, word)
			got := make([]byte, len(word))
			if _, err := io.ReadFull(v, got); string(got) != word {
				t.Fatalf("he got %q, %v; not %q", got, err, word)
			}
			time.Sleep(time.Hour)
		}
	})
}

func TestOldLinksThatAnswerStay(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		for range 6 {
			l := b.link(mercy)
			defer l.NetConn().Close()
			answers(l)
		}
		time.Sleep(time.Hour)
		if n := b.pools[mercy].idleNow(); n != 6 {
			t.Errorf("%d of 6 links are left", n)
		}
	})
}
