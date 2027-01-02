package main

import (
	"bufio"
	"bytes"
	"context"
	"crypto/sha256"
	"crypto/tls"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log"
	"math/rand/v2"
	"net"
	"net/netip"
	"regexp"
	"sync"
	"time"
)

// The link to the front (contracts 3).
const (
	linkProto  = "vpc-link/1"
	idleLinks  = 6
	silence    = 60 * time.Second // of an idle link, then it is taken for dead; the front sends a ping every 25 seconds
	greetTime  = 10 * time.Second // to connect, shake hands and be let in
	firstPause = time.Second
	longPause  = 30 * time.Second
)

// dialer connects to the front. An open link carries no pings of ours, so the kernel sends some: a visitor may be quiet for hours without the home router
// forgetting the connection, and one whose way is gone ends after 90 seconds.
var dialer = net.Dialer{KeepAliveConfig: net.KeepAliveConfig{Enable: true, Idle: 30 * time.Second, Interval: 15 * time.Second, Count: 4}}

// links keeps idle links at the front, so that the next visitor finds one, and hands each on when he has come.
type links struct {
	dial  func(ctx context.Context) (net.Conn, error)
	tls   *tls.Config
	hello []byte         // the first line, with the key
	serve func(*visitor) // gets every link that the front has opened
	out   io.Writer      // for the agent: {"links": n}

	mu    sync.Mutex
	idle  int
	why   refusal         // of the front's last answer, while it refuses this PC
	noted map[string]bool // what the log says already about the present trouble
}

func newLinks(c *config, serve func(*visitor), out io.Writer) *links {
	hello, _ := json.Marshal(struct {
		V    int    `json:"v"`
		Host string `json:"host"`
		Key  string `json:"key"`
		Join string `json:"join,omitempty"`
	}{1, c.Host, c.Front.Key, c.Front.Join}) // a number and strings cannot fail
	return &links{
		dial:  func(ctx context.Context) (net.Conn, error) { return dialer.DialContext(ctx, "tcp", c.Front.Addr) },
		hello: append(hello, '\n'),
		serve: serve,
		out:   out,
		noted: map[string]bool{},
		tls: &tls.Config{ServerName: c.Host, NextProtos: []string{linkProto}, MinVersion: tls.VersionTLS13,
			InsecureSkipVerify: true, // no authority signs this certificate; it has to be exactly the one that the settings name
			VerifyConnection: func(s tls.ConnectionState) error {
				if sum := sha256.Sum256(s.PeerCertificates[0].Raw); !bytes.Equal(sum[:], c.pin) {
					return errors.New("the front shows another certificate than front.cert_sha256")
				}
				return nil
			}},
	}
}

// run keeps the links until ctx ends, and returns when none of them is left.
func (l *links) run(ctx context.Context) {
	var wg sync.WaitGroup
	for range idleLinks {
		wg.Go(func() { l.keep(ctx) })
	}
	wg.Wait()
}

// keep has one link at a time that waits, and dials the next as soon as a visitor has taken it.
func (l *links) keep(ctx context.Context) {
	pause := firstPause
	for ctx.Err() == nil {
		start := time.Now()
		v, err := l.next(ctx)
		if err == nil {
			l.serve(v)
			pause = firstPause
			continue
		}
		if ctx.Err() != nil {
			return
		}
		l.note(err)
		if time.Since(start) > silence { // it stood for a while: this is a new trouble
			pause = firstPause
		}
		select {
		case <-time.After(pause/2 + rand.N(pause/2)): // not all six, and not both PCs, in the same moment
		case <-ctx.Done():
		}
		pause = min(2*pause, longPause)
	}
}

// next dials the front and waits until it opens the link for a visitor.
func (l *links) next(ctx context.Context) (*visitor, error) {
	conn, r, err := l.greet(ctx)
	if err != nil {
		return nil, err
	}
	l.count(1)
	defer l.count(-1)
	stop := context.AfterFunc(ctx, func() { conn.NetConn().Close() })
	addr, err := waitOpen(conn, r)
	if !stop() && err == nil {
		err = ctx.Err()
	}
	if err != nil {
		conn.NetConn().Close()
		return nil, fmt.Errorf("an idle link ended: %w", err)
	}
	return &visitor{Conn: conn, r: r, addr: addr}, nil
}

// greet connects to the front and shows it the key.
func (l *links) greet(ctx context.Context) (*tls.Conn, *bufio.Reader, error) {
	ctx, cancel := context.WithTimeout(ctx, greetTime)
	defer cancel()
	raw, err := l.dial(ctx)
	if err != nil {
		return nil, nil, err
	}
	stop := context.AfterFunc(ctx, func() { raw.Close() })
	defer stop()
	conn := tls.Client(raw, l.tls)
	r := bufio.NewReader(conn)
	var answer struct {
		OK  bool
		Why refusal
	}
	var line []byte
	if _, err = conn.Write(l.hello); err == nil { // this shakes hands first
		line, err = r.ReadSlice('\n')
	}
	if err == nil && json.Unmarshal(line, &answer) != nil {
		answer.OK = false
	}
	switch {
	case ctx.Err() != nil:
		err = ctx.Err()
	case errors.Is(err, io.EOF):
		err = errHungUp
	case err == nil && !answer.OK && answer.Why.known():
		err = answer.Why
	case err == nil && !answer.OK:
		err = errors.New("the front gave no ok")
	}
	if err != nil {
		raw.Close()
		return nil, nil, err
	}
	return conn, r, nil
}

// waitOpen answers the pings of the front until it opens the link, and answers the address of the visitor. It writes each pong before it reads on: that is
// how the front can tell the last pong from the first byte for the visitor.
func waitOpen(conn *tls.Conn, r *bufio.Reader) (addr netip.AddrPort, err error) {
	for {
		conn.SetDeadline(time.Now().Add(silence))
		line, err := r.ReadSlice('\n')
		if err != nil {
			return addr, err
		}
		var m struct{ T, Addr string }
		if err := json.Unmarshal(line, &m); err != nil {
			return addr, err
		}
		switch m.T {
		case "ping":
			if _, err := io.WriteString(conn, `{"t":"pong"}`+"\n"); err != nil {
				return addr, err
			}
		case "open":
			conn.SetDeadline(time.Time{})
			return netip.ParseAddrPort(m.Addr)
		default:
			return addr, fmt.Errorf("the front said %q", m.T)
		}
	}
}

// count tells the agent how many links wait. 0 means that nobody can reach this PC from outside.
func (l *links) count(n int) {
	l.mu.Lock()
	defer l.mu.Unlock()
	l.idle += n
	if n > 0 {
		l.why = ""
		clear(l.noted)
	}
	l.say()
}

// standing says whether a link waits, so that somebody from outside could come now.
func (l *links) standing() bool {
	l.mu.Lock()
	defer l.mu.Unlock()
	return l.idle > 0
}

var ourPort = regexp.MustCompile(`:\d+->`) // another one at each try

// note writes each kind of trouble down once, until a link stands again. The six fail in several ways at the same time, every few seconds, all night.
func (l *links) note(err error) {
	l.mu.Lock()
	defer l.mu.Unlock()
	l.heard(err)
	if what := ourPort.ReplaceAllString(err.Error(), "->"); !l.noted[what] {
		l.noted[what] = true
		log.Printf("link to the front: %s", what)
	}
}
