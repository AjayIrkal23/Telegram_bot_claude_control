package main

import (
	"net/netip"
	"sync"
	"time"
)

// limiter counts connections by source address: how many are open, and how many counted in the running minute.
type limiter struct {
	maxOpen, perMinute int

	mu      sync.Mutex
	sources map[netip.Prefix]*source
	swept   time.Time
}

type source struct {
	open, count int
	since       time.Time // begin of the minute that count belongs to
}

func newLimiter(maxOpen, perMinute int) *limiter {
	return &limiter{maxOpen: maxOpen, perMinute: perMinute, sources: map[netip.Prefix]*source{}, swept: time.Now()}
}

// enter takes a place for a connection of addr, or says no. n is what it adds to the count of the minute.
func (l *limiter) enter(addr netip.Addr, n int) bool {
	l.mu.Lock()
	defer l.mu.Unlock()
	now := time.Now()
	l.sweep(now)
	key := network(addr)
	s := l.sources[key]
	if s == nil {
		s = &source{since: now}
		l.sources[key] = s
	}
	if now.Sub(s.since) >= time.Minute {
		s.since, s.count = now, 0
	}
	if s.open >= l.maxOpen || s.count >= l.perMinute {
		return false
	}
	s.open++
	s.count += n
	return true
}

// leave gives the place back that enter took. n is added to the count of the minute, for what is only known at the end.
func (l *limiter) leave(addr netip.Addr, n int) {
	l.mu.Lock()
	defer l.mu.Unlock()
	s := l.sources[network(addr)] // stays while a place is taken
	s.open--
	s.count += n
}

// sweep forgets, once a minute, the addresses that have nothing open and nothing in the running minute.
func (l *limiter) sweep(now time.Time) {
	if now.Sub(l.swept) < time.Minute {
		return
	}
	l.swept = now
	for key, s := range l.sources {
		if s.open == 0 && now.Sub(s.since) >= time.Minute {
			delete(l.sources, key)
		}
	}
}

// network is what counts as one source: an IPv4 address, or the /64 that an IPv6 customer gets as a whole.
func network(addr netip.Addr) netip.Prefix {
	bits := 32
	if addr.Is6() {
		bits = 64
	}
	p, _ := addr.Prefix(bits)
	return p
}
