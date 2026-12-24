package main

import (
	"bytes"
	"crypto/tls"
	"io"
	"net"
	"slices"
	"strings"
	"testing"
	"testing/iotest"
)

// wire stands for a connection whose other side sends nothing more; it keeps what is written to it.
type wire struct {
	net.Conn
	sent bytes.Buffer
}

func (w *wire) Write(p []byte) (int, error) { return w.sent.Write(p) }
func (w *wire) Read([]byte) (int, error)    { return 0, io.EOF }

// helloTo answers the bytes that a real TLS client sends first.
func helloTo(name string, protos ...string) []byte {
	w := &wire{}
	tls.Client(w, &tls.Config{ServerName: name, NextProtos: protos}).Handshake()
	return w.sent.Bytes()
}

// longHello is a ClientHello with n more names of 99 letters in its ALPN list.
func longHello(n int) []byte {
	return helloTo("pc.docketrun.in", slices.Repeat([]string{strings.Repeat("x", 99)}, n)...)
}

func record(typ byte, payload []byte) []byte {
	return append([]byte{typ, 3, 1, byte(len(payload) >> 8), byte(len(payload))}, payload...)
}

func TestHello(t *testing.T) {
	whole := helloTo("PC.docketrun.in", "h2", "http/1.1")
	cases := map[string]io.Reader{
		"in one piece":       bytes.NewReader(whole),
		"byte by byte":       iotest.OneByteReader(bytes.NewReader(whole)),
		"in two TLS records": bytes.NewReader(append(record(22, whole[5:200]), record(22, whole[200:])...)),
		"more behind it":     bytes.NewReader(append(bytes.Clone(whole), "early"...)),
	}
	for name, r := range cases {
		t.Run(name, func(t *testing.T) {
			back := &wire{}
			var sent bytes.Buffer
			h, err := readHello(back, io.TeeReader(r, &sent))
			if err != nil || h.name != "pc.docketrun.in" || !slices.Equal(h.protos, []string{"h2", "http/1.1"}) {
				t.Fatalf("got %q %q %v", h.name, h.protos, err)
			}
			if !bytes.Equal(h.raw, sent.Bytes()) {
				t.Fatalf("%d bytes were read and %d kept", sent.Len(), len(h.raw))
			}
			if back.sent.Len() != 0 {
				t.Fatalf("the front answered before it knew who is there: %x", back.sent.Bytes())
			}
		})
	}
}

func TestHelloLength(t *testing.T) {
	fits, tooLong := longHello(60), longHello(90)
	if len(fits) < 6<<10 || len(fits) > 8<<10 || len(tooLong) <= 8<<10 {
		t.Fatalf("test hellos of %d and %d bytes", len(fits), len(tooLong))
	}
	if h, err := readHello(&wire{}, bytes.NewReader(fits)); err != nil || h.name != "pc.docketrun.in" {
		t.Fatalf("%d bytes were refused: %v", len(fits), err)
	}
	r := bytes.NewReader(append(tooLong, make([]byte, 1<<20)...))
	before := r.Len()
	if _, err := readHello(&wire{}, r); err == nil || before-r.Len() > 8<<10 {
		t.Fatalf("error %v after %d bytes", err, before-r.Len())
	}
}

func TestHelloRefused(t *testing.T) {
	good := helloTo("pc.docketrun.in")
	cases := map[string][]byte{
		"nothing":                nil,
		"cut":                    good[:len(good)-1],
		"plain HTTP":             []byte("GET / HTTP/1.1\r\nHost: pc.docketrun.in\r\n\r\n"),
		"a second PROXY line":    append([]byte("PROXY TCP4 1.2.3.4 1.2.3.4 1 1\r\n"), good...),
		"an alert":               record(21, []byte{2, 0}),
		"application data":       record(23, []byte("hello")),
		"empty records":          bytes.Repeat(record(22, nil), 2000),
		"another handshake type": record(22, append([]byte{2}, good[6:]...)),
		"SSL 2":                  {0x80, 0x2e, 1, 0, 2, 0, 0x15, 0, 0, 0, 0x10},
	}
	for name, sent := range cases {
		t.Run(name, func(t *testing.T) {
			back := &wire{}
			if h, err := readHello(back, bytes.NewReader(sent)); err == nil {
				t.Fatalf("accepted, name %q", h.name)
			}
			if back.sent.Len() != 0 {
				t.Fatalf("answered %x", back.sent.Bytes())
			}
		})
	}
}

func FuzzHello(f *testing.F) {
	f.Add(helloTo("pc.docketrun.in", "h2"))
	f.Add(helloTo("pc.docketrun.in", linkProto))
	f.Fuzz(func(t *testing.T, sent []byte) {
		back := &wire{}
		h, err := readHello(back, bytes.NewReader(sent))
		if err == nil && !bytes.HasPrefix(sent, h.raw) {
			t.Fatal("what was kept is not what came")
		}
		if back.sent.Len() != 0 {
			t.Fatal("answered")
		}
	})
}
