package main

import (
	"container/list"
	"crypto/tls"
	"io"
	"net"
	"sync"
	"time"
)

const (
	linger = 5 * time.Second // for the second direction, once the first has ended
	stall  = 5 * time.Minute // for one write: longer, and the other side has stopped reading for good
	piece  = 8 << 10         // of what is carried at a time; there are two for each visitor

	maxWrites = 300 // under way at the same time
)

// writes holds the connections that are being written to, the oldest write first. Usually there is hardly one, because a write takes microseconds.
var writes struct {
	sync.Mutex
	list.List
}

// duplex is a connection that can end one direction and keep the other: TCP, and TLS over it.
type duplex interface {
	net.Conn
	CloseWrite() error
}

// copyHalf carries one direction, each piece as soon as it comes, until it ends, with a goodbye or an error. It never cuts the other direction short:
// that one has a few seconds more to bring its last words.
func copyHalf(dst, src duplex, from io.Reader) {
	// The two wrappers hide shortcuts of bufio.Reader and TCPConn that would go around the limit in patient.
	io.CopyBuffer(patient{dst}, struct{ io.Reader }{from}, make([]byte, piece))
	dst.CloseWrite()
	time.AfterFunc(linger, func() { hangUp(dst, src) })
}

// patient gives every single write its limit. Without it a visitor who does not read holds both connections, even after his PC has died.
type patient struct{ net.Conn }

func (p patient) Write(b []byte) (int, error) {
	p.Conn.SetWriteDeadline(time.Now().Add(stall))
	writes.Lock()
	mine := writes.PushBack(p.Conn)
	// When hundreds do not read, the buffers in front of them would fill the 256 MB of the container, and its end is the end for everybody. So the one who
	// has read nothing for longest has to go, and what waits for him with him.
	if writes.Len() > maxWrites {
		oldest := raw(writes.Remove(writes.Front()).(net.Conn))
		if c, ok := oldest.(*net.TCPConn); ok {
			c.SetLinger(0)
		}
		oldest.Close()
	}
	writes.Unlock()
	defer func() {
		writes.Lock()
		writes.Remove(mine)
		writes.Unlock()
	}()
	return p.Conn.Write(b)
}

// hangUp closes connections at once. Close of a TLS connection says goodbye first, and waits up to 5 seconds when the other side does not read.
func hangUp(conns ...net.Conn) {
	for _, c := range conns {
		raw(c).Close()
	}
}

// raw is the connection below the TLS, if there is any.
func raw(c net.Conn) net.Conn {
	if t, ok := c.(*tls.Conn); ok {
		return t.NetConn()
	}
	return c
}
