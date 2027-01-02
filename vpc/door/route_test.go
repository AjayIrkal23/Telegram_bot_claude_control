package main

import (
	"bufio"
	"context"
	"crypto/sha256"
	"crypto/tls"
	"crypto/x509"
	"encoding/base64"
	"encoding/pem"
	"fmt"
	"io"
	"net"
	"net/http"
	"regexp"
	"testing"
	"time"
)

// route is the whole way: a visitor, the real front, the real door, a stand-in for the agent.
type route struct {
	t     testing.TB
	addr  string // of the front
	env   []string
	cert  tls.Certificate
	front *program
	roots *x509.CertPool
}

func newRoute(t testing.TB) *route {
	w := &route{t: t, addr: "127.0.0.1:0", cert: selfSigned(t, "vpc-link"), roots: x509.NewCertPool()}
	key, _ := x509.MarshalPKCS8PrivateKey(w.cert.PrivateKey)
	b64 := func(typ string, der []byte) string {
		return base64.StdEncoding.EncodeToString(pem.EncodeToMemory(&pem.Block{Type: typ, Bytes: der}))
	}
	hash := func(name string) string { return fmt.Sprintf("%s=%x", name, sha256.Sum256([]byte(keyOf(name)))) }
	w.env = []string{"PC_KEYS=" + hash(mercy) + "," + hash(girni), "LINK_CERT=" + b64("CERTIFICATE", w.cert.Certificate[0]),
		"LINK_KEY=" + b64("PRIVATE KEY", key), "HEALTH_LISTEN=127.0.0.1:0"}
	w.startFront()
	return w
}

var listening = regexp.MustCompile(`listening on (\S+), health on (\S+)`)

func (w *route) startFront() {
	w.front = start(w.t, append(w.env, "LISTEN="+w.addr), "vpcfront")
	for end := time.Now().Add(5 * time.Second); time.Now().Before(end); time.Sleep(20 * time.Millisecond) {
		if m := listening.FindStringSubmatch(w.front.log.String()); m != nil {
			w.addr = m[1]
			return
		}
	}
	w.t.Fatalf("the front does not start: %s", w.front.log)
}

// newPC is a PC whose door waits at the front.
func (w *route) newPC(name string) (*pc, *agentStandIn, *program) {
	p := newPC(w.t, name, w.addr, w.cert)
	ln, err := net.Listen("unix", p.dir+"/state/agent.sock")
	if err != nil {
		w.t.Fatal(err)
	}
	a := newAgentStandIn(w.t, ln)
	a.handle = echo
	w.roots.AddCert(p.cert.Leaf)
	d := p.door(w.t)
	d.wantLinks(w.t, 6)
	return p, a, d
}

// visit comes to the front as Traefik passes a browser on, with a line that names his address.
func (w *route) visit(name string, protos ...string) *tls.Conn {
	return w.visitFrom("203.0.113.9", name, protos...)
}

func (w *route) visitFrom(address, name string, protos ...string) *tls.Conn {
	conn, err := net.Dial("tcp", w.addr)
	if err != nil {
		w.t.Fatal(err)
	}
	conn.SetDeadline(time.Now().Add(20 * time.Second))
	io.WriteString(conn, "PROXY TCP4 "+address+" 172.18.0.7 51234 8443\r\n")
	return tls.Client(conn, &tls.Config{ServerName: name, RootCAs: w.roots, NextProtos: protos})
}

func (w *route) client(name string) *http.Client {
	t := &http.Transport{ForceAttemptHTTP2: true, DialTLSContext: func(context.Context, string, string) (net.Conn, error) {
		v := w.visit(name, "h2")
		return v, v.Handshake()
	}}
	w.t.Cleanup(t.CloseIdleConnections)
	return &http.Client{Transport: t}
}

func (w *route) socket(name string) *tls.Conn { return w.socketFrom("203.0.113.9", name) }

func (w *route) socketFrom(address, name string) *tls.Conn {
	v := w.visitFrom(address, name, "http/1.1")
	io.WriteString(v, upgrade("/ws/rpc", ours))
	if res, err := http.ReadResponse(bufio.NewReader(v), nil); err != nil || res.StatusCode != 101 {
		w.t.Fatal(res, err)
	}
	return v
}
