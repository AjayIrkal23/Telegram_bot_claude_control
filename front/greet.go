package main

import (
	"bufio"
	"bytes"
	"crypto/sha256"
	"crypto/subtle"
	"crypto/tls"
	"encoding/json"
	"fmt"
	"io"
	"net/netip"
	"strings"
	"time"
)

// greet finishes the TLS handshake with a PC and looks at its first line. A line that is not right is closed without a word. One whose join secret is right
// is told why it is refused, and that does not count against the address it came from: greet then answers how to tell it (contracts 27.2).
func (f *front) greet(conn duplex, r *bufio.Reader, h hello, addr netip.AddrPort) func() bool {
	conn.SetDeadline(time.Now().Add(greetTime))
	secure := tls.Server(replay{conn, io.MultiReader(bytes.NewReader(h.raw), r)}, f.tls)
	lines := bufio.NewReader(secure)
	line, err := lines.ReadSlice('\n')
	var pc struct {
		V    int
		Host string
		Key  string
		Join string
	}
	if err != nil || json.Unmarshal(line, &pc) != nil || pc.V != 1 {
		return nil
	}
	want, listed := f.keys[pc.Host]
	got := sha256.Sum256([]byte(pc.Key))
	keyFits := subtle.ConstantTimeCompare(got[:], want[:]) == 1
	joins := f.names.secret(pc.Join)
	if listed && !keyFits || !listed && !(joins && pc.Key != "" && pc.Host == nameFor(pc.Key, f.names.domain)) {
		return nil
	}
	refuse := func(why string) func() bool {
		return func() bool {
			conn.SetDeadline(time.Now().Add(lineTime))
			fmt.Fprintf(secure, "{\"ok\":false,\"why\":%q}\n", why)
			secure.CloseWrite()
			return false
		}
	}
	if f.blocked[strings.ToLower(pc.Host)] {
		if joins {
			return refuse("blocked")
		}
		return nil
	}
	p, gone := f.pools[pc.Host], func() {}
	if !listed {
		var why string
		if p, why = f.names.admit(pc.Host, addr.Addr()); why != "" {
			return refuse(why)
		}
		gone = func() { f.names.gone(pc.Host) }
	}
	if _, err := io.WriteString(secure, `{"ok":true}`+"\n"); err != nil {
		gone()
		return nil
	}
	conn.SetDeadline(time.Time{})
	l := &link{conn: secure, r: lines, ended: make(chan struct{}), pool: p}
	return func() bool {
		defer gone()
		l.run()
		return true
	}
}
