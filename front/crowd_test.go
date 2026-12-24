package main

import (
	"crypto/tls"
	"fmt"
	"io"
	"net"
	"os"
	"runtime"
	"strings"
	"sync"
	"testing"
	"time"
)

// Real sockets and real limits: what strangers and dying PCs do, and that nothing of it stays.

func openFiles(t testing.TB) int {
	list, err := os.ReadDir("/proc/self/fd")
	if err != nil {
		t.Fatal(err)
	}
	return len(list)
}

// held says what the front holds: goroutines that serve a connection, and places in its limits.
func (b *bench) held() string {
	stacks := make([]byte, 64<<20)
	goroutines := strings.Count(string(stacks[:runtime.Stack(stacks, true)]), "vpcfront.(*front).handle(")
	places := len(b.places)
	limits := []*limiter{b.unproven}
	for _, p := range b.pools {
		p.mu.Lock()
		places += len(p.idle) + len(p.waiting) + p.visitors
		p.mu.Unlock()
		limits = append(limits, p.from)
	}
	for _, l := range limits {
		l.mu.Lock()
		for _, s := range l.sources {
			places += s.open
		}
		l.mu.Unlock()
	}
	return fmt.Sprintf("%d goroutines, %d places", goroutines, places)
}

func (b *bench) wantNothingHeld(within time.Duration) {
	b.t.Helper()
	held := ""
	for end := time.Now().Add(within); time.Now().Before(end); time.Sleep(200 * time.Millisecond) {
		if held = b.held(); held == "0 goroutines, 0 places" {
			return
		}
	}
	b.t.Fatalf("after %v the front still holds %s", within, held)
}

func reset(c net.Conn) {
	c.(*net.TCPConn).SetLinger(0) // the other side sees a broken connection, not a closed one
	c.Close()
}

func TestNothingStaysBehind(t *testing.T) {
	b := portBench(t)
	files := openFiles(t)
	stop := b.keep(mercy, 6, echo)
	hello, linkHello := string(helloTo(mercy, "h2")), string(helloTo(mercy, linkProto))
	send := func(what ...string) func(net.Conn) {
		return func(c net.Conn) { io.WriteString(c, strings.Join(what, "")) }
	}
	scenes := map[string]func(c net.Conn){
		"not a word":           send(""),
		"leaves at once":       func(c net.Conn) { c.Close() },
		"breaks":               reset,
		"half a PROXY line":    send("PROXY TCP4 203.0.113"),
		"forged PROXY line":    send("PROXY TCP4 1.2.3.4 1.2.3.4 1 1\r\nPROXY TCP4 1.2.3.4 1.2.3.4 1 1\r\n", hello),
		"half a hello":         send(hello[:100]),
		"endless hello":        send(string(longHello(200))),
		"no TLS":               send("GET / HTTP/1.1\r\n\r\n"),
		"unknown name":         send(string(helloTo("example.org"))),
		"half a link":          send(linkHello),
		"broken link":          send(linkHello, "not the answer to a handshake"),
		"the PC is off":        send(string(helloTo(girni, "h2"))),
		"hello and silence":    send(hello),
		"hello and breaks":     func(c net.Conn) { io.WriteString(c, hello); reset(c) },
		"hello, half closed":   func(c net.Conn) { io.WriteString(c, hello); c.(*net.TCPConn).CloseWrite() },
		"more after the hello": send(hello, strings.Repeat("x", 1<<20)),
		"slow hello": func(c net.Conn) {
			for i := range hello {
				if _, err := io.WriteString(c, hello[i:i+1]); err != nil {
					return
				}
				time.Sleep(50 * time.Millisecond)
			}
		},
	}
	var wg sync.WaitGroup
	mine := make(chan net.Conn, 5*len(scenes))
	for name, scene := range scenes {
		for range 5 {
			c := b.dial()
			mine <- c
			if strings.Contains(name, "hello") || strings.Contains(name, "link") { // the others end before their address counts
				fmt.Fprintf(c, "PROXY TCP4 10.0.0.%d 172.18.0.7 1 8443\r\n", len(mine))
			}
			wg.Go(func() { scene(c) })
		}
	}
	for range 5 { // PCs: one with a wrong key, one that breaks while idle
		wg.Go(func() {
			l, _, _ := b.greetFront(`{"v":1,"host":"` + mercy + `","key":"x"}` + "\n")
			reset(l.NetConn())
			reset(b.link(girni).NetConn())
		})
	}
	for range 5 {
		v := b.visit(mercy, "198.51.100.7")
		if err := says(v, "he gets through meanwhile"); err != nil {
			t.Error(err)
		}
		v.Close()
	}
	time.Sleep(time.Second)
	stop() // mercy dies, with visitors on its links
	b.wantNothingHeld(15 * time.Second)

	close(mine) // only now the strangers let go
	for c := range mine {
		c.Close()
	}
	wg.Wait()
	eventually(t, func() bool { return openFiles(t) <= files })
}

func TestTenThousandFromOneAddress(t *testing.T) {
	b := portBench(t)
	files := openFiles(t)
	stop := b.keep(mercy, 6, echo)
	hello := "PROXY TCP4 203.0.113.9 172.18.0.7 1 8443\r\n" + string(helloTo(mercy, "h2"))
	const crowd = 10_000
	mine := make(chan net.Conn, crowd)
	var wg sync.WaitGroup
	for range 50 {
		wg.Go(func() {
			for range crowd / 50 {
				c := b.dial()
				io.WriteString(c, hello)
				mine <- c
			}
		})
	}
	var took []time.Duration
	for len(mine) < crowd {
		start := time.Now()
		v := b.visit(mercy, "198.51.100.7")
		if err := says(v, "the owner"); err != nil {
			t.Fatalf("after %d connections the owner got: %v", len(mine), err)
		}
		v.Close()
		took = append(took, time.Since(start))
		time.Sleep(200 * time.Millisecond)
	}
	wg.Wait()
	if m := median(took); m > time.Second {
		t.Errorf("the owner waited %v", m)
	}
	eventually(t, func() bool { return b.refused.Load() == crowd-16 })
	t.Logf("%s; the owner came through %d times, in %v", b.report(), len(took), median(took))

	stop()
	b.wantNothingHeld(15 * time.Second)
	close(mine)
	for c := range mine {
		reset(c)
	}
	eventually(t, func() bool { return openFiles(t) <= files })
}

// Strangers from many addresses who say nothing: a thousand may wait at once, the next is closed without a word, and who is in stays in.
func TestThousandSilentStrangers(t *testing.T) {
	b := portBench(t)
	defer b.keep(mercy, 2, echo)()
	inside := b.visit(mercy, "198.51.100.7")
	defer inside.Close()
	if err := says(inside, "hello"); err != nil {
		t.Fatal(err)
	}
	for i := range 1000 {
		c := b.dial()
		defer c.Close()
		fmt.Fprintf(c, "PROXY TCP4 10.0.0.%d 172.18.0.7 1 8443\r\n", i/16)
	}
	eventually(t, func() bool { return len(b.places) == 1000 })
	c := b.dial()
	defer c.Close()
	c.SetReadDeadline(time.Now().Add(3 * time.Second))
	if got, err := io.ReadAll(c); len(got) != 0 || isTimeout(err) {
		t.Fatalf("one more got %q, %v", got, err)
	}
	if err := says(inside, "still here"); err != nil {
		t.Fatal(err)
	}
}

func TestKeyPressIsNotHeldBack(t *testing.T) {
	b := portBench(t)
	defer b.keep(mercy, 1, echo)()
	v := b.visit(mercy, "")
	defer v.Close()
	var took []time.Duration
	for range 50 {
		start := time.Now()
		if err := says(v, "k"); err != nil {
			t.Fatal(err)
		}
		took = append(took, time.Since(start))
	}
	if m := median(took); m > 20*time.Millisecond { // waiting for more bytes shows as 40 ms
		t.Fatalf("a key took %v there and back", m)
	}
}

// The PC sends as fast as it can to a visitor who reads nothing. What it gets rid of is what waits on the way.
func TestSlowReader(t *testing.T) {
	b := portBench(t)
	taken := make(chan int)
	defer b.keep(mercy, 1, func(v net.Conn, _ string) {
		v.(*tls.Conn).NetConn().(*pcLink).NetConn().(*net.TCPConn).SetWriteBuffer(64 << 10)
		sent, piece := 0, make([]byte, 32<<10)
		for {
			v.SetWriteDeadline(time.Now().Add(time.Second))
			n, err := v.Write(piece)
			if sent += n; err != nil {
				taken <- sent
				return
			}
		}
	})()
	v := b.visit(mercy, "")
	defer v.Close()
	v.NetConn().(*net.TCPConn).SetReadBuffer(64 << 10)
	if err := v.Handshake(); err != nil {
		t.Fatal(err)
	}
	if n := <-taken; n > 1<<20 { // four socket buffers of 128 KB, two of them in the front, and one piece
		t.Fatalf("%d KB wait for a visitor who does not read", n>>10)
	}
}
