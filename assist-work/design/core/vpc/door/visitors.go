package main

import (
	"bufio"
	"crypto/tls"
	"net"
	"net/netip"
	"slices"
	"sync"
)

const maxVisitors = 64 // connections at once (contracts 4)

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

	mu   sync.Mutex
	open []*visitor // oldest first
}

func newVisitors() *visitors {
	return &visitors{next: make(chan net.Conn), closed: make(chan struct{})}
}

// add lets a visitor in, if there is a place or somebody gives his up.
func (s *visitors) add(v *visitor) {
	v.leave = func() {
		s.mu.Lock()
		defer s.mu.Unlock()
		s.open = slices.DeleteFunc(s.open, func(o *visitor) bool { return o == v })
	}
	s.mu.Lock()
	full := len(s.open) >= maxVisitors
	if full {
		if i := s.toGo(v); i >= 0 {
			s.open[i].NetConn().Close() // the HTTP server finds it broken
			s.open = slices.Delete(s.open, i, i+1)
			full = false
		}
	}
	if !full {
		s.open = append(s.open, v)
	}
	s.mu.Unlock()
	if full {
		v.NetConn().Close()
		return
	}
	s.next <- v
}

// toGo answers whose place a new visitor may have: the oldest connection of the address with the most of them, when that has more than a quarter of all
// places; -1 for nobody. The front lets one address have 64 connections, and that is all there is here: without this a single stranger could take every
// place and lock the owner out.
func (s *visitors) toGo(v *visitor) int {
	count := map[netip.Prefix]int{}
	greedy := network(v.addr)
	for _, o := range s.open {
		n := network(o.addr)
		if count[n]++; count[n] > count[greedy] {
			greedy = n
		}
	}
	if count[greedy] <= maxVisitors/4 || greedy == network(v.addr) {
		return -1
	}
	return slices.IndexFunc(s.open, func(o *visitor) bool { return network(o.addr) == greedy })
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
func network(a netip.AddrPort) netip.Prefix {
	bits := 32
	if a.Addr().Is6() {
		bits = 64
	}
	p, _ := a.Addr().Prefix(bits)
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
