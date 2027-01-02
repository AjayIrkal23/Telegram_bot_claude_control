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
	pool  *pool
	owes  time.Time // since when it owes a pong; zero: it owes none. Belongs to the mu of the pool
	heard time.Time // when it came or sent its last pong. Belongs to the mu of the pool

	mu       sync.Mutex  // held while a line is written, so that no ping can follow the open line
	pings    int         // sent, and their pong not read yet
	probed   bool        // it has the short time for its pong
	visitor  *visitor    // nil while the link is idle, and again when he was moved to another
	answered bool        // the PC has said something to him, or has ended the link: it is his for good
	dead     bool        // no visitor may have it any more
	timer    *time.Timer // idle: the next ping; open: the PC did not answer
}

// run stays with the link until it has ended, with or without a visitor. The caller closes the connection.
func (l *link) run() {
	p := l.pool
	l.conn.SetReadDeadline(time.Now().Add(silence))
	l.mu.Lock()
	l.timer = time.AfterFunc(pingEvery, l.ping)
	l.mu.Unlock()
	if old := p.put(l); old != nil {
		hangUp(old.conn)
	}
	if p.among != nil {
		if old := p.among.trim(); old != nil {
			hangUp(old.conn)
		}
	}
	for _, other := range p.others(l) {
		other.probe()
	}

	v := l.idle()
	if v == nil {
		p.drop(l)
		l.die()
		close(l.ended)
		return
	}
	copyHalf(v.conn, l.conn, l.r)
	close(l.ended)
	<-v.ended // his goroutine still writes to this connection
}

// idle speaks the line protocol. It answers the visitor as soon as everything that comes is for him, and nil when the link has ended before or is not his
// any more.
func (l *link) idle() *visitor {
	for {
		_, err := l.r.Peek(1)
		l.mu.Lock()
		v, owed := l.visitor, l.pings > 0
		his := v != nil && !owed // then this is the first that is for him
		if his {
			l.answered = true
			l.timer.Stop()
		}
		l.mu.Unlock()
		if his {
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
	l.send()
}

// probe asks a link that was here before the newest one whether it is still there: after a change in its network a PC dials anew, and what it had here
// is dead without anybody having heard of it. It gets for its answer what a visitor would give it, not the whole silence, and only once: with each new
// link that comes it would have more time. One that owes a pong already is not asked again.
func (l *link) probe() {
	l.mu.Lock()
	defer l.mu.Unlock()
	if l.probed || l.visitor != nil || l.pings == 0 && !l.send() {
		return
	}
	l.probed = true
	l.conn.SetReadDeadline(time.Now().Add(answerTime))
}

// send writes a ping to an idle link. The caller holds mu.
func (l *link) send() bool {
	if l.visitor != nil || l.dead {
		return false
	}
	if l.pings++; l.pings == 1 {
		l.pool.asked(l)
	}
	l.conn.SetWriteDeadline(time.Now().Add(lineTime))
	if _, err := io.WriteString(l.conn, `{"t":"ping"}`+"\n"); err != nil {
		hangUp(l.conn) // idle() finds it closed
		return false
	}
	l.timer.Reset(pingEvery)
	return true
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
		l.probed = false
		l.conn.SetReadDeadline(time.Now().Add(silence))
	}
	if l.pings == 0 {
		l.pool.answered(l)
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
