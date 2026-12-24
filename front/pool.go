package main

import (
	"slices"
	"sync"
	"time"
)

const (
	maxIdle     = 16  // links that wait for a visitor, per PC
	maxVisitors = 512 // open at once, per PC
)

// pool is what one PC has here: its idle links, the visitors who wait for one, and the number of all its visitors.
//
// Under a crowd links are what is scarce: a new one costs the PC three round trips, so it brings about ten a second. Served in the order in which they come,
// a dozen addresses with their 60 connections a minute would keep everybody else waiting until he gives up. So the turn is that of the address with least.
type pool struct {
	from *limiter // the addresses of its visitors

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

// put adds an idle link, or gives it to a visitor who waits. It answers the link that has to go when there are too many.
func (p *pool) put(l *link) *link {
	p.mu.Lock()
	defer p.mu.Unlock()
	if len(p.waiting) > 0 {
		p.end(slices.MinFunc(p.waiting, p.compare), l) // of equals the one who has waited longest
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

// take answers an idle link and waits for one until the given time; nil when none came. The newest goes first: after a change in its network a PC
// still has links here that are dead without anybody knowing it yet, and only the new ones work.
func (p *pool) take(from *source, until time.Time) *link {
	p.mu.Lock()
	if n := len(p.idle); n > 0 {
		l := p.idle[n-1]
		p.idle = slices.Delete(p.idle, n-1, n)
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
