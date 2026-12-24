package main

import (
	"crypto/tls"
	"io"
	"net"
	"time"
)

const (
	linger = 5 * time.Second // for the second direction, once the first has ended
	stall  = 5 * time.Minute // for one write: longer, and the other side has stopped reading for good
)

// duplex is a connection that can end one direction and keep the other: TCP, and TLS over it.
type duplex interface {
	net.Conn
	CloseWrite() error
}

// copyHalf carries one direction, each piece as soon as it comes, until it ends, with a goodbye or an error. It never cuts the other direction short:
// that one has a few seconds more to bring its last words.
func copyHalf(dst, src duplex, from io.Reader) {
	// The two wrappers hide shortcuts of bufio.Reader and TCPConn that would go around the limit in patient.
	io.Copy(patient{dst}, struct{ io.Reader }{from})
	dst.CloseWrite()
	time.AfterFunc(linger, func() { hangUp(dst, src) })
}

// patient gives every single write its limit. Without it a visitor who does not read holds both connections, even after his PC has died.
type patient struct{ net.Conn }

func (p patient) Write(b []byte) (int, error) {
	p.Conn.SetWriteDeadline(time.Now().Add(stall))
	return p.Conn.Write(b)
}

// hangUp closes connections at once. Close of a TLS connection says goodbye first, and waits up to 5 seconds when the other side does not read.
func hangUp(conns ...net.Conn) {
	for _, c := range conns {
		if t, ok := c.(*tls.Conn); ok {
			c = t.NetConn()
		}
		c.Close()
	}
}
