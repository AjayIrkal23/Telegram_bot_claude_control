package main

import (
	"slices"
	"sync"
	"time"
)

const (
	maxIdle     = 16  // links that wait for a visitor, per PC
	maxVisitors = 512 // open at once, per PC

	pongTime = 500 * time.Millisecond // for a pong on its way; the PCs are about 180 ms away. It costs a visitor of a slower one that wait, never the link
)

// pool is what one PC has here: its idle links, the visitors who wait for one, and the number of all its visitors.
//
// Under a crowd links are what is scarce: a new one costs the PC three round trips, so it brings about ten a second. Served in the order in which they come,
// a dozen addresses with their 60 connections a minute would keep everybody else waiting until he gives up. So the turn is that of the address with least.
type pool struct {
	from  *limiter // the addresses of its visitors
	among *names   // nil for a PC of PC_KEYS; the joined ones share their places (names.go)

	mu       sync.Mutex
	idle     []*link // oldest first
	waiting  []*turn // longest waiting first
	visitors int
}

type turn struct {
	from *source
	link chan *link // nil: somebody else needs his place
}

func newPool() *pool { return &pool{from: newLimiter(16, 60)} }

func (p *pool) compare(a, b *turn) int { return p.from.compare(a.from, b.from) }

// enter takes a place for a visitor. When there is none left, the address with most gives one up on which it only waits; nobody who has a link loses it.
func (p *pool) enter(from *source) bool {
	p.mu.Lock()
	defer p.mu.Unlock()
	if p.visitors >= maxVisitors {
		if len(p.waiting) == 0 {
			return false
		}
		most := slices.MaxFunc(p.waiting, p.compare)
		if p.from.compare(most.from, from) <= 0 {
			return false
		}
		p.end(most, nil)
	}
	p.visitors++
	return true
}

// end is the end of waiting, with a link or without.
func (p *pool) end(t *turn, l *link) {
	p.waiting = slices.DeleteFunc(p.waiting, func(o *turn) bool { return o == t })
	t.link <- l
}

func (p *pool) leave() {
	p.mu.Lock()
	defer p.mu.Unlock()
	p.visitors--
}

// give ends the waiting of the visitor whose turn it is. false: nobody waits.
func (p *pool) give(l *link) bool {
	if len(p.waiting) == 0 {
		return false
	}
	p.end(slices.MinFunc(p.waiting, p.compare), l) // of equals the one who has waited longest
	return true
}

// put adds an idle link, or gives it to a visitor who waits. It answers the link that has to go when there are too many.
func (p *pool) put(l *link) *link {
	p.mu.Lock()
	defer p.mu.Unlock()
	l.heard = time.Now()
	if p.give(l) {
		return nil
	}
	p.idle = append(p.idle, l)
	if len(p.idle) <= maxIdle {
		return nil
	}
	old := p.idle[0]
	p.idle = slices.Delete(p.idle, 0, 1)
	return old
}

// others answers the idle links beside l.
func (p *pool) others(l *link) []*link {
	p.mu.Lock()
	defer p.mu.Unlock()
	return slices.DeleteFunc(slices.Clone(p.idle), func(other *link) bool { return other == l })
}

// asked notes that a link owes a pong from now on.
func (p *pool) asked(l *link) {
	p.mu.Lock()
	defer p.mu.Unlock()
	l.owes = time.Now()
}

// answered notes that a link owes no pong any more. If somebody waits although it was idle, he waits because of that pong, and gets the link now.
func (p *pool) answered(l *link) {
	p.mu.Lock()
	defer p.mu.Unlock()
	l.owes, l.heard = time.Time{}, time.Now()
	if i := slices.Index(p.idle, l); i >= 0 && p.give(l) {
		p.idle = slices.Delete(p.idle, i, i+1)
	}
}

// best is the place of the link that the next visitor gets, or -1. After a change in its network a PC still has links here that are dead without anybody
// knowing it yet; only new ones and those that answer work. So the newest that owes no pong goes first, then the newest whose pong may be on its way.
// One whose pong is late is for nobody: he would sit on it for 10 s and be sent away, while the PC brings a new one within a second.
func (p *pool) best() int {
	coming := -1
	for i, l := range slices.Backward(p.idle) {
		if l.owes.IsZero() {
			return i
		}
		if coming < 0 && time.Since(l.owes) < pongTime {
			coming = i
		}
	}
	return coming
}

// fresher takes an idle link that owes no pong and on which the PC has been heard after since: it is there now, which one that has said nothing since then
// may not be. nil when there is none.
func (p *pool) fresher(since time.Time) *link {
	p.mu.Lock()
	defer p.mu.Unlock()
	for i, l := range slices.Backward(p.idle) {
		if l.owes.IsZero() && l.heard.After(since) {
			p.idle = slices.Delete(p.idle, i, i+1)
			return l
		}
	}
	return nil
}

// take answers an idle link and waits for one until the given time; nil when none came.
func (p *pool) take(from *source, until time.Time) *link {
	p.mu.Lock()
	if i := p.best(); i >= 0 {
		l := p.idle[i]
		p.idle = slices.Delete(p.idle, i, i+1)
		p.mu.Unlock()
		return l
	}
	t := &turn{from, make(chan *link, 1)}
	p.waiting = append(p.waiting, t)
	p.mu.Unlock()

	timer := time.NewTimer(time.Until(until))
	defer timer.Stop()
	select {
	case l := <-t.link:
		return l
	case <-timer.C:
	}
	p.mu.Lock()
	defer p.mu.Unlock()
	if slices.Contains(p.waiting, t) { // else his turn came in this very moment
		p.end(t, nil)
	}
	return <-t.link
}

// takeOldest removes the idle link that has waited longest, for the caller to hang up; nil when there is none.
func (p *pool) takeOldest() *link {
	p.mu.Lock()
	defer p.mu.Unlock()
	if len(p.idle) == 0 {
		return nil
	}
	l := p.idle[0]
	p.idle = slices.Delete(p.idle, 0, 1)
	return l
}

func (p *pool) drop(l *link) {
	p.mu.Lock()
	defer p.mu.Unlock()
	p.idle = slices.DeleteFunc(p.idle, func(other *link) bool { return other == l })
}

func (p *pool) idleNow() int {
	p.mu.Lock()
	defer p.mu.Unlock()
	return len(p.idle)
}
