package main

import (
	"slices"
	"sync"
	"time"
)

const (
	maxIdle     = 16  // links that wait for a visitor, per PC
	maxVisitors = 200 // open at once, per PC
)

// pool is what one PC has here: its idle links, the visitors who wait for one, and the number of all its visitors.
type pool struct {
	mu       sync.Mutex
	idle     []*link      // oldest first
	waiting  []chan *link // first come, first served
	visitors int
}

func (p *pool) enter() bool {
	p.mu.Lock()
	defer p.mu.Unlock()
	if p.visitors >= maxVisitors {
		return false
	}
	p.visitors++
	return true
}

func (p *pool) leave() {
	p.mu.Lock()
	defer p.mu.Unlock()
	p.visitors--
}

// put adds an idle link, or gives it to the visitor who waits longest. It answers the link that has to go when there are too many.
func (p *pool) put(l *link) *link {
	p.mu.Lock()
	defer p.mu.Unlock()
	if len(p.waiting) > 0 {
		p.waiting[0] <- l
		p.waiting = slices.Delete(p.waiting, 0, 1)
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
func (p *pool) take(until time.Time) *link {
	p.mu.Lock()
	if n := len(p.idle); n > 0 {
		l := p.idle[n-1]
		p.idle = slices.Delete(p.idle, n-1, n)
		p.mu.Unlock()
		return l
	}
	turn := make(chan *link, 1)
	p.waiting = append(p.waiting, turn)
	p.mu.Unlock()

	timer := time.NewTimer(time.Until(until))
	defer timer.Stop()
	select {
	case l := <-turn:
		return l
	case <-timer.C:
	}
	p.mu.Lock()
	defer p.mu.Unlock()
	p.waiting = slices.DeleteFunc(p.waiting, func(c chan *link) bool { return c == turn })
	select {
	case l := <-turn: // it came in this very moment
		return l
	default:
		return nil
	}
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
