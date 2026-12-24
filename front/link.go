package main

import (
	"bufio"
	"crypto/tls"
	"encoding/json"
	"io"
	"net/netip"
	"sync"
	"time"
)

const (
	pingEvery  = 25 * time.Second
	silence    = 60 * time.Second // of an idle link, then it is taken for dead
	answerTime = 10 * time.Second // from the open line to the first byte of the PC
	lineTime   = 10 * time.Second // for writing one line
)

// link is one connection of a PC. It waits for a visitor, carries his bytes and ends with him: one link serves one visitor.
type link struct {
	conn  *tls.Conn
	r     *bufio.Reader
	ended chan struct{} // closed when nothing more goes from here to the visitor

	mu      sync.Mutex  // held while a line is written, so that no ping can follow the open line
	pings   int         // sent, and their pong not read yet
	visitor *visitor    // nil while the link is idle
	dead    bool        // no visitor may have it any more
	timer   *time.Timer // idle: the next ping; open: the PC did not answer
}

type visitor struct {
	conn  duplex
	ended chan struct{} // closed when nothing more goes from here to the PC
}

// run stays with the link until it has ended, with or without a visitor. The caller closes the connection.
func (l *link) run(p *pool) {
	l.conn.SetReadDeadline(time.Now().Add(silence))
	l.mu.Lock()
	l.timer = time.AfterFunc(pingEvery, l.ping)
	l.mu.Unlock()
	if old := p.put(l); old != nil {
		hangUp(old.conn)
	}

	v := l.idle()
	if v == nil {
		p.drop(l)
		l.die()
		close(l.ended)
		return
	}
	l.timer.Stop() // the PC has answered; nobody else touches the timer of an open link
	copyHalf(v.conn, l.conn, l.r)
	close(l.ended)
	<-v.ended // his goroutine still writes to this connection
}

// idle speaks the line protocol. It answers the visitor as soon as everything that comes is for him, and nil when the link has ended before.
func (l *link) idle() *visitor {
	for {
		_, err := l.r.Peek(1)
		l.mu.Lock()
		v, owed := l.visitor, l.pings > 0
		l.mu.Unlock()
		if v != nil && !owed {
			return v // also when the link has just ended: copying finds that out
		}
		if err != nil || !owed || !l.pong() {
			return nil
		}
	}
}

func (l *link) ping() {
	l.mu.Lock()
	defer l.mu.Unlock()
	if l.visitor != nil || l.dead {
		return
	}
	l.pings++
	l.conn.SetWriteDeadline(time.Now().Add(lineTime))
	if _, err := io.WriteString(l.conn, `{"t":"ping"}`+"\n"); err != nil {
		hangUp(l.conn) // idle() finds it closed
		return
	}
	l.timer.Reset(pingEvery)
}

// pong reads the answer to a ping. It may come after the open line was sent, when the two passed each other on the way.
func (l *link) pong() bool {
	var m struct{ T string }
	line, err := l.r.ReadSlice('\n')
	if err != nil || json.Unmarshal(line, &m) != nil || m.T != "pong" {
		return false
	}
	l.mu.Lock()
	defer l.mu.Unlock()
	l.pings--
	if l.visitor == nil {
		l.conn.SetReadDeadline(time.Now().Add(silence))
	}
	return true
}

// open gives the link to a visitor: the open line and what he has sent so far go out in one piece. false: the link is dead, he may try another.
func (l *link) open(v *visitor, first []byte) bool {
	l.mu.Lock()
	defer l.mu.Unlock()
	if l.dead {
		return false
	}
	l.timer.Stop()
	l.conn.SetReadDeadline(time.Time{})
	l.conn.SetWriteDeadline(time.Now().Add(lineTime))
	if _, err := l.conn.Write(first); err != nil {
		l.dead = true
		hangUp(l.conn)
		return false
	}
	l.visitor = v
	l.timer = time.AfterFunc(answerTime, func() { hangUp(l.conn) })
	return true
}

// die ends a link that broke while idle, and the visitor who may have got it in the same moment.
func (l *link) die() {
	l.mu.Lock()
	defer l.mu.Unlock()
	l.dead = true
	l.timer.Stop()
	if l.visitor != nil {
		hangUp(l.visitor.conn)
	}
}

func openLine(addr netip.AddrPort) []byte {
	line, _ := json.Marshal(struct {
		T    string `json:"t"`
		Addr string `json:"addr"`
	}{"open", addr.String()}) // two strings cannot fail
	return append(line, '\n')
}
