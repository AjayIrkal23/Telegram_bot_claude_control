package main

import (
	"bytes"
	"io"
	"log"
	"net"
	"os"
	"strings"
	"syscall"
	"testing"
	"testing/synctest"
	"time"
)

// What goes wrong for one connection, or for a moment, must not end the front: everybody goes through it.

type brokenConn struct{ duplex }

func (brokenConn) Read([]byte) (int, error) { panic("a fault of ours") }

func TestAPanicEndsOnlyItsConnection(t *testing.T) {
	var said bytes.Buffer
	log.SetOutput(&said)
	defer log.SetOutput(os.Stderr)
	b := newBench(t)
	conn, other := memPipe()
	b.places <- struct{}{}
	b.handle(brokenConn{conn}) // would end the test program
	if _, err := io.ReadAll(other); err != nil {
		t.Errorf("the connection is still open: %v", err)
	}
	if held := b.held(); !strings.HasSuffix(held, " 0 places") {
		t.Errorf("the front still holds %s", held)
	}
	if !strings.Contains(said.String(), "a fault of ours") || !strings.Contains(said.String(), "front.go") {
		t.Errorf("the log does not say where: %q", said.String())
	}
}

// tiredListener has no file descriptor left for a while, then a connection, and is closed after that.
type tiredListener struct {
	net.Listener
	failures int
	conn     net.Conn
}

func (l *tiredListener) Accept() (net.Conn, error) {
	if l.failures > 0 {
		l.failures--
		return nil, &net.OpError{Op: "accept", Err: os.NewSyscallError("accept4", syscall.EMFILE)}
	}
	if conn := l.conn; conn != nil {
		l.conn = nil
		return conn, nil
	}
	return nil, net.ErrClosed
}

func TestTheFrontGoesOnWithoutFileDescriptors(t *testing.T) {
	synctest.Test(t, func(t *testing.T) {
		b := newBench(t)
		start := time.Now()
		ours, theirs := memPipe()
		if err := b.serve(&tiredListener{failures: 50, conn: theirs}); err != net.ErrClosed {
			t.Errorf("it ended with %v", err)
		}
		if d := time.Since(start); d != 5*time.Second { // tried again ten times a second, not in a loop without a pause
			t.Errorf("50 failures took %v", d)
		}
		io.WriteString(ours, "no TLS")
		if _, err := io.ReadAll(ours); err != nil || b.refused.Load() != 1 {
			t.Errorf("the connection after them was not served: %v, %d refused", err, b.refused.Load())
		}
	})
}
