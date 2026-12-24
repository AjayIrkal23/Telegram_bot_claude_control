package main

import (
	"bufio"
	"context"
	"crypto/tls"
	"io"
	"net"
	"net/http"
	"strings"
	"testing"
	"testing/synctest"
	"time"
)

// The tests of this file run in fake time with the real limits.

// memListener hands out the ends of connections in memory.
type memListener chan net.Conn

func (l memListener) Accept() (net.Conn, error) {
	if c, ok := <-l; ok {
		return c, nil
	}
	return nil, net.ErrClosed
}
func (l memListener) Close() error   { close(l); return nil }
func (l memListener) Addr() net.Addr { return &net.UnixAddr{Name: "memory"} }

// inside runs a test with the parts of a door joined in memory, as main joins them. It also proves that nothing stays behind: the bubble panics when a
// goroutine is left a minute after the door has closed.
func inside(t *testing.T, test func(t *testing.T, r *rig)) {
	synctest.Test(t, func(t *testing.T) {
		f := bareFront(t)
		r := &rig{pc: newPC(t, mercy, "memory", f.cert), t: t, front: f}
		agentSide := make(memListener)
		r.agent = newAgentStandIn(t, agentSide)
		c, err := readConfig(r.write(t))
		if err != nil {
			t.Fatal(err)
		}
		web, err := newWeb(c, func(context.Context) (net.Conn, error) {
			ours, theirs := memPipe()
			agentSide <- theirs
			return ours, nil
		})
		if err != nil {
			t.Fatal(err)
		}
		guests := newVisitors()
		links := newLinks(c, guests.add, io.Discard)
		links.dial = func(context.Context) (net.Conn, error) {
			ours, theirs := memPipe()
			go f.greet(theirs)
			return ours, nil
		}
		server := web.server(&tls.Config{Certificates: []tls.Certificate{r.cert}})
		go server.ServeTLS(guests, "", "")
		ctx, cancel := context.WithCancel(t.Context())
		ended := make(chan struct{})
		go func() { links.run(ctx); close(ended) }()
		go func() {
			for ctx.Err() == nil {
				time.Sleep(25 * time.Second)
				f.ping()
			}
		}()

		test(t, r)
		time.Sleep(10 * time.Minute) // nothing of the test is left by itself, before the door closes
		guests.mu.Lock()
		if n := len(guests.open); n != 0 {
			t.Errorf("%d visitors are still there", n)
		}
		guests.mu.Unlock()
		cancel()
		<-ended
		server.Close()
		time.Sleep(time.Minute)
	})
}

// closedAfter reads until the door hangs up and answers how long that took.
func closedAfter(c io.Reader) time.Duration {
	start := time.Now()
	io.Copy(io.Discard, c)
	return time.Since(start)
}

func TestSlowVisitors(t *testing.T) {
	const get = "GET /healthz HTTP/1.1\r\nHost: x\r\n"
	for name, tc := range map[string]struct {
		send string
		want time.Duration
	}{
		"nothing after the handshake": {"", 10 * time.Second},
		"half a header":               {get, 10 * time.Second},
		"nothing after an answer":     {get + "\r\n", 60 * time.Second},
		"half a body nobody wants":    {get + "Content-Length: 100\r\n\r\nx", 30 * time.Second},
	} {
		t.Run(name, func(t *testing.T) {
			inside(t, func(t *testing.T, r *rig) {
				v := r.visit("203.0.113.9:1", "http/1.1")
				defer v.NetConn().Close()
				v.Handshake()
				io.WriteString(v, tc.send)
				if d := closedAfter(v); d != tc.want {
					t.Errorf("closed after %v, not %v", d, tc.want)
				}
			})
		})
	}
	t.Run("no handshake", func(t *testing.T) {
		inside(t, func(t *testing.T, r *rig) {
			l := r.front.open("203.0.113.9:1")
			io.WriteString(l, "\x16\x03\x01")
			if d := closedAfter(l); d != 10*time.Second {
				t.Errorf("closed after %v", d)
			}
		})
	})
}

func (r *rig) socket() (*tls.Conn, *bufio.Reader) {
	v := r.visit("203.0.113.9:1", "http/1.1")
	io.WriteString(v, upgrade("/ws/rpc", ours))
	in := bufio.NewReader(v)
	if res, err := http.ReadResponse(in, nil); err != nil || res.StatusCode != 101 {
		r.t.Fatal(res, err)
	}
	return v, in
}

func TestQuietSocketStays(t *testing.T) {
	inside(t, func(t *testing.T, r *rig) {
		r.agent.handle = echo
		v, _ := r.socket()
		defer v.Close()
		for range 5 {
			time.Sleep(20 * time.Hour)
			if err := says(v, "k"); err != nil {
				t.Fatal(err)
			}
		}
	})
}

func TestAgentHangsUpAndVisitorStays(t *testing.T) {
	inside(t, func(t *testing.T, r *rig) {
		r.agent.handle = func(w http.ResponseWriter, _ *http.Request) {
			c, _, _ := http.NewResponseController(w).Hijack()
			io.WriteString(c, "HTTP/1.1 101 Switching Protocols\r\nConnection: Upgrade\r\nUpgrade: websocket\r\n\r\nlast words")
			c.Close()
		}
		v, in := r.socket()
		defer v.NetConn().Close()
		start := time.Now()
		if got, _ := io.ReadAll(in); string(got) != "last words" || time.Since(start) != 0 {
			t.Errorf("%q after %v", got, time.Since(start))
		}
		for {
			if _, err := io.WriteString(v, "I am still here"); err != nil {
				break
			}
			time.Sleep(time.Second)
		}
		if d := time.Since(start); d < 5*time.Second || d > 6*time.Second {
			t.Errorf("he was cut off after %v", d)
		}
	})
}

func TestSocketThatNobodyReads(t *testing.T) {
	inside(t, func(t *testing.T, r *rig) {
		ended := make(chan time.Time, 1)
		r.agent.handle = func(w http.ResponseWriter, _ *http.Request) {
			c, _, _ := http.NewResponseController(w).Hijack()
			io.WriteString(c, "HTTP/1.1 101 Switching Protocols\r\nConnection: Upgrade\r\nUpgrade: websocket\r\n\r\n")
			for {
				if _, err := io.WriteString(c, strings.Repeat("x", 1000)); err != nil {
					ended <- time.Now()
					return
				}
			}
		}
		v, _ := r.socket()
		defer v.NetConn().Close()
		start := time.Now()
		if d := (<-ended).Sub(start); d < 5*time.Minute || d > 5*time.Minute+10*time.Second {
			t.Errorf("the agent heard of it after %v", d)
		}
	})
}
