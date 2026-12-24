package main

import (
	"bytes"
	"crypto/tls"
	"errors"
	"io"
	"net"
	"strings"
)

const maxHello = 8 << 10

// hello is what the first TLS message of a connection says, and its bytes as they came.
type hello struct {
	name   string   // server name, lower case
	protos []string // ALPN
	raw    []byte
}

var errSeen = errors.New("seen")

// readHello lets Go's own TLS server read the ClientHello and stops it before it answers.
func readHello(conn net.Conn, r io.Reader) (hello, error) {
	var h hello
	var raw bytes.Buffer
	mute := muteConn{conn, io.TeeReader(io.LimitReader(r, maxHello), &raw)}
	err := tls.Server(mute, &tls.Config{GetConfigForClient: func(info *tls.ClientHelloInfo) (*tls.Config, error) {
		h.name, h.protos = strings.ToLower(info.ServerName), info.SupportedProtos
		return nil, errSeen
	}}).Handshake()
	if !errors.Is(err, errSeen) {
		return h, err
	}
	h.raw = raw.Bytes()
	return h, nil
}

// muteConn reads from r and never writes: even an alert would tell a stranger what stands here.
type muteConn struct {
	net.Conn
	r io.Reader
}

func (c muteConn) Read(p []byte) (int, error) { return c.r.Read(p) }
func (muteConn) Write([]byte) (int, error)    { return 0, io.ErrClosedPipe }

// replay is a connection whose first bytes were read already and come again.
type replay struct {
	net.Conn
	r io.Reader
}

func (c replay) Read(p []byte) (int, error) { return c.r.Read(p) }
