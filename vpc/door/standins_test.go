package main

import (
	"bufio"
	"context"
	"crypto/tls"
	"crypto/x509"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"sync/atomic"
	"testing"
	"time"
)

// frontStandIn takes the links of one door and opens them when a test wants to visit. It speaks contracts 3 by itself, so that a mistake which front and
// door have in common shows.
type frontStandIn struct {
	t    testing.TB
	addr string
	cert tls.Certificate
	idle chan *openLink
	seen chan string // the first line of each link
	down atomic.Bool // hangs up on everybody
}

type openLink struct {
	*tls.Conn
	r *bufio.Reader
}

func (l *openLink) Read(p []byte) (int, error) { return l.r.Read(p) }

func bareFront(t testing.TB) *frontStandIn {
	return &frontStandIn{t: t, cert: selfSigned(t, "vpc-link"), idle: make(chan *openLink, 1000), seen: make(chan string, 1000)}
}

func newFrontStandIn(t testing.TB) *frontStandIn {
	f := bareFront(t)
	ln, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	f.addr = ln.Addr().String()
	t.Cleanup(func() { ln.Close() })
	go func() {
		for {
			conn, err := ln.Accept()
			if err != nil {
				return
			}
			if f.down.Load() {
				conn.Close()
				continue
			}
			go f.greet(conn)
		}
	}()
	return f
}

func (f *frontStandIn) greet(conn net.Conn) {
	c := tls.Server(conn, &tls.Config{Certificates: []tls.Certificate{f.cert}, NextProtos: []string{"vpc-link/1"}})
	l := &openLink{c, bufio.NewReader(c)}
	line, err := l.r.ReadString('\n')
	if err != nil {
		conn.Close()
		return
	}
	s := c.ConnectionState()
	f.seen <- s.ServerName + " " + s.NegotiatedProtocol + " " + line
	var m struct {
		V         int
		Host, Key string
	}
	if json.Unmarshal([]byte(line), &m) != nil || m.V != 1 || m.Key != keyOf(m.Host) {
		conn.Close()
		return
	}
	io.WriteString(c, `{"ok":true}`+"\n")
	f.idle <- l
}

// ping asks every idle link whether the door is still there, and forgets those that do not answer.
func (f *frontStandIn) ping() {
	for range len(f.idle) {
		l := <-f.idle
		io.WriteString(l, `{"t":"ping"}`+"\n")
		if line, err := l.r.ReadString('\n'); err == nil && line == `{"t":"pong"}`+"\n" {
			f.idle <- l
		}
	}
}

// open gives an idle link to a visitor from the given address. What the caller writes to it is what the visitor sends.
func (f *frontStandIn) open(from string) *openLink {
	f.t.Helper()
	select {
	case l := <-f.idle:
		f.t.Cleanup(func() { l.NetConn().Close() })
		fmt.Fprintf(l, `{"t":"open","addr":%q}`+"\n", from)
		return l
	case <-time.After(10 * time.Second):
		f.t.Fatal("the door has no idle link")
		return nil
	}
}

// rig is a door between the two stand-ins.
type rig struct {
	*pc
	t     testing.TB
	front *frontStandIn
	agent *agentStandIn
	door  *program
}

func newRig(t testing.TB) *rig { return rigWith(t, func(*pc) {}) }

// rigWith is a rig whose settings are changed before the door starts.
func rigWith(t testing.TB, change func(p *pc)) *rig {
	f := newFrontStandIn(t)
	r := &rig{pc: newPC(t, mercy, f.addr, f.cert), t: t, front: f}
	change(r.pc)
	ln, err := net.Listen("unix", r.dir+"/state/agent.sock")
	if err != nil {
		t.Fatal(err)
	}
	r.agent = newAgentStandIn(t, ln)
	r.door = r.pc.door(t)
	r.door.wantLinks(t, 6)
	return r
}

func (r *rig) tls(protos ...string) *tls.Config {
	roots := x509.NewCertPool()
	roots.AddCert(r.cert.Leaf)
	return &tls.Config{ServerName: r.name, RootCAs: roots, NextProtos: protos}
}

// visit connects like a browser, with a connection of its own.
func (r *rig) visit(from string, protos ...string) *tls.Conn {
	return r.over(r.front.open(from), protos...)
}

func (r *rig) over(l *openLink, protos ...string) *tls.Conn { return tls.Client(l, r.tls(protos...)) }

// client is a browser at 203.0.113.9 that speaks the given protocol.
func (r *rig) client(proto string) *http.Client {
	t := &http.Transport{TLSClientConfig: r.tls(proto), ForceAttemptHTTP2: proto == "h2", DisableCompression: true,
		DialContext: func(context.Context, string, string) (net.Conn, error) { return r.front.open("203.0.113.9:51234"), nil }}
	r.t.Cleanup(t.CloseIdleConnections)
	return &http.Client{Transport: t, Timeout: 20 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
}

// do sends one request over HTTP/1.1 exactly as it is written, and reads the answer.
func (r *rig) do(raw string) (*http.Response, string) {
	r.t.Helper()
	v := r.visit("203.0.113.9:51234", "http/1.1")
	defer v.Close()
	v.SetDeadline(time.Now().Add(20 * time.Second))
	io.WriteString(v, raw)
	res, err := http.ReadResponse(bufio.NewReader(v), nil)
	if err != nil {
		r.t.Fatalf("%.80q: %v", raw, err)
	}
	wantAlways(r.t, fmt.Sprintf("%.60q", raw), res)
	if res.StatusCode == http.StatusSwitchingProtocols { // a socket has no body that ends
		return res, ""
	}
	body, _ := io.ReadAll(res.Body)
	return res, string(body)
}

// agentStandIn listens on the agent's socket and keeps every request that gets there.
type agentStandIn struct {
	asked  chan *http.Request
	handle http.HandlerFunc // what it does; by default it says so
}

func newAgentStandIn(t testing.TB, ln net.Listener) *agentStandIn {
	a := &agentStandIn{asked: make(chan *http.Request, 100)}
	a.handle = func(w http.ResponseWriter, r *http.Request) { io.WriteString(w, "from the agent") }
	s := &http.Server{Handler: http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		a.asked <- r
		a.handle(w, r)
	})}
	go s.Serve(ln)
	t.Cleanup(func() { s.Close() })
	return a
}

// echo turns the request into a WebSocket and sends back what comes.
func echo(w http.ResponseWriter, r *http.Request) {
	c, buf, err := http.NewResponseController(w).Hijack()
	if err != nil {
		return
	}
	defer c.Close()
	io.WriteString(c, "HTTP/1.1 101 Switching Protocols\r\nConnection: Upgrade\r\nUpgrade: websocket\r\nServer: Python aiohttp\r\n\r\n")
	io.Copy(c, buf)
}

func upgrade(path, origin string, more ...string) string {
	head := "GET " + path + " HTTP/1.1\r\nHost: " + mercy + "\r\nConnection: keep-alive, Upgrade\r\nUpgrade: websocket\r\n" +
		"Sec-WebSocket-Version: 13\r\nSec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\nSec-WebSocket-Extensions: permessage-deflate\r\n"
	if origin != "" {
		head += "Origin: " + origin + "\r\n"
	}
	for _, line := range more {
		head += line + "\r\n"
	}
	return head + "\r\n"
}

func says(c net.Conn, word string) error {
	if _, err := io.WriteString(c, word); err != nil {
		return err
	}
	back := make([]byte, len(word))
	if _, err := io.ReadFull(c, back); err != nil {
		return err
	}
	if string(back) != word {
		return fmt.Errorf("%q came back as %q", word, back)
	}
	return nil
}
