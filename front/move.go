package main

import (
	"sync"
	"time"
)

const (
	lateAfter = 2 * time.Second // for the first byte of a PC that is there: it is about 200 ms away and orders no certificate while a visitor waits
	lookEvery = 100 * time.Millisecond
)

// visitor is what his goroutine and his link share. In TLS he says nothing after his hello until the PC has answered, and as long as that is so a link
// that stays silent can be exchanged: after a change in its network a PC never gets what is written to a link that it had before.
type visitor struct {
	conn  duplex
	ended chan struct{} // closed when nothing more goes from here to the PC
	first []byte        // the open line and his hello

	mu    sync.Mutex
	link  *link       // the one that he has
	since time.Time   // when he got it
	look  *time.Timer // for a better one, while the PC says nothing
	done  bool        // he keeps the one that he has
}

// await starts the looking, right after he got his link.
func (v *visitor) await(l *link) {
	v.mu.Lock()
	defer v.mu.Unlock()
	v.link, v.since = l, time.Now()
	v.look = time.AfterFunc(lateAfter, v.better)
}

// better runs while the PC says nothing. It moves him, once, to a link on which the PC has been heard since he got his. While there is none, the other
// links are asked: who answers is there.
func (v *visitor) better() {
	v.mu.Lock()
	defer v.mu.Unlock()
	if v.done || v.move() {
		return
	}
	for _, other := range v.link.pool.others(v.link) {
		other.probe()
	}
	v.look.Reset(lookEvery)
}

// move exchanges a silent link for a better one. true: there is nothing more to look for, he was moved, or the link is his because the PC has answered.
func (v *visitor) move() bool {
	old := v.link
	old.mu.Lock()
	defer old.mu.Unlock()
	if old.answered {
		return true
	}
	for l := old.pool.fresher(v.since); l != nil; l = old.pool.fresher(v.since) {
		if l.open(v, v.first) {
			v.link = l
			old.visitor, old.dead = nil, true // its goroutine ends without a word to him
			hangUp(old.conn)
			return true
		}
	}
	return false
}

// settle ends the looking, because he has said more than his hello or has left, and answers the link that is his.
func (v *visitor) settle() *link {
	v.mu.Lock()
	defer v.mu.Unlock()
	v.done = true
	v.look.Stop()
	return v.link
}
