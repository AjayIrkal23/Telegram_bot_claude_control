package main

import (
	"io"
	"net"
	"os"
	"sync"
	"syscall"
	"testing"
	"testing/synctest"
	"time"
)

// memConn is one end of a connection in memory that behaves like TCP: what is written goes into a buffer, each direction can be closed by itself, and
// deadlines work. net.Pipe has no buffer and cannot be half closed, and real sockets do not run in fake time.
type memConn struct{ in, out *way }

// way is one direction.
type way struct {
	mu                        sync.Mutex
	cond                      *sync.Cond
	buf                       []byte
	finished                  bool // nothing more will be written
	writerGone, readerGone    bool
	readDeadline, writeBefore time.Time
}

const waySize = 64 << 10

func memPipe() (a, b *memConn) {
	x, y := &way{}, &way{}
	x.cond, y.cond = sync.NewCond(&x.mu), sync.NewCond(&y.mu)
	return &memConn{x, y}, &memConn{y, x}
}

// wait blocks until something changes or the deadline is over. The caller holds mu.
func (w *way) wait(until time.Time) error {
	if until.IsZero() {
		w.cond.Wait()
		return nil
	}
	left := time.Until(until)
	if left <= 0 {
		return os.ErrDeadlineExceeded
	}
	timer := time.AfterFunc(left, w.cond.Broadcast)
	defer timer.Stop()
	w.cond.Wait()
	return nil
}

func (w *way) change(f func()) error {
	w.mu.Lock()
	defer w.mu.Unlock()
	f()
	w.cond.Broadcast()
	return nil
}

func (c *memConn) Read(p []byte) (int, error) {
	w := c.in
	w.mu.Lock()
	defer w.mu.Unlock()
	for {
		switch {
		case w.readerGone:
			return 0, net.ErrClosed
		case !w.readDeadline.IsZero() && !time.Now().Before(w.readDeadline):
			return 0, os.ErrDeadlineExceeded
		case len(w.buf) > 0:
			n := copy(p, w.buf)
			w.buf = w.buf[n:]
			w.cond.Broadcast()
			return n, nil
		case w.finished:
			return 0, io.EOF
		}
		if err := w.wait(w.readDeadline); err != nil {
			return 0, err
		}
	}
}

func (c *memConn) Write(p []byte) (sent int, err error) {
	w := c.out
	w.mu.Lock()
	defer w.mu.Unlock()
	for len(p) > 0 {
		switch {
		case w.writerGone:
			return sent, net.ErrClosed
		case w.finished || w.readerGone:
			return sent, syscall.EPIPE
		case !w.writeBefore.IsZero() && !time.Now().Before(w.writeBefore):
			return sent, os.ErrDeadlineExceeded
		case len(w.buf) < waySize:
			n := min(len(p), waySize-len(w.buf))
			w.buf = append(w.buf, p[:n]...)
			p, sent = p[n:], sent+n
			w.cond.Broadcast()
			continue
		}
		if err := w.wait(w.writeBefore); err != nil {
			return sent, err
		}
	}
	return sent, nil
}

func (c *memConn) CloseWrite() error { return c.out.change(func() { c.out.finished = true }) }

func (c *memConn) Close() error {
	c.in.change(func() { c.in.readerGone, c.in.buf = true, nil })
	return c.out.change(func() { c.out.finished, c.out.writerGone = true, true })
}

func (c *memConn) SetReadDeadline(t time.Time) error {
	return c.in.change(func() { c.in.readDeadline = t })
}

func (c *memConn) SetWriteDeadline(t time.Time) error {
	return c.out.change(func() { c.out.writeBefore = t })
}

func (c *memConn) SetDeadline(t time.Time) error {
	c.SetReadDeadline(t)
	return c.SetWriteDeadline(t)
}

func (c *memConn) LocalAddr() net.Addr  { return &net.UnixAddr{Name: "memory"} }
func (c *memConn) RemoteAddr() net.Addr { return &net.UnixAddr{Name: "memory"} }

func TestMemConn(t *testing.T) {
	synctest.Test(t, func(t *testing.T) {
		a, b := memPipe()
		io.WriteString(a, "words")
		a.CloseWrite()
		if got, err := io.ReadAll(b); string(got) != "words" || err != nil {
			t.Fatalf("%q, %v", got, err)
		}
		if _, err := b.Write([]byte("back")); err != nil {
			t.Fatal("the other direction closed too:", err)
		}
		start := time.Now()
		b.SetWriteDeadline(start.Add(time.Minute))
		if n, err := b.Write(make([]byte, 1<<20)); n != waySize-4 || !os.IsTimeout(err) || time.Since(start) != time.Minute {
			t.Fatalf("wrote %d, %v after %v", n, err, time.Since(start))
		}
		a.Close()
		if _, err := b.Write([]byte("x")); err != syscall.EPIPE {
			t.Fatal(err)
		}
	})
}
