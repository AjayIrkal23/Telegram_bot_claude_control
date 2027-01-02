package main

import (
	"crypto/sha256"
	"crypto/subtle"
	"encoding/base32"
	"maps"
	"net/netip"
	"slices"
	"strings"
	"sync"
	"sync/atomic"
	"time"
)

// The PCs that came in with the join secret (contracts 27.2). PC_KEYS does not hold them: the name belongs to the key, so no other PC can take it. Whoever
// has the secret is still a stranger to the PCs that are listed, so these have limits of their own.
const (
	maxNames    = 50
	forgetAfter = 10 * time.Minute // after the last link of a name
	startAfresh = 10 * time.Minute // after a start neither count of new names counts: every PC that is on comes back at once
	joinedIdle  = 300              // waiting links of all joined names together
	joinedMost  = 1500             // their visitors together
)

// nameFor is the only name below the domain that a key may take with the join secret.
func nameFor(key, domain string) string {
	sum := sha256.Sum256([]byte(key))
	return "pc-" + strings.ToLower(base32.StdEncoding.EncodeToString(sum[:])[:16]) + "." + domain
}

type names struct {
	join               [][sha256.Size]byte // of the secrets, the secret taken as text
	domain             string
	perAddress, perDay int
	started            time.Time
	visitors           atomic.Int64

	mu   sync.Mutex
	here map[string]*joined
	seen map[string]bool              // since the start: never new again
	day  []time.Time                  // of the new names of the last 24 hours
	from map[netip.Prefix][]time.Time // of those of the last hour, by address
}

type joined struct {
	pool  *pool
	links int
	left  time.Time // when the last one went
}

func newNames(join [][sha256.Size]byte, domain string, perAddress, perDay int) *names {
	return &names{join: join, domain: domain, perAddress: perAddress, perDay: perDay, started: time.Now(),
		here: map[string]*joined{}, seen: map[string]bool{}, from: map[netip.Prefix][]time.Time{}}
}

// secret says whether the line brings one of the join secrets. A nil names takes none.
func (n *names) secret(join string) bool {
	if n == nil || join == "" {
		return false
	}
	got, right := sha256.Sum256([]byte(join)), 0
	for _, want := range n.join {
		right |= subtle.ConstantTimeCompare(got[:], want[:])
	}
	return right == 1
}

// admit takes a link of a name that has shown its secret and its key, and answers its pool, or why not: "full" or "limit". Every link that it takes has to
// be given back with gone.
func (n *names) admit(name string, addr netip.Addr) (*pool, string) {
	n.mu.Lock()
	defer n.mu.Unlock()
	now := time.Now()
	n.sweep(now)
	j := n.here[name]
	if j == nil {
		if len(n.here) >= maxNames {
			return nil, "full"
		}
		if !n.seen[name] && now.Sub(n.started) >= startAfresh {
			from := network(addr)
			n.day, n.from[from] = since(n.day, now.Add(-24*time.Hour)), since(n.from[from], now.Add(-time.Hour))
			if len(n.day) >= n.perDay || len(n.from[from]) >= n.perAddress {
				return nil, "limit"
			}
			n.day, n.from[from] = append(n.day, now), append(n.from[from], now)
		}
		n.seen[name] = true
		j = &joined{pool: newPool()}
		j.pool.among = n
		n.here[name] = j
	}
	j.links++
	return j.pool, ""
}

func (n *names) gone(name string) {
	n.mu.Lock()
	defer n.mu.Unlock()
	if j := n.here[name]; j != nil {
		if j.links--; j.links == 0 {
			j.left = time.Now()
		}
	}
}

// find answers the pool of a name for a visitor, or nil.
func (n *names) find(name string) *pool {
	if n == nil {
		return nil
	}
	n.mu.Lock()
	defer n.mu.Unlock()
	n.sweep(time.Now())
	if j := n.here[name]; j != nil {
		return j.pool
	}
	return nil
}

// sweep forgets the names that have had no link for a while, and the addresses that have brought no new one for an hour. The caller holds mu.
func (n *names) sweep(now time.Time) {
	maps.DeleteFunc(n.here, func(_ string, j *joined) bool { return j.links == 0 && now.Sub(j.left) >= forgetAfter })
	maps.DeleteFunc(n.from, func(_ netip.Prefix, at []time.Time) bool { return len(since(at, now.Add(-time.Hour))) == 0 })
}

// since keeps the moments after the given one; they are in order.
func since(at []time.Time, after time.Time) []time.Time {
	i := 0
	for i < len(at) && !at[i].After(after) {
		i++
	}
	return at[i:]
}

// trim keeps all joined names together at their share of waiting links: the one that waits with most gives up its oldest, which its PC dials anew only when
// it has fewer than it wants.
func (n *names) trim() *link {
	n.mu.Lock()
	defer n.mu.Unlock()
	total, most, count := 0, (*pool)(nil), 0
	for _, j := range n.here {
		idle := j.pool.idleNow()
		total += idle
		if idle > count {
			most, count = j.pool, idle
		}
	}
	if total <= joinedIdle {
		return nil
	}
	return most.takeOldest()
}

// enter takes one of the places for visitors that the joined names have together. Each that it takes has to be given back with leave.
func (n *names) enter() bool {
	if n.visitors.Add(1) <= joinedMost {
		return true
	}
	n.visitors.Add(-1)
	return false
}

func (n *names) leave() { n.visitors.Add(-1) }

// pools answers the joined names that are here, in order, for the report.
func (n *names) pools() (list []string, idle []int) {
	if n == nil {
		return nil, nil
	}
	n.mu.Lock()
	defer n.mu.Unlock()
	n.sweep(time.Now())
	for _, name := range slices.Sorted(maps.Keys(n.here)) {
		list, idle = append(list, name), append(idle, n.here[name].pool.idleNow())
	}
	return list, idle
}
