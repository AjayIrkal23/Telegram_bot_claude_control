package main

import (
	"cmp"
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
	open, count, before int       // before: the count of the last minute
	since               time.Time // begin of the minute that count belongs to
}

func newLimiter(maxOpen, perMinute int) *limiter {
	return &limiter{maxOpen: maxOpen, perMinute: perMinute, sources: map[netip.Prefix]*source{}, swept: time.Now()}
}

// enter takes a place for a connection of addr and answers its source, or nil when that has had its share. n is what it adds to the count of the minute.
func (l *limiter) enter(addr netip.Addr, n int) *source {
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
	if age := now.Sub(s.since); age >= time.Minute {
		s.before = s.count
		if age >= 2*time.Minute {
			s.before = 0
		}
		s.since, s.count = now, 0
	}
	if s.open >= l.maxOpen || s.count >= l.perMinute {
		return nil
	}
	s.open++
	s.count += n
	return s
}

// leave gives the place back that enter took. n is added to the count of the minute, for what is only known at the end.
func (l *limiter) leave(s *source, n int) {
	l.mu.Lock()
	defer l.mu.Unlock()
	s.open--
	s.count += n
}

// compare puts the source first that has had less: new connections in this minute and the last, because each of those costs a link, and then open ones.
// Without the last a crowd that began in the same second would be as good as a newcomer once a minute.
func (l *limiter) compare(a, b *source) int {
	l.mu.Lock()
	defer l.mu.Unlock()
	return cmp.Or(a.before+a.count-b.before-b.count, a.open-b.open)
}

// sweep forgets, once a minute, the addresses that have nothing open and have not come for two minutes.
func (l *limiter) sweep(now time.Time) {
	if now.Sub(l.swept) < time.Minute {
		return
	}
	l.swept = now
	for key, s := range l.sources {
		if s.open == 0 && now.Sub(s.since) >= 2*time.Minute {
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
