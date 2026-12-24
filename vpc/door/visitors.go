package main

import (
	"bufio"
	"crypto/tls"
	"encoding/json"
	"io"
	"net"
	"net/netip"
	"slices"
	"strings"
	"sync"
)

// Connections at once (contracts 7).
const (
	maxVisitors  = 512
	maxFromOne   = 16                  // of one address
	maxStrangers = maxVisitors * 3 / 4 // the last quarter is for addresses that the agent knows
)

// visitor is a link that the front has opened: a connection from somewhere on the internet, which speaks TLS with this PC inside the TLS of the link.
type visitor struct {
	*tls.Conn
	r     *bufio.Reader // holds what came together with the open line
	addr  netip.AddrPort
	leave func()
}

func (v *visitor) Read(p []byte) (int, error) { return v.r.Read(p) }

// RemoteAddr is the address of the visitor, not of the front: net/http hands it on with every request.
func (v *visitor) RemoteAddr() net.Addr { return net.TCPAddrFromAddrPort(v.addr) }

func (v *visitor) Close() error {
	v.leave()
	return v.Conn.Close()
}

// visitors is the listener of the HTTP server: what it accepts comes from the links and not from a port.
type visitors struct {
	next   chan net.Conn
	closed chan struct{}

	mu    sync.Mutex
	open  []*visitor            // oldest first
	known map[netip.Prefix]bool // a paired device has logged in from there in the last 30 days
}

func newVisitors() *visitors {
	return &visitors{next: make(chan net.Conn), closed: make(chan struct{})}
}

// hear listens to the agent until it ends. A line {"known": [...]} brings all addresses from which a paired device has logged in lately: no port, IPv6 as a
// network. The door sees no logins itself.
func (s *visitors) hear(agent io.Reader) {
	for in := bufio.NewReader(agent); ; {
		line, err := in.ReadBytes('\n')
		var said struct{ Known []string }
		if json.Unmarshal(line, &said) == nil && said.Known != nil {
			known := map[netip.Prefix]bool{}
			for _, a := range said.Known {
				a, _, _ = strings.Cut(a, "/")
				if addr, err := netip.ParseAddr(a); err == nil {
					known[network(addr)] = true
				}
			}
			s.mu.Lock()
			s.known = known
			s.mu.Unlock()
		}
		if err != nil {
			return
		}
	}
}

// add lets a visitor in, if there is a place for him.
func (s *visitors) add(v *visitor) {
	v.leave = func() {
		s.mu.Lock()
		defer s.mu.Unlock()
		s.open = slices.DeleteFunc(s.open, func(o *visitor) bool { return o == v })
	}
	s.mu.Lock()
	ok := s.room(v)
	if ok {
		s.open = append(s.open, v)
	}
	s.mu.Unlock()
	if !ok {
		v.NetConn().Close()
		return
	}
	s.next <- v
}

// room finds a place for v. When strangers have all of theirs, the address with most gives up its oldest connection, if it keeps as many as the newcomer's
// then has. Without that two dozen addresses could keep him out who comes from a new one, as a phone does every day. Whoever has logged in has nothing to
// fear: his address is known.
func (s *visitors) room(v *visitor) bool {
	from := network(v.addr.Addr())
	count, strangers, most := map[netip.Prefix]int{}, 0, from
	for _, o := range s.open {
		n := network(o.addr.Addr())
		count[n]++
		if s.known[n] {
			continue
		}
		if strangers++; count[n] > count[most] {
			most = n
		}
	}
	switch {
	case count[from] >= maxFromOne:
		return false
	case s.known[from]:
		return len(s.open) < maxVisitors
	case strangers < maxStrangers && len(s.open) < maxVisitors:
		return true
	case count[most]-1 <= count[from]:
		return false
	}
	i := slices.IndexFunc(s.open, func(o *visitor) bool { return network(o.addr.Addr()) == most })
	s.open[i].NetConn().Close() // the HTTP server finds it broken
	s.open = slices.Delete(s.open, i, i+1)
	return true
}

// hangUp ends every connection, for example because the network under them is another one now.
func (s *visitors) hangUp() {
	s.mu.Lock()
	defer s.mu.Unlock()
	for _, v := range s.open {
		v.NetConn().Close()
	}
}

// network is what counts as one address: the /64 of an IPv6 address belongs to one customer as a whole.
func network(addr netip.Addr) netip.Prefix {
	bits := 32
	if addr.Is6() {
		bits = 64
	}
	p, _ := addr.Prefix(bits)
	return p
}

func (s *visitors) Accept() (net.Conn, error) {
	select {
	case v := <-s.next:
		return v, nil
	case <-s.closed:
		return nil, net.ErrClosed
	}
}

func (s *visitors) Close() error {
	close(s.closed)
	return nil
}

func (s *visitors) Addr() net.Addr { return &net.TCPAddr{} }
