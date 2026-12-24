package main

import (
	"io"
	"net"
	"strings"
	"testing"
	"testing/synctest"
	"time"
)

// The tests of this file run in fake time with the real limits.

// bubble also proves that nothing stays behind: it panics when a goroutine is still there a minute after the test.
func bubble(t *testing.T, test func(t *testing.T, b *bench)) {
	synctest.Test(t, func(t *testing.T) {
		test(t, memoryBench(t))
		time.Sleep(time.Minute)
	})
}

// closedAfter reads until the front hangs up and answers what came and how long it took.
func closedAfter(c io.Reader) (string, time.Duration) {
	start := time.Now()
	got, _ := io.ReadAll(c)
	return string(got), time.Since(start)
}

func TestStrangerGetsTenSeconds(t *testing.T) {
	hello := string(helloTo(mercy, "h2"))
	for name, send := range map[string]func(c net.Conn){
		"silent":            func(net.Conn) {},
		"half a PROXY line": func(c net.Conn) { io.WriteString(c, "PROXY TCP4 203") },
		"half a hello":      func(c net.Conn) { io.WriteString(c, hello[:len(hello)/2]) },
		"a late PROXY line": func(c net.Conn) {
			time.Sleep(6 * time.Second)
			io.WriteString(c, "PROXY TCP4 203.0.113.9 172.18.0.7 51234 8443\r\n"+hello[:100])
		},
		"a byte a second": func(c net.Conn) {
			for i := 0; ; i++ {
				if _, err := io.WriteString(c, hello[i:i+1]); err != nil {
					return
				}
				time.Sleep(time.Second)
			}
		},
	} {
		t.Run(name, func(t *testing.T) {
			bubble(t, func(t *testing.T, b *bench) {
				c := b.dial()
				go send(c)
				if got, d := closedAfter(c); got != "" || d != 10*time.Second {
					t.Fatalf("got %q after %v", got, d)
				}
				c.Close()
			})
		})
	}
}

func TestPCShowsItsKeyWithinFiveSeconds(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		c := b.dial()
		defer c.Close()
		start := time.Now()
		io.WriteString(c, string(helloTo(mercy, linkProto)))
		io.Copy(io.Discard, c)
		if d := time.Since(start); d != 5*time.Second {
			t.Errorf("a handshake that stops was ended after %v", d)
		}
		start = time.Now()
		if l, answer, err := b.greetFront(`{"v":1,"host":`); answer != "" || err == nil || time.Since(start) != 5*time.Second {
			t.Errorf("half a line got %q, %v after %v", answer, err, time.Since(start))
		} else {
			l.Close()
		}
	})
}

func TestIdleLinkIsPinged(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		l := b.link(mercy)
		defer l.Close()
		start := time.Now()
		for i := range 200 { // about 80 minutes
			line, err := l.r.ReadString('\n')
			if at := time.Since(start); err != nil || line != `{"t":"ping"}`+"\n" || at != time.Duration(i+1)*25*time.Second {
				t.Fatalf("%q, %v at %v", line, err, at)
			}
			io.WriteString(l, `{"t": "pong"}`+"\n")
		}
		go func() { l.waitOpen(); l.Close() }()
		v := b.visit(mercy, "203.0.113.9")
		if err := v.Handshake(); err == nil || isTimeout(err) {
			t.Fatalf("the old link was not given to the visitor: %v", err)
		}
		v.Close()
	})
}

func TestSilentPCIsDropped(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		l := b.link(mercy)
		defer l.Close()
		if _, d := closedAfter(l); d != 60*time.Second {
			t.Fatalf("closed after %v", d)
		}
		synctest.Wait()
		if n := b.pools[mercy].idleNow(); n != 0 {
			t.Fatalf("%d dead links are kept for visitors", n)
		}
	})
}

func TestPCThatTalksUnaskedIsDropped(t *testing.T) {
	for _, said := range []string{`{"t":"pong"}` + "\n", "hello\n", "x"} {
		bubble(t, func(t *testing.T, b *bench) {
			l := b.link(mercy)
			defer l.Close()
			io.WriteString(l, said)
			if _, d := closedAfter(l); d != 0 {
				t.Fatalf("%q: closed after %v", said, d)
			}
		})
	}
}

// The ping and the open line can both be on their way when the PC answers the first. Its pong must not reach the visitor.
func TestPongAfterOpen(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		l := b.link(mercy)
		defer l.Close()
		time.Sleep(25 * time.Second) // the ping is out, and read here only below
		said := make(chan string)
		go func() {
			v := b.dial()
			defer v.Close()
			go io.WriteString(v, string(helloTo(mercy, "h2")))
			got, _ := closedAfter(v)
			said <- got
		}()
		for _, want := range []string{"ping", "open"} {
			if line, err := l.r.ReadString('\n'); err != nil || !strings.Contains(line, want) {
				t.Fatalf("%q, %v instead of %s", line, err, want)
			}
		}
		go io.Copy(io.Discard, l) // the hello of the visitor
		io.WriteString(l, `{"t":"pong"}`+"\nbytes of the PC\n")
		l.Close()
		if got := <-said; got != "bytes of the PC\n" {
			t.Fatalf("the visitor got %q", got)
		}
	})
}

func TestVisitorWaitsForALink(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		v := b.dial()
		defer v.Close()
		io.WriteString(v, string(helloTo(mercy, "h2")))
		if got, d := closedAfter(v); got != "" || d != 10*time.Second {
			t.Fatalf("without a PC: %q after %v", got, d)
		}
		stop := make(chan func(), 1)
		time.AfterFunc(9*time.Second, func() { stop <- b.keep(mercy, 1, echo) })
		w := b.visit(mercy, "203.0.113.9")
		if err := says(w, "hello"); err != nil {
			t.Fatalf("the link that came after 9 seconds: %v", err)
		}
		w.Close()
		(<-stop)()
	})
}

func TestIdleLinksPerPC(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		links := make([]*pcLink, 18)
		opened, closed := make(chan int, len(links)), make(chan int, len(links))
		for i := range links {
			links[i] = b.link(mercy)
			go func() {
				if _, err := links[i].waitOpen(); err == nil {
					opened <- i
				} else {
					closed <- i
				}
				links[i].Close()
			}()
			synctest.Wait()
		}
		if n := b.pools[mercy].idleNow(); n != 16 || len(closed) != 2 || <-closed != 0 || <-closed != 1 {
			t.Fatalf("%d idle links; the two oldest should have been closed", n)
		}
		for _, want := range []int{17, 16, 15} { // the newest is the one that is most surely alive
			v := b.dial()
			io.WriteString(v, string(helloTo(mercy, "h2")))
			if got := <-opened; got != want {
				t.Errorf("link %d was opened, not %d", got, want)
			}
			v.Close()
		}
		for _, l := range links {
			l.NetConn().Close()
		}
	})
}
