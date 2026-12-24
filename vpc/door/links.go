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
	dial   func(ctx context.Context) (net.Conn, error)
	tls    *tls.Config
	hello  []byte         // the first line, with the key
	serve  func(*visitor) // gets every link that the front has opened
	out    io.Writer      // for the agent: {"links": n}
	linked chan struct{}  // closed when the first link stands

	mu    sync.Mutex
	idle  int
	once  sync.Once
	noted string // the last trouble in the log, so that it stands there once
}

func newLinks(c *config, serve func(*visitor), out io.Writer) *links {
	hello, _ := json.Marshal(struct {
		V    int    `json:"v"`
		Host string `json:"host"`
		Key  string `json:"key"`
	}{1, c.Host, c.Front.Key}) // a number and two strings cannot fail
	return &links{
		dial:   func(ctx context.Context) (net.Conn, error) { return dialer.DialContext(ctx, "tcp", c.Front.Addr) },
		hello:  append(hello, '\n'),
		serve:  serve,
		out:    out,
		linked: make(chan struct{}),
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
	var answer struct{ OK bool }
	var line []byte
	if _, err = conn.Write(l.hello); err == nil { // this shakes hands first
		line, err = r.ReadSlice('\n')
	}
	switch {
	case ctx.Err() != nil:
		err = ctx.Err()
	case errors.Is(err, io.EOF):
		err = errors.New("the front hung up: does it know this key?")
	case err == nil && (json.Unmarshal(line, &answer) != nil || !answer.OK):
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
	fmt.Fprintf(l.out, "{\"links\": %d}\n", l.idle)
	if n > 0 {
		l.noted = ""
		l.once.Do(func() { close(l.linked) })
	}
}

func (l *links) note(err error) {
	l.mu.Lock()
	defer l.mu.Unlock()
	if l.noted != err.Error() {
		l.noted = err.Error()
		log.Printf("link to the front: %v", err)
	}
}
