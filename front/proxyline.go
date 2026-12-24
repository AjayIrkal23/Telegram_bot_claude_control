package main

import (
	"bufio"
	"errors"
	"net/netip"
	"strconv"
	"strings"
)

const maxProxyLine = 107 // of the PROXY protocol, version 1, with its line end

var errProxyLine = errors.New("broken PROXY line")

// readProxy takes the PROXY protocol v1 line off r, if there is one, and answers the address of the visitor. Traefik writes that line,
// because the connection itself comes from Traefik. Only one line is taken: a second one, sent by a visitor, is then a broken ClientHello.
func readProxy(r *bufio.Reader, peer netip.AddrPort) (netip.AddrPort, error) {
	first, err := r.Peek(1)
	if err != nil {
		return peer, err
	}
	if first[0] != 'P' { // a TLS record begins with 0x16
		return peer, nil
	}
	raw, err := r.ReadSlice('\n')
	line, whole := strings.CutSuffix(string(raw), "\r\n")
	if err != nil || !whole || len(raw) > maxProxyLine {
		return peer, errProxyLine
	}
	f := strings.Split(line, " ")
	if len(f) >= 2 && f[0] == "PROXY" && f[1] == "UNKNOWN" { // the protocol says: use the address of the connection
		return peer, nil
	}
	if len(f) != 6 || f[0] != "PROXY" {
		return peer, errProxyLine
	}
	addr, err := netip.ParseAddr(f[2])
	port, err2 := strconv.ParseUint(f[4], 10, 16)
	familyFits := f[1] == "TCP4" && addr.Is4() || f[1] == "TCP6" && addr.Is6() && addr.Zone() == ""
	if err != nil || err2 != nil || !familyFits {
		return peer, errProxyLine
	}
	return netip.AddrPortFrom(addr.Unmap(), uint16(port)), nil
}
