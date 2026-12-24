package main

import (
	"bufio"
	"io"
	"net/netip"
	"strings"
	"testing"
)

var peer = netip.MustParseAddrPort("172.18.0.5:40000") // Traefik, as the front sees it

func TestProxyLine(t *testing.T) {
	const rest = "\x16\x03\x01rest"
	good := map[string]struct{ line, addr string }{
		"no line":          {"", "172.18.0.5:40000"},
		"IPv4":             {"PROXY TCP4 203.0.113.9 172.18.0.7 51234 8443\r\n", "203.0.113.9:51234"},
		"IPv6":             {"PROXY TCP6 2001:db8::9 2001:db8::1 51234 8443\r\n", "[2001:db8::9]:51234"},
		"IPv4 inside IPv6": {"PROXY TCP6 ::ffff:203.0.113.9 ::1 51234 8443\r\n", "203.0.113.9:51234"},
		"longest":          {"PROXY TCP6 " + strings.Repeat("ffff:", 7) + "ffff " + strings.Repeat("ffff:", 7) + "ffff 65535 65535\r\n", "[ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff]:65535"},
		"unknown":          {"PROXY UNKNOWN\r\n", "172.18.0.5:40000"},
	}
	for name, tc := range good {
		t.Run(name, func(t *testing.T) {
			r := bufio.NewReader(strings.NewReader(tc.line + rest))
			addr, err := readProxy(r, peer)
			if err != nil || addr.String() != tc.addr {
				t.Fatalf("got %v, %v; want %s", addr, err, tc.addr)
			}
			if left, _ := io.ReadAll(r); string(left) != rest {
				t.Fatalf("the bytes after the line changed: %q", left)
			}
		})
	}
}

func TestProxyLineRefused(t *testing.T) {
	bad := map[string]string{
		"empty":              "",
		"cut":                "PROXY TCP4 203.0.113.9",
		"no carriage return": "PROXY TCP4 203.0.113.9 172.18.0.7 51234 8443\n",
		"another word":       "POXY TCP4 203.0.113.9 172.18.0.7 51234 8443\r\n",
		"plain HTTP":         "PUT / HTTP/1.1\r\n",
		"wrong family":       "PROXY TCP4 2001:db8::9 2001:db8::1 51234 8443\r\n",
		"wrong family 6":     "PROXY TCP6 203.0.113.9 172.18.0.7 51234 8443\r\n",
		"zone":               "PROXY TCP6 fe80::1%eth0 fe80::2 51234 8443\r\n",
		"port too high":      "PROXY TCP4 203.0.113.9 172.18.0.7 65536 8443\r\n",
		"port with a sign":   "PROXY TCP4 203.0.113.9 172.18.0.7 +80 8443\r\n",
		"no address":         "PROXY TCP4 \" 172.18.0.7 51234 8443\r\n",
		"two spaces":         "PROXY TCP4  203.0.113.9 172.18.0.7 51234 8443\r\n",
		"one word too many":  "PROXY TCP4 203.0.113.9 172.18.0.7 51234 8443 x\r\n",
		"too long":           "PROXY UNKNOWN " + strings.Repeat("x", 100) + "\r\n",
		"endless":            "PROXY " + strings.Repeat("x", 1<<20),
	}
	for name, line := range bad {
		t.Run(name, func(t *testing.T) {
			if addr, err := readProxy(bufio.NewReader(strings.NewReader(line)), peer); err == nil {
				t.Fatalf("accepted as %v", addr)
			}
		})
	}
}

func FuzzProxyLine(f *testing.F) {
	f.Add("PROXY TCP4 203.0.113.9 172.18.0.7 51234 8443\r\n")
	f.Add("PROXY TCP6 2001:db8::9 2001:db8::1 51234 8443\r\nPROXY TCP4 1.2.3.4 1.2.3.4 1 1\r\n")
	f.Fuzz(func(t *testing.T, line string) {
		addr, err := readProxy(bufio.NewReader(strings.NewReader(line)), peer)
		if again, bad := netip.ParseAddrPort(addr.String()); err == nil && (bad != nil || again != addr) {
			t.Fatalf("%q became %q, which is no address", line, addr)
		}
	})
}
