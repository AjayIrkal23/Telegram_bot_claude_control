package main

import (
	"encoding/binary"
	"io"
	"net"
	"strings"
	"testing"

	"golang.org/x/net/dns/dnsmessage"
)

// bothOnOnePort: a free port for UDP may be taken for TCP by another socket, so it tries a few.
func bothOnOnePort(t *testing.T) (net.PacketConn, net.Listener) {
	var err error
	for range 10 {
		var udp net.PacketConn
		var tcp net.Listener
		if udp, err = net.ListenPacket("udp", "127.0.0.1:0"); err != nil {
			continue
		}
		if tcp, err = net.Listen("tcp", udp.LocalAddr().String()); err == nil {
			return udp, tcp
		}
		udp.Close()
	}
	t.Fatal(err)
	return nil, nil
}

// aDNS answers on one port of this PC over UDP and TCP. A name that starts with "long." is cut short over UDP, "bad." fails, and one that is not
// listed does not exist.
func aDNS(t *testing.T, records map[string][]caaRecord) string {
	udp, tcp := bothOnOnePort(t)
	t.Cleanup(func() { udp.Close(); tcp.Close() })
	answer := func(query []byte, overUDP bool) []byte {
		var p dnsmessage.Parser
		h, err := p.Start(query)
		if err != nil {
			return nil
		}
		q, err := p.Question()
		if err != nil || q.Type != caaType {
			return nil
		}
		name := strings.TrimSuffix(q.Name.String(), ".")
		found, known := records[name]
		head := dnsmessage.Header{ID: h.ID, Response: true}
		switch {
		case strings.HasPrefix(name, "bad."):
			head.RCode = dnsmessage.RCodeServerFailure
		case !known:
			head.RCode = dnsmessage.RCodeNameError
		}
		if overUDP && strings.HasPrefix(name, "long.") {
			head.Truncated, found = true, nil
		}
		b := dnsmessage.NewBuilder(nil, head)
		b.EnableCompression()
		b.StartQuestions()
		b.Question(q)
		b.StartAnswers()
		if len(found) > 0 { // a CNAME before them, which is passed over
			b.CNAMEResource(dnsmessage.ResourceHeader{Name: q.Name, Class: dnsmessage.ClassINET}, dnsmessage.CNAMEResource{CNAME: q.Name})
		}
		for _, r := range found {
			data := append([]byte{0, byte(len(r.tag))}, r.tag+r.value...)
			b.UnknownResource(dnsmessage.ResourceHeader{Name: q.Name, Class: dnsmessage.ClassINET}, dnsmessage.UnknownResource{Type: caaType, Data: data})
		}
		message, _ := b.Finish()
		return message
	}
	go func() {
		buffer := make([]byte, 512)
		for {
			n, from, err := udp.ReadFrom(buffer)
			if err != nil {
				return
			}
			udp.WriteTo(answer(buffer[:n], true), from)
		}
	}()
	go func() {
		for {
			conn, err := tcp.Accept()
			if err != nil {
				return
			}
			var length [2]byte
			io.ReadFull(conn, length[:])
			query := make([]byte, binary.BigEndian.Uint16(length[:]))
			io.ReadFull(conn, query)
			reply := answer(query, false)
			conn.Write(append(binary.BigEndian.AppendUint16(nil, uint16(len(reply))), reply...))
			conn.Close()
		}
	}()
	return udp.LocalAddr().String()
}
