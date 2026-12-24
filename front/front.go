package main

import (
	"bufio"
	"bytes"
	"crypto/sha256"
	"crypto/subtle"
	"crypto/tls"
	"encoding/json"
	"errors"
	"io"
	"log"
	"net"
	"net/netip"
	"runtime/debug"
	"slices"
	"sync/atomic"
	"time"
)

// What strangers get (contracts 3 and 7). The numbers for a PC and for one address at it stand in pool.go.
const (
	linkProto   = "vpc-link/1"
	helloTime   = 10 * time.Second // for the PROXY line and the whole ClientHello
	greetTime   = 5 * time.Second  // for the TLS handshake and the first line of a PC
	linkWait    = 10 * time.Second // of a visitor for an idle link
	maxUnproven = 1000             // connections that have not shown yet what they are, all addresses together
	socketSpace = 32 << 10         // buffer of a socket in each direction; with 16 KB the kernel drops whole packets, and uploads stand still
)

type front struct {
	keys     map[string][sha256.Size]byte // name of a PC -> SHA-256 of its key
	pools    map[string]*pool             // name of a PC -> its links
	tls      *tls.Config                  // for links; a visitor's TLS ends on the PC
	places   chan struct{}                // one for each unproven connection
	unproven *limiter
	served   atomic.Int64
	refused  atomic.Int64
}

func newFront(keys map[string][sha256.Size]byte, cert tls.Certificate) *front {
	f := &front{
		keys:     keys,
		pools:    map[string]*pool{},
		tls:      &tls.Config{Certificates: []tls.Certificate{cert}, NextProtos: []string{linkProto}, MinVersion: tls.VersionTLS13, SessionTicketsDisabled: true},
		places:   make(chan struct{}, maxUnproven),
		unproven: newLimiter(16, 60), // counts failures only, so that visitors from the network of a PC never keep its links out
	}
	for name := range keys {
		f.pools[name] = newPool()
	}
	return f
}

// serve accepts connections until the listener is closed.
func (f *front) serve(ln net.Listener) error {
	for {
		conn, err := ln.Accept()
		if errors.Is(err, net.ErrClosed) {
			return err
		}
		if err != nil { // no file descriptor left, for example: connections that end give some back
			time.Sleep(100 * time.Millisecond)
			continue
		}
		select {
		case f.places <- struct{}{}:
			go f.handle(conn.(duplex))
		default:
			f.refused.Add(1)
			conn.Close()
		}
	}
}

// handle stays with one connection until its end.
func (f *front) handle(conn duplex) {
	defer conn.Close()
	defer func() {
		if p := recover(); p != nil { // one broken connection must not end all others
			log.Printf("panic: %v\n%s", p, debug.Stack())
		}
	}()
	if serve := f.identify(conn); serve == nil || !serve() {
		f.refused.Add(1)
	}
}

// identify finds out who is there, within the time and the bytes that a stranger gets, and answers how he is served. nil means: hang up.
func (f *front) identify(conn duplex) (serve func() bool) {
	defer func() { <-f.places }()
	peer := netip.AddrPort{}
	if c, ok := conn.(*net.TCPConn); ok {
		c.SetReadBuffer(socketSpace)
		c.SetWriteBuffer(socketSpace)
		p := c.RemoteAddr().(*net.TCPAddr).AddrPort()
		peer = netip.AddrPortFrom(p.Addr().Unmap(), p.Port())
	}
	conn.SetDeadline(time.Now().Add(helloTime))
	r := bufio.NewReader(conn)
	addr, err := readProxy(r, peer)
	if err != nil {
		return nil
	}
	from := f.unproven.enter(addr.Addr(), 0)
	if from == nil {
		return nil
	}
	defer func() {
		failed := 0
		if serve == nil {
			failed = 1
		}
		f.unproven.leave(from, failed)
	}()
	h, err := readHello(conn, r)
	if err != nil {
		return nil
	}
	if slices.Contains(h.protos, linkProto) {
		return f.greet(conn, r, h)
	}
	p := f.pools[h.name]
	if p == nil {
		return nil
	}
	conn.SetDeadline(time.Time{})
	return func() bool { return f.serveVisitor(conn, r, h, addr, p) }
}

// greet finishes the TLS handshake with a PC and checks the key in its first line.
func (f *front) greet(conn duplex, r *bufio.Reader, h hello) func() bool {
	conn.SetDeadline(time.Now().Add(greetTime))
	secure := tls.Server(replay{conn, io.MultiReader(bytes.NewReader(h.raw), r)}, f.tls)
	lines := bufio.NewReader(secure)
	line, err := lines.ReadSlice('\n')
	var pc struct {
		V    int
		Host string
		Key  string
	}
	if err != nil || json.Unmarshal(line, &pc) != nil || pc.V != 1 {
		return nil
	}
	want, known := f.keys[pc.Host]
	got := sha256.Sum256([]byte(pc.Key))
	if subtle.ConstantTimeCompare(got[:], want[:]) != 1 || !known {
		return nil
	}
	if _, err := io.WriteString(secure, `{"ok":true}`+"\n"); err != nil {
		return nil
	}
	conn.SetDeadline(time.Time{})
	l := &link{conn: secure, r: lines, ended: make(chan struct{})}
	return func() bool {
		l.run(f.pools[pc.Host])
		return true
	}
}

// serveVisitor passes the bytes of a visitor on to a link of his PC, while the goroutine of that link passes those of the PC back.
func (f *front) serveVisitor(conn duplex, r *bufio.Reader, h hello, addr netip.AddrPort, p *pool) bool {
	from := p.from.enter(addr.Addr(), 1)
	if from == nil {
		return false
	}
	defer p.from.leave(from, 0)
	if !p.enter(from) {
		return false
	}
	defer p.leave()

	v := &visitor{conn, make(chan struct{})}
	first := append(openLine(addr), h.raw...)
	until := time.Now().Add(linkWait)
	l := p.take(from, until)
	for l != nil && !l.open(v, first) {
		l = p.take(from, until)
	}
	if l == nil {
		return false
	}
	f.served.Add(1)
	copyHalf(l.conn, conn, r)
	close(v.ended)
	// When the PC has hung up first, he may still be sending. Closing a connection with unread bytes in it destroys what is on its way back to him, so
	// they are read and thrown away until he hangs up too or the time of copyHalf is over.
	io.Copy(io.Discard, r)
	<-l.ended // the goroutine of the link still writes to this connection
	return true
}
