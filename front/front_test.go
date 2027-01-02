package main

import (
	"bytes"
	"crypto/tls"
	"errors"
	"io"
	"net"
	"slices"
	"strings"
	"syscall"
	"testing"
	"time"
)

func TestVisitorReachesTheNamedPC(t *testing.T) {
	b := portBench(t)
	for _, name := range []string{mercy, girni} {
		defer b.keep(name, 2, func(v net.Conn, addr string) { io.WriteString(v, name+" "+addr); echo(v, addr) })()
	}
	for _, name := range []string{girni, mercy, mercy, girni} {
		v := b.visit(name, "203.0.113.9")
		// The certificate of the PC is checked in the handshake, so this also shows that TLS ends there and not at the front.
		if err := v.Handshake(); err != nil {
			t.Fatalf("%s: %v", name, err)
		}
		if p := v.ConnectionState().NegotiatedProtocol; p != "h2" {
			t.Fatalf("ALPN %q", p)
		}
		want := name + " 203.0.113.9:51234"
		got := make([]byte, len(want))
		if _, err := io.ReadFull(v, got); err != nil || string(got) != want {
			t.Fatalf("got %q, %v; want %q", got, err, want)
		}
		if err := says(v, "hello"); err != nil {
			t.Fatal(err)
		}
		v.Close()
	}
}

func TestAddressWithoutProxyLine(t *testing.T) {
	b := portBench(t)
	defer b.keep(mercy, 1, func(v net.Conn, addr string) { io.WriteString(v, addr) })()
	v := b.visit(mercy, "")
	defer v.Close()
	if got, _ := io.ReadAll(v); string(got) != v.LocalAddr().String() {
		t.Fatalf("the PC was told %q, the visitor is %s", got, v.LocalAddr())
	}
}

func TestStrangersAreClosed(t *testing.T) {
	b := portBench(t)
	defer b.keep(mercy, 2, echo)()
	hello := string(helloTo(mercy, "h2"))
	cases := map[string]string{
		"unknown name":        string(helloTo("example.org", "h2")),
		"name with more":      string(helloTo("x."+mercy, "h2")),
		"no name":             string(helloTo("127.0.0.1", "h2")),
		"no TLS":              "GET / HTTP/1.1\r\nHost: " + mercy + "\r\n\r\n",
		"forged second line":  "PROXY TCP4 203.0.113.9 172.18.0.7 51234 8443\r\nPROXY TCP4 198.51.100.7 172.18.0.7 1 8443\r\n" + hello,
		"line without an end": "PROXY TCP4 203.0.113.9 172.18.0.7 51234 8443 " + hello + "\n",
	}
	for name, sent := range cases {
		t.Run(name, func(t *testing.T) {
			conn := b.dial()
			defer conn.Close()
			io.WriteString(conn, sent)
			conn.SetReadDeadline(time.Now().Add(5 * time.Second))
			if got, err := io.ReadAll(conn); len(got) != 0 || isTimeout(err) {
				t.Fatalf("got %q, %v", got, err)
			}
		})
	}
	if err := says(b.visit(mercy, ""), "still there"); err != nil {
		t.Fatal(err)
	}
}

func TestWrongKeyIsRefused(t *testing.T) {
	b := portBench(t)
	right := `{"v":1,"host":"` + mercy + `","key":"` + keyOf(mercy) + `"}`
	for name, line := range map[string]string{
		"wrong key":               strings.Replace(right, keyOf(mercy), keyOf("x"), 1),
		"key of the other PC":     strings.Replace(right, keyOf(mercy), keyOf(girni), 1),
		"right key, unknown name": strings.Replace(right, mercy, "pc-other.docketrun.in", 1),
		"no key":                  `{"v":1,"host":"` + mercy + `"}`,
		"unknown name, no key":    `{"v":1,"host":"x"}`,
		"other version":           strings.Replace(right, `"v":1`, `"v":2`, 1),
		"no JSON":                 "hello",
		"endless line":            strings.Repeat("x", 1<<16),
	} {
		t.Run(name, func(t *testing.T) {
			l, answer, err := b.greetFront(line + "\n")
			defer l.Close()
			if answer != "" || err == nil || isTimeout(err) {
				t.Fatalf("got %q, %v", answer, err)
			}
			if n := b.pools[mercy].idleNow() + b.pools[girni].idleNow(); n != 0 {
				t.Fatalf("%d links are kept", n)
			}
		})
	}
	defer b.link(mercy).Close() // the right key still works
}

func TestLinksNeedTheirProtocol(t *testing.T) {
	b := portBench(t)
	c := tls.Client(b.dial(), &tls.Config{ServerName: mercy, NextProtos: []string{linkProto}, InsecureSkipVerify: true, MaxVersion: tls.VersionTLS12})
	defer c.Close()
	if err := c.Handshake(); err == nil {
		t.Fatal("a link over TLS 1.2")
	}
	l := b.link(mercy)
	defer l.Close()
	if s := l.ConnectionState(); s.NegotiatedProtocol != linkProto || !bytes.Equal(s.PeerCertificates[0].Raw, b.tls.Certificates[0].Certificate[0]) {
		t.Fatalf("ALPN %q or another certificate", s.NegotiatedProtocol)
	}
}

func TestReportHoldsOnlyNumbers(t *testing.T) {
	b := portBench(t)
	defer b.keep(mercy, 3, echo)()
	for range 2 {
		v := b.visit(mercy, "203.0.113.9")
		if err := says(v, "secret"); err != nil {
			t.Fatal(err)
		}
		v.Close()
	}
	conn := b.dial()
	io.WriteString(conn, "PROXY TCP4 203.0.113.9 172.18.0.7 51234 8443\r\nno TLS")
	io.ReadAll(conn)
	want := "visitors 2, refused 1, idle links pc-girni.docketrun.in=0 pc.docketrun.in=3"
	eventually(t, func() bool { return b.pools[mercy].idleNow() == 3 })
	if got := b.report(); got != want {
		t.Fatalf("got  %q\nwant %q", got, want)
	}
	if got := b.report(); !strings.HasPrefix(got, "visitors 0, refused 0,") {
		t.Fatalf("the numbers do not start again: %q", got)
	}
}

// Closing a TCP connection with unread bytes in it destroys what is on its way in the other direction. The PC answers and is killed, while the visitor
// goes on sending and has read nothing yet: he still has to get the whole answer.
func TestLastWordsOverTCP(t *testing.T) {
	b := portBench(t)
	answer := strings.Repeat("the end ", 5000)
	pc := b.link(mercy)
	v := b.dial()
	defer v.Close()
	v.(*net.TCPConn).SetReadBuffer(4 << 10) // most of the answer waits in the front
	v.Write(helloTo(mercy, "h2"))
	if _, err := pc.waitOpen(); err != nil {
		t.Fatal(err)
	}
	io.WriteString(pc, answer)
	eventually(t, func() bool { return b.served.Load() == 1 })
	time.Sleep(100 * time.Millisecond) // the answer has left the PC
	reset(pc.NetConn())
	for range 20 {
		io.WriteString(v, strings.Repeat("x", 10_000))
		time.Sleep(10 * time.Millisecond)
	}
	if got, err := io.ReadAll(v); string(got) != answer || err != nil {
		t.Fatalf("%d of %d bytes, %v", len(got), len(answer), err)
	}
}

// Whoever has to go because he does not read goes with a reset. After a normal end the kernel would go on holding what waits for him.
func TestWhoNeverReadsIsReset(t *testing.T) {
	ln, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer ln.Close()
	reader, err := net.Dial("tcp", ln.Addr().String())
	if err != nil {
		t.Fatal(err)
	}
	defer reader.Close()
	stuck, err := ln.Accept()
	if err != nil {
		t.Fatal(err)
	}
	count := func(more ...net.Conn) int {
		writes.Lock()
		defer writes.Unlock()
		for _, c := range more {
			writes.PushBack(c)
		}
		return writes.Len()
	}
	go patient{stuck}.Write(make([]byte, 64<<20))
	eventually(t, func() bool { return count() == 1 })
	other, _ := memPipe()
	count(slices.Repeat([]net.Conn{other}, maxWrites-1)...)
	defer func() { writes.Lock(); writes.Init(); writes.Unlock() }()
	patient{other}.Write([]byte("one more than there may be"))
	if n, err := io.Copy(io.Discard, reader); !errors.Is(err, syscall.ECONNRESET) {
		t.Errorf("after %d bytes: %v", n, err)
	}
}

func isTimeout(err error) bool {
	e, ok := err.(net.Error)
	return ok && e.Timeout()
}

func eventually(t testing.TB, ok func() bool) {
	t.Helper()
	for end := time.Now().Add(10 * time.Second); !ok(); time.Sleep(10 * time.Millisecond) {
		if time.Now().After(end) {
			t.Fatal("it did not happen within 10 seconds")
		}
	}
}

func median(d []time.Duration) time.Duration { slices.Sort(d); return d[len(d)/2] }
