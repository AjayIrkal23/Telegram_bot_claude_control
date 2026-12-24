package main

import (
	"bufio"
	"crypto/tls"
	"fmt"
	"io"
	"net"
	"net/http"
	"testing"
	"time"
)

// The whole way under a crowd from 40 addresses: the real front, the real door, and between them the distance to the server. That decides here, because a
// link costs three round trips.

// far answers an address that leads to addr, one round trip away. Setting up a connection costs one, too.
func far(t testing.TB, addr string, trip time.Duration) string {
	ln, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { ln.Close() })
	type piece struct {
		at   time.Time
		data []byte
	}
	carry := func(dst, src net.Conn, from time.Time) {
		way := make(chan piece, 10_000)
		go func() {
			for p := range way {
				time.Sleep(time.Until(p.at))
				dst.Write(p.data)
			}
			dst.(*net.TCPConn).CloseWrite()
		}()
		defer close(way)
		for {
			data := make([]byte, 16<<10)
			n, err := src.Read(data)
			if err != nil {
				return
			}
			at := time.Now()
			if at.Before(from) {
				at = from
			}
			way <- piece{at.Add(trip / 2), data[:n]}
		}
	}
	go func() {
		for {
			near, err := ln.Accept()
			if err != nil {
				return
			}
			there, err := net.Dial("tcp", addr)
			if err != nil {
				near.Close()
				continue
			}
			go carry(there, near, time.Now().Add(trip))
			go func() {
				carry(near, there, time.Time{})
				near.Close()
				there.Close()
			}()
		}
	}()
	return ln.Addr().String()
}

// comes is somebody at the given address who opens a connection and gets his first answer from the PC.
func (w *route) comes(from string) (*tls.Conn, error) {
	conn, err := net.Dial("tcp", w.addr)
	if err != nil {
		return nil, err
	}
	conn.SetDeadline(time.Now().Add(15 * time.Second))
	fmt.Fprintf(conn, "PROXY TCP4 %s 172.18.0.7 51234 8443\r\n", from)
	v := tls.Client(conn, &tls.Config{ServerName: mercy, RootCAs: w.roots, NextProtos: []string{"http/1.1"}})
	io.WriteString(v, "GET /healthz HTTP/1.1\r\nHost: x\r\n\r\n")
	if _, err := http.ReadResponse(bufio.NewReader(v), nil); err != nil {
		conn.Close()
		return nil, err
	}
	return v, nil
}

// stays is a stranger who keeps his place for as long as he can and comes back at once.
func (w *route) stays(from string) {
	for w.t.Context().Err() == nil {
		if v, err := w.comes(from); err == nil {
			v.SetDeadline(time.Time{})
			v.Read(make([]byte, 1))
			v.Close()
		}
		time.Sleep(time.Second)
	}
}

// comesAndGoes is an address with a new connection every second, which is what the front allows, each given up as soon as it is served.
func (w *route) comesAndGoes(from string) {
	for w.t.Context().Err() == nil {
		go func() {
			if v, err := w.comes(from); err == nil {
				v.Close()
			}
		}()
		time.Sleep(1010 * time.Millisecond)
	}
}

func TestHeGetsInThroughACrowd(t *testing.T) {
	for name, crowd := range map[string]struct {
		trip, before time.Duration
		each         int
		stranger     func(w *route, from string)
	}{
		"that takes every place": {30 * time.Millisecond, 9 * time.Second, 20, (*route).stays},
		"that comes and goes":    {100 * time.Millisecond, 6 * time.Second, 1, (*route).comesAndGoes},
	} {
		t.Run(name, func(t *testing.T) {
			w := newRoute(t)
			front := w.addr
			w.addr = far(t, front, crowd.trip)
			_, _, d := w.newPC(mercy)
			w.addr = front
			go func() {
				for range d.lines {
				}
			}()
			io.WriteString(d.stdin, `{"known": ["198.51.100.7"]}`+"\n")
			for i := range 40 * crowd.each {
				go crowd.stranger(w, fmt.Sprintf("203.0.113.%d", i%40))
			}
			time.Sleep(crowd.before)
			for i := range 6 {
				for _, from := range []string{"198.51.100.7", fmt.Sprintf("192.0.2.%d", i)} { // from home, and from an address that he has never had
					start := time.Now()
					v, err := w.comes(from)
					if took := time.Since(start); err != nil || took > time.Second {
						t.Errorf("he came from %s: %v after %v", from, err, took)
					} else {
						t.Logf("he came from %s and was in after %v", from, took.Round(time.Millisecond))
						defer v.Close()
					}
				}
			}
		})
	}
}
