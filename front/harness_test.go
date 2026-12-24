package main

import (
	"bufio"
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/sha256"
	"crypto/tls"
	"crypto/x509"
	"encoding/json"
	"fmt"
	"io"
	"math/big"
	"net"
	"testing"
	"time"
)

const (
	mercy = "pc.docketrun.in"
	girni = "pc-girni.docketrun.in"
)

// bench is a front for two made-up PCs, and the way to connect to it: over a real port of this machine, or in memory inside a synctest bubble.
type bench struct {
	*front
	t     testing.TB
	dial  func() net.Conn
	addr  string
	certs map[string]tls.Certificate // of the PCs, for their visitors
	roots *x509.CertPool
}

func newBench(t testing.TB) *bench {
	b := &bench{t: t, certs: map[string]tls.Certificate{}, roots: x509.NewCertPool()}
	keys := map[string][sha256.Size]byte{}
	for _, name := range []string{mercy, girni} {
		keys[name] = sha256.Sum256([]byte(keyOf(name)))
		b.certs[name] = selfSigned(t, name)
		b.roots.AddCert(b.certs[name].Leaf)
	}
	b.front = newFront(keys, selfSigned(t, "vpc-link"))
	return b
}

// portBench listens on a free port until the test ends.
func portBench(t testing.TB) *bench { return newBench(t).listen() }

func (b *bench) listen() *bench {
	t := b.t
	ln, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { ln.Close() })
	go b.serve(ln)
	b.addr = ln.Addr().String()
	b.dial = func() net.Conn {
		conn, err := net.Dial("tcp", b.addr)
		if err != nil {
			t.Fatal(err)
		}
		return conn
	}
	return b
}

// memoryBench is for fake time, which real sockets do not know.
func memoryBench(t testing.TB) *bench {
	b := newBench(t)
	b.dial = func() net.Conn {
		ours, theirs := memPipe()
		b.places <- struct{}{}
		go b.handle(theirs)
		return ours
	}
	return b
}

func keyOf(name string) string { return fmt.Sprintf("%x", sha256.Sum256([]byte("key of "+name))) }

func selfSigned(t testing.TB, name string) tls.Certificate {
	key, err := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	now := time.Now()
	template := &x509.Certificate{SerialNumber: big.NewInt(1), DNSNames: []string{name}, IsCA: true, BasicConstraintsValid: true,
		NotBefore: now.Add(-time.Hour), NotAfter: now.Add(1000 * time.Hour)}
	der, err := x509.CreateCertificate(rand.Reader, template, template, &key.PublicKey, key)
	if err != nil {
		t.Fatal(err)
	}
	leaf, _ := x509.ParseCertificate(der)
	return tls.Certificate{Certificate: [][]byte{der}, PrivateKey: key, Leaf: leaf}
}

// pcLink is the PC's end of a link.
type pcLink struct {
	*tls.Conn
	r *bufio.Reader
}

func (l *pcLink) Read(p []byte) (int, error) { return l.r.Read(p) }

// greetFront opens a link the way a PC does, with whatever first line the test wants. The answer of the front is returned as it came.
func (b *bench) greetFront(firstLine string) (*pcLink, string, error) {
	c := tls.Client(b.dial(), &tls.Config{ServerName: mercy, NextProtos: []string{linkProto}, InsecureSkipVerify: true})
	l := &pcLink{c, bufio.NewReader(c)}
	if _, err := io.WriteString(c, firstLine); err != nil {
		return l, "", err
	}
	line, err := l.r.ReadString('\n')
	return l, line, err
}

// link is an idle link of a PC that shows its right key.
func (b *bench) link(name string) *pcLink {
	l, line, err := b.greetFront(fmt.Sprintf(`{"v":1,"host":%q,"key":%q}`+"\n", name, keyOf(name)))
	if err != nil || line != `{"ok":true}`+"\n" {
		b.t.Errorf("the front answered %q, %v", line, err)
	}
	return l
}

// waitOpen answers pings until the front opens the link, and answers the address of the visitor.
func (l *pcLink) waitOpen() (string, error) {
	for {
		line, err := l.r.ReadBytes('\n')
		if err != nil {
			return "", err
		}
		var m struct{ T, Addr string }
		json.Unmarshal(line, &m)
		switch m.T {
		case "open":
			return m.Addr, nil
		case "ping":
			io.WriteString(l, `{"t":"pong"}`+"\n")
		default:
			return "", fmt.Errorf("the front said %q", line)
		}
	}
}

// keep holds n idle links and serves every visitor in TLS with the certificate of the PC, until stop is called or the front has gone.
func (b *bench) keep(name string, n int, serve func(visitor net.Conn, addr string)) (stop func()) {
	stopped := make(chan struct{})
	for range n {
		go func() {
			for {
				l := b.link(name)
				go func() { <-stopped; l.NetConn().Close() }()
				addr, err := l.waitOpen()
				if err != nil {
					l.Close()
					return
				}
				go func() {
					defer l.Close()
					v := tls.Server(l, &tls.Config{Certificates: []tls.Certificate{b.certs[name]}, NextProtos: []string{"h2", "http/1.1"}})
					defer v.Close()
					serve(v, addr)
				}()
			}
		}()
	}
	return func() { close(stopped) }
}

func echo(v net.Conn, _ string) { io.Copy(v, v) }

// visit connects like a browser. from is the PROXY line of Traefik, or nothing.
func (b *bench) visit(name, from string) *tls.Conn {
	conn := b.dial()
	if from != "" {
		io.WriteString(conn, "PROXY TCP4 "+from+" 172.18.0.7 51234 8443\r\n")
	}
	return tls.Client(conn, &tls.Config{ServerName: name, RootCAs: b.roots, NextProtos: []string{"h2", "http/1.1"}})
}

// says sends a word and wants it back.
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
